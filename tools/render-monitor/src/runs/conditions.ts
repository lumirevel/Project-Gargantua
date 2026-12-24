import path from 'node:path';

const SOLAR_MASS_KG = 1.98847e30;

/** What a render uses. The renderer reports the values, defaults included; until
 * then, and for a renderer that reports none, they are what its command says. */
export interface RunConditions {
  /** Output size in pixels; `samples` is the number of rays per pixel. */
  width?: number;
  height?: number;
  samples?: number;
  /** Only the pixels that need it get all the samples. */
  adaptive?: boolean;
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
  /** Whether aperture, shutter and ISO reach the picture. */
  cameraUsed?: boolean;
  iso?: number;
  fNumber?: number;
  shutterSeconds?: number;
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
  '--exposure-mode': 'exposureMode', '--disk-time-sweep': 'diskTimeSweep',
} as const;
const REPORTED: Partial<Record<keyof RunConditions, 'number' | 'string' | 'boolean'>> = {
  width: 'number', height: 'number', samples: 'number', adaptive: 'boolean', source: 'string', metric: 'string',
  spin: 'number', solarMasses: 'number', cameraX: 'number', cameraY: 'number', cameraZ: 'number', fieldOfView: 'number',
  roll: 'number', look: 'string', presentation: 'string', exposureMode: 'string', exposureEV: 'number', iso: 'number',
  fNumber: 'number', shutterSeconds: 'number', ndStops: 'number', cameraUsed: 'boolean', diskTime: 'number',
};
const SOURCES = ['--source-model', '--realism-profile', '--disk-model'];
const MAX_TEXT = 80;
/** The renderer and the scripts that start it. */
export const RENDERERS = ['Blackhole', 'run_pipeline.sh', 'run_scene.sh'];

/** null when the command starts no renderer or nothing is known of it. */
export function runConditions(command: string[], reported: unknown): RunConditions | null {
  const asked = readConditions(command);
  if (reported === null || typeof reported !== 'object') return asked;
  const values = reported as Record<string, unknown>;
  const used = Object.entries(REPORTED).filter(([key, type]) => typeof values[key] === type)
    .map(([key]) => [key, typeof values[key] === 'string' ? (values[key] as string).slice(0, MAX_TEXT) : values[key]]);
  return { ...asked, ...Object.fromEntries(used) };
}

/** null when the command starts no renderer or sets none of these values. */
export function readConditions(command: string[]): RunConditions | null {
  const renderer = command.findIndex(arg => RENDERERS.includes(path.basename(arg)));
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
  const [over, under = 1] = (values.get('--camera-shutter') ?? '').split('/').map(Number);
  if (over > 0 && under > 0) found.shutterSeconds = over / under;
  const mass = number('--bh-mass');
  if (mass) found.solarMasses = mass / SOLAR_MASS_KG;
  const [width, height, step, ssaa] = ['--width', '--height', '--downsample', '--ssaa'].map(number);
  if (width && height) {
    // The renderer is given the traced size, run_pipeline.sh with --ssaa the final one.
    Object.assign(found, { width: Math.floor(width / (step ?? 1)), height: Math.floor(height / (step ?? 1)) });
    const perAxis = ssaa ?? step ?? (path.basename(command[renderer]) === 'run_pipeline.sh' ? undefined : 1);
    if (perAxis) found.samples = perAxis * perAxis;
  }
  const given = Object.entries(found).filter(([, value]) => value !== undefined);
  return given.length ? Object.fromEntries(given) : null;
}
