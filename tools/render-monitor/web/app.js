import { CardDialog } from './card-dialog.js';
import { conditionGroups, conditionRows } from './condition-text.mjs';
import { conditionList, mediaUrl, player } from './dom.js';
import { formatDuration, runFacts } from './job-text.mjs';
import { formatLogLine } from './log-text.mjs';
import { drawNow } from './now.js';
import { phaseRemainingMs, splitNow } from './now-text.mjs';
import { stepsFor } from './step-text.mjs';
import { drawSteps, element, statusBadge, statuses } from './steps.js';

const view = id => document.getElementById(id);
const artifactStatuses = {
  pending: '확인 대기', verified: '확인됨', missing: '파일 없음', unchanged: '기존 파일 그대로',
  empty: '빈 파일', unreadable: '확인 실패', 'not a regular file': '일반 파일 아님',
};
const formatter = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'short', timeStyle: 'medium' });
let selected = null;
let previousList = '';
let displayedRun = null;
let currentRuns = [];
let known = false;  // nothing is said about the runs before the server has
let currentJobs = [];
let machine = null;
let showMock = false;
let logView = 'raw';
const imageDialog = view('image-dialog');
const renderedCards = new Map();

const detail = new CardDialog(view('detail'), {
  cardOf: () => document.querySelector(`[data-runs~="${selected}"]`),
  onClose: () => {
    selected = null;
    displayedRun = null;
    view('video').dataset.url = '';
    view('video').replaceChildren();
  },
});
view('detail-close').addEventListener('click', () => detail.close());

function previewUrl(id) {
  return `/api/runs/${id}/preview`;
}

/** The picture of a run: the result itself when it is small, else a reduced one. */
function pictureOf(run) {
  if (run.preview) return { url: previewUrl(run.id), size: `${run.preview.width} × ${run.preview.height} · PNG` };
  const url = mediaUrl(run, 'frame');
  return url && { url, size: '축소한 이미지' };
}

function pictureButton(run, className, picture, mark, label) {
  const button = element('button', '');
  button.type = 'button';
  button.className = className;
  button.dataset.thumbnail = run.id;
  button.setAttribute('aria-label', label);
  if (picture) {
    const image = element('img', '');
    image.alt = '';
    image.loading = 'lazy';
    image.decoding = 'async';
    image.src = picture.url;
    button.append(image);
  }
  const sign = element('span', mark);
  sign.setAttribute('aria-hidden', 'true');
  button.append(sign);
  return button;
}

/** A finished run's video, played in its place, or its picture; null when it has neither. */
function resultFor(run) {
  if (run.media.video) {
    const button = pictureButton(run, 'card-thumbnail card-play', pictureOf({ ...run, preview: null }), '▶', `${run.name} 영상 재생`);
    button.addEventListener('click', () => {
      const video = player(run);
      video.className = 'card-video';
      button.replaceWith(video);
      video.focus();
      video.play().catch(() => {});  // the controls are there
    });
    return button;
  }
  const picture = pictureOf(run);
  if (!picture) return null;
  const button = pictureButton(run, 'card-thumbnail', picture, '⤢', `${run.name} 결과 이미지 크게 보기`);
  button.setAttribute('aria-haspopup', 'dialog');
  button.addEventListener('click', () => {
    imageDialog.dataset.run = run.id;
    view('image-title').textContent = run.name;
    view('image-size').textContent = picture.size;
    view('large-preview').src = picture.url;
    imageDialog.showModal();
  });
  return button;
}

imageDialog.addEventListener('close', () => {
  view('large-preview').removeAttribute('src');
  view('runs').querySelector(`[data-thumbnail="${imageDialog.dataset.run}"]`)?.focus({ preventScroll: true });
});

function select(id) {
  selected = id;
  const run = currentRuns.find(item => item.id === id);
  view('run-name').textContent = run.name;
  statusBadge(view('run-status'), run.status);
  document.querySelector('.detail-body').hidden = true;  // until this run's details are here
  detail.show();
  loadSelected();
}

/** Running renders on top, then the records of the other runs. */
function drawPage() {
  if (!known) return;
  const now = Date.now();
  const jobs = currentJobs.map(job => (job.current && now - job.receivedAt > 5000
    ? { ...job, remainingMs: null, current: { ...job.current, stale: true } } : job));
  const top = splitNow(currentRuns, jobs, now);
  drawNow(top.items, machine && now - machine.receivedAt < 10_000 ? machine : null, select);
  drawList(top.runIds, jobs);
}

