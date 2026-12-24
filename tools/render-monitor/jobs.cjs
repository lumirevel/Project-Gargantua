// A job is one wanted result, rendered by one or more runs (EVENTS.md). The
// server keeps a small record per run so the job survives the eviction of runs.

const PHASES = ['trace', 'refine', 'compose'];
const RECENT_BATCHES = 3;  // the time left follows these
const SHOWN_BATCHES = 60;
const KEPT_BATCHES = 500;
const CURVE_POINTS = 20;
const JOB_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const isCount = value => Number.isSafeInteger(value) && value >= 0;
const isRange = value => isCount(value?.first) && isCount(value?.last) && value.first <= value.last;

function validJob(job) {
  return JOB_ID.test(job?.id) && typeof job.name === 'string' && job.name.length <= 200 &&
    (job.frames === null || (isCount(job.frames) && job.frames >= 1 && job.frames <= 1_000_000));
}

function validRender(render) {
  const { frames, batch, phase, batches, retries } = render;
  return isCount(frames?.first) && isCount(frames.done) && isCount(frames.total) && frames.done <= frames.total &&
    (batch === null || isRange(batch)) &&
    (phase === null || (PHASES.includes(phase?.name) && isCount(phase.done) && isCount(phase.total) &&
      phase.done <= phase.total)) &&
    isCount(retries) && Array.isArray(batches) && batches.length <= 10 &&
    batches.every(item => isRange(item) && isCount(item.elapsedMs) &&
      item.phaseMs && typeof item.phaseMs === 'object' &&
      Object.entries(item.phaseMs).every(([name, value]) => PHASES.includes(name) && isCount(value)) &&
      (item.curves === undefined || validCurves(item.curves)));
}

const validCurves = curves => curves !== null && typeof curves === 'object' &&
  Object.entries(curves).every(([name, curve]) => PHASES.includes(name) && Array.isArray(curve) &&
    curve.length === CURVE_POINTS && curve.every((value, i) => isCount(value) && value <= 1000 && value >= (curve[i - 1] ?? 0)));

function validGpu(gpu) {
  return isCount(gpu.utilization) && gpu.utilization <= 100 && isCount(gpu.average) && gpu.average <= 100 &&
    isCount(gpu.memoryBytes);
}

/** What a job remembers of one run: everything but its live progress. A run
 * reports only its last batches, so earlier ones come from the `previous` record. */
function recordRun(run, previous) {
  const { frames, batches = [], retries = 0 } = run.render ?? {};
  const succeeded = run.status === 'completed';
  return {
    id: run.id, status: run.status, startedAt: run.startedAt, finishedAt: run.finishedAt ?? null,
    exitCode: run.exitCode ?? null, error: run.error ?? null, retries,
    // Events can be lost; a verified exit means that every frame of the run exists.
    frames: frames ? { ...frames, done: succeeded ? frames.total : frames.done } : null,
    batches: [
      ...(previous?.batches ?? []).filter(old => !batches.some(item => item.first === old.first)), ...batches,
    // Only the last batch's curves predict the next one.
    ].slice(-KEPT_BATCHES).map(({ curves, ...item }, i, all) => (i === all.length - 1 && curves ? { ...item, curves } : item)),
  };
}

