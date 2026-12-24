import { type DynamicModule, Global, Module } from '@nestjs/common';
import { MONITOR_OPTIONS, type MonitorOptions } from '../options.js';
import { JobRepository } from './job.repository.js';
import { MediaRepository } from './media.repository.js';
import { RunRepository } from './run.repository.js';

@Global()
@Module({})
export class StorageModule {
  static forRoot(options: MonitorOptions): DynamicModule {
    return {
      module: StorageModule,
      providers: [{ provide: MONITOR_OPTIONS, useValue: options }, RunRepository, JobRepository, MediaRepository],
      exports: [RunRepository, JobRepository, MediaRepository],
    };
  }
}