function drawList(onTop, jobs) {
  const past = currentRuns.filter(run => !onTop.has(run.id));
  const visibleRuns = past.filter(run => showMock || run.kind !== 'mock');
  const mocks = past.filter(run => run.kind === 'mock').length;
  view('show-mock').hidden = !mocks;
  view('show-mock').textContent = showMock ? '시험 실행 숨기기' : `시험 실행 ${mocks}개 보기`;
  view('show-mock').setAttribute('aria-pressed', String(showMock));
  const cards = visibleRuns.map(run => {
    const steps = stepsFor(run);
    const facts = runFacts(run, jobs.find(job => job.runs.some(item => item.id === run.id)));
    const key = JSON.stringify([
      run.id, run.name, run.kind, run.status, run.stale, run.startedAt, run.preview, run.media, run.conditions, facts,
      steps.map(step => [step.label, step.status, step.progress?.percent]),
    ]);
    return { run, steps, facts, key };
  });
  const list = JSON.stringify([showMock, cards.map(({ key }) => key)]);
  if (list === previousList) return;
  const focusedRun = document.activeElement?.dataset.openRun;
  const focusedThumbnail = document.activeElement?.dataset.thumbnail;
  const items = cards.map(({ run, steps, facts, key }) => {
    const previous = renderedCards.get(run.id);
    if (previous?.key === key) return previous.item;
    const item = element('li', '');
    const card = element('article', '');
    card.className = 'run-card';
    card.dataset.runs = run.id;
    card.dataset.status = run.status;
    card.dataset.kind = run.kind;
    const heading = element('div', '');
    heading.className = 'card-heading';
    const title = element('h3', '');
    title.className = 'card-title';
    const button = element('button', run.name);
    button.type = 'button';
    button.dataset.openRun = run.id;
    button.setAttribute('aria-haspopup', 'dialog');
    button.addEventListener('click', () => select(run.id));
    title.append(button);
    heading.append(title, statusBadge(element('span', ''), run.status));
    const started = element('time', formatter.format(new Date(run.startedAt)));
    started.className = 'card-time';
    started.dateTime = run.startedAt;
    const meta = element('div', '');
    meta.className = 'card-meta';
    meta.append(started);
    if (facts.length) {
      const line = element('p', facts.join(' · '));
      line.className = 'card-facts';
      meta.append(line);
    }
    const active = steps.findLast(step => step.status === 'running');
    if (run.stale || active) {
      const current = element('p', run.stale ? '수집기 연결 끊김' : `현재 · ${active.label}`);
      current.className = 'card-current';
      meta.append(current);
    }
    card.append(heading, meta);
    const conditions = conditionRows(run.conditions);
    if (conditions.length) card.append(conditionList(conditions));
    const result = run.status === 'running' ? null : resultFor(run);
    if (result) card.append(result);
    if (steps.length) {
      const rows = element('ol', '');
      rows.className = 'steps';
      rows.append(...drawSteps(steps));
      card.append(rows);
    }
    item.append(card);
    previous?.item.replaceWith(item);
    renderedCards.set(run.id, { key, item });
    return item;
  });
  const gallery = view('runs');
  const present = new Set(visibleRuns.map(run => run.id));
  for (const [id, { item }] of renderedCards) {
    if (!present.has(id)) {
      item.remove();
      renderedCards.delete(id);
    }
  }
  let cursor = gallery.firstElementChild;
  for (const item of items) {
    if (item === cursor) cursor = cursor.nextElementSibling;
    else gallery.insertBefore(item, cursor);
  }
  if (focusedRun) view('runs').querySelector(`[data-open-run="${focusedRun}"]`)?.focus({ preventScroll: true });
  if (focusedThumbnail) {
    view('runs').querySelector(`[data-thumbnail="${focusedThumbnail}"]`)?.focus({ preventScroll: true });
  }
  view('empty').hidden = items.length > 0;
  view('counts').textContent = items.length ? Object.entries(statuses)
    .filter(([status]) => visibleRuns.some(run => run.status === status))
    .map(([status, label]) => `${label} ${visibleRuns.filter(run => run.status === status).length}`).join(' · ') : '';
  previousList = list;
}

function drawLogs(run, switched = false) {
  const logs = view('logs');
  const follow = switched || logs.scrollHeight - logs.scrollTop - logs.clientHeight < 24;
  const text = run.logs.map(log => formatLogLine(log, logView)).join('\n') || '수신한 로그가 없습니다.';
  if (logs.textContent !== text) logs.textContent = text;
  if (follow) logs.scrollTop = logs.scrollHeight;
}

