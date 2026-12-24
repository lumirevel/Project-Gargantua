import assert from 'node:assert/strict';
import { test } from 'node:test';
import { conditionGroups, conditionSummary } from '../web/condition-text.mjs';

test('a manual exposure is summed up on the card and listed in full', () => {
  const conditions = {
    width: 1920, height: 1080, samples: 4, metric: 'kerr', spin: 0.9, solarMasses: 4e10, eddingtonRate: 0.1,
    cameraX: 60, cameraZ: 5, fieldOfView: 32, roll: -8, look: 'cinema-film', exposureMode: 'photographic',
    iso: 400, fNumber: 2, shutter: '1/48', ndStops: 27.3, diskTime: 500,
  };
  assert.deepEqual(conditionSummary(conditions),
    ['1920×1080', 'cinema-film', '수동 노출', 'ISO 400', 'f/2', '1/48초', 'ND 27.3']);
  assert.deepEqual(conditionGroups(conditions), [
    ['출력', [['크기', '1920×1080'], ['픽셀당 광선', '4개']]],
    ['장면', [['시공간', 'kerr'], ['스핀', '0.9'], ['질량', '태양 질량의 400억 배'], ['강착률', '에딩턴의 10%'], ['시각', '500']]],
    ['시점', [['위치', 'X 60, Z 5'], ['시야각', '32°'], ['기울기', '-8°']]],
    ['카메라', [['룩', 'cinema-film'], ['노출', '수동'], ['ISO', '400'], ['조리개', 'f/2'], ['셔터', '1/48초'], ['ND 필터', '27.3스톱']]],
  ]);
});

test('values the command leaves out are not guessed', () => {
  assert.deepEqual(conditionSummary(null), []);
  assert.deepEqual(conditionGroups(null), []);
  assert.deepEqual(conditionSummary({ look: 'hdr-rich-bloom', exposure: 1e-7 }), ['hdr-rich-bloom', '고정 노출']);
  assert.deepEqual(conditionGroups({ spin: 0 }), [['장면', [['스핀', '0']]]]);
});
