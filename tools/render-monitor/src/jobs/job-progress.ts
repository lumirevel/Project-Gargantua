// A job is one wanted result, rendered by one or more runs (EVENTS.md). The
// server keeps a small record per run so the job survives the eviction of runs.
import type { RunRecord } from '../runs/run.types.js';
import { CURVE_POINTS } from './job-validation.js';
import { type Batch, type CurrentRun, type JobRecord, type JobRun, type JobView, type LiveRun, PHASES, type PhaseProgress } from './job.types.js';

const RECENT_BATCHES = 3;  // the time left follows these
const SHOWN_BATCHES = 60;
const KEPT_BATCHES = 500;

/** What a job remembers of one run: everything but its live progress. A run
 * reports only its last batches, so earlier ones come from the `previous` record. */
export function recordRun(
  run: Pick<RunRecord, 'id' | 'status' | 'startedAt'> & Partial<RunRecord>, previous?: JobRun,
): JobRun {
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

type Range = [first: number, end: number];

/** Sorted, disjoint [first, end) ranges. */
function merge(ranges: Range[]): Range[] {
  const merged: Range[] = [];
  for (const [first, end] of ranges.filter(([a, b]) => b > a).sort((a, b) => a[0] - b[0])) {
    const last = merged.at(-1);
    if (last && first <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([first, end]);
  }
  return merged;
}

const size = (ranges: Range[]): number => ranges.reduce((sum, [first, end]) => sum + end - first, 0);

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

/** Share of a phase's time that has passed when `share` of its work is done. */
function timeShare(share: number, curve?: number[]): number {
  if (!curve) return share;
  const at = share * CURVE_POINTS;
  const step = Math.min(Math.floor(at), CURVE_POINTS - 1);
  const from = step ? curve[step - 1] : 0;
  return (from + (curve[step] - from) * (at - step)) / 1000;
}

/** Fraction of the running batch's time, from how the phases of the last batch went. */
function batchFraction(phase: PhaseProgress | null, { phaseMs, curves }: Partial<Batch> = {}): number | null {
  const time = (name: PhaseProgress['name']): number => phaseMs?.[name] ?? 0;
  const total = PHASES.reduce((sum, name) => sum + time(name), 0);
  if (!total) return null;
  if (!phase) return 0;
  const before = PHASES.slice(0, PHASES.indexOf(phase.name)).reduce((sum, name) => sum + time(name), 0);
  const within = phase.total ? timeShare(phase.done / phase.total, curves?.[phase.name]) : 1;
  return (before + time(phase.name) * within) / total;
}

/** The job as the API shows it. `liveRun(id)` gives the current run, if it is still kept. */
export function describeJob(job: JobRecord, liveRun: (id: string) => LiveRun | undefined | false): JobView {
  const runs = [...job.runs].sort((a, b) => a.startedAt.localeCompare(b.startedAt));
  const span = (run: JobRun): Range | null => (run.frames ? [run.frames.first, run.frames.first + run.frames.total] : null);
  const described = runs.map(({ batches: _, ...run }, index) => {
    const own = span(runs[index]);
    const earlier = runs.slice(0, index).map(span);
    const attempt = 1 + earlier.filter(range => own && range && range[0] < own[1] && own[0] < range[1]).length;
    return { ...run, attempt };
  });

  const finished = merge(runs.flatMap(({ frames }): Range[] => (frames ? [[frames.first, frames.first + frames.done]] : [])));
  const total = job.frames ?? (runs.length === 1 ? runs[0].frames?.total ?? null : null);
  const done = total === null ? size(finished) : Math.min(size(finished), total);

  const batches = runs.flatMap(run => run.batches);
  const recent = batches.slice(-RECENT_BATCHES);
  const frameMs = recent.length
    ? Math.round(median(recent.map(item => item.elapsedMs / (item.last - item.first + 1)))) : null;

  // A run whose launcher and collector were both killed stays "running" for ever;
  // it stops counting once a later run exists.
  const running = runs.filter(run => run.status === 'running')
    .map((run): LiveRun => liveRun(run.id) || { id: run.id, stale: true })
    .filter(run => !run.stale || run.id === runs.at(-1)?.id);
  const active = running.filter(run => !run.stale).at(-1) ?? running.at(-1) ?? null;
  let current: CurrentRun | null = null;
  if (active) {
    const { batch = null, phase = null } = active.render ?? {};
    const fraction = batch ? batchFraction(phase, batches.at(-1)) : null;
    current = { runId: active.id, stale: active.stale, batch, phase, batchFraction: fraction, gpu: active.gpu ?? null };
  }

  const last = runs.at(-1);
  const status = running.length ? 'running'
    : (total === null ? last?.status === 'completed' : done >= total) ? 'completed' : 'idle';

  let remainingMs: number | null = null;
  if (status === 'running' && current && !current.stale && total !== null && frameMs !== null) {
    // Frames of the running batch count as work even when an earlier run made them.
    const batch: Range[] = current.batch ? [[current.batch.first, current.batch.last + 1]] : [];
    const waiting = Math.max(total - size(merge([...finished, ...batch])), 0);
    remainingMs = Math.round(frameMs * (waiting + size(batch) * (1 - (current.batchFraction ?? 0))));
  }
  return {
    id: job.id, name: job.name, status, startedAt: runs[0]?.startedAt ?? null,
    finishedAt: status === 'running' ? null : last?.finishedAt ?? null,
    frames: { done, total }, frameMs, remainingMs, current,
    batches: batches.slice(-SHOWN_BATCHES).map(({ first, last: end, elapsedMs }) => (
      { first, last: end, frameMs: Math.round(elapsedMs / (end - first + 1)) })),
    retries: runs.reduce((sum, run) => sum + run.retries, 0),
    last: last ? { status: last.status, exitCode: last.exitCode, error: last.error } : null,
    runs: described,
  };
}
