/** Render conditions (src/runs/conditions.ts) as Korean text. */
const round = (value, digits = 3) => Number(value.toPrecision(digits)).toLocaleString('ko-KR', { maximumFractionDigits: 6 });
const given = (value, text) => (value === undefined ? null : text(value));

function mass(value) {
  if (value >= 1e8) return `태양 질량의 ${round(value / 1e8)}억 배`;
  if (value >= 1e4) return `태양 질량의 ${round(value / 1e4)}만 배`;
  return `태양 질량의 ${round(value)}배`;
}

const size = c => given(c.width, () => `${c.width}×${c.height}`);
const exposureModes = {
  auto: '자동', fixed: '고정', photographic: '수동', photo: '수동', camera: '수동', 'manual-camera': '수동',
};
/** The renderer meters by itself unless a mode or a fixed value is given. */
const exposureMode = c => (c.exposureMode ? exposureModes[c.exposureMode.toLowerCase()] ?? c.exposureMode
  : c.exposure === undefined ? null : '고정');

const camera = c => [
  given(c.iso, value => `ISO ${value}`), given(c.fNumber, value => `f/${value}`),
  given(c.shutter, value => `${value}초`), given(c.ndStops, value => `ND ${value}`),
];

/** The few values that tell runs apart, for a card. */
export function conditionSummary(c) {
  if (!c) return [];
  return [size(c), c.look ?? c.presentation, exposureMode(c) && `${exposureMode(c)} 노출`, ...camera(c)].filter(Boolean);
}

/** Every value of the command, as [group, [label, text][]]. */
export function conditionGroups(c) {
  if (!c) return [];
  const position = [['X', c.cameraX], ['Y', c.cameraY], ['Z', c.cameraZ]]
    .filter(([, value]) => value !== undefined).map(([axis, value]) => `${axis} ${value}`).join(', ');
  return [
    ['출력', [['크기', size(c)], ['픽셀당 광선', given(c.samples, value => `${value}개`)]]],
    ['장면', [
      ['프리셋', c.preset], ['원반', c.source], ['시공간', c.metric], ['스핀', c.spin],
      ['질량', given(c.solarMasses, mass)], ['강착률', given(c.eddingtonRate, value => `에딩턴의 ${round(value * 100)}%`)],
      ['시각', given(c.diskTime, String)], ['시간 구간', c.diskTimeSweep],
    ]],
    ['시점', [
      ['위치', position], ['시야각', given(c.fieldOfView, value => `${value}°`)], ['기울기', given(c.roll, value => `${value}°`)],
    ]],
    ['카메라', [
      ['룩', c.look], ['표시 방식', c.presentation], ['노출', exposureMode(c)],
      ['노출값', given(c.exposure, String)], ['노출 보정', given(c.exposureEV, value => `${value > 0 ? '+' : ''}${value}스톱`)],
      ['ISO', c.iso], ['조리개', given(c.fNumber, value => `f/${value}`)], ['셔터', given(c.shutter, value => `${value}초`)],
      ['ND 필터', given(c.ndStops, value => `${value}스톱`)],
    ]],
  ].map(([group, rows]) => [group, rows
    .filter(([, value]) => value !== undefined && value !== null && value !== '').map(([label, value]) => [label, String(value)])])
    .filter(([, rows]) => rows.length);
}
