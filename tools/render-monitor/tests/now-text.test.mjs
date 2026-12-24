import assert from 'node:assert/strict';
import { test } from 'node:test';
import { machineLoad, phaseRemainingMs, splitNow } from '../web/now-text.mjs';

const NOW = Date.parse('2026-12-25T12:00:00Z');
const at = seconds => new Date(NOW + seconds * 1000).toISOString();
const run = (id, start, extra = {}) => ({ id, status: 'running', startedAt: at(start), receivedAt: NOW - 1000, ...extra });
const film = (extra = {}) => ({ id: 'film', status: 'running', startedAt: at(-500), finishedAt: null,
  frames: { done: 3, total: 9 }, current: { runId: 'c', stale: false, gpu: null }, ...extra });
const ids = ({ items }) => items.map(item => item.id);

test('running renders stand on top, oldest first, and finished ones do not', () => {
  const top = splitNow([run('a', -10), run('b', -90), run('d', -5, { status: 'completed' })], [], NOW);
  assert.deepEqual(ids(top), ['run b', 'run a']);
  assert.deepEqual([...top.runIds], ['a', 'b']);
  assert.deepEqual(ids(splitNow([], [], NOW)), []);
});

test('a job stands for its run, which is not shown twice', () => {
  const top = splitNow([run('a', -10), run('c', -20)], [film()], NOW);
  assert.deepEqual(ids(top), ['job film', 'run a']);
  assert.deepEqual([...top.runIds], ['a', 'c']);
  assert.deepEqual([...top.jobIds], ['film']);
});

test('a single image takes the GPU load from its unnamed job', () => {
  const id = '9ef73193-fd38-4521-a84e-262cd4bcd919';
  const gpu = { utilization: 97, average: 95, memoryBytes: 1e9 };
  const { items } = splitNow([run(id, -10)], [film({ id, frames: { done: 0, total: 1 }, current: { runId: id, gpu } })], NOW);
  assert.deepEqual([items.length, items[0].id, items[0].gpu], [1, `run ${id}`, gpu]);
  assert.equal(machineLoad([...items, { id: 'run b', gpu: null }]), gpu);
  assert.equal(machineLoad([]), null);
});

test('a run that lost its collector leaves the top after a minute', () => {
  const lost = seconds => [run('c', -900, { receivedAt: NOW - seconds * 1000, stale: true })];
  assert.deepEqual(ids(splitNow(lost(30), [], NOW)), ['run c']);
  assert.deepEqual(ids(splitNow(lost(90), [film()], NOW)), []);
});

test('a job keeps its place while its next run starts', () => {
  const between = seconds => film({ status: 'idle', current: null, finishedAt: at(-seconds) });
  assert.deepEqual(ids(splitNow([], [between(5)], NOW)), ['job film']);
  assert.deepEqual(ids(splitNow([], [between(90)], NOW)), []);
  assert.deepEqual(ids(splitNow([], [film({ status: 'completed', current: null, finishedAt: at(-5) })], NOW)), []);
});

test('the time left counts down and ends with an old estimate', () => {
  const eta = seconds => run('a', -10, { progress: { etaSeconds: 40, observedAt: at(-seconds) } });
  assert.equal(phaseRemainingMs(eta(2), NOW), 38_000);
  assert.equal(phaseRemainingMs(eta(9), NOW), null);
  assert.equal(phaseRemainingMs({ ...eta(2), stale: true }, NOW), null);
  assert.equal(phaseRemainingMs(run('a', -10), NOW), null);
});
