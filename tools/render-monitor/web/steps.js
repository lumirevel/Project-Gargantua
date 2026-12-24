// How states and steps are drawn.
import { formatPercent } from './job-text.mjs';

export const statuses = {
  running: '실행 중', completed: '완료', failed: '실패', skipped: '건너뜀', pending: '대기', stale: '연결 끊김',
};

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

export function drawSteps(steps) {
  return steps.map(step => {
    const row = element('li', '');
    row.className = 'step-row';
    row.dataset.status = step.status;
    const label = element('span', step.label);
    label.className = 'step-label';
    const percent = step.progress?.percent;
    let meter;
    if (Number.isFinite(percent)) {
      meter = element('progress', '');
      meter.className = 'step-meter';
      meter.max = 100;
      meter.value = percent;
      meter.setAttribute('aria-label', `${step.label} · ${statuses[step.status]}`);
    } else {
      meter = element('span', '');
      meter.className = 'step-track';
      meter.dataset.status = step.status;
      meter.setAttribute('aria-hidden', 'true');
    }
    const value = element('span', Number.isFinite(percent) ? formatPercent(percent / 100) : statuses[step.status]);
    value.className = 'step-status';
    row.append(label, meter, value);
    return row;
  });
}
