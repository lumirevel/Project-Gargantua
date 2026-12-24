const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { mkdtemp, readdir, rm, writeFile } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const path = require('node:path');
const { setTimeout: delay } = require('node:timers/promises');
const { after, before, test } = require('node:test');
const { start } = require('../dist/app.js');

let app, base, scratch, stateDirectory;
const launcher = path.join(__dirname, '../launch.py');
const pipelineEta = path.join(__dirname, '../../../Blackhole/scripts/pipeline_eta.py');

before(async () => {
  scratch = await mkdtemp(path.join(tmpdir(), 'render-monitor-'));
  stateDirectory = path.join(scratch, 'state');
  app = await start(0, stateDirectory);
  base = await app.getUrl();
});
after(async () => {
  await app?.close();
  if (scratch) await rm(scratch, { recursive: true, force: true });
});

async function get(route) {
  const response = await fetch(base + route);
  assert.equal(response.status, 200);
  return response.json();
}

async function waitForRun(name, predicate) {
  for (let attempt = 0; attempt < 55; attempt++) {
    const list = await get('/api/runs');
    const match = list.find(run => run.name === name);
    if (match) {
      const snapshot = await get(`/api/runs/${match.id}`);
      if (predicate(snapshot)) return snapshot;
    }
    await delay(100);
  }
  assert.fail(`Run never reached expected state: ${name}`);
}

function launch(name, command, { etaTty = false, artifacts = [`${name}.png`], kind, job = [] } = {}) {
  const child = spawn('python3', [
    launcher, '--name', name, '--cwd', scratch, '--port', new URL(base).port,
    ...artifacts.flatMap(file => ['--artifact', file]),
    ...(kind ? ['--kind', kind] : []),
    ...(etaTty ? ['--eta-tty'] : []), ...job, '--', ...command,
  ], { stdio: ['ignore', 'pipe', 'pipe'], env: { ...process.env, RENDER_MONITOR_STATE_DIR: stateDirectory } });
  let output = '';
  child.stdout.on('data', data => { output += data; });
  child.stderr.on('data', data => { output += data; });
  const closed = new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('close', code => resolve({ code, output }));
  });
  return { child, closed };
}

test('Nest serves the dashboard and rejects invalid snapshots', async () => {
  const response = await fetch(base);
  assert.equal(response.status, 200);
  assert.match(await response.text(), /블랙홀 렌더 모니터/);
  assert.equal((await fetch(base + '/app.js')).status, 200);
  const invalid = await fetch(base + '/api/runs/9ef73193-fd38-4521-a84e-262cd4bcd919', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: '{"status":"completed"}',
  });
  assert.equal(invalid.status, 400);
});

