import { BadRequestException, Injectable, type PipeTransform } from '@nestjs/common';
import { isGpuLoad, isJobReference, isRenderProgress } from '../jobs/job-validation.js';
import type { Artifact, LogLine, RunSnapshot, Stage } from './run.types.js';

export const RUN_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const MAX_ITEMS = 32;
const MAX_LOG_LINES = 150;

type Loose<T> = { [K in keyof T]?: unknown };
const oneOf = (value: unknown, ...allowed: string[]): boolean => allowed.includes(value as string);
const isText = (value: unknown): value is string => typeof value === 'string';
const isEmpty = (value: unknown): boolean => Array.isArray(value) && value.length === 0;
/** A list of 1 to `MAX_ITEMS` items that all pass. */
const isList = <T>(value: unknown, valid: (item: Loose<T>) => boolean): value is T[] =>
  Array.isArray(value) && value.length > 0 && value.length <= MAX_ITEMS && value.every(item => item != null && valid(item));

export function isRunSnapshot(value: unknown): value is RunSnapshot {
  if (value === null || typeof value !== 'object') return false;
  const run: Loose<RunSnapshot> = value;
  return Number.isSafeInteger(run.revision) && (run.revision as number) >= 1 &&
    oneOf(run.status, 'running', 'completed', 'failed') &&
    (run.kind == null || oneOf(run.kind, 'render', 'mock')) &&
    (run.timing == null || typeof run.timing === 'boolean') &&
    isText(run.name) && isText(run.cwd) &&
    isText(run.startedAt) && Number.isFinite(Date.parse(run.startedAt)) &&
    Array.isArray(run.command) && run.command.length > 0 && run.command.every(isText) &&
    // Empty when the output files of an attached render are not known.
    (isEmpty(run.artifacts) || isList<Artifact>(run.artifacts, item => isText(item.path) && isText(item.status))) &&
    isList<Stage>(run.stages, item => isText(item.name) && oneOf(item.status, 'running', 'completed', 'failed', 'skipped')) &&
    (run.job == null || isJobReference(run.job)) &&
    (run.render == null || isRenderProgress(run.render)) &&
    (run.gpu == null || isGpuLoad(run.gpu)) &&
    Array.isArray(run.logs) && run.logs.length <= MAX_LOG_LINES &&
    run.logs.every((line: Loose<LogLine> | null) => isText(line?.text) && oneOf(line?.stream, 'stdout', 'stderr')) &&
    (run.status !== 'completed' || isVerifiedCompletion(run as RunSnapshot));
}

/** Completion needs exit code 0 and that every known output file was checked. */
const isVerifiedCompletion = (run: RunSnapshot): boolean => run.exitCode === 0 && run.signal === null &&
  run.artifacts.every(item => item.status === 'verified' && (item.bytes ?? 0) > 0);

@Injectable()
export class RunIdPipe implements PipeTransform<string, string> {
  transform(value: string): string {
    if (!RUN_ID.test(value)) throw new BadRequestException('Invalid run ID');
    return value;
  }
}

@Injectable()
export class RunSnapshotPipe implements PipeTransform<unknown, RunSnapshot> {
  transform(value: unknown): RunSnapshot {
    if (!isRunSnapshot(value)) {
      throw new BadRequestException('Invalid run snapshot; completion requires exit code 0 and verified output files');
    }
    return value;
  }
}
