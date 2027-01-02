// In-app "What is new" page: shows up to twelve highlights from /whats-new.json with a "Show" button
// that jumps straight to each place without turning anything on. Never opens by itself.
const whatsNew = (() => {
  const dialog = $('wn-dialog');
  if (!dialog) return {open() {}, hasDot: () => false};
  const STORE_KEY = 'proxy-workbench-whats-new-v1';
  const PENDING = 'pending:' + PRODUCT_VERSION;
  const SEEN = 'seen:' + PRODUCT_VERSION;
  const MAX_ITEMS = 12;
  const listEl = $('wn-list'), emptyEl = $('wn-empty'), titleEl = $('wn-title'), allEl = $('wn-all');
  const TONES = new Set(['green', 'amber', 'blue', 'violet', 'rose']);
  let catalog = null, catalogFailed = false, loading = null, opener = null, restoreFocus = true;

  function readMark() {
    try { return localStorage.getItem(STORE_KEY) || ''; } catch { return ''; }
  }
  function writeMark(value) {
    try { localStorage.setItem(STORE_KEY, value); } catch { /* Storage may be blocked. */ }
  }
  function hasDot() {
    return readMark() === PENDING;
  }
  function syncDot() {
    const show = hasDot();
    for (const id of ['sidebar-about', 'gh-whats-new', 'shell-row-about']) {
      const node = $(id);
      if (!node) continue;
      node.classList.toggle('wn-has-dot', show);
      if (show) node.dataset.wnDot = 'true';
      else delete node.dataset.wnDot;
    }
  }
  function markPending() {
    if (readMark() !== SEEN) writeMark(PENDING);
    syncDot();
  }
  function markSeen() {
    writeMark(SEEN);
    syncDot();
  }

  function validItem(item) {
    return Boolean(item && typeof item === 'object' && typeof item.id === 'string' &&
      item.open && typeof item.open === 'object' && typeof item.open.tab === 'string');
  }
  async function loadCatalog() {
    if (catalog) return catalog;
    if (loading) return loading;
    loading = fetch('/whats-new.json', {cache: 'no-cache'})
      .then(reply => {
        if (!reply.ok) throw new Error('HTTP ' + reply.status);
        return reply.json();
      })
      .then(data => {
        if (!data || typeof data !== 'object' || !Array.isArray(data.items)) {
          throw new Error('Invalid catalog');
        }
        catalog = {
          version: typeof data.version === 'string' && data.version ? data.version : PRODUCT_VERSION,
          items: data.items.filter(validItem).slice(0, MAX_ITEMS),
        };
        loading = null;
        return catalog;
      })
      .catch(() => {
        loading = null;
        return null;
      });
    return loading;
  }

  function tabAvailable(tab) {
    return Boolean(document.querySelector(`.nav[data-tab="${tab}"]:not([data-unavailable])`));
  }
  function canShow(item) {
    if (!tabAvailable(item.open.tab)) return false;
    if (typeof item.needs !== 'string' || !item.needs.trim()) return true;
    const parts = item.needs.trim().split(/[\s,|]+/).filter(Boolean);
    return parts.every(need => {
      if (need === 'unblock') return tabAvailable('unblock');
      if (need === 'spare') return Boolean($('self-fallback-box'));
      if (typeof toolFacts === 'object' && toolFacts && need in toolFacts) return toolFacts[need] === true;
      return false;
    });
  }

  function focusAndScroll(target) {
    if (!target) return;
    if (!target.matches('summary, button, input, select, textarea, a[href], [tabindex]')) target.tabIndex = -1;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: 'center', behavior: 'instant'});
  }
  function waitForFocus(focusId, until, panelOnly) {
    const check = () => {
      const target = $(focusId);
      const panel = $('ob-panel');
      if (target && (!panelOnly || (panel?.open && panel.contains(target))) && target.checkVisibility?.()) {
        if (target.matches('details')) {
          target.open = true;
          focusAndScroll(target.querySelector(':scope > summary') || target);
        } else {
          focusAndScroll(target);
        }
        return;
      }
      if (performance.now() < until) setTimeout(check, 80);
    };
    check();
  }
  function openPlace(item) {
    const tab = item.open.tab;
    const place = typeof item.open.place === 'string' ? item.open.place : '';
    const focusId = typeof item.open.focus === 'string' ? item.open.focus : '';
    if (!tabAvailable(tab)) return;
    restoreFocus = false;
    opener = null;
    dialog.close();
    if (place.startsWith('ob=')) {
      const section = $('ob-' + place.slice(3));
      const target = section ? (section.querySelector(':scope > summary') || section) : $('page-' + tab);
      if (target) {
        document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab, target, borrow: true}, cancelable: true}));
      }
      if (currentTab !== tab) showTab(tab);
      if (focusId) waitForFocus(focusId, performance.now() + 2500, tab === 'unblock');
      return;
    }
    const target = (place && $(place)) || $('page-' + tab);
    if (!target) return;
    document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab, target, borrow: true}, cancelable: true}));
    if (currentTab !== tab) showTab(tab);
    if (typeof revealToolTarget === 'function') revealToolTarget(target);
    if (focusId) {
      waitForFocus(focusId, performance.now() + 2000, false);
      document.addEventListener('pwb:self-update', () => waitForFocus(focusId, performance.now() + 300, false), {once: true});
    } else {
      focusAndScroll(target);
    }
  }

  function render() {
    const version = catalog?.version || PRODUCT_VERSION;
    titleEl.textContent = t('whatsNew.title', {version});
    if (allEl && typeof releasePage === 'function') allEl.href = releasePage(version);
    const items = (catalog?.items || []).filter(canShow);
    emptyEl.hidden = (!catalog && !catalogFailed) || items.length > 0;
    listEl.replaceChildren(...items.map(item => {
      const row = document.createElement('li');
      row.className = 'wn-card';
      row.dataset.wnItem = item.id;
      const iconBox = document.createElement('span');
      const tone = TONES.has(item.tone) && item.tone !== 'green' ? ' gh-' + item.tone : '';
      iconBox.className = 'gh-tile wn-icon' + tone;
      iconBox.setAttribute('aria-hidden', 'true');
      if (typeof pwIcon === 'function') iconBox.innerHTML = pwIcon(item.icon || 'sparkles', 24);
      const body = document.createElement('div');
      body.className = 'wn-body';
      const title = t(`whatsNew.${item.id}.title`);
      const heading = document.createElement('b');
      heading.textContent = title;
      const text = document.createElement('p');
      text.textContent = t(`whatsNew.${item.id}.text`);
      body.append(heading, text);
      const show = document.createElement('button');
      show.type = 'button';
      show.className = 'gh-quiet wn-show';
      show.textContent = t('whatsNew.show');
      show.setAttribute('aria-label', t('whatsNew.show') + ': ' + title);
      show.onclick = () => openPlace(item);
      row.append(iconBox, body, show);
      return row;
    }));
  }

  async function open() {
    const about = $('gh-about');
    if (about?.open) about.close();
    const sheet = $('shell-menu');
    if (sheet?.open) sheet.close();
    if (!dialog.open) {
      const active = document.activeElement;
      opener = active && active !== document.body && !dialog.contains(active) ? active : null;
      restoreFocus = true;
      dialog.showModal();
    }
    markSeen();
    catalogFailed = false;
    render();
    titleEl.focus({preventScroll: true});
    const loaded = await loadCatalog();
    if (loaded) {
      catalog = loaded;
      catalogFailed = false;
    } else {
      catalogFailed = true;
    }
    if (dialog.open) render();
    if (loaded?.items.some(item => item.needs) && typeof askToolFacts === 'function') {
      askToolFacts().then(() => { if (dialog.open) render(); }).catch(() => {});
    }
  }

  $('wn-close').onclick = () => dialog.close();
  $('wn-tell').onclick = () => {
    restoreFocus = false;
    opener = null;
    dialog.close();
    aboutProject.open('share');
  };
  $('gh-whats-new')?.addEventListener('click', () => open());
  $('shell-gear')?.addEventListener('click', () => setTimeout(syncDot, 0));
  dialog.addEventListener('click', event => {
    const r = dialog.getBoundingClientRect();
    if (event.target === dialog && (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom)) dialog.close();
  });
  dialog.addEventListener('keydown', event => {
    if (event.key !== 'Tab') return;
    const controls = [...dialog.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])')]
      .filter(node => node.checkVisibility?.());
    if (!controls.length) return;
    const first = controls[0], last = controls.at(-1);
    if (event.shiftKey && (document.activeElement === first || document.activeElement === titleEl || !controls.includes(document.activeElement))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  dialog.addEventListener('close', () => {
    if (!restoreFocus) {
      restoreFocus = true;
      opener = null;
      return;
    }
    const target = opener?.isConnected && opener.checkVisibility?.() ? opener : $('sidebar-about');
    opener = null;
    if (target?.isConnected && target.checkVisibility?.()) target.focus({preventScroll: true});
  });
  document.addEventListener('pwb:updated', markPending);
  document.addEventListener('pwb:language', () => {
    syncDot();
    if (dialog.open) render();
  });
  syncDot();
  return {open, hasDot};
})();
