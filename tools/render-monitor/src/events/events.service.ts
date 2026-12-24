import { Injectable, type MessageEvent } from '@nestjs/common';
import { defer, from, merge, type Observable, Subject } from 'rxjs';

/** Changes for the open dashboards, as server-sent events. */
@Injectable()
export class EventsService {
  private readonly changes = new Subject<MessageEvent>();

  /** `current` is read when a dashboard connects, in the same turn as it starts
   * to receive changes, so none is missed in between. */
  stream(current: () => MessageEvent[]): Observable<MessageEvent> {
    return defer(() => merge(from(current()), this.changes));
  }

  get watched(): boolean { return this.changes.observed; }
  publish(type: string, data: object): void { this.changes.next({ type, data }); }
  close(): void { this.changes.complete(); }
}
