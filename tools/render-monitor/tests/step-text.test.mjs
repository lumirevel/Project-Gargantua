import assert from 'node:assert/strict';
import { test } from 'node:test';
import { stepsFor } from '../web/step-text.mjs';

const run = (status, groups, more = {}) => ({
  status, artifacts: [{ status: status === 'completed' ? 'verified' : 'pending' }],
  stages: [{ name: 'Command', status, phases: groups.map((group, i) => ({
    group, status: i < groups.length - 1 ? 'completed' : status, progress: { percent: 40 },
  })) }], ...more,
});
const states = item => stepsFor(item).map(step => step.status).join(' ');

test('every render has the same steps, however often a sweep repeats its phases', () => {
  const labels = ['준비', '광선 추적', '정밀 계산', '합성', '결과 확인'];
  const sweep = ['trace', ...Array(8).fill(['light', 'compose']).flat()];
  for (const item of [{ status: 'running' }, run('running', []), run('running', sweep), run('completed', sweep), run('failed', ['trace'])]) {
    assert.deepEqual(stepsFor(item).map(step => step.label), labels);
  }
  assert.equal(states(run('completed', sweep)), 'completed completed skipped completed completed');
});

test('the steps follow the pass a running render is in', () => {
  assert.equal(states(run('running', [])), 'running pending pending pending pending');
  assert.equal(states(run('running', ['trace'])), 'completed running pending pending pending');
  assert.equal(states(run('running', ['trace'], { conditions: { adaptive: false } })), 'completed running skipped pending pending');
  const adaptive = { conditions: { adaptive: true }, phase: { name: 'compose', done: 0, total: 2 } };
  assert.equal(states(run('running', ['trace'], adaptive)), 'completed completed completed running pending');
  assert.equal(states(run('running', ['trace', 'refine'])), 'completed completed running pending pending');
  assert.equal(states(run('running', ['trace', 'light'])), 'completed completed skipped running pending');
  assert.equal(states(run('running', ['trace', 'refine', 'compose', 'trace'])), 'completed running pending pending pending');
  assert.deepEqual(stepsFor(run('running', ['trace'])).map(step => step.progress?.percent), [undefined, 40, undefined, undefined, undefined]);
  assert.equal(stepsFor(run('running', ['trace', 'light']))[3].progress, undefined);  // not the progress of the step itself
});

test('the phase the renderer reports wins over the one in the log', () => {
  const item = run('running', ['trace'], { phase: { name: 'refine', done: 8, total: 25 }, refined: true });
  assert.equal(states(item), 'completed completed running pending pending');
  assert.equal(stepsFor(item)[2].progress.percent, 32);
  assert.equal(states(run('completed', ['trace', 'compose'], { refined: true })), 'completed completed completed completed completed');
  assert.equal(states({ ...item, status: 'failed' }), 'completed completed failed skipped skipped');
});

test('a failed render shows where it stopped', () => {
  assert.equal(states(run('failed', [])), 'failed skipped skipped skipped skipped');
  assert.equal(states(run('failed', ['trace'])), 'completed failed skipped skipped skipped');
  const written = { ...run('completed', ['trace', 'compose']), status: 'failed', artifacts: [{ status: 'missing' }] };
  assert.equal(states(written), 'completed completed skipped completed failed');
  assert.equal(states(run('completed', [], { artifacts: [] })), 'completed completed skipped completed skipped');
});

test('a timed render has no steps until it ends', () => {
  const timed = { timing: true, stages: [{ name: 'Command', status: 'running' }], artifacts: [] };
  assert.deepEqual(stepsFor({ ...timed, status: 'running' }), []);
  assert.equal(stepsFor({ ...timed, status: 'completed' }).length, 5);
});
