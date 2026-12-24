import {
  describeCurrent, formatDuration, formatBytes, formatFrameTime, formatPercent, formatTick, frameRange, isShown, timeAxis,
} from './job-text.mjs';

const view = id => document.getElementById(id);
const labels = { running: '실행 중', completed: '완료', idle: '대기', stale: '연결 끊김' };
const clock = new Intl.DateTimeFormat('ko-KR', { hour: 'numeric', minute: '2-digit' });
const dayClock = new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const panels = new Map();
let previousRows = '';

function node(tag, className, text) {
  const made = document.createElement(tag);
  if (className) made.className = className;
  if (text != null) made.textContent = text;
  return made;
}

function set(target, text) {
  if (target.textContent !== text) target.textContent = text;
}

function drawBadge(target, status) {
  target.dataset.status = status;
  set(target, labels[status]);
}

function finishTime(ms) {
  const at = new Date(Date.now() + ms);
  const sameDay = at.toDateString() === new Date().toDateString();
  return `${(sameDay ? clock : dayClock).format(at)} 완료 예상`;
}

function svg(tag, attributes) {
  const made = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) made.setAttribute(name, value);
  return made;
}

/** Time per frame over the batches in the order they finished. */
class FrameTimeChart {
  constructor() {
    this.root = node('figure', 'job-chart');
    this.caption = node('figcaption', '', '프레임당 시간');
    this.plot = node('div', 'job-plot');
    this.tip = node('p', 'job-tip');
    this.tip.hidden = true;
    const table = node('details', 'job-table');
    table.append(node('summary', '', '표로 보기'));
    this.rows = node('tbody');
    const head = node('tr');
    head.append(node('th', '', '묶음'), node('th', '', '프레임당 시간'));
    const grid = node('table');
    const top = node('thead');
    top.append(head);
    grid.append(top, this.rows);
    table.append(grid);
    this.root.append(this.caption, this.plot, table);
    this.plot.addEventListener('pointermove', event => this.point(event));
    this.plot.addEventListener('pointerleave', () => this.leave());
    new ResizeObserver(() => this.draw()).observe(this.plot);
  }

  update(batches) {
    this.root.hidden = batches.length < 2;
    const key = JSON.stringify(batches);
    if (key === this.key) return;
    this.key = key;
    this.batches = batches;
    this.rows.replaceChildren(...batches.map(batch => {
      const row = node('tr');
      row.append(node('td', '', frameRange(batch)), node('td', '', formatFrameTime(batch.frameMs)));
      return row;
    }));
    this.draw();
  }

  draw() {
    const width = this.plot.clientWidth;
    if (!width || !(this.batches?.length >= 2)) return;
    const height = 132;
    const box = { left: 52, right: width - 12, top: 10, bottom: height - 22 };
    const ticks = timeAxis(this.batches.map(batch => batch.frameMs));
    const x = index => box.left + (box.right - box.left) * index / (this.batches.length - 1);
    const y = value => box.bottom - (box.bottom - box.top) * (value - ticks[0]) / (ticks.at(-1) - ticks[0]);
    const image = svg('svg', { width, height, role: 'img', 'aria-label': '묶음별 프레임당 시간. 값은 아래 표에 있습니다.' });
    for (const tick of ticks) {
      image.append(svg('line', { class: 'grid', x1: box.left, x2: box.right, y1: y(tick), y2: y(tick) }));
      const label = svg('text', { x: box.left - 8, y: y(tick) + 4, 'text-anchor': 'end' });
      label.textContent = formatTick(tick);
      image.append(label);
    }
    const ends = [[0, 'start'], [this.batches.length - 1, 'end']];
    for (const [index, anchor] of ends) {
      const label = svg('text', { x: x(index), y: height - 5, 'text-anchor': anchor });
      label.textContent = frameRange(this.batches[index]);
      image.append(label);
    }
    this.points = this.batches.map((batch, index) => [x(index), y(batch.frameMs)]);
    image.append(svg('polyline', { class: 'line', points: this.points.map(point => point.join()).join(' ') }));
    this.guide = svg('line', { class: 'guide', y1: box.top, y2: box.bottom, visibility: 'hidden' });
    const [lastX, lastY] = this.points.at(-1);
    this.dot = svg('circle', { class: 'dot', r: 4, cx: lastX, cy: lastY });
    image.append(this.guide, this.dot);
    this.plot.replaceChildren(image, this.tip);
  }

  point(event) {
    if (!this.points) return;
    const at = event.clientX - this.plot.getBoundingClientRect().left;
    const step = this.points[1][0] - this.points[0][0];
    const index = Math.min(Math.max(Math.round((at - this.points[0][0]) / step), 0), this.points.length - 1);
    const [x, y] = this.points[index];
    this.guide.setAttribute('x1', x);
    this.guide.setAttribute('x2', x);
    this.guide.setAttribute('visibility', 'visible');
    this.dot.setAttribute('cx', x);
    this.dot.setAttribute('cy', y);
    const batch = this.batches[index];
    this.tip.replaceChildren(node('strong', '', formatFrameTime(batch.frameMs)), ` ${frameRange(batch)}`);
    this.tip.hidden = false;
    const room = this.plot.clientWidth - this.tip.offsetWidth;
    this.tip.style.left = `${Math.min(Math.max(x - this.tip.offsetWidth / 2, 0), room)}px`;
  }

