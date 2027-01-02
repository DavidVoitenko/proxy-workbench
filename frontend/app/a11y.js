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

  function setupThemeToggleState() {
    const btn = $('theme-toggle');
    if (!btn) return;
    const sync = () => {
      const isDark = document.documentElement.dataset.theme === 'dark';
      btn.setAttribute('aria-pressed', String(isDark));
    };
    sync();
    new MutationObserver(sync).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme'],
    });
  }

  // The word of the button says what a press does. "Pressed" on top of it would turn "Disconnect" around.
  // The state and the note are live: they are announced when they change. As a description of the button that has the
  // focus they would be read a second and a third time, so the description changes only while the focus is elsewhere.
  function setupConnectButtonState() {
    const hero = $('ob-hero');
    const btn = $('ob-connect');
    if (!hero || !btn) return;
    const about = document.createElement('span');
    about.id = 'ob-connect-about';
    about.hidden = true;
    btn.after(about);
    btn.setAttribute('aria-describedby', about.id);
    const words = () => ['ob-state', 'ob-note'].map(id => ($(id)?.textContent || '').trim()).filter(Boolean).join(' ');
    let old = '';
    const sync = () => {
      if (document.activeElement === btn) return;
      const text = words();
      if (text === old) return;
      old = '';
      if (about.textContent !== text) about.textContent = text;
    };
    sync();
    new MutationObserver(sync).observe(hero, { childList: true, characterData: true, subtree: true });
    // A press begins something new, and the focus often goes back to the button before the answer. Until the state
    // changes its old words would be wrong. They come back after a moment if nothing has begun.
    let moment;
    const back = () => { old = ''; sync(); };
    document.addEventListener('click', () => {
      old = words();
      about.textContent = '';
      clearTimeout(moment);
      moment = setTimeout(back, 1500);
    }, true);
    btn.addEventListener('blur', () => setTimeout(back));
  }

  // The state is a heading. Inside of a heading VoiceOver reads the text that a live region had before: "Not connected" at
  // the moment of the connection. So a place of its own says the new state, and is empty again afterwards.
  function setupStateAnnouncer() {
    const state = $('ob-state');
    const said = $('ob-state-said');
    if (!state || !said) return;
    let text = state.textContent.trim();
    let later;
    new MutationObserver(() => {
      const now = state.textContent.trim();
      if (now === text) return;
      text = now;
      if ($('ob-hero')?.dataset.phase === 'loading') return;
      said.textContent = now;
      clearTimeout(later);
      later = setTimeout(() => { said.textContent = ''; }, 10000);
    }).observe(state, { childList: true, characterData: true, subtree: true });
  }

  // After a break the button with the focus is gone, and the next Tab would begin at the top of the page.
  // The place of the person is then at the way out of it, and that button also says what has happened.
  function setupConnectFocusKeeper() {
    const hero = $('ob-hero');
    const btn = $('ob-connect');
    if (!hero || !btn) return;
    $('ob-again')?.setAttribute('aria-describedby', 'ob-note');
    // During trouble the button stays in its place, transparent and inert.
    const seen = node => Boolean(node) && !node.closest('[hidden], [inert]') && (typeof node.checkVisibility !== 'function' || node.checkVisibility());
    let had = false;
    document.addEventListener('focusin', event => { had = event.target === btn; });
    btn.addEventListener('blur', () => { if (seen(btn)) had = false; });
    new MutationObserver(() => {
      // The browser takes the focus from a hidden button only with the next picture, so it may still have it here.
      if (!had || seen(btn) || ![btn, document.body].includes(document.activeElement)) return;
      const next = ['ob-again', 'ob-open-anyway', 'ob-cancel'].map($).find(seen);
      if (!next) return;
      had = false;
      const note = $('ob-note');
      if (next.getAttribute('aria-describedby') === 'ob-note' && note?.getAttribute('aria-live') === 'polite') {
        note.setAttribute('aria-live', 'off'); // the button says it now, and once is enough
        setTimeout(() => note.setAttribute('aria-live', 'polite'), 1000);
      }
      next.focus({ preventScroll: true });
    }).observe(hero, { attributes: true, attributeFilter: ['hidden', 'inert', 'data-phase', 'class'], subtree: true });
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
  setupThemeToggleState();
  setupConnectButtonState();
  setupStateAnnouncer();
  setupConnectFocusKeeper();
  setupDialogFocusReturn();
})();
