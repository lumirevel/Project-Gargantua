import { randomUUID } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

/** Replaces `<name>.json` in one step, so a stop leaves the old or the new record. */
export async function saveRecord(directory: string, name: string, record: unknown, durable: boolean): Promise<void> {
  const temporary = path.join(directory, `.${name}.${randomUUID()}.tmp`);
  const file = await fs.open(temporary, 'wx', 0o600);
  try {
    try {
      await file.writeFile(JSON.stringify(record));
      if (durable) await file.sync();
    } finally {
      await file.close();
    }
    await fs.rename(temporary, path.join(directory, `${name}.json`));
  } catch (error) {
    await fs.rm(temporary, { force: true }).catch(() => {});
    throw error;
  }
}

export const removeRecord = (directory: string, name: string): Promise<void> =>
  fs.rm(path.join(directory, `${name}.json`), { force: true });
