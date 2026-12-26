import path from 'node:path';
import { RENDERERS, runConditions } from './conditions.js';
import type { Preview, PreviewInfo, RunDetail, RunKind, RunMedia, RunRecord, RunSummary } from './run.types.js';

const STALE_AFTER_MS = 5_000;

export const withConnection = <T extends Pick<RunRecord, 'status' | 'receivedAt'>>(run: T): T & { stale: boolean } =>
  ({ ...run, stale: run.status === 'running' && Date.now() - run.receivedAt > STALE_AFTER_MS });

function classify({ kind, name, command }: RunRecord): RunKind | 'unknown' {
  if (kind) return kind;
  if (/^(?:모의|mock)(?=$|[\s·:._-])/i.test(name)) return 'mock';
  if (RENDERERS.includes(path.basename(command[0]))) return 'render';
  const wrappedRender = /^실제 렌더(?=$|[\s·:._-])/.test(name) && command.some(arg => path.basename(arg) === 'Blackhole');
  return wrappedRender ? 'render' : 'unknown';
}

function describePreview(preview: Preview | undefined): PreviewInfo | null {
  if (!preview) return null;
  const { bytes: _, ...info } = preview;
  return info;
}

const reportedPhases = ({ render }: RunRecord): Pick<RunSummary, 'phase' | 'refined'> => ({
  phase: render?.phase ?? null,
  refined: render?.phase?.name === 'refine' || (render?.batches.some(batch => 'refine' in batch.phaseMs) ?? false),
});

/** What the dashboard's cards need. */
export function summarizeRun(run: RunRecord, preview: Preview | undefined, media: RunMedia): RunSummary {
  const { id, name, status, startedAt, finishedAt, receivedAt, stages, progress, revision, command, artifacts } = run;
  return withConnection({
    id, name, status, startedAt, finishedAt, receivedAt, stages, progress, revision,
    kind: classify(run),
    timing: run.timing ?? false,
    preview: describePreview(preview),
    media,
    conditions: runConditions(command, run.reported),
    ...reportedPhases(run),
    artifacts: artifacts.map(file => ({ status: file.status })),
  });
}

export const detailRun = (run: RunRecord, preview: Preview | undefined, media: RunMedia): RunDetail => ({
  ...withConnection(run), preview: describePreview(preview), media,
  conditions: runConditions(run.command, run.reported), ...reportedPhases(run),
});
