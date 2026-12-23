require('reflect-metadata');

const { randomUUID } = require('node:crypto');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const {
  BadRequestException, Body, Controller, Get, Header, HttpCode, Module, NotFoundException,
  Param, Put, Res, ServiceUnavailableException, StreamableFile,
} = require('@nestjs/common');
const { NestFactory } = require('@nestjs/core');

const MAX_RUNS = 50;
const STALE_AFTER_MS = 5_000;
const MAX_PREVIEW_BYTES = 512 * 1024;
const PNG_SIGNATURE = Buffer.from('89504e470d0a1a0a', 'hex');
const RUN_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DEFAULT_STATE_DIRECTORY = path.join(os.homedir(), 'Library', 'Application Support', 'Blackhole Render Monitor');

function classifyRun({ kind, name, command }) {
  if (kind) return kind;
  if (/^(?:모의|mock)(?=$|[\s·:._-])/i.test(name)) return 'mock';
  if (['Blackhole', 'run_pipeline.sh'].includes(path.basename(command[0]))) return 'render';
  const wrappedRender = /^실제 렌더(?=$|[\s·:._-])/.test(name) &&
    command.some(arg => path.basename(arg) === 'Blackhole');
  return wrappedRender ? 'render' : 'unknown';
}

function validateSnapshot(id, run) {
  if (!RUN_ID.test(id) || !run || !Number.isSafeInteger(run.revision) || run.revision < 1 ||
      !['running', 'completed', 'failed'].includes(run.status) ||
      (run.kind != null && !['render', 'mock'].includes(run.kind)) ||
      typeof run.name !== 'string' || typeof run.cwd !== 'string' ||
      !Number.isFinite(Date.parse(run.startedAt)) ||
      !Array.isArray(run.command) || !run.command.length || run.command.some(arg => typeof arg !== 'string') ||
      !Array.isArray(run.artifacts) || !run.artifacts.length || run.artifacts.length > 32 ||
      run.artifacts.some(item => typeof item?.path !== 'string' || typeof item.status !== 'string') ||
      !Array.isArray(run.stages) || !run.stages.length || run.stages.length > 32 ||
      run.stages.some(item => typeof item?.name !== 'string' ||
        !['running', 'completed', 'failed', 'skipped'].includes(item.status)) ||
      !Array.isArray(run.logs) || run.logs.length > 150 ||
      run.logs.some(log => typeof log?.text !== 'string' || !['stdout', 'stderr'].includes(log.stream))) {
    throw new BadRequestException('Invalid run snapshot');
  }
  if (run.status === 'completed' && (run.exitCode !== 0 || run.signal !== null ||
      run.artifacts.some(item => item.status !== 'verified' || !(item.bytes > 0)))) {
    throw new BadRequestException('Completion requires exit code 0 and verified output files');
  }
}

async function saveRun(directory, record) {
  const temporary = path.join(directory, `.${record.id}.${randomUUID()}.tmp`);
  const file = await fs.open(temporary, 'wx', 0o600);
  try {
    try {
      await file.writeFile(JSON.stringify(record));
      if (record.status !== 'running') await file.sync();
    } finally {
      await file.close();
    }
    await fs.rename(temporary, path.join(directory, `${record.id}.json`));
  } catch (error) {
    await fs.rm(temporary, { force: true }).catch(() => {});
    throw error;
  }
}

