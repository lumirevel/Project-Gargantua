import { type DynamicModule, Module } from '@nestjs/common';
import { JobsModule } from './jobs/jobs.module.js';
import { MachineModule } from './machine/machine.module.js';
import type { MonitorOptions } from './options.js';
import { RunsModule } from './runs/runs.module.js';
import { StorageModule } from './storage/storage.module.js';

@Module({})
export class AppModule {
  static forRoot(options: MonitorOptions): DynamicModule {
    return { module: AppModule, imports: [StorageModule.forRoot(options), JobsModule, RunsModule, MachineModule] };
  }
}