function drawRun(run) {
  const changed = !displayedRun || displayedRun.id !== run.id || displayedRun.revision !== run.revision ||
    JSON.stringify(displayedRun.media) !== JSON.stringify(run.media);
  const switched = !displayedRun || displayedRun.id !== run.id;
  displayedRun = run;
  document.querySelector('.detail-body').hidden = false;
  view('stale').hidden = !run.stale;
  const left = phaseRemainingMs(run, Date.now());
  view('eta').hidden = left === null;
  if (left !== null) view('eta').textContent = `이 단계 예상 남은 시간 ${formatDuration(left)}`;
  if (!changed) return;

  view('run-name').textContent = run.name;
  statusBadge(view('run-status'), run.status);
  view('run-times').textContent = formatter.format(new Date(run.startedAt)) +
    (run.finishedAt ? ` → ${formatter.format(new Date(run.finishedAt))}` : '');
  view('run-error').hidden = !run.error;
  view('run-error').textContent = run.error ?? '';
  view('process').hidden = run.status === 'running';
  view('exit-code').textContent = run.exitCode ?? '—';
  view('exit-signal').textContent = run.signal ?? '—';
  view('command').textContent = `${run.cwd}\n${JSON.stringify(run.command)}`;
  const conditions = conditionGroups(run.conditions);
  view('conditions').hidden = !conditions.length;
  view('condition-groups').replaceChildren(...conditions.map(([group, rows]) => {
    const section = element('section', '');
    const list = element('dl', '');
    list.append(...rows.flatMap(([label, value]) => [element('dt', label), element('dd', value)]));
    section.append(element('h4', group), list);
    return section;
  }));
  view('stages').replaceChildren(...drawSteps(stepsFor(run)));
  view('artifacts').replaceChildren(...run.artifacts.map(file => {
    const li = element('li', file.path);
    const bytes = file.bytes == null ? '' : ` · ${file.bytes.toLocaleString('ko-KR')} B`;
    li.append(element('small', (artifactStatuses[file.status] ?? file.status) + bytes));
    if (file.detail) li.append(element('small', file.detail));
    return li;
  }));
  if (!run.artifacts.length) view('artifacts').append(element('li', '명령에서 결과 파일을 알 수 없어 확인하지 않습니다.'));
  const videoUrl = run.status === 'running' ? null : mediaUrl(run, 'video');
  if (view('video').dataset.url !== (videoUrl ?? '')) {
    view('video').dataset.url = videoUrl ?? '';
    view('video').replaceChildren(...videoUrl ? [player(run)] : []);
  }
  const picture = videoUrl ? null : pictureOf(run);
  view('preview').hidden = !picture;
  if (picture) {
    const image = view('preview-image');
    if (image.getAttribute('src') !== picture.url) image.src = picture.url;
    view('preview-link').href = picture.url;
    view('preview-size').textContent = picture.size;
  } else {
    view('preview-image').removeAttribute('src');
    view('preview-link').removeAttribute('href');
  }
  drawLogs(run, switched);
}

async function json(url) {
  const response = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(3500) });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function loadSelected() {
  const id = selected;
  if (!id) return;
  try {
    const run = await json(`/api/runs/${id}`);
    if (id === selected && (displayedRun?.id !== id || run.revision >= displayedRun.revision)) {
      drawRun(run);
    }
  } catch {
    if (id === selected) {
      statusBadge(view('connection'), 'failed', '실행 정보 연결 끊김');
      view('eta').hidden = true;
    }
  }
}

const received = job => ({ ...job, receivedAt: Date.now() });

async function refresh() {
  try {
    if (stream.readyState !== EventSource.OPEN) {
      const [list, jobs] = await Promise.all([json('/api/runs'), json('/api/jobs')]);
      if (stream.readyState !== EventSource.OPEN) {
        currentRuns = list;
        known = true;
        currentJobs = jobs.map(received);
      }
    }
    statusBadge(view('connection'), 'completed', 'API 연결됨');
    currentRuns = currentRuns.map(run => ({
      ...run, stale: run.status === 'running' && Date.now() - run.receivedAt > 5000,
    }));
    drawPage();
    await loadSelected();
  } catch {
    drawPage();
    statusBadge(view('connection'), 'failed', 'API 연결 끊김');
    view('eta').hidden = true;
  } finally {
    setTimeout(refresh, 1000);
  }
}

view('show-mock').addEventListener('click', () => {
  showMock = !showMock;
  drawPage();
});

for (const button of view('log-views').querySelectorAll('button')) {
  button.addEventListener('click', () => {
    logView = button.dataset.logView;
    for (const option of view('log-views').querySelectorAll('button')) {
      option.setAttribute('aria-pressed', String(option === button));
    }
    if (displayedRun) drawLogs(displayedRun);
  });
}

const stream = new EventSource('/api/runs/events');
stream.addEventListener('runs', event => {
  currentRuns = JSON.parse(event.data);
  known = true;
  statusBadge(view('connection'), 'completed', 'API 연결됨');
  drawPage();
  loadSelected();
});
stream.addEventListener('run', event => {
  const { run, evicted } = JSON.parse(event.data);
  const previous = currentRuns.find(item => item.id === run.id);
  currentRuns = currentRuns.filter(item => item.id !== run.id && item.id !== evicted);
  currentRuns.push(run);
  currentRuns.sort((a, b) => b.startedAt.localeCompare(a.startedAt));
  drawPage();
  if (run.id === selected && previous?.status !== run.status) loadSelected();
});

stream.addEventListener('jobs', event => {
  currentJobs = JSON.parse(event.data).map(received);
  drawPage();
});
stream.addEventListener('job', event => {
  const job = received(JSON.parse(event.data));
  currentJobs = [job, ...currentJobs.filter(item => item.id !== job.id)]
    .sort((a, b) => (b.startedAt ?? '').localeCompare(a.startedAt ?? ''));
  drawPage();
});

stream.addEventListener('machine', event => {
  machine = received(JSON.parse(event.data));
  drawPage();
});

refresh();
