import path from 'node:path';
import { NestFactory } from '@nestjs/core';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { AppModule } from './app.module.js';
import { DEFAULT_STATE_DIRECTORY } from './options.js';

export async function start(
  port = 3737,
  stateDirectory = process.env.RENDER_MONITOR_STATE_DIR || DEFAULT_STATE_DIRECTORY,
): Promise<NestExpressApplication> {
  const app = await NestFactory.create<NestExpressApplication>(AppModule.forRoot({ stateDirectory }), {
    logger: ['error', 'warn'], abortOnError: false, bodyParser: false,
  });
  app.useBodyParser('json', { limit: '3mb' });
  app.useStaticAssets(path.join(import.meta.dirname, '..', 'web'));
  await app.listen(port, '127.0.0.1');
  return app;
}
