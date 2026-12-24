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
