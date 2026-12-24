import { Body, Controller, Get, Header, type MessageEvent, Param, Put, Req, Sse, StreamableFile } from '@nestjs/common';
import type { Request } from 'express';
import type { Observable } from 'rxjs';
import { RunIdPipe, RunSnapshotPipe } from './run-snapshot.js';
import type { RunDetail, RunSnapshot, RunSummary } from './run.types.js';
import { RunsService, type UpdateResult } from './runs.service.js';

@Controller('api/runs')
export class RunsController {
  constructor(private readonly runs: RunsService) {}

  @Get()
  list(): RunSummary[] {
    return this.runs.list();
  }

  /** A dashboard that stops reading is dropped, and gets both lists when it reconnects. */
  @Sse('events', { maxPendingDataLength: 512 * 1024 })
  events(@Req() request: Request): Observable<MessageEvent> {
    const stream = this.runs.stream();
    // The stream ends when the server stops; an idle connection would hold that up.
    request.res?.once('finish', () => request.socket.end());
    return stream;
  }

  @Get(':id/preview')
  @Header('X-Content-Type-Options', 'nosniff')
  preview(@Param('id') id: string): StreamableFile {
    return new StreamableFile(this.runs.previewImage(id), { type: 'image/png' });
  }

  @Get(':id')
  get(@Param('id') id: string): RunDetail {
    return this.runs.get(id);
  }

  @Put(':id')
  update(@Param('id', RunIdPipe) id: string, @Body(RunSnapshotPipe) snapshot: RunSnapshot): Promise<UpdateResult> {
    return this.runs.update(id, snapshot);
  }
}