test('a frame and a video are kept with their run and served in parts', async () => {
  const id = 'aaaaaaaa-0000-4000-8000-000000000001';
  const url = `${base}/api/runs/${id}/media`;
  const put = (kind, body) => fetch(`${url}/${kind}`, { method: 'PUT', body, headers: { 'Content-Type': 'application/octet-stream' } });
  const video = Buffer.concat([Buffer.from('\0\0\0\x20ftypisom'), Buffer.alloc(100_000, 7)]);
  assert.equal((await put('video', video)).status, 404);  // no such run
  await fetch(`${base}/api/runs/${id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
    revision: 1, status: 'running', name: 'media', cwd: '/', command: ['Blackhole'], startedAt: new Date().toISOString(),
    artifacts: [], stages: [{ name: 'Command', status: 'running' }], logs: [],
  }) });
  assert.equal((await fetch(`${url}/video`)).status, 404);
  assert.equal((await put('video', 'no video at all')).status, 400);
  assert.equal((await put('other', video)).status, 400);
  assert.equal((await put('frame', Buffer.alloc(5 * 1024 * 1024, 0xff))).status, 400);
  assert.deepEqual((await get(`/api/runs/${id}`)).media, {});
  assert.equal((await put('video', video)).status, 200);
  assert.ok((await get('/api/runs')).find(run => run.id === id).media.video > 0);
  const part = await fetch(`${url}/video`, { headers: { Range: 'bytes=4-7' } });
  assert.equal(part.status, 206);
  assert.equal(part.headers.get('content-type'), 'video/mp4');
  assert.equal(await part.text(), 'ftyp');
  assert.deepEqual(await readdir(path.join(stateDirectory, 'media')), [`${id}.mp4`]);
  const again = await start(0, stateDirectory);  // found again after a restart
  assert.ok((await (await fetch(`${await again.getUrl()}/api/runs/${id}`)).json()).media.video > 0);
  await again.close();
});

test('a launched run reports live stage/counts, both log streams, and verified output', async () => {
  const name = 'live';
  const { closed } = launch(name, ['python3', '-u', '-c', `
import sys, time
from pathlib import Path
print("== Stage 1/1 - Swift ==")
print("ETA_PROGRESS 14 80 swift_trace task=trace tile=2/8", file=sys.stderr)
print("mock stderr", file=sys.stderr)
time.sleep(1.7)
Path("live.png").write_bytes(b"mock image")
print("== Outputs ==")
`]);
  const live = await waitForRun(name, run => run.progress?.percent === 25);
  assert.equal(live.status, 'running');
  assert.equal(live.progress.etaSeconds, null);
  assert.equal(live.stages.at(-1).name, 'Stage 1/1 - Swift');
  const list = await get('/api/runs');
  assert.equal(list.find(run => run.id === live.id).stages.at(-1).phases[0].progress.percent, 25);
  assert.equal(live.artifacts[0].status, 'pending');
  const result = await closed;
  assert.equal(result.code, 0, result.output);
  const final = await get(`/api/runs/${live.id}`);
  assert.equal(final.status, 'completed');
  assert.equal(final.exitCode, 0);
  assert.equal(final.artifacts[0].status, 'verified');
  assert.equal(final.progress, null);
  assert.equal(final.stages[1].phases[0].progress.percent, 25);
  assert.ok(final.logs.some(log => log.stream === 'stderr' && log.text === 'mock stderr'));
  assert.ok(final.logs.some(log => log.stream === 'stdout' && log.text === '== Outputs =='));

  const rollback = await fetch(base + `/api/runs/${live.id}`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(live),
  });
  assert.deepEqual(await rollback.json(), { accepted: false });
  assert.equal((await get(`/api/runs/${live.id}`)).status, 'completed');
});

test('dashboard stream receives intermediate values for both phases and serves the output PNG', async () => {
  const name = 'live-png';
  const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aC1sAAAAASUVORK5CYII=';
  const abort = new AbortController();
  const timeout = setTimeout(() => abort.abort(), 5000);
  const seen = [];
  try {
    const response = await fetch(base + '/api/runs/events', { signal: abort.signal });
    assert.match(response.headers.get('content-type'), /^text\/event-stream/);
    const { closed } = launch(name, ['python3', '-u', '-c', `
import base64, sys, time
from pathlib import Path
for phase, tile in [('swift_trace', 1), ('swift_trace', 2), ('swift_compose', 1), ('swift_compose', 3)]:
    print(f"ETA_PROGRESS {tile} 10 {phase} tile={tile}/4", file=sys.stderr)
    time.sleep(.13)
Path("live-png.png").write_bytes(base64.b64decode("${png}"))
`], { kind: 'mock' });
    let pending = '';
    let completed;
    for await (const chunk of response.body.pipeThrough(new TextDecoderStream())) {
      pending += chunk;
      const events = pending.split('\n\n');
      pending = events.pop();
      for (const event of events) {
        if (!event.startsWith('event: run\n')) continue;
        const { run } = JSON.parse(event.split('\ndata: ')[1]);
        if (run.name !== name) continue;
        assert.equal(run.kind, 'mock');
        if (run.status === 'running') {
          assert.equal(run.preview, null);
          if (run.progress) seen.push([run.progress.phase, run.progress.percent]);
        }
        if (run.status === 'completed') completed = run;
      }
      if (completed) break;
    }
    const result = await closed;
    assert.equal(result.code, 0, result.output);
    for (const point of [['swift_trace', 25], ['swift_trace', 50], ['swift_compose', 25], ['swift_compose', 75]]) {
      assert.ok(seen.some(sample => sample[0] === point[0] && sample[1] === point[1]), JSON.stringify(seen));
    }
    const preview = { artifact: 0, width: 1, height: 1 };
    assert.deepEqual(completed.preview, preview);
    assert.deepEqual((await get('/api/runs')).find(run => run.id === completed.id).preview, preview);
    const final = await get(`/api/runs/${completed.id}`);
    assert.deepEqual(final.preview, preview);
    const image = await fetch(base + `/api/runs/${completed.id}/preview`);
    assert.equal(image.headers.get('content-type'), 'image/png');
    assert.deepEqual(Buffer.from(await image.arrayBuffer()), Buffer.from(png, 'base64'));
  } finally {
    clearTimeout(timeout);
    abort.abort();
  }
});

test('a missing, unchanged, or empty artifact fails even with exit code 0', async () => {
  await writeFile(path.join(scratch, 'existing.png'), 'prior render');
  const { closed } = launch('missing-files', ['python3', '-c',
    'from pathlib import Path; Path("empty.png").touch()'],
    { artifacts: ['missing.png', 'existing.png', 'empty.png'] });
  const result = await closed;
  assert.equal(result.code, 1, result.output);
  const final = await waitForRun('missing-files', run => run.status === 'failed');
  assert.equal(final.exitCode, 0);
  assert.deepEqual(final.artifacts.map(file => file.status), ['missing', 'unchanged', 'empty']);
});

test('nonzero exit fails even with an output file', async () => {
  const { closed } = launch('nonzero', ['python3', '-c',
    'from pathlib import Path; Path("nonzero.png").write_bytes(b"partial"); raise SystemExit(7)']);
  const result = await closed;
  assert.equal(result.code, 7, result.output);
  const final = await waitForRun('nonzero', run => run.status === 'failed');
  assert.equal(final.exitCode, 7);
  assert.equal(final.artifacts[0].status, 'verified');
  assert.equal(final.stages.at(-1).status, 'failed');
});

test('a subprocess killed by a signal reports the signal', async () => {
  const { closed } = launch('signaled', ['python3', '-c',
    'import os, signal; os.kill(os.getpid(), signal.SIGTERM)']);
  const result = await closed;
  assert.equal(result.code, 143, result.output);
  const final = await waitForRun('signaled', run => run.status === 'failed');
  assert.equal(final.exitCode, null);
  assert.equal(final.signal, 'SIGTERM');
});

test('real pipeline_eta.py exposes measured progress/ETA on a PTY and hides it on a pipe', async () => {
  for (const etaTty of [true, false]) {
    const name = etaTty ? 'eta-pty' : 'eta-pipe';
    const { closed } = launch(name, [
      'python3', pipelineEta, '--history', `${name}.json`, '--stage', 'swift',
      '--width', '4', '--height', '4', '--relay-output', 'always', '--eta-mode', 'runtime-linear',
      '--cmd', 'python3', '-u', '-c', `
import time
from pathlib import Path
print("ETA_PROGRESS 1 4 swift_trace task=trace tile=1/4")
print("ordinary child log")
time.sleep(1.65)
Path("${name}.png").write_bytes(b"mock image")
`,
    ], { etaTty });
    const live = await waitForRun(name, run => run.logs.some(log => log.text.includes('ordinary child log')));
    assert.equal(live.status, 'running');
    if (etaTty) {
      assert.equal(live.progress?.percent, 25);
      assert.equal(typeof live.progress?.etaSeconds, 'number');
    } else {
      assert.equal(live.progress, null);
    }
    const result = await closed;
    assert.equal(result.code, 0, result.output);
    const final = await get(`/api/runs/${live.id}`);
    assert.equal(final.status, 'completed');
    assert.ok(final.logs.some(log => log.text.startsWith('[eta-phase] group=trace done')));
    assert.equal(final.progress, null);
  }
});

test('runs of one job add up, reach the dashboard stream, and survive a restart', async () => {
  const job = ['--job', 'demo-video', '--job-name', '시험 영상', '--job-frames', '8'];
  const command = (first, exit) => ['python3', '-c', `
import json, os, sys, time
from pathlib import Path
fd, sequence = int(os.environ["BH_RENDER_EVENT_FD"]), 0
def send(event, finished, **fields):
    global sequence
    sequence += 1
    os.write(fd, (json.dumps({"v": 1, "event": event, "sequence": sequence, "timeMs": time.time_ns() // 10**6,
        "frames": {"first": ${first}, "done": finished, "total": 4}, **fields}) + "\\n").encode())
batch = {"first": ${first}, "last": ${first} + 3}
send("batch.started", 0, batch=batch)
for step in range(3):
    send("batch.progress", 0, batch=batch, phase="trace", done=step, total=2)
    time.sleep(.15)
Path("job-${first}.png").write_bytes(b"mock image")
if ${exit}: sys.exit(${exit})
for i in range(4):
    send("frame.completed", i + 1, frame=${first} + i, file=f"f{${first} + i:03d}.png")
send("batch.completed", 4, batch=batch, elapsedMs=2000, phaseMs={"trace": 1800, "compose": 200})
`];
  const abort = new AbortController();
  const stream = await fetch(base + '/api/runs/events', { signal: abort.signal });
  const seen = [];
  const reading = (async () => {
    let pending = '';
    for await (const chunk of stream.body.pipeThrough(new TextDecoderStream())) {
      const events = (pending + chunk).split('\n\n');
      pending = events.pop();
      seen.push(...events.filter(event => event.startsWith('event: job\n'))
        .map(event => JSON.parse(event.split('\ndata: ')[1])).filter(item => item.id === 'demo-video'));
    }
  })().catch(() => {});

  const outcomes = [];
  for (const [first, exit] of [[0, 0], [4, 3], [4, 0]]) {
    const { closed } = launch(`job-${first}-${exit}`, command(first, exit), { job, artifacts: [`job-${first}.png`] });
    outcomes.push((await closed).code);
    const state = await get('/api/jobs/demo-video');
    if (exit) assert.deepEqual([state.status, state.frames.done, state.last.exitCode], ['idle', 4, 3]);
  }
  abort.abort();
  await reading;
  assert.deepEqual(outcomes, [0, 3, 0]);
  const final = await get('/api/jobs/demo-video');
  assert.deepEqual([final.name, final.status, final.frames, final.frameMs],
    ['시험 영상', 'completed', { done: 8, total: 8 }, 500]);
  assert.deepEqual(final.runs.map(item => item.attempt), [1, 1, 2]);
  // The cards of the list look up the job of their run.
  const listed = (await get('/api/jobs')).find(item => item.id === 'demo-video');
  assert.deepEqual(listed.runs, final.runs.map(({ id, frames }) => ({ id, frames })));
  assert.ok(seen.some(item => item.status === 'running' && item.current.phase?.name === 'trace' && item.remainingMs > 0),
    JSON.stringify(seen.slice(0, 3)));
  assert.equal(seen.at(-1).status, 'completed');

  await app.close();
  app = await start(0, stateDirectory);
  base = await app.getUrl();
  assert.deepEqual(await get('/api/jobs/demo-video'), final);
  assert.equal((await fetch(base + '/api/jobs/none')).status, 404);
});

test('restarting restores previous cards, logs, and the original PNG', async () => {
  const cards = await get('/api/runs');
  const finished = cards.find(run => run.name === 'live-png');
  const route = `/api/runs/${finished.id}`;
  const detail = await get(route);
  const png = await (await fetch(base + route + '/preview')).arrayBuffer();

  // Keep an active dashboard stream attached while stopping the API.
  const stream = await fetch(base + '/api/runs/events');
  const events = stream.text();
  const stopping = performance.now();
  await app.close();
  assert.ok(performance.now() - stopping < 1000, 'an open dashboard must not delay the stop');
  assert.match(await events, /^\n?event: runs\n/);

  app = await start(0, stateDirectory);
  base = await app.getUrl();
  assert.deepEqual(await get('/api/runs'), cards);
  assert.deepEqual(await get(route), detail);
  const restored = await fetch(base + route + '/preview');
  assert.equal(restored.headers.get('content-type'), 'image/png');
  assert.deepEqual(Buffer.from(await restored.arrayBuffer()), Buffer.from(png));
});

test('run summaries classify legacy renderers and mocks without rewriting history', async () => {
  const list = await get('/api/runs');
  const source = await get(`/api/runs/${list.find(run => run.name === 'nonzero').id}`);
  const variants = [
    ['7e328583-17e8-4de2-8d76-b06d15e88d00', 'old CLI', ['./run_pipeline.sh'], 'render'],
    ['7e328583-17e8-4de2-8d76-b06d15e88d01', '실제 렌더 · 이전 작업', ['/bin/bash', 'runner', '/opt/tool/Blackhole'], 'render'],
    ['7e328583-17e8-4de2-8d76-b06d15e88d02', '모의 · 이전 작업', ['python3', 'mock.py'], 'mock'],
    ['7e328583-17e8-4de2-8d76-b06d15e88d03', '명령 출력', ['echo', 'Blackhole'], 'unknown'],
  ];
  for (const [id, name, command] of variants) {
    const response = await fetch(base + `/api/runs/${id}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...source, name, command }),
    });
    assert.deepEqual(await response.json(), { accepted: true });
    assert.equal((await get(`/api/runs/${id}`)).kind, undefined);
  }
  const classified = new Map((await get('/api/runs')).map(run => [run.id, run.kind]));
  for (const [id, , , expected] of variants) assert.equal(classified.get(id), expected);
});

