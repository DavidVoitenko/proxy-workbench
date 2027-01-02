// Accessibility helpers: skip link, ARIA state sync and modal focus return.
(() => {
  'use strict';

  function visibleHeading() {
    const firstRun = $('first-run');
    if (firstRun && !firstRun.hidden) {
      return firstRun.querySelector('h1');
    }
    const activePage = document.querySelector('.page.active');
    if (activePage) {
      return activePage.querySelector('h1');
    }
    return $('main-content') || document.querySelector('main');
  }

  function setupSkipLink() {
    const skip = $('skip-to-main');
    if (!skip) return;
    skip.addEventListener('click', event => {
      const target = visibleHeading();
      if (!target) return;
      event.preventDefault();
      if (target.tabIndex < 0 || !target.hasAttribute('tabindex')) {
        target.tabIndex = -1;
      }
      target.focus({ preventScroll: false });
    });
  }

  // The names of these buttons say what a press does: "Disconnect", "Light theme". A pressed state on top of that says
  // the opposite to a reader: "Disconnect, pressed". So they have no aria-pressed.
  function setupConnectButtonState() {
    // Keep the button description attached even before unblock.js finishes loading.
    $('ob-connect')?.setAttribute('aria-describedby', 'ob-state ob-note');
  }

  function setupDialogFocusReturn() {
    if (typeof HTMLDialogElement === 'undefined') return;
    const openers = new WeakMap();
    const originalShowModal = HTMLDialogElement.prototype.showModal;
    if (typeof originalShowModal === 'function' && !originalShowModal._pwA11yWrapped) {
      const wrapped = function showModalWithFocusReturn() {
        const active = document.activeElement;
        if (active instanceof HTMLElement && active !== document.body && active !== document.documentElement) {
          openers.set(this, active);
        }
        return originalShowModal.apply(this, arguments);
      };
      wrapped._pwA11yWrapped = true;
      HTMLDialogElement.prototype.showModal = wrapped;
    }

    document.addEventListener('close', event => {
      const dialog = event.target;
      if (!(dialog instanceof HTMLDialogElement)) return;
      const opener = openers.get(dialog);
      openers.delete(dialog);
      if (!opener) return;
      // Restore only when the dialog itself did not move focus back to a valid control.
      queueMicrotask(() => {
        const current = document.activeElement;
        if (current && current !== document.body && current !== document.documentElement) return;
        if (opener.isConnected && !opener.closest('[hidden]') && typeof opener.focus === 'function') {
          if (typeof opener.checkVisibility !== 'function' || opener.checkVisibility()) {
            opener.focus({ preventScroll: true });
          }
        }
      });
    }, true);
  }

  setupSkipLink();
  setupConnectButtonState();
  setupDialogFocusReturn();
})();
