import {
  Injectable, type MessageEvent, NotFoundException, type OnModuleDestroy, type OnModuleInit, ServiceUnavailableException,
} from '@nestjs/common';
import type { Observable } from 'rxjs';
import { EventsService } from '../events/events.service.js';
import { JobsService } from '../jobs/jobs.service.js';
import { RunRepository } from '../storage/run.repository.js';
import { parsePreview } from './preview.js';
import { detailRun, summarizeRun } from './run-view.js';
import type { RunDetail, RunRecord, RunSnapshot, RunSummary } from './run.types.js';

const MAX_RUNS = 50;

export interface UpdateResult { accepted: boolean }

@Injectable()
export class RunsService implements OnModuleInit, OnModuleDestroy {
  /** Updates are written one after another, in the order they arrive. */
  private pending: Promise<unknown> = Promise.resolve();
  private closing = false;

  constructor(
    private readonly runs: RunRepository, private readonly jobs: JobsService, private readonly events: EventsService,
  ) {}

  /** A stop between two writes can leave a job behind its runs, or one run too many. */
  async onModuleInit(): Promise<void> {
    for (const run of this.runs.all()) await this.jobs.record(run);
    while (this.runs.size > MAX_RUNS) await this.runs.evictOldest();
  }

  async onModuleDestroy(): Promise<void> {
    this.closing = true;
    this.events.close();
    await this.pending;
  }

  list(): RunSummary[] {
    return this.runs.all().sort((a, b) => b.startedAt.localeCompare(a.startedAt)).map(run => this.summarize(run));
  }

  get(id: string): RunDetail {
    const run = this.runs.get(id);
    if (!run) throw new NotFoundException('Run not found');
    return detailRun(run, this.runs.preview(id));
  }

  previewImage(id: string): Buffer {
    const preview = this.runs.preview(id);
    if (!preview) throw new NotFoundException('PNG preview not found');
    return preview.bytes;
  }

  /** Both lists first, then every change. */
  stream(): Observable<MessageEvent> {
    this.assertOpen();
    return this.events.stream(() => [
      { type: 'runs', data: this.list() }, { type: 'jobs', data: this.jobs.list() },
    ]);
  }

  update(id: string, snapshot: RunSnapshot): Promise<UpdateResult> {
    this.assertOpen();
    const update = this.pending.then(() => this.apply(id, snapshot));
    this.pending = update.catch(() => {});
    return update;
  }

  private async apply(id: string, snapshot: RunSnapshot): Promise<UpdateResult> {
    const previous = this.runs.get(id);
    if (previous && (previous.status !== 'running' || previous.revision >= snapshot.revision)) return { accepted: false };
    const { name, cwd, command, status, startedAt, finishedAt, exitCode, signal, error, artifacts, stages, progress, logs, revision } = snapshot;
    const record: RunRecord = {
      id, name, cwd, command, status, kind: snapshot.kind ?? previous?.kind, startedAt, finishedAt, exitCode, signal, error,
      artifacts, stages, progress, events: snapshot.events ?? null, logs,
      job: snapshot.job ?? null, render: snapshot.render ?? null, reported: snapshot.reported ?? null, gpu: snapshot.gpu ?? null, revision, receivedAt: Date.now(),
    };
    const preview = parsePreview(snapshot);
    await this.runs.write(record, preview);
    const evicted = !previous && this.runs.size >= MAX_RUNS ? await this.runs.evictOldest() : null;
    this.runs.keep(record, preview);
    const job = await this.jobs.record(record);
    if (this.events.watched) {
      this.events.publish('run', { run: this.summarize(record), evicted });
      if (job) this.events.publish('job', job);
    }
    return { accepted: true };
  }

  private summarize(run: RunRecord): RunSummary {
    return summarizeRun(run, this.runs.preview(run.id));
  }

  private assertOpen(): void {
    if (this.closing) throw new ServiceUnavailableException('Monitor is shutting down');
  }
}
