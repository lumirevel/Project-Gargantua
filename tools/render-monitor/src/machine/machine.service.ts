import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { Injectable, type OnModuleDestroy, type OnModuleInit } from '@nestjs/common';
import { EventsService } from '../events/events.service.js';

const INTERVAL_MS = 2_000;
const RECENT = 5;
const run = promisify(execFile);

/** GPU load of the whole Mac: the mean of the last ten seconds and the memory in use. */
export interface MachineLoad { utilization: number; memoryBytes: number }

/** The driver's own counters in ioreg's output (no root needed), or null without them. */
export function parseLoad(output: string): MachineLoad | null {
  const read = (key: string): number => Number(output.match(new RegExp(`"${key}"=(\\d+)`))?.[1] ?? NaN);
  const load = { utilization: Math.min(read('Device Utilization %'), 100), memoryBytes: read('In use system memory') };
  return Number.isFinite(load.utilization + load.memoryBytes) ? load : null;
}

/** Reports the load whether or not something renders, but only while a dashboard is open. */
@Injectable()
export class MachineService implements OnModuleInit, OnModuleDestroy {
  private recent: number[] = [];
  private timer?: NodeJS.Timeout;
  private closed = false;

  constructor(private readonly events: EventsService) {}

  onModuleInit(): void { void this.sample(); }

  onModuleDestroy(): void {
    this.closed = true;
    clearTimeout(this.timer);
  }

  private async sample(): Promise<void> {
    if (!this.events.watched) this.recent = [];
    else {
      const load = await run('/usr/sbin/ioreg', ['-r', '-d', '1', '-c', 'IOAccelerator'], { timeout: INTERVAL_MS })
        .then(({ stdout }) => parseLoad(stdout), () => null);
      if (load) {
        this.recent = [...this.recent, load.utilization].slice(-RECENT);
        const utilization = Math.round(this.recent.reduce((sum, value) => sum + value, 0) / this.recent.length);
        this.events.publish('machine', { ...load, utilization });
      }
    }
    if (!this.closed) this.timer = setTimeout(() => void this.sample(), INTERVAL_MS);
  }
}