test('an attached render may not know its output files', async () => {
  const source = await get(`/api/runs/${(await get('/api/runs')).find(run => run.name === 'nonzero').id}`);
  const id = '7e328583-17e8-4de2-8d76-b06d15e88d04';
  const response = await fetch(base + `/api/runs/${id}`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...source, status: 'completed', exitCode: 0, error: null, artifacts: [] }),
  });
  assert.deepEqual(await response.json(), { accepted: true });
  assert.equal((await get(`/api/runs/${id}`)).status, 'completed');
});

test('a job keeps its finished frames after its first runs leave the history', async () => {
  const source = await get(`/api/runs/${(await get('/api/runs')).find(run => run.name === 'nonzero').id}`);
  const runs = 60;
  for (let index = 0; index < runs; index++) {
    const id = `00000000-0000-4000-8000-${String(index).padStart(12, '0')}`;
    const response = await fetch(base + `/api/runs/${id}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...source, startedAt: new Date(Date.UTC(2026, 0, 1, 0, index)).toISOString(),
        job: { id: 'long-video', name: 'long', frames: runs * 12 },
        render: { frames: { first: index * 12, done: 12, total: 12 }, batch: null, phase: null, file: null,
          batches: [], retries: 0, retry: null },
      }),
    });
    assert.deepEqual(await response.json(), { accepted: true });
  }
  assert.equal((await get('/api/runs')).length, 50);
  const job = await get('/api/jobs/long-video');
  assert.deepEqual([job.status, job.frames], ['completed', { done: 720, total: 720 }]);
  assert.equal(job.runs.length, runs);
});
