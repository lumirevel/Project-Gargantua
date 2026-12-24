import { type Batch, type FrameRange, type GpuLoad, type JobReference, PHASES, type PhaseName, type RenderProgress } from './job.types.js';

export const CURVE_POINTS = 20;
const JOB_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

type Loose<T> = { [K in keyof T]?: unknown };
const isObject = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === 'object';
const isCount = (value: unknown): value is number => Number.isSafeInteger(value) && (value as number) >= 0;
const isPhase = (name: unknown): name is PhaseName => PHASES.includes(name as PhaseName);
const isRange = (value: unknown): value is FrameRange =>
  isObject(value) && isCount(value.first) && isCount(value.last) && value.first <= value.last;

export function isJobReference(value: unknown): value is JobReference {
  if (!isObject(value)) return false;
  const { id, name, frames }: Loose<JobReference> = value;
  return typeof id === 'string' && JOB_ID.test(id) && typeof name === 'string' && name.length <= 200 &&
    (frames === null || (isCount(frames) && frames >= 1 && frames <= 1_000_000));
}

const isCurves = (value: unknown): value is Batch['curves'] => isObject(value) &&
  Object.entries(value).every(([name, curve]) => isPhase(name) && Array.isArray(curve) && curve.length === CURVE_POINTS &&
    curve.every((point, i) => isCount(point) && point <= 1000 && point >= (curve[i - 1] ?? 0)));

const isBatch = (value: unknown): value is Batch => {
  if (!isRange(value)) return false;
  const { elapsedMs, phaseMs, curves }: Loose<Batch> = value;
  return isCount(elapsedMs) && isObject(phaseMs) &&
    Object.entries(phaseMs).every(([name, time]) => isPhase(name) && isCount(time)) &&
    (curves === undefined || isCurves(curves));
};

export function isRenderProgress(value: unknown): value is RenderProgress {
  if (!isObject(value)) return false;
  const { frames, batch, phase, batches, retries }: Loose<RenderProgress> = value;
  return isObject(frames) && isCount(frames.first) && isCount(frames.done) && isCount(frames.total) &&
    frames.done <= frames.total &&
    (batch === null || isRange(batch)) &&
    (phase === null || (isObject(phase) && isPhase(phase.name) && isCount(phase.done) && isCount(phase.total) &&
      phase.done <= phase.total)) &&
    isCount(retries) && Array.isArray(batches) && batches.length <= 10 && batches.every(isBatch);
}

export function isGpuLoad(value: unknown): value is GpuLoad {
  if (!isObject(value)) return false;
  const { utilization, average, memoryBytes, ownUtilization }: Loose<GpuLoad> = value;
  return (ownUtilization == null || (isCount(ownUtilization) && ownUtilization <= 100)) &&
    isCount(utilization) && utilization <= 100 && isCount(average) && average <= 100 && isCount(memoryBytes);
}
