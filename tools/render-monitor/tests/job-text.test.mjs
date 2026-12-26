import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  describeCurrent, formatBytes, formatDuration, formatFrameTime, formatPercent, formatTick, frameRange, isShown, runFacts, timeAxis,
} from '../web/job-text.mjs';

test('durations stay short and never show 60 of a unit', () => {
  const cases = [[0, '0초'], [59_600, '1분'], [94_000, '1분 34초'], [599_600, '10분'], [725_000, '12분'],
    [3_599_000, '1시간'], [12_540_000, '3시간 29분'], [86_399_000, '1일'], [104_400_000, '1일 5시간']];
  for (const [ms, text] of cases) assert.equal(formatDuration(ms), text);
  assert.deepEqual([435, 54_425, 207_000].map(formatFrameTime), ['435ms', '54.4초', '3분 27초']);
  assert.deepEqual([60_000, 52_500, 400].map(formatTick), ['60초', '52.5초', '400ms']);
});

test('memory reads in the unit people use', () => {
  assert.deepEqual([571_326_464, 12_345_678_901].map(formatBytes), ['571MB', '12.3GB']);
});

test('an unfinished job never reads as 100 %', () => {
  assert.equal(formatPercent(2999 / 3000), '99.9%');
  assert.equal(formatPercent(1), '100.0%');
});

test('the current line names the batch and phase, or why there is none', () => {
  const batch = { first: 32, last: 43 };
  const job = { status: 'running', current: { stale: false, batch, phase: { name: 'refine', done: 18, total: 36 }, batchFraction: 0.91 } };
  assert.deepEqual(describeCurrent(job), { text: '프레임 32–43 · 정밀 계산 50.0%', fraction: 0.91 });
  assert.equal(describeCurrent({ ...job, current: { ...job.current, batchFraction: null } }).fraction, 0.5);
  assert.match(describeCurrent({ ...job, current: { ...job.current, stale: true } }).text, /끊겨/);
  assert.equal(describeCurrent({ ...job, current: { ...job.current, stale: true } }).tone, 'warning');
  assert.match(describeCurrent({ status: 'idle', last: { status: 'failed' } }).text, /실패/);
  assert.equal(describeCurrent({ status: 'completed' }), null);
  assert.equal(frameRange({ first: 0, last: 0 }), '프레임 0');
});

test('only named jobs and films get a panel', () => {
  const id = '9ef73193-fd38-4521-a84e-262cd4bcd919';
  assert.equal(isShown({ id, frames: { total: 1 } }), false);
  assert.equal(isShown({ id, frames: { total: null } }), false);
  assert.equal(isShown({ id, frames: { total: 300 } }), true);
  assert.equal(isShown({ id: 'video', frames: { total: null } }), true);
});

test('the time axis has round ticks, holds the data, and does not blow up jitter', () => {
  const ticks = timeAxis([56_100, 54_600, 54_200, 54_500, 55_900, 53_900, 53_200]);
  assert.ok(ticks[0] <= 53_200 && ticks.at(-1) >= 56_100 && ticks.length <= 5, String(ticks));
  assert.ok(ticks.every(tick => tick % 1000 === 0), String(ticks));
  const flat = timeAxis([500, 500]);
  assert.ok(flat[0] < 500 && flat.at(-1) >= 500 && flat.at(-1) > flat[0], String(flat));
  assert.ok(timeAxis([1, 1000])[0] >= 0);
});

test('a card tells the time a run took and the frames it made', () => {
  const run = { id: 'a', status: 'completed', startedAt: '2026-12-25T00:00:00Z', finishedAt: '2026-12-25T00:01:12Z' };
  const part = { id: 'a', frames: { first: 0, done: 6, total: 6 } };
  const job = { id: 'video', name: '영상', frames: { done: 6, total: 300 }, frameMs: 11900, runs: [part] };
  assert.deepEqual(runFacts(run, undefined), ['1분 12초']);
  assert.deepEqual(runFacts({ ...run, timing: true }, undefined), ['1분 12초', '속도 측정']);
  assert.deepEqual(runFacts(run, job), ['1분 12초', '6 / 6 프레임', '프레임당 11.9초']);
  assert.deepEqual(runFacts(run, { ...job, runs: [part, { id: 'b' }] })[2], '영상 전체 6 / 300');
  assert.deepEqual(runFacts({ ...run, status: 'running', finishedAt: null }, undefined), []);
});