/** Sorted, disjoint [first, end) ranges. */
function merge(ranges) {
  const merged = [];
  for (const [first, end] of ranges.filter(([a, b]) => b > a).sort((a, b) => a[0] - b[0])) {
    const last = merged.at(-1);
    if (last && first <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([first, end]);
  }
  return merged;
}

const size = ranges => ranges.reduce((sum, [first, end]) => sum + end - first, 0);

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

/** Share of a phase's time that has passed when `share` of its work is done. */
function timeShare(share, curve) {
  if (!curve) return share;
  const at = share * CURVE_POINTS;
  const step = Math.min(Math.floor(at), CURVE_POINTS - 1);
  const from = step ? curve[step - 1] : 0;
  return (from + (curve[step] - from) * (at - step)) / 1000;
}

/** Fraction of the running batch's time, from how the phases of the last batch went. */
function batchFraction(phase, { phaseMs, curves } = {}) {
  const total = PHASES.reduce((sum, name) => sum + (phaseMs?.[name] ?? 0), 0);
  if (!total) return null;
  if (!phase) return 0;
  const before = PHASES.slice(0, PHASES.indexOf(phase.name)).reduce((sum, name) => sum + (phaseMs[name] ?? 0), 0);
  const within = phase.total ? timeShare(phase.done / phase.total, curves?.[phase.name]) : 1;
  return (before + (phaseMs[phase.name] ?? 0) * within) / total;
}

/** The job as the API shows it. `liveRun(id)` gives the current run, if it is still kept. */
function describeJob(job, liveRun) {
  const runs = [...job.runs].sort((a, b) => a.startedAt.localeCompare(b.startedAt));
  const span = run => (run.frames ? [run.frames.first, run.frames.first + run.frames.total] : null);
  const described = runs.map((run, index) => {
    const own = span(run);
    const earlier = runs.slice(0, index).map(span);
    const attempt = 1 + earlier.filter(range => own && range && range[0] < own[1] && own[0] < range[1]).length;
    return { ...run, attempt };
  });

  const finished = merge(runs.filter(run => run.frames)
    .map(({ frames }) => [frames.first, frames.first + frames.done]));
  const total = job.frames ?? (runs.length === 1 ? runs[0].frames?.total ?? null : null);
  const done = total === null ? size(finished) : Math.min(size(finished), total);

  const batches = runs.flatMap(run => run.batches);
  const recent = batches.slice(-RECENT_BATCHES);
  const frameMs = recent.length
    ? Math.round(median(recent.map(item => item.elapsedMs / (item.last - item.first + 1)))) : null;

  // A run whose launcher and collector were both killed stays "running" for ever;
  // it stops counting once a later run exists.
  const running = runs.filter(run => run.status === 'running').map(run => liveRun(run.id) || { id: run.id, stale: true })
    .filter(run => !run.stale || run.id === runs.at(-1).id);
  const active = running.filter(run => !run.stale).at(-1) ?? running.at(-1) ?? null;
  let current = null;
  if (active) {
    const { batch = null, phase = null } = active.render ?? {};
    const fraction = batch ? batchFraction(phase, batches.at(-1)) : null;
    current = { runId: active.id, stale: active.stale, batch, phase, batchFraction: fraction,
      gpu: active.gpu ?? null };
  }

  const status = running.length ? 'running'
    : (total === null ? runs.at(-1)?.status === 'completed' : done >= total) ? 'completed' : 'idle';

  let remainingMs = null;
  if (status === 'running' && !current?.stale && current && total !== null && frameMs !== null) {
    // Frames of the running batch count as work even when an earlier run made them.
    const batch = current.batch ? [[current.batch.first, current.batch.last + 1]] : [];
    const waiting = Math.max(total - size(merge([...finished, ...batch])), 0);
    remainingMs = Math.round(frameMs * (waiting + size(batch) * (1 - (current.batchFraction ?? 0))));
  }
  return {
    id: job.id, name: job.name, status, startedAt: runs[0]?.startedAt ?? null,
    finishedAt: status === 'running' ? null : runs.at(-1)?.finishedAt ?? null,
    frames: { done, total }, frameMs, remainingMs, current,
    batches: batches.slice(-SHOWN_BATCHES).map(({ first, last, elapsedMs }) => (
      { first, last, frameMs: Math.round(elapsedMs / (last - first + 1)) })),
    retries: runs.reduce((sum, run) => sum + run.retries, 0),
    last: runs.length ? { status: runs.at(-1).status, exitCode: runs.at(-1).exitCode, error: runs.at(-1).error } : null,
    runs: described.map(({ batches: _, ...run }) => run),
  };
}

module.exports = { describeJob, recordRun, validGpu, validJob, validRender };
