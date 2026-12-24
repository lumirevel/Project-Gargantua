import { createHash } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { Inject, Injectable, Logger, type OnModuleInit } from '@nestjs/common';
import { describeJob } from '../jobs/job-progress.js';
import { isJobReference } from '../jobs/job-validation.js';
import type { JobRecord } from '../jobs/job.types.js';
import { MONITOR_OPTIONS, type MonitorOptions } from '../options.js';
import { removeRecord, saveRecord } from './record-files.js';

const MAX_JOBS = 100;
// macOS file names ignore case and job IDs do not, so files are named by hash.
const fileName = (id: string): string => createHash('sha256').update(id).digest('hex');

/** The kept jobs, in memory and one file each. */
@Injectable()
export class JobRepository implements OnModuleInit {
  private readonly logger = new Logger(JobRepository.name);
  private readonly jobs = new Map<string, JobRecord>();
  private readonly directory: string;

  constructor(@Inject(MONITOR_OPTIONS) options: MonitorOptions) {
    this.directory = path.join(options.stateDirectory, 'jobs');
  }

  async onModuleInit(): Promise<void> {
    await fs.mkdir(this.directory, { recursive: true, mode: 0o700 });
    for (const name of await fs.readdir(this.directory)) {
      if (!/^[0-9a-f]{64}\.json$/.test(name)) continue;
      try {
        const job = JSON.parse(await fs.readFile(path.join(this.directory, name), 'utf8'));
        if (!isJobReference(job) || `${fileName(job.id)}.json` !== name ||
            !Array.isArray((job as Partial<JobRecord>).runs)) throw new Error('Invalid job');
        describeJob(job as JobRecord, () => undefined);  // throws on malformed runs
        this.jobs.set(job.id, job as JobRecord);
      } catch (error) {
        this.logger.warn(`Skipping invalid job ${name}: ${(error as Error).message}`);
      }
    }
  }

  all(): JobRecord[] { return [...this.jobs.values()]; }
  get(id: string): JobRecord | undefined { return this.jobs.get(id); }

  async save(job: JobRecord, durable: boolean): Promise<void> {
    await saveRecord(this.directory, fileName(job.id), job, durable);
    this.jobs.set(job.id, job);
    while (this.jobs.size > MAX_JOBS) {
      const candidates = this.all().filter(item => item.id !== job.id).sort((a, b) => a.updatedAt - b.updatedAt);
      const oldest = candidates.find(item => !item.runs.some(run => run.status === 'running')) ?? candidates[0];
      await removeRecord(this.directory, fileName(oldest.id));
      this.jobs.delete(oldest.id);
    }
  }
}
