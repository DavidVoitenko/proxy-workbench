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
  // The state and the note are live: they are announced when they change. As a description of the button that has the
  // focus they would be read a second and a third time, so the new words come only while the focus is elsewhere. The old
  // ones go at once: "Connected" on a button that is read again after a break would be wrong, and nothing is silent.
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
      const text = words();
      if (document.activeElement === btn && document.hasFocus()) {
        if (about.textContent && about.textContent !== text) about.textContent = '';
        return;
      }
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

  // Chrome spends the first Escape in a search field on its text and says nothing. In a window Escape closes the window.
  function setupEscapeFromSearch() {
    document.addEventListener('keydown', event => {
      const field = event.target, dialog = field?.closest?.('dialog[open]');
      if (event.key !== 'Escape' || event.isComposing || !dialog || !field.matches('input[type="search"]') || !field.value) return;
      event.preventDefault();
      if (dialog.dispatchEvent(new Event('cancel', {cancelable: true}))) dialog.close();
    });
  }

  const seen = node => Boolean(node) && !node.closest('[hidden], [inert]') && (typeof node.checkVisibility !== 'function' || node.checkVisibility());

  // The state and the note are said together from a place of their own, which is empty again afterwards. Three habits of
  // VoiceOver make this necessary. Inside of a heading it reads the text that was there before: "Not connected" at the
  // moment of the connection. Of two places that change together it reads one. And it drops a sentence when the focus
  // moves at the same time, so this waits until the page and the focus have come to rest.
  function setupAnnouncer() {
    const said = $('ob-said');
    const sources = ['ob-state', 'ob-note'].map($).filter(Boolean);
    if (!said) return;
    const waiting = new Map();
    let timer;
    let later;
    let again;
    let arrived = 0;
    const speak = () => {
      // A control that got the focus after the change is described by the new text, and once is enough.
      const described = (document.activeElement?.getAttribute('aria-describedby') || '').split(' ');
      const words = sources.filter(source => waiting.has(source) && seen(source)
        && !(described.includes(source.id) && arrived >= waiting.get(source) - 50)).map(source => source.textContent.trim());
      waiting.clear();
      if (!words.length) return;
      const next = words.map(text => /\p{P}$/u.test(text) ? text : text + '.').join(' ');
      clearTimeout(later);
      clearTimeout(again);
      if (said.textContent === next) {
        said.textContent = '';
        again = setTimeout(() => {
          said.textContent = next;
          later = setTimeout(() => { said.textContent = ''; }, 10000);
        }, 50);
        return;
      }
      said.textContent = next;
      later = setTimeout(() => { said.textContent = ''; }, 10000);
    };
    const soon = () => { clearTimeout(timer); clearTimeout(again); timer = setTimeout(speak, 700); };
    document.addEventListener('focusin', () => {
      arrived = performance.now();
      if (waiting.size) soon();
    });
    for (const source of sources) {
      let text = source.textContent.trim();
      new MutationObserver(() => {
        const now = source.textContent.trim();
        if (now === text) return;
        text = now;
        waiting.delete(source);
        if (!now || $('ob-hero')?.dataset.phase === 'loading') return;
        waiting.set(source, performance.now());
        soon();
      }).observe(source, { childList: true, characterData: true, subtree: true });
    }
  }

  // After a break the button with the focus is gone, and the next Tab would begin at the top of the page.
  // The place of the person is then at the way out of it, and that button also says what has happened.
  function setupConnectFocusKeeper() {
    const hero = $('ob-hero');
    const btn = $('ob-connect');
    if (!hero || !btn) return;
    $('ob-again')?.setAttribute('aria-describedby', 'ob-note');
    let had = false;
    document.addEventListener('focusin', event => { had = event.target === btn; });
    // With another window in front the button is still the place of the person here, although it gets a blur.
    btn.addEventListener('blur', () => { if (seen(btn) && document.activeElement !== btn) had = false; });
    new MutationObserver(() => {
      // During trouble the button stays in its place, transparent and inert.
      // The browser takes the focus from a hidden button only with the next picture, so it may still have it here.
      if (!had || seen(btn) || ![btn, document.body].includes(document.activeElement)) return;
      const next = ['ob-again', 'ob-open-anyway', 'ob-cancel'].map($).find(seen);
      if (!next) return;
      had = false;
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
  setupConnectButtonState();
  setupEscapeFromSearch();
  setupAnnouncer();
  setupConnectFocusKeeper();
  setupDialogFocusReturn();
})();
