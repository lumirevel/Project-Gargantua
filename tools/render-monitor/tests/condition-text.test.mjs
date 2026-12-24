import assert from 'node:assert/strict';
import { test } from 'node:test';
import { conditionGroups, conditionRows } from '../web/condition-text.mjs';

test('a manual exposure is summed up on the card and listed in full', () => {
  const conditions = {
    width: 1920, height: 1080, samples: 4, metric: 'kerr', spin: 0.9, solarMasses: 4e10, eddingtonRate: 0.1,
    cameraX: 60, cameraZ: 5, fieldOfView: 32, roll: -8, look: 'cinema-film', exposureMode: 'photographic',
    iso: 400, fNumber: 2, shutterSeconds: 1 / 48, ndStops: 27.3, diskTime: 500,
  };
  assert.deepEqual(conditionRows({ ...conditions, source: 'mri-eddy-thin-disk-v1' }), [
    ['크기', '1920×1080 · 픽셀당 4개'], ['블랙홀', '스핀 0.9 · 태양 질량의 400억 배'], ['원반', 'MRI 난류 원반'],
    ['룩', 'cinema-film'], ['노출', '수동 · ND 27.3'], ['카메라', 'f/2 · 1/48초 · ISO 400']]);
  assert.deepEqual(conditionGroups(conditions), [
    ['출력', [['크기', '1920×1080'], ['픽셀당 광선', '4개']]],
    ['장면', [['시공간', 'kerr'], ['스핀', '0.9'], ['질량', '태양 질량의 400억 배'], ['강착률', '에딩턴의 10%'], ['시각', '500']]],
    ['시점', [['위치', 'X 60, Z 5'], ['시야각', '32°'], ['기울기', '-8°']]],
    ['카메라', [['룩', 'cinema-film'], ['노출', '수동'], ['ISO', '400'], ['조리개', 'f/2'], ['셔터', '1/48초'], ['ND 필터', '27.3스톱']]],
  ]);
});

test('values the command leaves out are not guessed', () => {
  assert.deepEqual(conditionRows(null), []);
  assert.deepEqual(conditionGroups(null), []);
  assert.deepEqual(conditionGroups({ spin: 0 }), [['장면', [['스핀', '0']]]]);
});

test('every card has the same lines in the same order', () => {
  const lines = c => conditionRows(c).map(([label]) => label);
  const labels = ['크기', '블랙홀', '원반', '룩', '노출', '카메라'];
  for (const c of [{}, { spin: 0.5 }, { cameraUsed: false }, { look: 'x', iso: 1 }]) assert.deepEqual(lines(c), labels);
  const values = Object.fromEntries(conditionRows({ look: 'hdr-rich-bloom', exposure: 1e-7, metric: 'schwarzschild', cameraUsed: false }));
  assert.deepEqual(values, { 크기: '—', 블랙홀: '스핀 0', 원반: '—', 룩: 'hdr-rich-bloom', 노출: '고정', 카메라: '사용 안 함' });
  const metered = { exposureMode: 'auto', exposureEV: 0.5, ndStops: 26.961, fNumber: 2.8, shutterSeconds: 0.0166667, iso: 400 };
  assert.deepEqual(conditionRows(metered).slice(4).map(row => row[1]), ['자동 · +0.5스톱 · ND 26.96', 'f/2.8 · 1/60초 · ISO 400']);
  assert.equal(conditionRows({ shutterSeconds: 2 })[5][1], '2초');
});
