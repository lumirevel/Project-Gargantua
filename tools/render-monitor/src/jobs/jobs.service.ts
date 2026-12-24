import { Injectable, NotFoundException } from '@nestjs/common';
import { withConnection } from '../runs/run-view.js';
import type { RunRecord } from '../runs/run.types.js';
import { JobRepository } from '../storage/job.repository.js';
import { RunRepository } from '../storage/run.repository.js';
import { describeJob, recordRun } from './job-progress.js';
import type { JobRecord, JobView } from './job.types.js';

/** Of its runs a list only tells which they are and the frames they made. */
export type JobSummary = Omit<JobView, 'runs'> & { runs: Pick<JobView['runs'][number], 'id' | 'frames'>[] };

@Injectable()
export class JobsService {
  constructor(private readonly jobs: JobRepository, private readonly runs: RunRepository) {}

  list(): JobSummary[] {
    return this.jobs.all().map(job => this.summarize(job))
      .sort((a, b) => (b.startedAt ?? '').localeCompare(a.startedAt ?? ''));
  }

  get(id: string): JobView {
    const job = this.jobs.get(id);
    if (!job) throw new NotFoundException('Job not found');
    return this.describe(job);
  }

  /** Adds a run's state to its job; writes only when more than live progress changed. */
  async record(run: RunRecord): Promise<JobSummary | null> {
    if (!run.job) return null;
    const { id, name } = run.job;
    const previous = this.jobs.get(id);
    const known = previous?.runs.find(item => item.id === run.id);
    const entry = recordRun(run, known);
    const others = previous?.runs.filter(item => item.id !== run.id) ?? [];
    const frames = run.job.frames ?? previous?.frames ?? null;
    if (previous && known && previous.name === name && previous.frames === frames &&
        JSON.stringify(known) === JSON.stringify(entry)) return this.summarize(previous);
    const job: JobRecord = { id, name, frames, updatedAt: Date.now(), runs: [...others, entry] };
    await this.jobs.save(job, run.status !== 'running');
    return this.summarize(job);
  }

  private summarize(job: JobRecord): JobSummary {
    const { runs, ...summary } = this.describe(job);
    return { ...summary, runs: runs.map(({ id, frames }) => ({ id, frames })) };
  }

  private describe(job: JobRecord): JobView {
    return describeJob(job, id => {
      const run = this.runs.get(id);
      return run && withConnection(run);
    });
  }
}
