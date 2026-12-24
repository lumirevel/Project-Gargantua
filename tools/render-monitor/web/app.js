import { conditionGroups, conditionSummary } from './condition-text.mjs';
import { drawJobs } from './jobs.js';
import { formatLogLine } from './log-text.mjs';

const view = id => document.getElementById(id);
const statuses = { running: '실행 중', completed: '완료', failed: '실패', skipped: '건너뜀', pending: '대기' };
const phaseLabels = { trace: '광선 추적', light: '조명 전처리', compose: '합성' };
const artifactStatuses = {
  pending: '확인 대기', verified: '확인됨', missing: '파일 없음', unchanged: '기존 파일 그대로',
  empty: '빈 파일', unreadable: '확인 실패', 'not a regular file': '일반 파일 아님',
};
const formatter = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'short', timeStyle: 'medium' });
let selected = null;
let previousList = '';
let displayedRun = null;
let currentRuns = [];
let currentJobs = [];
let manuallySelected = false;
let kindFilter = 'all';
let logView = 'raw';
const imageDialog = view('image-dialog');
const renderedCards = new Map();

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function statusBadge(node, status, label = statuses[status]) {
  node.classList.add('badge');
  node.dataset.status = status;
  node.textContent = label;
  return node;
}

function stepsFor(run) {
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

function drawSteps(steps, { showRange = false } = {}) {
  return steps.map(step => {
    const row = element('li', '');
    row.className = 'step-row';
    row.dataset.status = step.status;
    const label = element('span', step.label);
    label.className = 'step-label';
    const percent = step.progress?.percent;
    const firstPercent = step.progress?.firstPercent;
    const range = Number.isFinite(firstPercent) && firstPercent !== percent
      ? `${firstPercent.toFixed(1)}% → ${percent.toFixed(1)}%` : null;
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
      ? range : Number.isFinite(percent) ? `${percent.toFixed(1)}%` : statuses[step.status]);
    value.className = 'step-status';
    row.append(label, meter, value);
    return row;
  });
}

function previewUrl(id) {
  return `/api/runs/${id}/preview`;
}

function thumbnailFor(run) {
  const button = element('button', '');
  button.type = 'button';
  button.className = 'card-thumbnail';
  button.dataset.thumbnail = run.id;
  button.setAttribute('aria-label', `${run.name} 결과 이미지 크게 보기`);
  button.setAttribute('aria-haspopup', 'dialog');
  const image = element('img', '');
  image.alt = '';
  image.width = run.preview.width;
  image.height = run.preview.height;
  image.loading = 'lazy';
  image.decoding = 'async';
  image.src = previewUrl(run.id);
  const zoom = element('span', '⤢');
  zoom.setAttribute('aria-hidden', 'true');
  button.append(image, zoom);
  button.addEventListener('click', () => {
    imageDialog.dataset.run = run.id;
    view('image-title').textContent = run.name;
    view('image-size').textContent = `${run.preview.width} × ${run.preview.height} · PNG`;
    view('large-preview').src = previewUrl(run.id);
    imageDialog.showModal();
  });
  return button;
}

imageDialog.addEventListener('close', () => {
  view('large-preview').removeAttribute('src');
  view('runs').querySelector(`[data-thumbnail="${imageDialog.dataset.run}"]`)?.focus({ preventScroll: true });
});

