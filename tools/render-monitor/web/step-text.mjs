// The steps of a render: always the same ones, from the first moment to the last.
const STEPS = [['trace', '광선 추적'], ['refine', '정밀 계산'], ['compose', '합성']];
/** Lighting belongs to the compose step: it takes a moment and comes again for every frame. */
const stepOf = { trace: 'trace', refine: 'refine', light: 'compose', compose: 'compose' };

/** A sweep passes the phases once per batch or frame; the steps show the pass it is in. */
export function stepsFor(run) {
  if (run.timing && run.status === 'running') return [];  // it reports none until it ends
  const phases = (run.stages ?? []).flatMap(stage => stage.phases ?? []).filter(phase => phase.group in stepOf);
  // What the renderer reports is newer than what the log shows.
  const last = run.phase ? {
    group: run.phase.name, status: run.status, progress: { percent: run.phase.total ? 100 * run.phase.done / run.phase.total : 0 },
  } : phases.at(-1);
  const at = STEPS.findIndex(([group]) => group === stepOf[last?.group]);
  const running = run.status === 'running';
  const completed = run.status === 'completed';
  const refined = run.refined || run.conditions?.adaptive || phases.some(phase => phase.group === 'refine');

  const status = (group, index) => {
    if (group === 'refine' && !refined && (!running || at > index || run.conditions?.adaptive === false)) return 'skipped';
    if (completed || index < at) return 'completed';
    if (index === at) return running ? 'running' : last.status === 'completed' ? 'completed' : 'failed';
    return running ? 'pending' : 'skipped';
  };
  const steps = STEPS.map(([group, label], index) => {
    const step = { label, status: status(group, index) };
    if (index === at && last.group === group && ['running', 'failed'].includes(step.status)) step.progress = last.progress;
    return step;
  });

  const files = run.artifacts ?? [];
  const checked = files.length > 0 && files.every(file => file.status === 'verified');
  const failedEarlier = !running && !completed && (at < 0 || steps.some(step => step.status === 'failed'));
  return [
    { label: '준비', status: at >= 0 || completed ? 'completed' : running ? 'running' : 'failed' },
    ...steps,
    { label: '결과 확인', status: running ? 'pending' : checked ? 'completed' : failedEarlier || !files.length ? 'skipped' : 'failed' },
  ];
}