  leave() {
    this.tip.hidden = true;
    if (!this.points) return;
    this.guide.setAttribute('visibility', 'hidden');
    const [x, y] = this.points.at(-1);
    this.dot.setAttribute('cx', x);
    this.dot.setAttribute('cy', y);
  }
}

class JobPanel {
  constructor() {
    this.root = node('article', 'panel job-panel');
    const heading = node('div', 'run-heading');
    this.name = node('h3');
    this.badge = node('span', 'badge');
    heading.append(this.name, this.badge);
    const hero = node('div', 'job-hero');
    this.percent = node('strong', 'job-percent');
    this.frames = node('span', 'muted');
    hero.append(this.percent, this.frames);
    this.meter = node('progress', 'job-meter');
    this.meter.max = 1;
    this.meter.setAttribute('aria-label', '전체 진행률');
    this.now = node('div', 'job-now');
    this.nowText = node('p');
    this.nowMeter = node('progress', 'step-meter');
    this.nowMeter.max = 1;
    this.nowMeter.setAttribute('aria-label', '현재 묶음 진행률');
    this.now.append(this.nowText, this.nowMeter);
    const stats = node('dl', 'job-stats');
    [this.time, this.speed, this.gpu, this.retries] = ['남은 시간', '프레임당 시간', 'GPU 사용률', '다시 계산'].map(label => {
      const cell = node('div');
      const stat = { cell, label: node('dt', '', label), value: node('dd'), note: node('dd', 'job-note') };
      cell.append(stat.label, stat.value, stat.note);
      stats.append(cell);
      return stat;
    });
    this.chart = new FrameTimeChart();
    this.root.append(heading, hero, this.meter, this.now, stats, this.chart.root);
  }

  update(job) {
    const { done, total } = job.frames;
    set(this.name, job.name);
    const status = job.current?.stale ? 'stale' : job.status;
    drawBadge(this.badge, status);
    this.root.dataset.status = status;
    set(this.percent, total === null ? `${done}장` : formatPercent(done / total));
    set(this.frames, total === null ? '전체 프레임 수를 모릅니다' : `${done} / ${total} 프레임`);
    this.meter.hidden = total === null;
    if (total !== null) this.meter.value = done / total;

    const now = describeCurrent(job);
    this.now.hidden = !now;
    if (now) {
      set(this.nowText, now.text);
      this.now.dataset.tone = now.tone ?? '';
      this.nowMeter.hidden = now.fraction === null;
      if (now.fraction !== null) this.nowMeter.value = now.fraction;
    }
    if (job.status === 'completed') {
      set(this.time.label, '걸린 시간');
      set(this.time.value, job.finishedAt ? formatDuration(Date.parse(job.finishedAt) - Date.parse(job.startedAt)) : '—');
      set(this.time.note, job.finishedAt ? `${dayClock.format(new Date(job.finishedAt))} 완료` : '');
    } else {
      set(this.time.label, '남은 시간');
      set(this.time.value, job.remainingMs === null ? '—' : formatDuration(job.remainingMs));
      set(this.time.note, job.remainingMs !== null ? finishTime(job.remainingMs)
        : job.status === 'running' && !job.current?.stale && job.frameMs === null ? '첫 묶음이 끝나면 표시' : '');
    }
    set(this.speed.value, job.frameMs === null ? '—' : formatFrameTime(job.frameMs));
    set(this.speed.note, job.frameMs === null ? '' : '최근 묶음 3개 기준');
    const gpu = job.current?.stale ? null : job.current?.gpu;
    this.gpu.cell.hidden = !gpu;
    if (gpu) {
      set(this.gpu.value, `${gpu.utilization}%`);
      set(this.gpu.note, `메모리 ${formatBytes(gpu.memoryBytes)} · Mac 전체`);
    }
    set(this.retries.value, `${job.retries}번`);
    set(this.retries.note, 'GPU 오류');
    this.chart.update(job.batches);
  }
}

/** Running jobs get panels, or the newest one when nothing runs; the rest are rows. */
export function drawJobs(jobs) {
  const shown = jobs.filter(isShown);
  view('jobs').hidden = !shown.length;
  let open = shown.filter(job => job.status === 'running');
  if (!open.length) open = shown.slice(0, 1);
  for (const [id, panel] of panels) {
    if (!open.some(job => job.id === id)) {
      panel.root.remove();
      panels.delete(id);
    }
  }
  open.forEach((job, index) => {
    let panel = panels.get(job.id);
    if (!panel) panels.set(job.id, panel = new JobPanel());
    const place = view('job-panels').children[index];
    if (place !== panel.root) view('job-panels').insertBefore(panel.root, place ?? null);
    panel.update(job);
  });

  const rest = shown.filter(job => !open.includes(job));
  const rows = JSON.stringify(rest.map(job => [job.id, job.name, job.status, job.frames, job.frameMs]));
  if (rows === previousRows) return;
  previousRows = rows;
  view('job-history').hidden = !rest.length;
  view('job-history-title').textContent = `이전 작업 ${rest.length}개`;
  view('job-rows').replaceChildren(...rest.map(job => {
    const row = node('li');
    const badge = node('span', 'badge');
    drawBadge(badge, job.status);
    const { done, total } = job.frames;
    const facts = [total === null ? `${done}장` : `${done} / ${total} 프레임`];
    if (job.frameMs !== null) facts.push(`프레임당 ${formatFrameTime(job.frameMs)}`);
    row.append(node('strong', '', job.name), node('span', 'muted', facts.join(' · ')), badge);
    return row;
  }));
}
