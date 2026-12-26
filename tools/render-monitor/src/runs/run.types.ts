import type { GpuLoad, JobReference, RenderProgress } from '../jobs/job.types.js';
import type { RunConditions } from './conditions.js';

export type RunStatus = 'running' | 'completed' | 'failed';
export type RunKind = 'render' | 'mock';

export interface Artifact { path: string; status: string; bytes?: number | null; detail?: string | null }
export interface Stage { name: string; status: 'running' | 'completed' | 'failed' | 'skipped'; phases?: unknown[]; progress?: unknown }
export interface LogLine { text: string; stream: 'stdout' | 'stderr' }

/** The state of a run as its collector sends it. */
export interface RunSnapshot {
  revision: number;
  name: string;
  kind?: RunKind | null;
  /** A timed render: it sends no progress while it runs. */
  timing?: boolean | null;
  cwd: string;
  command: string[];
  status: RunStatus;
  startedAt: string;
  finishedAt?: string | null;
  exitCode?: number | null;
  signal?: string | null;
  error?: string | null;
  artifacts: Artifact[];
  stages: Stage[];
  progress?: unknown;
  events?: unknown;
  logs: LogLine[];
  job?: JobReference | null;
  render?: RenderProgress | null;
  /** Conditions as the renderer reports them (EVENTS.md, `run.conditions`). */
  reported?: unknown;
  gpu?: GpuLoad | null;
  preview?: { artifact?: unknown; png?: unknown } | null;
}

export interface RunRecord extends Omit<RunSnapshot, 'preview' | 'kind'> {
  id: string;
  kind?: RunKind;
  receivedAt: number;
}

/** A small PNG result, as bytes. `artifact` is its place in the run's artifacts. */
export interface Preview { artifact: number; bytes: Buffer; width: number; height: number }
export type PreviewInfo = Omit<Preview, 'bytes'>;

export type MediaKind = 'frame' | 'video';
/** The files that exist, each with a number that changes with its content. */
export type RunMedia = Partial<Record<MediaKind, number>>;

export interface RunSummary extends Pick<RunRecord, 'id' | 'name' | 'status' | 'startedAt' | 'finishedAt' | 'receivedAt' | 'stages' | 'progress' | 'revision'> {
  timing: boolean;
  stale: boolean;
  kind: RunKind | 'unknown';
  preview: PreviewInfo | null;
  media: RunMedia;
  conditions: RunConditions | null;
  /** The phase the renderer reports for the batch it works on. */
  phase: RenderProgress['phase'];
  /** Whether a batch had a refine phase. */
  refined: boolean;
  artifacts: Pick<Artifact, 'status'>[];
}

export interface RunDetail extends RunRecord {
  stale: boolean;
  preview: PreviewInfo | null;
  media: RunMedia;
  conditions: RunConditions | null;
  /** The phase the renderer reports for the batch it works on. */
  phase: RenderProgress['phase'];
  /** Whether a batch had a refine phase. */
  refined: boolean;
}
