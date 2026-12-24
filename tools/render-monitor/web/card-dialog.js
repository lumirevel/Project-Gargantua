// A dialog that a card turns into: it flips and grows out of the card, and back into it.

const FLIP = { duration: 380, easing: 'cubic-bezier(.2, .75, .25, 1)' };

function fromCard(dialog, card) {
  const [from, to] = [card.getBoundingClientRect(), dialog.getBoundingClientRect()];
  const x = from.left + from.width / 2 - (to.left + to.width / 2);
  const y = from.top + from.height / 2 - (to.top + to.height / 2);
  return {
    transform: `translate(${x}px, ${y}px) perspective(1800px) rotateY(-85deg) scale(${from.width / to.width}, ${from.height / to.height})`,
    opacity: 0.25,
  };
}

const settled = { transform: 'translate(0, 0) perspective(1800px) rotateY(0deg) scale(1, 1)', opacity: 1 };

/** `cardOf()` finds the card again when the dialog closes: it may have moved or gone. */
export class CardDialog {
  constructor(dialog, { cardOf, onClose }) {
    this.dialog = dialog;
    this.cardOf = cardOf;
    this.closing = false;
    dialog.addEventListener('cancel', event => {
      event.preventDefault();
      this.close();
    });
    dialog.addEventListener('click', event => { if (event.target === dialog) this.close(); });
    dialog.addEventListener('close', () => {
      const card = cardOf();
      onClose();
      card?.querySelector('[data-open-run]')?.focus({ preventScroll: true });
    });
  }

  get open() {
    return this.dialog.open && !this.closing;
  }

  show() {
    if (this.dialog.open) return;
    this.dialog.showModal();
    this.dialog.scrollTop = 0;
    this.flip(false);
  }

  async close() {
    if (!this.open) return;
    this.closing = true;
    await this.flip(true);
    this.closing = false;
    this.dialog.close();
  }

  async flip(back) {
    const card = this.cardOf();
    if (!card || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const frames = [fromCard(this.dialog, card), settled];
    // A hidden page does not run animations; closing must not wait for one.
    const animation = this.dialog.animate(back ? frames.reverse() : frames, FLIP);
    await Promise.race([animation.finished.catch(() => {}), new Promise(done => setTimeout(done, FLIP.duration + 100))]);
    if (back) animation.cancel();
  }
}
