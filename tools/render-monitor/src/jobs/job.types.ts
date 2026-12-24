import type { RunStatus } from '../runs/run.types.js';

export const PHASES = ['trace', 'refine', 'compose'] as const;
export type PhaseName = (typeof PHASES)[number];

export interface FrameRange { first: number; last: number }
export interface FrameProgress { first: number; done: number; total: number }
export interface PhaseProgress { name: PhaseName; done: number; total: number }

export interface Batch extends FrameRange {
  elapsedMs: number;
  phaseMs: Partial<Record<PhaseName, number>>;
  /** Time passed at 5 %, 10 %, ... of each phase's work, in thousandths of its time. */
  curves?: Partial<Record<PhaseName, number[]>>;
}

/** What a run reports about its frames (EVENTS.md). */
export interface RenderProgress {
  frames: FrameProgress;
  batch: FrameRange | null;
  phase: PhaseProgress | null;
  batches: Batch[];
  retries: number;
}

/** Load of the whole Mac. `ownUtilization` is the part that the run itself used. */
export interface GpuLoad { utilization: number; average: number; memoryBytes: number; ownUtilization?: number | null }

export interface JobReference { id: string; name: string; frames: number | null }

/** What a job remembers of one run. */
export interface JobRun {
  id: string;
  status: RunStatus;
  startedAt: string;
  finishedAt: string | null;
  exitCode: number | null;
  error: string | null;
  retries: number;
  frames: FrameProgress | null;
  batches: Batch[];
}

/** One wanted result, rendered by one or more runs. */
export interface JobRecord extends JobReference { updatedAt: number; runs: JobRun[] }

export interface JobView extends JobReferenceView {
  status: 'running' | 'completed' | 'idle';
  startedAt: string | null;
  finishedAt: string | null;
  frameMs: number | null;
  remainingMs: number | null;
  current: CurrentRun | null;
  batches: (FrameRange & { frameMs: number })[];
  retries: number;
  last: Pick<JobRun, 'status' | 'exitCode' | 'error'> | null;
  runs: (Omit<JobRun, 'batches'> & { attempt: number })[];
}

interface JobReferenceView { id: string; name: string; frames: { done: number; total: number | null } }

export interface CurrentRun {
  runId: string;
  stale: boolean;
  batch: FrameRange | null;
  phase: PhaseProgress | null;
  batchFraction: number | null;
  gpu: GpuLoad | null;
}

/** The live side of a run, as a job's progress needs it. */
export interface LiveRun { id: string; stale: boolean; render?: RenderProgress | null; gpu?: GpuLoad | null }
