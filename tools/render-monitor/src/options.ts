import os from 'node:os';
import path from 'node:path';

export const MONITOR_OPTIONS = Symbol('MONITOR_OPTIONS');

export interface MonitorOptions {
  /** Run records are kept here, job records in its `jobs` directory. */
  stateDirectory: string;
}

export const DEFAULT_STATE_DIRECTORY =
  path.join(os.homedir(), 'Library', 'Application Support', 'Blackhole Render Monitor');