async function createAppModule(stateDirectory) {
  await fs.mkdir(stateDirectory, { recursive: true, mode: 0o700 });
  const runs = new Map();
  const previews = new Map();
  const listeners = new Set();
  let pendingWrite = Promise.resolve();
  let shuttingDown = false;
  const withConnection = run => ({
    ...run, stale: run.status === 'running' && Date.now() - run.receivedAt > STALE_AFTER_MS,
  });
  const describePreview = id => {
    const image = previews.get(id);
    if (!image) return null;
    const { artifact, width, height } = image;
    return { artifact, width, height };
  };
  const summarize = ({ id, name, status, startedAt, receivedAt, stages, progress, artifacts, command, revision, kind }) =>
    withConnection({
      id, name, status, startedAt, receivedAt, stages, progress, revision,
      kind: classifyRun({ kind, name, command }),
      preview: describePreview(id),
      pipeline: command.some(arg => path.basename(arg) === 'run_pipeline.sh'),
      artifacts: artifacts.map(file => ({ status: file.status })),
    });
  const listRuns = () => Array.from(runs.values())
    .sort((a, b) => b.startedAt.localeCompare(a.startedAt)).map(summarize);

  function parsePreview(run) {
    const { artifact, png } = run.preview ?? {};
    const file = run.artifacts[artifact];
    if (run.status !== 'completed' || !Number.isInteger(artifact) || file?.status !== 'verified' ||
        typeof png !== 'string' || png.length > Math.ceil(MAX_PREVIEW_BYTES / 3) * 4) return;
    const bytes = Buffer.from(png, 'base64');
    if (bytes.length !== file.bytes || bytes.length < 33 || bytes.length > MAX_PREVIEW_BYTES ||
        !bytes.subarray(0, 8).equals(PNG_SIGNATURE) || bytes.toString('ascii', 12, 16) !== 'IHDR') return;
    const width = bytes.readUInt32BE(16);
    const height = bytes.readUInt32BE(20);
    if (!width || !height || width * height > 4_194_304) return;
    return { artifact, bytes, width, height };
  }

  for (const entry of await fs.readdir(stateDirectory, { withFileTypes: true })) {
    const id = path.basename(entry.name, '.json');
    if (!entry.isFile() || !entry.name.endsWith('.json') || !RUN_ID.test(id)) continue;
    const source = await fs.readFile(path.join(stateDirectory, entry.name), 'utf8');
    try {
      const record = JSON.parse(source);
      validateSnapshot(id, record);
      if (record.id !== id || !Number.isFinite(record.receivedAt)) throw new Error('Snapshot metadata mismatch');
      const { preview, ...run } = record;
      runs.set(id, run);
      const image = parsePreview(record);
      if (image) previews.set(id, image);
    } catch (error) {
      console.warn(`Skipping invalid render history ${entry.name}: ${error.message}`);
    }
  }

  async function evictOldest() {
    const candidates = [...runs.values()].sort((a, b) => a.receivedAt - b.receivedAt);
    const oldest = candidates.find(item => item.status !== 'running') ?? candidates[0];
    await fs.rm(path.join(stateDirectory, `${oldest.id}.json`), { force: true });
    runs.delete(oldest.id);
    previews.delete(oldest.id);
    return oldest.id;
  }

  // A stop between publishing the new file and evicting the previous run can
  // leave one extra file. Apply the same retention policy when opening history.
  while (runs.size > MAX_RUNS) await evictOldest();

  async function updateRun(id, run) {
    const previous = runs.get(id);
    if (previous && (previous.status !== 'running' || previous.revision >= run.revision)) {
      return { accepted: false };
    }
    const record = {
      id, name: run.name, cwd: run.cwd, command: run.command, status: run.status,
      kind: run.kind ?? previous?.kind,
      startedAt: run.startedAt, finishedAt: run.finishedAt, exitCode: run.exitCode,
      signal: run.signal, error: run.error, artifacts: run.artifacts, stages: run.stages,
      progress: run.progress, events: run.events ?? null, logs: run.logs, revision: run.revision, receivedAt: Date.now(),
    };
    const image = parsePreview(run);
    await saveRun(stateDirectory, {
      ...record, preview: image && { artifact: image.artifact, png: image.bytes.toString('base64') },
    });
    let evicted = null;
    if (!previous && runs.size >= MAX_RUNS) evicted = await evictOldest();
    runs.set(id, record);
    if (image) previews.set(id, image);
    if (listeners.size) {
      const event = `event: run\ndata: ${JSON.stringify({ run: summarize(record), evicted })}\n\n`;
      for (const response of listeners) {
        if (response.writableLength < 512 * 1024) response.write(event);
        else response.end();
      }
    }
    return { accepted: true };
  }

  class RunsController {
    list() {
      return listRuns();
    }

    events(response) {
      if (shuttingDown) throw new ServiceUnavailableException('Monitor is shutting down');
      response.set({
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache, no-transform',
        Connection: 'keep-alive',
      });
      response.flushHeaders();
      response.on('close', () => listeners.delete(response));
      response.write(`event: runs\ndata: ${JSON.stringify(listRuns())}\n\n`);
      listeners.add(response);
    }

    get(id) {
      const run = runs.get(id);
      if (!run) throw new NotFoundException('Run not found');
      return { ...withConnection(run), preview: describePreview(id) };
    }

    image(id) {
      const preview = previews.get(id);
      if (!preview) throw new NotFoundException('PNG preview not found');
      return new StreamableFile(preview.bytes, { type: 'image/png' });
    }

    update(id, run) {
      if (shuttingDown) throw new ServiceUnavailableException('Monitor is shutting down');
      validateSnapshot(id, run);
      const commit = pendingWrite.then(() => updateRun(id, run));
      pendingWrite = commit.catch(() => {});
      return commit;
    }
  }

  class RunLifecycle {
    async onModuleDestroy() {
      shuttingDown = true;
      for (const response of listeners) response.end();
      await pendingWrite;
    }
  }

  Controller('api/runs')(RunsController);
  const routes = RunsController.prototype;
  Get()(routes, 'list', Object.getOwnPropertyDescriptor(routes, 'list'));
  Get('events')(routes, 'events', Object.getOwnPropertyDescriptor(routes, 'events'));
  Res()(routes, 'events', 0);
  Get(':id/preview')(routes, 'image', Object.getOwnPropertyDescriptor(routes, 'image'));
  Header('X-Content-Type-Options', 'nosniff')(routes, 'image', Object.getOwnPropertyDescriptor(routes, 'image'));
  Param('id')(routes, 'image', 0);
  Get(':id')(routes, 'get', Object.getOwnPropertyDescriptor(routes, 'get'));
  Param('id')(routes, 'get', 0);
  Put(':id')(routes, 'update', Object.getOwnPropertyDescriptor(routes, 'update'));
  HttpCode(200)(routes, 'update', Object.getOwnPropertyDescriptor(routes, 'update'));
  Param('id')(routes, 'update', 0);
  Body()(routes, 'update', 1);

  class AppModule {}
  Module({ controllers: [RunsController], providers: [RunLifecycle] })(AppModule);
  return AppModule;
}

async function start(port = 3737, stateDirectory = process.env.RENDER_MONITOR_STATE_DIR || DEFAULT_STATE_DIRECTORY) {
  const app = await NestFactory.create(await createAppModule(stateDirectory), {
    logger: ['error'], abortOnError: false, bodyParser: false,
  });
  app.useBodyParser('json', { limit: '3mb' });
  app.useStaticAssets(path.join(__dirname, 'web'));
  await app.listen(port, '127.0.0.1');
  return app;
}

if (require.main === module) {
  const port = Number(process.env.PORT ?? 3737);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    console.error('PORT must be between 1 and 65535');
    process.exitCode = 1;
  } else {
    start(port).then(app => {
      app.enableShutdownHooks(['SIGINT', 'SIGTERM']);
      console.log(`Render monitor · http://127.0.0.1:${port}/`);
    })
      .catch(error => { console.error(error.message); process.exitCode = 1; });
  }
}

module.exports = { start };
