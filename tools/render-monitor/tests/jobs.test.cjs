const assert = require('node:assert/strict');
const { test } = require('node:test');
const { describeJob, recordRun } = require('../dist/jobs/job-progress.js');
const { isGpuLoad, isJobReference, isRenderProgress } = require('../dist/jobs/job-validation.js');

// Times of the 10 s thick-disk video, 2026-12-24 (1080p, 12 frames a batch).
const PHASES = { trace: 547_100, refine: 97_700, compose: 8_300 };

function run(id, first, total, { done = total, status = 'completed', elapsedMs, batch = null, phase = null,
  stale = false, retries = 0, minute = 0 } = {}) {
  return {
    id, status, stale, exitCode: status === 'completed' ? 0 : status === 'failed' ? 3 : null,
    startedAt: `2026-12-24T01:${String(minute).padStart(2, '0')}:00.000+00:00`,
    render: {
      frames: { first, done, total }, batch, phase, retries, retry: null, file: null,
      batches: elapsedMs ? [{ first, last: first + total - 1, elapsedMs, phaseMs: PHASES }] : [],
    },
  };
}

function job(frames, ...runs) {
  const live = new Map(runs.map(item => [item.id, item]));
  return describeJob({ id: 'video', name: 'video', frames, runs: runs.map(recordRun) }, id => live.get(id));
}

test('a repeated range counts once and shows as a second attempt', () => {
  const state = job(300, run('a', 8, 12, { elapsedMs: 655_100, minute: 1 }),
    run('b', 20, 12, { elapsedMs: 650_400, retries: 1, minute: 2 }), run('c', 20, 12, { elapsedMs: 653_100, minute: 3 }));
  assert.deepEqual(state.frames, { done: 24, total: 300 });
  assert.deepEqual(state.runs.map(item => item.attempt), [1, 1, 2]);
  assert.equal(state.retries, 1);
  assert.equal(state.status, 'idle');
  assert.equal(state.remainingMs, null);
});

test('time left covers the rest of the batch and the frames after it', () => {
  const state = job(300, run('a', 0, 32, { elapsedMs: 32 * 54_425, minute: 1 }), run('b', 32, 12, {
    done: 0, status: 'running', batch: { first: 32, last: 43 }, phase: { name: 'refine', done: 18, total: 36 }, minute: 2,
  }));
  assert.equal(state.status, 'running');
  assert.equal(state.frameMs, 54_425);
  const fraction = (547_100 + 97_700 / 2) / 653_100;
  assert.ok(Math.abs(state.current.batchFraction - fraction) < 1e-12);
  assert.equal(state.remainingMs, Math.round(54_425 * (256 + 12 * (1 - fraction))));
});

test('the last batch says how much time a share of the rays takes', () => {
  // Half of the rays in a fifth of the time, and 10 % left after the last ray.
  const trace = Array.from({ length: 20 }, (_, i) => (i < 10 ? 20 * (i + 1) : 200 + 70 * (i - 9)));
  const before = run('a', 0, 12, { elapsedMs: 653_100, minute: 1 });
  before.render.batches[0].curves = { trace };
  const at = done => job(24, before, run('b', 12, 12, {
    done: 0, status: 'running', batch: { first: 12, last: 23 }, phase: { name: 'trace', done, total: 1000 }, minute: 2,
  })).current.batchFraction * 653_100 / 547_100;
  for (const [done, share] of [[0, 0], [25, 0.01], [500, 0.2], [775, 0.585], [1000, 0.9]]) {
    assert.ok(Math.abs(at(done) - share) < 1e-9, `${done}: ${at(done)}`);
  }
  assert.ok(isRenderProgress(before.render));
  before.render.batches[0].curves = { trace: trace.toReversed() };
  assert.ok(!isRenderProgress(before.render));
});

test('only the last batch keeps its curves', () => {
  const curve = Array.from({ length: 20 }, (_, i) => 50 * (i + 1));
  const batch = first => ({ first, last: first, elapsedMs: 1, phaseMs: PHASES, curves: { trace: curve } });
  const film = run('a', 0, 3, { done: 2, status: 'running' });
  film.render.batches = [batch(0), batch(1)];
  assert.deepEqual(recordRun(film).batches.map(item => Boolean(item.curves)), [false, true]);
});

