// The steps of a run and how they are drawn.
import { formatPercent } from './job-text.mjs';

export const statuses = {
  running: '실행 중', completed: '완료', failed: '실패', skipped: '건너뜀', pending: '대기', stale: '연결 끊김',
};
const phaseLabels = { trace: '광선 추적', light: '조명 전처리', compose: '합성' };

export function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

export function statusBadge(node, status, label = statuses[status]) {
  node.classList.add('badge');
  node.dataset.status = status;
  node.textContent = label;
  return node;
}

export function stepsFor(run) {
  const stages = run.stages ?? [];
  const pipeline = run.pipeline ?? run.command?.some(arg => /(^|\/)run_pipeline\.sh$/.test(arg));
  const hasSwift = stages.some(stage => / - Swift$/.test(stage.name));
  const steps = stages.flatMap((stage, index) => {
    const swift = / - Swift$/.test(stage.name);
    const python = / - Python$/.test(stage.name);
    const phases = (stage.phases ?? []).map(phase => ({
      ...phase,
      label: phase.group === 'compose' && python ? 'Python 합성' : phaseLabels[phase.group] ?? phase.group,
    }));
    if ((swift || python) && phases.length) return phases;
    const label = {
      Command: '명령 실행', Build: '빌드', Outputs: '파일 출력',
    }[stage.name] ?? (swift ? 'Swift 렌더링' : python ? 'Python 합성' : stage.name);
    const legacyProgress = index === stages.length - 1 && !phases.length ? run.progress : null;
    return [{ label, status: stage.status, progress: stage.progress ?? legacyProgress }, ...phases];
  });
  if (run.status === 'running' && (pipeline || hasSwift)) {
    if (!hasSwift) steps.push({ label: 'Swift 렌더링', status: 'pending' });
    if (!steps.some(step => step.group === 'compose' || step.label === 'Python 합성')) {
      steps.push({ label: '합성', status: 'pending' });
    }
  }
  if (run.artifacts?.length) {
    const verified = run.artifacts.every(file => file.status === 'verified');
    const waiting = run.artifacts.every(file => file.status === 'pending');
    const status = run.status === 'running' ? 'pending' : verified ? 'completed' : waiting ? 'skipped' : 'failed';
    steps.push({ label: '결과 확인', status });
  }
  return steps;
}

export function drawSteps(steps, { showRange = false } = {}) {
  return steps.map(step => {
    const row = element('li', '');
    row.className = 'step-row';
    row.dataset.status = step.status;
    const label = element('span', step.label);
    label.className = 'step-label';
    const percent = step.progress?.percent;
    const firstPercent = step.progress?.firstPercent;
    const range = Number.isFinite(firstPercent) && firstPercent !== percent
      ? `${formatPercent(firstPercent / 100)} → ${formatPercent(percent / 100)}` : null;
    let meter;
    if (Number.isFinite(percent)) {
      meter = element('progress', '');
      meter.className = 'step-meter';
      meter.max = 100;
      meter.value = percent;
      meter.setAttribute('aria-label', `${step.label} · ${statuses[step.status]}`);
      if (range) {
        meter.title = `첫 관측 → 마지막 관측 · ${range}`;
        meter.setAttribute('aria-valuetext', range);
      }
    } else {
      meter = element('span', '');
      meter.className = 'step-track';
      meter.dataset.status = step.status;
      meter.setAttribute('aria-hidden', 'true');
    }
    const value = element('span', showRange && range
      ? range : Number.isFinite(percent) ? formatPercent(percent / 100) : statuses[step.status]);
    value.className = 'step-status';
    row.append(label, meter, value);
    return row;
  });
}
