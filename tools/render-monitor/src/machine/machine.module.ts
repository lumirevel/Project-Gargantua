import { Module } from '@nestjs/common';
import { EventsModule } from '../events/events.module.js';
import { MachineService } from './machine.service.js';

@Module({ imports: [EventsModule], providers: [MachineService] })
export class MachineModule {}
