import fs from 'node:fs/promises';
import path from 'node:path';
import { Inject, Injectable, Logger, type OnModuleInit } from '@nestjs/common';
import { MONITOR_OPTIONS, type MonitorOptions } from '../options.js';
import { parsePreview } from '../runs/preview.js';
import { isRunSnapshot, RUN_ID } from '../runs/run-snapshot.js';
import type { Preview, RunRecord } from '../runs/run.types.js';
import { removeRecord, saveRecord } from './record-files.js';

/** The kept runs, in memory and one file each. */
@Injectable()
export class RunRepository implements OnModuleInit {
  private readonly logger = new Logger(RunRepository.name);
  private readonly runs = new Map<string, RunRecord>();
  private readonly previews = new Map<string, Preview>();
  private readonly directory: string;

  constructor(@Inject(MONITOR_OPTIONS) options: MonitorOptions) {
    this.directory = options.stateDirectory;
  }

  async onModuleInit(): Promise<void> {
    await fs.mkdir(this.directory, { recursive: true, mode: 0o700 });
    for (const entry of await fs.readdir(this.directory, { withFileTypes: true })) {
      const id = path.basename(entry.name, '.json');
      if (!entry.isFile() || !entry.name.endsWith('.json') || !RUN_ID.test(id)) continue;
      const source = await fs.readFile(path.join(this.directory, entry.name), 'utf8');
      try {
        const stored = JSON.parse(source);
        if (!isRunSnapshot(stored) || (stored as Partial<RunRecord>).id !== id ||
            !Number.isFinite((stored as Partial<RunRecord>).receivedAt)) throw new Error('Invalid run record');
        const { preview: _, ...run } = stored;
        this.runs.set(id, run as RunRecord);
        const image = parsePreview(stored);
        if (image) this.previews.set(id, image);
      } catch (error) {
        this.logger.warn(`Skipping invalid render history ${entry.name}: ${(error as Error).message}`);
      }
    }
  }

  get size(): number { return this.runs.size; }
  all(): RunRecord[] { return [...this.runs.values()]; }
  get(id: string): RunRecord | undefined { return this.runs.get(id); }
  preview(id: string): Preview | undefined { return this.previews.get(id); }

  /** Writes the file only; `keep` makes the record visible. */
  async write(record: RunRecord, image: Preview | null): Promise<void> {
    const preview = image && { artifact: image.artifact, png: image.bytes.toString('base64') };
    await saveRecord(this.directory, record.id, { ...record, preview }, record.status !== 'running');
  }

  keep(record: RunRecord, image: Preview | null): void {
    this.runs.set(record.id, record);
    if (image) this.previews.set(record.id, image);
  }

  /** Drops the run that has been quiet longest, a finished one if there is any. */
  async evictOldest(): Promise<string> {
    const candidates = this.all().sort((a, b) => a.receivedAt - b.receivedAt);
    const oldest = candidates.find(run => run.status !== 'running') ?? candidates[0];
    await removeRecord(this.directory, oldest.id);
    this.runs.delete(oldest.id);
    this.previews.delete(oldest.id);
    return oldest.id;
  }
}
