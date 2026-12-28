import { conditionRows } from './condition-text.mjs';
import { conditionList, mediaUrl, node, set, syncPanels } from './dom.js';
import { formatBytes, formatDuration, formatPercent } from './job-text.mjs';
import { JobPanel } from './jobs.js';
import { phaseRemainingMs } from './now-text.mjs';
import { stepsFor } from './step-text.mjs';
import { drawSteps, statusBadge } from './steps.js';

const view = id => document.getElementById(id);
const clock = new Intl.DateTimeFormat('ko-KR', { hour: 'numeric', minute: '2-digit' });
const panels = new Map();

/** A render on its own: what it is doing now, large, beside all its steps. */
class RunPanel {
  constructor() {
    this.root = node('article', 'panel job-panel');
    const heading = node('div', 'run-heading');
    this.name = node('h3');
    this.badge = node('span');
    heading.append(this.name, this.badge);
    const body = node('div', 'now-body');
    const main = node('div');
    const hero = node('div', 'job-hero');
    this.percent = node('strong', 'job-percent');
    this.step = node('span', 'now-step');
    hero.append(this.percent, this.step);
    this.meter = node('progress', 'job-meter');
    this.meter.max = 100;
    const stats = node('dl', 'job-stats');
    [this.elapsed, this.left, this.gpu] = ['지난 시간', '이 단계 남은 시간', '이 렌더의 GPU'].map(label => {
      const cell = node('div');
      const stat = { cell, value: node('dd'), note: node('dd', 'job-note') };
      cell.append(node('dt', '', label), stat.value, stat.note);
      stats.append(cell);
      return stat;
    });
    main.append(hero, this.meter, stats);
    this.steps = node('ol', 'steps');
    body.append(main, this.steps);
    this.root.append(heading, body);
  }

  update({ run, gpu }) {
    set(this.name, run.name);
    const status = run.stale ? 'stale' : 'running';
    if (this.badge.dataset.status !== status) statusBadge(this.badge, status);
    this.root.dataset.status = status;

    const steps = stepsFor(run);
    const active = steps.findLast(step => step.status === 'running');
    const percent = active?.progress?.percent;
    const measured = Number.isFinite(percent);
    set(this.percent, run.timing ? '속도 측정 중' : measured ? formatPercent(percent / 100) : active?.label ?? '준비 중');
    set(this.step, run.timing ? '측정에 영향을 주지 않도록 진행률은 받지 않습니다' : measured ? active.label : '');
    this.steps.hidden = !steps.length;
    this.meter.hidden = !measured;
    if (measured) {
      this.meter.value = percent;
      this.meter.setAttribute('aria-label', `${active.label} 진행률`);
    }
    const key = JSON.stringify(steps);
    if (key !== this.key) this.steps.replaceChildren(...drawSteps(steps));
    this.key = key;

    const started = new Date(run.startedAt);
    set(this.elapsed.value, formatDuration(Math.max((run.stale ? run.receivedAt : Date.now()) - started, 0)));
    set(this.elapsed.note, `${clock.format(started)} 시작`);
    const left = phaseRemainingMs(run, Date.now());
    this.left.cell.hidden = left === null;
    if (left !== null) set(this.left.value, formatDuration(left));
    const own = gpu?.ownUtilization ?? null;
    this.gpu.cell.hidden = own === null;
    if (own !== null) set(this.gpu.value, `${own}%`);
    set(this.gpu.note, '최근 10초');
  }
}

/** Adds the button, as large as the panel, that opens the panel into its run's details. */
class NowPanel {
  constructor(item, select) {
    this.inner = item.job ? new JobPanel() : new RunPanel();
    this.root = this.inner.root;
    this.open = node('button', 'now-open', '로그와 자세한 정보');
    this.open.type = 'button';
    this.open.dataset.openRun = '';
    this.open.setAttribute('aria-haspopup', 'dialog');
    this.open.addEventListener('click', () => select(this.runId));
    this.frame = node('figure', 'now-frame');
    this.image = node('img');
    this.image.alt = '';
    this.frame.append(this.image, node('figcaption', '', '완성된 프레임'));
    this.frame.hidden = true;
    this.root.firstElementChild.after(this.frame);
    this.root.append(this.open);
  }

  update(item) {
    if (item.job) this.inner.update(item.job, item.run);
    else this.inner.update(item);
    const rows = conditionRows(item.run?.conditions);
    const key = JSON.stringify(rows);
    if (key !== this.conditionKey) {
      this.conditions?.remove();
      this.conditions = rows.length ? conditionList(rows) : null;
      if (this.conditions) this.root.firstElementChild.after(this.conditions);
    }
    this.conditionKey = key;
    const url = mediaUrl(item.run, 'frame');
    this.frame.hidden = !url;
    if (url && this.image.getAttribute('src') !== url) this.image.src = url;
    this.runId = item.run?.id;
    this.root.dataset.runs = this.runId ?? '';
    this.open.hidden = !this.runId;
  }
}

const row = view('now-panels');

/** Offers the arrows and the keyboard only while there is something to scroll to. */
function drawMoves() {
  const room = row.scrollWidth - row.clientWidth;
  view('now-moves').hidden = room < 2;
  row.tabIndex = room < 2 ? -1 : 0;
  view('now-back').disabled = row.scrollLeft < 2;
  view('now-next').disabled = row.scrollLeft > room - 2;
}

function move(direction) {
  const [first, second] = row.children;
  const step = second ? second.offsetLeft - first.offsetLeft : 0;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  row.scrollBy({ left: direction * step, behavior: still ? 'auto' : 'smooth' });
}

view('now-back').addEventListener('click', () => move(-1));
view('now-next').addEventListener('click', () => move(1));
row.addEventListener('scroll', drawMoves, { passive: true });
new ResizeObserver(drawMoves).observe(row);

/** `load` is the whole Mac's, null when it is not known. */
export function drawNow(items, load, select) {
  view('now').hidden = false;
  view('now-empty').hidden = items.length > 0;
  row.hidden = !items.length;
  set(view('now-title'), items.length > 1 ? `지금 실행 중 ${items.length}개` : '지금 실행 중');
  view('machine').hidden = !load;
  if (load) set(view('machine'), `Mac GPU ${load.utilization}% · 메모리 ${formatBytes(load.memoryBytes)}`);
  syncPanels(row, panels, items, item => new NowPanel(item, select));
  drawMoves();
}
