/** Render conditions (src/runs/conditions.ts) as Korean text. */
const round = (value, digits = 3) => Number(value.toPrecision(digits)).toLocaleString('ko-KR', { maximumFractionDigits: 6 });
const given = (value, text) => (value === undefined ? null : text(value));

function mass(value) {
  if (value >= 1e12) return `태양 질량의 ${round(value / 1e12)}조 배`;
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

const disks = {
  'mri-eddy-thin-disk-v1': 'MRI 난류 원반', 'mri-shearing-box-data-v1': 'MRI 시뮬레이션 원반',
  streamline_particles_v1: '흐름선 원반', flow: '흐름선 원반',
};
const samples = c => given(c.samples, value => `픽셀당 ${c.adaptive ? '최대 ' : ''}${value}개`);
const ev = c => (c.exposureEV ? `${c.exposureEV > 0 ? '+' : ''}${c.exposureEV}스톱` : null);
const nd = c => given(c.ndStops, value => `ND ${Number(value.toFixed(2))}`);

function shutter(seconds) {
  const under = Math.round(1 / seconds);
  return seconds < 0.5 && Math.abs(under * seconds - 1) < 1e-3 ? `1/${under}초` : `${round(seconds)}초`;
}

/** The same lines in the same order for every card, whatever is known of the run. */
export function conditionRows(c) {
  if (!c) return [];
  const spin = c.metric === 'schwarzschild' ? 0 : c.spin;
  const rows = [
    ['크기', [size(c), samples(c)]],
    ['블랙홀', [given(spin, value => `스핀 ${value}`), given(c.solarMasses, mass)]],
    ['원반', [given(c.source, value => disks[value] ?? value)]],
    ['룩', [c.look ?? c.presentation]],
    ['노출', [exposureMode(c), ev(c), nd(c)]],
    ['카메라', c.cameraUsed === false ? ['사용 안 함'] : [
      given(c.fNumber, value => `f/${value}`), given(c.shutterSeconds, shutter), given(c.iso, value => `ISO ${value}`)]],
  ];
  return rows.map(([label, values]) => [label, values.filter(Boolean).join(' · ') || '—']);
}

/** Every known value, as [group, [label, text][]]. */
export function conditionGroups(c) {
  if (!c) return [];
  const position = [['X', c.cameraX], ['Y', c.cameraY], ['Z', c.cameraZ]]
    .filter(([, value]) => value !== undefined).map(([axis, value]) => `${axis} ${value}`).join(', ');
  return [
    ['출력', [['크기', size(c)], ['픽셀당 광선', given(c.samples, value => `${c.adaptive ? '최대 ' : ''}${value}개`)]]],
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
      ['노출값', given(c.exposure, String)], ['노출 보정', ev(c)],
      ['렌즈·센서 값', c.cameraUsed === false ? '사용 안 함' : null], ['ISO', c.iso], ['조리개', given(c.fNumber, value => `f/${value}`)], ['셔터', given(c.shutterSeconds, shutter)],
      ['ND 필터', given(c.ndStops, value => `${Number(value.toFixed(2))}스톱`)],
    ]],
  ].map(([group, rows]) => [group, rows
    .filter(([, value]) => value !== undefined && value !== null && value !== '').map(([label, value]) => [label, String(value)])])
    .filter(([, rows]) => rows.length);
}
