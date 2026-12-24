// What stands on top of the page as running, apart from the page so tests can reach it.
import { isShown } from './job-text.mjs';

// A run whose collector was killed stays "running" for ever; it must not hold the top.
const LOST_MS = 60_000;
// The next run of a job usually follows at once; its panel should not jump in between.
const NEXT_RUN_MS = 60_000;

const gpuOf = job => (job?.current && !job.current.stale && job.current.gpu) || null;

/** The running jobs and the other running runs, oldest first so that no panel moves
 * when one starts, and the ids that need no place below. */
export function splitNow(runs, jobs, now) {
  const live = new Map(runs
    .filter(run => run.status === 'running' && now - run.receivedAt < LOST_MS).map(run => [run.id, run]));
  const topJobs = jobs.filter(job => isShown(job) && (job.current ? live.has(job.current.runId)
    : job.status === 'idle' && now - Date.parse(job.finishedAt) < NEXT_RUN_MS));
  const inJobs = new Set(topJobs.map(job => job.current?.runId));
  const items = [
    ...topJobs.map(job => ({ id: `job ${job.id}`, startedAt: job.startedAt, job, run: live.get(job.current?.runId), gpu: gpuOf(job) })),
    ...[...live.values()].filter(run => !inJobs.has(run.id)).map(run => ({
      id: `run ${run.id}`, startedAt: run.startedAt, run,
      gpu: gpuOf(jobs.find(job => job.current?.runId === run.id)),
    })),
  ].sort((a, b) => (a.startedAt ?? '').localeCompare(b.startedAt ?? ''));
  return { items, runIds: new Set(live.keys()), jobIds: new Set(topJobs.map(job => job.id)) };
}

/** The load of the whole Mac: every run reports the same machine, so one of them is enough. */
export function machineLoad(items) {
  return items.findLast(item => item.gpu)?.gpu ?? null;
}

/** Time left in the current phase; null when the last estimate is too old. */
export function phaseRemainingMs(run, now) {
  const { etaSeconds, observedAt } = run.progress ?? {};
  const age = now - Date.parse(observedAt);
  if (etaSeconds == null || run.stale || run.status !== 'running' || age > 5000) return null;
  return Math.max(etaSeconds * 1000 - Math.max(age, 0), 0);
}
