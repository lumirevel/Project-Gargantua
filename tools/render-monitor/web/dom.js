// Small helpers for the parts of the page that keep their nodes between updates.

export function node(tag, className, text) {
  const made = document.createElement(tag);
  if (className) made.className = className;
  if (text != null) made.textContent = text;
  return made;
}

export function set(target, text) {
  if (target.textContent !== text) target.textContent = text;
}

/** Address of a run's newest frame or its video; null when there is none. */
export const mediaUrl = (run, kind) => (run?.media?.[kind] ? `/api/runs/${run.id}/media/${kind}?v=${run.media[kind]}` : null);

/** A video that plays again and again: a sweep can be shorter than a second. */
export function player(run) {
  const video = node('video');
  Object.assign(video, { controls: true, loop: true, muted: true, playsInline: true, preload: 'none', src: mediaUrl(run, 'video') });
  const poster = mediaUrl(run, 'frame');
  if (poster) video.poster = poster;
  video.setAttribute('aria-label', `${run.name} 영상`);
  return video;
}

/** Labelled values, one line each; a line too long for its place is cut and has a tooltip. */
export function conditionList(rows) {
  const list = node('dl', 'card-conditions');
  list.setAttribute('aria-label', '렌더 조건');
  for (const [label, value] of rows) {
    const text = node('dd', '', value);
    text.title = value;
    const row = node('div');
    row.append(node('dt', '', label), text);
    list.append(row);
  }
  return list;
}

/** Shows one panel per item, in order. A panel stays the same node while its item stays. */
export function syncPanels(container, panels, items, make) {
  for (const [id, panel] of panels) {
    if (!items.some(item => item.id === id)) {
      panel.root.remove();
      panels.delete(id);
    }
  }
  items.forEach((item, index) => {
    let panel = panels.get(item.id);
    if (!panel) panels.set(item.id, panel = make(item));
    const place = container.children[index];
    if (place !== panel.root) container.insertBefore(panel.root, place ?? null);
    panel.update(item);
  });
}