test('rendering finished frames again is work left, not progress', () => {
  const state = job(44, run('a', 0, 44, { elapsedMs: 44 * 50_000, minute: 1 }), run('b', 20, 12, {
    done: 0, status: 'running', batch: { first: 20, last: 31 }, minute: 2,
  }));
  assert.equal(state.status, 'running');
  assert.deepEqual(state.frames, { done: 44, total: 44 });
  assert.equal(state.remainingMs, 12 * 50_000);
});

test('no estimate before the first batch, without contact, or without a frame count', () => {
  const live = { done: 0, status: 'running', batch: { first: 0, last: 11 }, phase: { name: 'trace', done: 1, total: 9 } };
  const first = job(300, run('a', 0, 12, live));
  assert.equal(first.remainingMs, null);
  assert.equal(first.current.batchFraction, null);
  const stale = job(300, run('a', 0, 12, { elapsedMs: 1000 }), run('b', 12, 12, { ...live, stale: true, minute: 1 }));
  assert.equal(stale.remainingMs, null);
  assert.equal(stale.current.stale, true);
  assert.equal(job(null, run('a', 0, 12, { elapsedMs: 1000 }), run('b', 12, 12, { ...live, minute: 1 })).remainingMs, null);
});

test('a verified exit makes up for lost events; a failure keeps the frames it saved', () => {
  assert.equal(job(12, run('a', 0, 12, { done: 5 })).status, 'completed');
  const failed = job(12, run('a', 0, 12, { done: 5, status: 'failed' }));
  assert.equal(failed.status, 'idle');
  assert.equal(failed.frames.done, 5);
  assert.deepEqual(failed.last, { status: 'failed', exitCode: 3, error: null });
});

test('an abandoned run stops blocking the job once a later run exists', () => {
  const lost = { done: 0, status: 'running', stale: true };
  assert.equal(job(12, run('a', 0, 12, lost)).status, 'running');
  assert.equal(job(12, run('a', 0, 12, lost), run('b', 0, 12, { minute: 1 })).status, 'completed');
});

test('batches a run no longer reports stay in the job', () => {
  const batch = first => ({ first, last: first + 11, elapsedMs: 12 * (50_000 + first), phaseMs: PHASES });
  const film = run('a', 0, 300, { done: 24, status: 'running' });
  film.render.batches = [batch(0), batch(12)];
  const before = recordRun(film);
  film.render.batches = [batch(12), batch(24)];
  const state = describeJob({ id: 'video', name: 'video', frames: 300, runs: [recordRun(film, before)] }, () => film);
  assert.deepEqual(state.batches, [0, 12, 24].map(first => ({ first, last: first + 11, frameMs: 50_000 + first })));
  assert.equal(state.runs[0].batches, undefined);
});

test('a run that sends no events still gives its job a result', () => {
  const plain = { ...run('a', 0, 1), render: null };
  assert.equal(job(null, plain).status, 'completed');
  assert.equal(job(300, plain).status, 'idle');
});

test('bad jobs and render states are refused', () => {
  assert.ok(isJobReference({ id: 'thickdisk-10s', name: '두꺼운 원반', frames: 300 }));
  for (const bad of [{ id: '../x', name: 'x', frames: 1 }, { id: 'x', name: 'x', frames: 0 }, { id: 'x', frames: 1 }]) {
    assert.ok(!isJobReference(bad));
  }
  assert.ok(isRenderProgress(run('a', 0, 12, { elapsedMs: 1 }).render));
  assert.ok(isGpuLoad({ utilization: 98, average: 90, memoryBytes: 5e9 }));
  assert.ok(isGpuLoad({ utilization: 98, average: 90, memoryBytes: 5e9, ownUtilization: 40 }));
  assert.ok(isGpuLoad({ utilization: 98, average: 90, memoryBytes: 5e9, ownUtilization: null }));
  assert.ok(!isGpuLoad({ utilization: 98, average: 90, memoryBytes: 5e9, ownUtilization: 101 }));
  assert.ok(!isGpuLoad({ utilization: 101, average: 90, memoryBytes: 0 }));
  assert.ok(!isRenderProgress({ ...run('a', 0, 12).render, phase: { name: 'paint', done: 0, total: 1 } }));
  assert.ok(!isRenderProgress({ ...run('a', 0, 12).render, frames: { first: 0, done: 2, total: 1 } }));
});
