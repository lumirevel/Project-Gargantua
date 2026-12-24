import 'reflect-metadata';
import { start } from './app.js';

const port = Number(process.env.PORT ?? 3737);
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  console.error('PORT must be between 1 and 65535');
  process.exitCode = 1;
} else {
  try {
    const app = await start(port);
    app.enableShutdownHooks(['SIGINT', 'SIGTERM']);
    console.log(`Render monitor · http://127.0.0.1:${port}/`);
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  }
}
