import { randomUUID } from 'node:crypto';
import { createWriteStream } from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import { type Readable, Transform } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { Inject, Injectable, type OnModuleInit } from '@nestjs/common';
import { MONITOR_OPTIONS, type MonitorOptions } from '../options.js';
import { RUN_ID } from '../runs/run-snapshot.js';
import type { MediaKind, RunMedia } from '../runs/run.types.js';

/** `at` is where a file of this kind holds its signature. */
const KINDS = {
  frame: { extension: '.jpg', type: 'image/jpeg', maxBytes: 4 * 1024 * 1024, at: 0, signature: Buffer.from('ffd8ff', 'hex') },
  video: { extension: '.mp4', type: 'video/mp4', maxBytes: 512 * 1024 * 1024, at: 4, signature: Buffer.from('ftyp') },
} as const;

export class InvalidMediaError extends Error {}

/** The newest frame and the playable video of a run, one file each beside the records. */
@Injectable()
export class MediaRepository implements OnModuleInit {
  private readonly media = new Map<string, RunMedia>();
  private readonly directory: string;

  constructor(@Inject(MONITOR_OPTIONS) options: MonitorOptions) {
    this.directory = path.join(options.stateDirectory, 'media');
  }

  async onModuleInit(): Promise<void> {
    await fs.mkdir(this.directory, { recursive: true, mode: 0o700 });
    for (const name of await fs.readdir(this.directory)) {
      const { name: id, ext } = path.parse(name);
      const kind = (Object.keys(KINDS) as MediaKind[]).find(item => KINDS[item].extension === ext);
      if (kind && RUN_ID.test(id)) this.remember(id, kind, (await fs.stat(path.join(this.directory, name))).mtimeMs);
      else if (name.endsWith('.tmp')) await fs.rm(path.join(this.directory, name), { force: true });
    }
  }

  get(id: string): RunMedia { return this.media.get(id) ?? {}; }
  ids(): string[] { return [...this.media.keys()]; }

  file(id: string, kind: MediaKind): { path: string; type: string } | null {
    return this.get(id)[kind] ? { path: this.path(id, kind), type: KINDS[kind].type } : null;
  }

  /** Replaces the file in one step, so nobody sees half of it. `announced` is the size the sender gave. */
  async save(id: string, kind: MediaKind, content: Readable, announced: number): Promise<void> {
    const { maxBytes, at, signature } = KINDS[kind];
    if (announced > maxBytes) throw new InvalidMediaError('File is too large');
    const temporary = path.join(this.directory, `.${id}.${randomUUID()}.tmp`);
    let bytes = 0;
    let head = Buffer.alloc(0);
    const check = new Transform({
      transform(chunk: Buffer, _encoding, done) {
        bytes += chunk.length;
        if (head.length < 16) head = Buffer.concat([head, chunk.subarray(0, 16)]);
        done(bytes > maxBytes ? new InvalidMediaError('File is too large') : null, chunk);
      },
    });
    try {
      await pipeline(content, check, createWriteStream(temporary, { flags: 'wx', mode: 0o600 }));
      if (!head.subarray(at, at + signature.length).equals(signature)) throw new InvalidMediaError(`Not a ${KINDS[kind].type} file`);
      await fs.rename(temporary, this.path(id, kind));
    } catch (error) {
      await fs.rm(temporary, { force: true }).catch(() => {});
      throw error;
    }
    this.remember(id, kind, Date.now());
  }

  async remove(id: string): Promise<void> {
    this.media.delete(id);
    for (const kind of Object.keys(KINDS) as MediaKind[]) await fs.rm(this.path(id, kind), { force: true });
  }

  private path(id: string, kind: MediaKind): string {
    return path.join(this.directory, id + KINDS[kind].extension);
  }

  private remember(id: string, kind: MediaKind, version: number): void {
    this.media.set(id, { ...this.get(id), [kind]: Math.round(version) });
  }
}
