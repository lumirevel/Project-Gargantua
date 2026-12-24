import {
  BadRequestException, Body, Controller, Get, Header, type MessageEvent, Param, ParseEnumPipe, Put, Req, Res, Sse, StreamableFile,
} from '@nestjs/common';
import type { Request, Response } from 'express';
import type { Observable } from 'rxjs';
import { InvalidMediaError } from '../storage/media.repository.js';
import { RunIdPipe, RunSnapshotPipe } from './run-snapshot.js';
import type { MediaKind, RunDetail, RunSnapshot, RunSummary } from './run.types.js';
import { RunsService, type UpdateResult } from './runs.service.js';

const KIND = new ParseEnumPipe({ frame: 'frame', video: 'video' });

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

  /** In parts when asked, which Safari needs to play a video. */
  @Get(':id/media/:kind')
  media(@Param('id', RunIdPipe) id: string, @Param('kind', KIND) kind: MediaKind, @Res() response: Response): void {
    const file = this.runs.mediaFile(id, kind);
    response.set({ 'Content-Type': file.type, 'X-Content-Type-Options': 'nosniff' });
    response.sendFile(file.path, { dotfiles: 'allow' }, error => {
      if (error && !response.headersSent) response.sendStatus(404);
    });
  }

  @Put(':id/media/:kind')
  async saveMedia(@Param('id', RunIdPipe) id: string, @Param('kind', KIND) kind: MediaKind, @Req() request: Request): Promise<void> {
    try {
      await this.runs.saveMedia(id, kind, request, Number(request.get('content-length')));
    } catch (error) {
      request.resume();  // the client reads the answer only after it has sent everything
      throw error instanceof InvalidMediaError ? new BadRequestException(error.message) : error;
    }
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
