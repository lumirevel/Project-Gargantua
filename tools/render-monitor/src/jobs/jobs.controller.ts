import { Controller, Get, Param } from '@nestjs/common';
import type { JobView } from './job.types.js';
import { JobsService, type JobSummary } from './jobs.service.js';

@Controller('api/jobs')
export class JobsController {
  constructor(private readonly jobs: JobsService) {}

  @Get()
  list(): JobSummary[] {
    return this.jobs.list();
  }

  @Get(':id')
  get(@Param('id') id: string): JobView {
    return this.jobs.get(id);
  }
}