function drawList({ followNewest = false } = {}) {
  const visibleRuns = kindFilter === 'all' ? currentRuns : currentRuns.filter(run => run.kind === kindFilter);
  if (followNewest || !visibleRuns.some(run => run.id === selected)) selected = visibleRuns[0]?.id ?? null;
  if (displayedRun?.id !== selected) view('detail').hidden = true;
  const cards = visibleRuns.map(run => {
    const steps = stepsFor(run);
    const key = JSON.stringify([
      run.id, run.name, run.kind, run.status, run.stale, run.startedAt, run.preview, run.conditions, run.id === selected,
      steps.map(step => [step.label, step.status, step.progress?.percent, step.progress?.firstPercent]),
    ]);
    return { run, steps, key };
  });
  const list = JSON.stringify([kindFilter, cards.map(({ key }) => key)]);
  if (list === previousList) return;
  const focusedRun = document.activeElement?.dataset.run;
  const focusedThumbnail = document.activeElement?.dataset.thumbnail;
  const items = cards.map(({ run, steps, key }) => {
    const previous = renderedCards.get(run.id);
    if (previous?.key === key) return previous.item;
    const item = element('li', '');
    const card = element('article', '');
    card.className = 'run-card';
    card.dataset.selected = String(run.id === selected);
    card.dataset.status = run.status;
    card.dataset.kind = run.kind;
    const heading = element('div', '');
    heading.className = 'card-heading';
    const title = element('h3', '');
    title.className = 'card-title';
    const button = element('button', run.name);
    button.type = 'button';
    button.dataset.run = run.id;
    button.setAttribute('aria-pressed', String(run.id === selected));
    button.setAttribute('aria-controls', 'detail');
    button.addEventListener('click', () => {
      selected = run.id;
      manuallySelected = true;
      drawList();
      loadSelected({ reveal: true });
    });
    title.append(button);
    heading.append(title, statusBadge(element('span', ''), run.status));
    const started = element('time', formatter.format(new Date(run.startedAt)));
    started.className = 'card-time';
    started.dateTime = run.startedAt;
    const meta = element('div', '');
    meta.className = 'card-meta';
    meta.append(started);
    const active = steps.findLast(step => step.status === 'running');
    if (run.stale || active) {
      const current = element('p', run.stale ? '수집기 연결 끊김' : `현재 · ${active.label}`);
      current.className = 'card-current';
      meta.append(current);
    }
    card.append(heading, meta);
    const conditions = conditionSummary(run.conditions);
    if (conditions.length) {
      const list = element('ul', '');
      list.className = 'card-conditions';
      list.setAttribute('aria-label', '렌더 조건');
      list.append(...conditions.map(text => element('li', text)));
      card.append(list);
    }
    if (run.status === 'completed' && run.preview) card.append(thumbnailFor(run));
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
  if (focusedRun) view('runs').querySelector(`[data-run="${focusedRun}"]`)?.focus({ preventScroll: true });
  if (focusedThumbnail) {
    view('runs').querySelector(`[data-thumbnail="${focusedThumbnail}"]`)?.focus({ preventScroll: true });
  }
  view('empty').hidden = items.length > 0;
  view('empty-message').textContent = {
    all: '표시할 실행 기록이 없습니다.',
    render: '실제 렌더 기록이 없습니다.',
    mock: '모의 실행 기록이 없습니다.',
  }[kindFilter];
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
  const changed = !displayedRun || displayedRun.id !== run.id || displayedRun.revision !== run.revision;
  const switched = !displayedRun || displayedRun.id !== run.id;
  displayedRun = run;
  view('detail').hidden = false;
  view('stale').hidden = !run.stale;
  const progress = run.status === 'running' && run.progress;
  const eta = progress?.etaSeconds;
  view('eta').hidden = eta == null || run.stale || Date.now() - Date.parse(progress.observedAt) > 5000;
  if (!view('eta').hidden) {
    const seconds = Math.ceil(eta);
    view('eta').textContent = `이 단계 예상 남은 시간 ${Math.floor(seconds / 60)}분 ${seconds % 60}초`;
  }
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
  view('stages').replaceChildren(...drawSteps(stepsFor(run), { showRange: true }));
  view('artifacts').replaceChildren(...run.artifacts.map(file => {
    const li = element('li', file.path);
    const bytes = file.bytes == null ? '' : ` · ${file.bytes.toLocaleString('ko-KR')} B`;
    li.append(element('small', (artifactStatuses[file.status] ?? file.status) + bytes));
    if (file.detail) li.append(element('small', file.detail));
    return li;
  }));
  const preview = run.preview;
  view('preview').hidden = !preview;
  if (preview) {
    const url = previewUrl(run.id);
    const image = view('preview-image');
    if (image.getAttribute('src') !== url) image.src = url;
    view('preview-link').href = url;
    view('preview-size').textContent = `${preview.width} × ${preview.height} · PNG`;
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

async function loadSelected({ reveal = false } = {}) {
  const id = selected;
  if (!id) {
    view('detail').hidden = true;
    displayedRun = null;
    return;
  }
  try {
    const run = await json(`/api/runs/${id}`);
    if (id === selected && (displayedRun?.id !== id || run.revision >= displayedRun.revision)) {
      drawRun(run);
      if (reveal && view('detail').getBoundingClientRect().top >= window.innerHeight - 100) {
        view('detail').scrollIntoView({ block: 'start' });
      }
    }
  } catch {
    if (id === selected) {
      statusBadge(view('connection'), 'failed', '실행 정보 연결 끊김');
      view('eta').hidden = true;
    }
  }
}

const received = job => ({ ...job, receivedAt: Date.now() });

function refreshJobs() {
  drawJobs(currentJobs.map(job => (job.current && Date.now() - job.receivedAt > 5000
    ? { ...job, remainingMs: null, current: { ...job.current, stale: true } } : job)));
}

async function refresh() {
  try {
    if (stream.readyState !== EventSource.OPEN) {
      const [list, jobs] = await Promise.all([json('/api/runs'), json('/api/jobs')]);
      if (stream.readyState !== EventSource.OPEN) {
        currentRuns = list;
        currentJobs = jobs.map(received);
      }
    }
    refreshJobs();
    statusBadge(view('connection'), 'completed', 'API 연결됨');
    currentRuns = currentRuns.map(run => ({
      ...run, stale: run.status === 'running' && Date.now() - run.receivedAt > 5000,
    }));
    drawList();
    await loadSelected();
  } catch {
    refreshJobs();
    statusBadge(view('connection'), 'failed', 'API 연결 끊김');
    view('eta').hidden = true;
  } finally {
    setTimeout(refresh, 1000);
  }
}

for (const button of view('run-filters').querySelectorAll('button')) {
  button.addEventListener('click', () => {
    kindFilter = button.dataset.kindFilter;
    for (const option of view('run-filters').querySelectorAll('button')) {
      option.setAttribute('aria-pressed', String(option === button));
    }
    drawList();
    loadSelected();
  });
}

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
  statusBadge(view('connection'), 'completed', 'API 연결됨');
  drawList({ followNewest: !manuallySelected });
  loadSelected();
});
stream.addEventListener('run', event => {
  const { run, evicted } = JSON.parse(event.data);
  const previous = currentRuns.find(item => item.id === run.id);
  currentRuns = currentRuns.filter(item => item.id !== run.id && item.id !== evicted);
  currentRuns.push(run);
  currentRuns.sort((a, b) => b.startedAt.localeCompare(a.startedAt));
  const priorSelection = selected;
  const newlyVisible = !previous && (kindFilter === 'all' || kindFilter === run.kind);
  drawList({ followNewest: newlyVisible && !manuallySelected });
  if (selected !== priorSelection || (run.id === selected && previous?.status !== run.status)) loadSelected();
});

stream.addEventListener('jobs', event => {
  currentJobs = JSON.parse(event.data).map(received);
  refreshJobs();
});
stream.addEventListener('job', event => {
  const job = received(JSON.parse(event.data));
  currentJobs = [job, ...currentJobs.filter(item => item.id !== job.id)]
    .sort((a, b) => (b.startedAt ?? '').localeCompare(a.startedAt ?? ''));
  refreshJobs();
});

refresh();
