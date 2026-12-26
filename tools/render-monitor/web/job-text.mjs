// Wording and geometry of the job panels, apart from the page so tests can reach them.

const PHASES = { trace: '광선 계산', refine: '정밀 계산', compose: '합성·저장' };
const RUN_ID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

/** A job gets a panel when the caller named it or when it makes several frames. */
export function isShown(job) {
  return !RUN_ID.test(job.id) || job.frames.total > 1;
}

export function formatDuration(ms) {
  const seconds = Math.round(ms / 1000);
  if (seconds < 60) return `${seconds}초`;
  const minutes = Math.round(seconds / 60);
  if (seconds < 3600 && minutes < 60) {
    const rest = seconds % 60;
    return seconds < 600 && rest ? `${Math.floor(seconds / 60)}분 ${rest}초` : `${minutes}분`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours >= 24) {
    const allHours = Math.round(minutes / 60);
    return allHours % 24 ? `${Math.floor(allHours / 24)}일 ${allHours % 24}시간` : `${allHours / 24}일`;
  }
  return minutes % 60 ? `${hours}시간 ${minutes % 60}분` : `${hours}시간`;
}

export function formatFrameTime(ms) {
  if (ms < 1000) return `${ms}ms`;
  return ms < 100_000 ? `${(ms / 1000).toFixed(1)}초` : formatDuration(ms);
}

/** Axis labels: the same units, without a trailing .0 on whole seconds. */
/** The time a finished run took and, for several frames, how many it made; `job` is the job it belongs to. */
export function runFacts(run, job) {
  const facts = [];
  if (run.status !== 'running' && run.finishedAt) facts.push(formatDuration(Date.parse(run.finishedAt) - Date.parse(run.startedAt)));
  if (run.timing && facts.length) facts.push('속도 측정');
  if (!job || !isShown(job)) return facts;
  const frames = job.runs.find(item => item.id === run.id)?.frames;
  if (frames) facts.push(`${frames.done} / ${frames.total} 프레임`);
  if (job.runs.length > 1) {
    const { done, total } = job.frames;
    facts.push(`${job.name} 전체 ${total === null ? `${done}장` : `${done} / ${total}`}`);
  }
  if (job.frameMs !== null) facts.push(`프레임당 ${formatFrameTime(job.frameMs)}`);
  return facts;
}

export function formatTick(ms) {
  return formatFrameTime(ms).replace('.0초', '초');
}

export function formatBytes(bytes) {
  return bytes < 1e9 ? `${Math.round(bytes / 1e6)}MB` : `${(bytes / 1e9).toFixed(1)}GB`;
}

export function frameRange({ first, last }) {
  return first === last ? `프레임 ${first}` : `프레임 ${first}–${last}`;
}

export function formatPercent(fraction) {
  // 299 of 300 must not read as finished.
  return `${(Math.floor(fraction * 1000) / 10).toFixed(1)}%`;
}

/** What the running batch is doing, in words, and how far its phase is. */
export function describeCurrent(job) {
  const { current, status } = job;
  if (status === 'idle') {
    const failed = job.last?.status === 'failed';
    return failed ? { text: '마지막 실행이 실패했습니다. 다음 실행을 기다립니다.', fraction: null, tone: 'failed' }
      : { text: '다음 실행을 기다립니다.', fraction: null };
  }
  if (status !== 'running' || !current) return null;
  if (current.stale) return { text: '수집기 연결이 끊겨 마지막 상태를 표시합니다.', fraction: null, tone: 'warning' };
  if (!current.batch) return { text: '렌더러의 진행 정보를 기다립니다.', fraction: null };
  const { phase } = current;
  if (!phase) return { text: `${frameRange(current.batch)} · 준비`, fraction: 0 };
  const within = phase.total ? phase.done / phase.total : 1;
  return {
    text: `${frameRange(current.batch)} · ${PHASES[phase.name]} ${formatPercent(within)}`,
    fraction: current.batchFraction ?? within,
  };
}

/** Rounded axis limits that hold every value, with the ticks between them. */
export function timeAxis(values) {
  const low = Math.min(...values);
  const high = Math.max(...values);
  // At least 10 % of the value, so ordinary jitter does not look like a cliff.
  const reach = Math.max(high - low, high * 0.1, 1);
  const rough = reach / 2;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].find(factor => factor * power >= rough) * power;
  const start = Math.max(Math.floor((low - (reach - (high - low)) / 2) / step) * step, 0);
  const ticks = [start];
  while (ticks.at(-1) < high) ticks.push(ticks.at(-1) + step);
  return ticks;
}
