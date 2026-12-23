import assert from 'node:assert/strict';
import { test } from 'node:test';
import { formatLogLine } from '../web/log-text.mjs';

test('Korean log view retains paths and measured counts', () => {
  const text = 'Saved image at: /tmp/test image.png';
  assert.equal(formatLogLine({ stream: 'stdout', text }, 'ko'), '[stdout] 결과 이미지 저장: /tmp/test image.png');
  assert.equal(formatLogLine({ stream: 'stdout', text }, 'raw'), `[stdout] ${text}`);
  assert.equal(formatLogLine({ stream: 'stderr', text: 'trace in-flight=3, slotBytes=1792, tiles=1120' }, 'ko'),
    '[stderr] 광선 추적: 동시 처리 3개, 슬롯당 1792바이트, 전체 1120타일');
});

test('messages without a local translation use their original text', () => {
  const text = 'unexpected simulator output';
  assert.equal(formatLogLine({ stream: 'stderr', text }, 'ko'), `[stderr] ${text}`);
});
