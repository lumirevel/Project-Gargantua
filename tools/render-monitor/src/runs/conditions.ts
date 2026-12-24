import path from 'node:path';

const SOLAR_MASS_KG = 1.98847e30;

/** What a render was asked for, read from its command. A value that the command
 * leaves to the renderer's default is absent. */
export interface RunConditions {
  /** Output size in pixels; `samples` is the number of rays per pixel. */
  width?: number;
  height?: number;
  samples?: number;
  preset?: string;
  source?: string;
  metric?: string;
  spin?: number;
  solarMasses?: number;
  eddingtonRate?: number;
  cameraX?: number;
  cameraY?: number;
  cameraZ?: number;
  fieldOfView?: number;
  roll?: number;
  look?: string;
  presentation?: string;
  exposureMode?: string;
  exposure?: number;
  exposureEV?: number;
  iso?: number;
  fNumber?: number;
  shutter?: string;
  ndStops?: number;
  diskTime?: number;
  diskTimeSweep?: string;
}

const NUMBERS = {
  '--spin': 'spin', '--disk-mdot-edd': 'eddingtonRate',
  '--camX': 'cameraX', '--camY': 'cameraY', '--camZ': 'cameraZ', '--fov': 'fieldOfView', '--roll': 'roll',
  '--exposure': 'exposure', '--exposure-ev': 'exposureEV', '--camera-iso': 'iso', '--camera-f-number': 'fNumber',
  '--camera-nd': 'ndStops', '--disk-time': 'diskTime',
} as const;
const TEXTS = {
  '--preset': 'preset', '--metric': 'metric', '--look': 'look', '--presentation-mode': 'presentation',
  '--exposure-mode': 'exposureMode', '--camera-shutter': 'shutter', '--disk-time-sweep': 'diskTimeSweep',
} as const;
const SOURCES = ['--source-model', '--realism-profile', '--disk-model'];
const MAX_TEXT = 80;

/** null when the command starts no renderer or sets none of these values. */
export function readConditions(command: string[]): RunConditions | null {
  const renderer = command.findIndex(arg => ['Blackhole', 'run_pipeline.sh'].includes(path.basename(arg)));
  if (renderer < 0) return null;
  // The renderer takes the first of repeated flags.
  const values = new Map<string, string>();
  for (let i = renderer + 1; i < command.length - 1; i++) {
    if (command[i].startsWith('--') && !command[i + 1].startsWith('--') && !values.has(command[i])) {
      values.set(command[i], command[i + 1].slice(0, MAX_TEXT));
    }
  }
  const number = (flag: string): number | undefined => {
    const text = values.get(flag);
    return text?.trim() && Number.isFinite(Number(text)) ? Number(text) : undefined;
  };

  const found: RunConditions = {};
  for (const [flag, key] of Object.entries(NUMBERS)) found[key] = number(flag);
  for (const [flag, key] of Object.entries(TEXTS)) found[key] = values.get(flag);
  found.source = SOURCES.map(flag => values.get(flag)).find(Boolean);
  const mass = number('--bh-mass');
  if (mass) found.solarMasses = mass / SOLAR_MASS_KG;
  const [width, height, step = 1] = [number('--width'), number('--height'), number('--downsample')];
  if (width && height && step >= 1) {
    Object.assign(found, { width: Math.floor(width / step), height: Math.floor(height / step), samples: step * step });
  }
  const given = Object.entries(found).filter(([, value]) => value !== undefined);
  return given.length ? Object.fromEntries(given) : null;
}
