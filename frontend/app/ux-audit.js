// UX audit helpers: localize backend bootstrap notice and hide redundant empty-search hint.
(() => {
  'use strict';

  const ENGLISH_BOOTSTRAP_PREFIX = 'There is no administrator key yet.';

  function syncBootstrapNotice() {
    const note = $('keys-bootstrap-note');
    if (!note) return;
    const text = (note.textContent || '').trim();
    if (text.startsWith(ENGLISH_BOOTSTRAP_PREFIX)) {
      note.dataset.uxauditBootstrap = '1';
    }
    if (note.dataset.uxauditBootstrap !== '1') return;
    if (lang === 'en') {
      const enText = t('uxaudit.keysBootstrapNotice');
      if (note.textContent !== enText) note.textContent = enText;
      return;
    }
    const translated = t('uxaudit.keysBootstrapNotice');
    if (note.textContent !== translated) note.textContent = translated;
  }

  function setupBootstrapNoticeTranslation() {
    const note = $('keys-bootstrap-note');
    if (!note) return;
    let busy = false;
    const run = () => {
      if (busy) return;
      busy = true;
      try { syncBootstrapNotice(); } finally { busy = false; }
    };
    run();
    new MutationObserver(run).observe(note, { childList: true, characterData: true, subtree: true });
    document.addEventListener('pwb:language', run);
  }

  function syncCountryEmptyNotice() {
    const list = $('ob-country-lists');
    const search = $('ob-country-find');
    const hint = $('ob-country-hint');
    if (!list || !search) return;
    const hasQuery = search.value.trim().length > 0;
    const hasHint = Boolean(hint && hint.textContent.trim().length > 0);
    const emptyText = t('workspace.unblock.countries.none');
    for (const p of list.querySelectorAll('p.hint')) {
      const matches = p.textContent.trim() === emptyText;
      if (matches || p.dataset.uxauditHiddenEmpty === '1') {
        const shouldHide = !hasQuery && hasHint;
        p.hidden = shouldHide;
        if (shouldHide) p.dataset.uxauditHiddenEmpty = '1';
        else delete p.dataset.uxauditHiddenEmpty;
      }
    }
  }

  function setupCountryEmptyNotice() {
    const list = $('ob-country-lists');
    const search = $('ob-country-find');
    const hint = $('ob-country-hint');
    if (!list || !search) return;
    let busy = false;
    const run = () => {
      if (busy) return;
      busy = true;
      try { syncCountryEmptyNotice(); } finally { busy = false; }
    };
    run();
    new MutationObserver(run).observe(list, { childList: true, subtree: true });
    if (hint) {
      new MutationObserver(run).observe(hint, { childList: true, characterData: true, subtree: true });
    }
    search.addEventListener('input', run);
    document.addEventListener('pwb:language', run);
  }

  setupBootstrapNoticeTranslation();
  setupCountryEmptyNotice();
})();
