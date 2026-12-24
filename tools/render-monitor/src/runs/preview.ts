import type { Preview, RunSnapshot } from './run.types.js';

const MAX_BYTES = 512 * 1024;
const MAX_PIXELS = 4_194_304;
const PNG_SIGNATURE = Buffer.from('89504e470d0a1a0a', 'hex');

/** The PNG sent with a completed run, or null unless it is the verified file itself. */
export function parsePreview(run: RunSnapshot): Preview | null {
  const { artifact, png } = run.preview ?? {};
  if (run.status !== 'completed' || !Number.isInteger(artifact) || typeof png !== 'string') return null;
  const file = run.artifacts[artifact as number];
  if (file?.status !== 'verified' || png.length > Math.ceil(MAX_BYTES / 3) * 4) return null;
  const bytes = Buffer.from(png, 'base64');
  if (bytes.length !== file.bytes || bytes.length < 33 || bytes.length > MAX_BYTES ||
      !bytes.subarray(0, 8).equals(PNG_SIGNATURE) || bytes.toString('ascii', 12, 16) !== 'IHDR') return null;
  const width = bytes.readUInt32BE(16);
  const height = bytes.readUInt32BE(20);
  if (!width || !height || width * height > MAX_PIXELS) return null;
  return { artifact: artifact as number, bytes, width, height };
}
