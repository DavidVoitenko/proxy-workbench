// The first launch asks once what the person came for. The answer chooses the page
// that opens at start and can be changed at the bottom of the window.
const START_TAB_KEY = 'proxy-workbench-start-tab-v1';

// The interface without the desktop host has no connection to open, and so no choice to make.
function canUnblock() {
  return Array.from(document.querySelectorAll('.nav')).some(node => node.dataset.tab === 'unblock' && !('unavailable' in node.dataset));
}

function savedStartTab() {
  try {
    const saved = localStorage.getItem(START_TAB_KEY);
    return saved === 'unblock' && canUnblock() || saved === 'scan' ? saved : '';
  } catch { return ''; }
}

function chooseStartTab(name) {
  try { localStorage.setItem(START_TAB_KEY, name); } catch {}
  const field = $('start-tab');
  if (field) field.value = name;
  askFirst(false);
}

// The question lies over the whole page. What is below it must not take the focus either.
function askFirst(open) {
  const question = $('first-run');
  if (!question) return;
  question.hidden = !open;
  for (const node of [$('skip-to-main'), document.querySelector('.sidebar'), ...question.parentElement.children]) {
    if (node && node !== question && !['toast', 'pw-toaster'].includes(node.id)) node.inert = open;
  }
}

// Settings that were saved once belong to somebody who has worked already. The browser cannot
// tell: up to 3.3.3 the page had a new port, and so an empty storage, at every start.
async function hasOwnSettings() {
  try {
    const initial = await api('/api/defaults');
    const value = (from, key) => JSON.stringify(key === 'targets' ? from.targets.map(target => target.url) : from[key]);
    return Object.keys(initial).some(key => value(initial, key) !== value(settings, key));
  } catch { return true; }
}

function setupStartChoice() {
  const field = $('start-tab'), question = $('first-run');
  if (!field || !question) return;
  if (!canUnblock()) {
    $('start-tab-field').hidden = true;
    return;
  }
  field.value = savedStartTab() || 'scan';
  field.addEventListener('change', () => chooseStartTab(field.value));
  question.querySelectorAll('[data-start]').forEach(button => button.addEventListener('click', () => {
    // A built-in source catalog can make quick-start infer an existing workspace.
    // Only persist the explicit choice. Closing without answering must ask again.
    const mode = $('workspace-mode');
    if (mode.getAttribute('aria-pressed') === 'true') mode.click();
    try { localStorage.setItem('proxy-workbench-advanced-v1', 'no'); } catch {}
    chooseStartTab(button.dataset.start);
    showTab(button.dataset.start);
    const title = $('page-' + button.dataset.start)?.querySelector('h1');
    if (title) { title.tabIndex = -1; title.focus({preventScroll: true}); }
  }));
  if (tabFromLocation() === 'unblock') renderTab('unblock');
  if (savedStartTab() || window.location.hash) return;
  try {
    if (localStorage.getItem('proxy-workbench-advanced-v1') ||
        localStorage.getItem('proxy-workbench-start-guide-v1')) return;
  } catch { /* The choice still works for this session. */ }

  // Wait for quick-start to finish checking the workspace, independently of
  // whether it decided to expand its form. Default public sources are not work.
  const root = document.documentElement;
  root.classList.add('start-pending');
  const timeout = setTimeout(() => root.classList.remove('start-pending'), 4000);
  // On a slow computer the answers come later than that. The question is still right, unless the person has begun.
  // Until the page is there nobody can begin: a press on the empty window is only impatience. A word says that it is alive.
  document.body.dataset.starting = t('start.opening');
  let begun = false;
  const begin = () => { begun ||= !root.classList.contains('start-pending'); };
  for (const kind of ['pointerdown', 'keydown']) document.addEventListener(kind, begin, {capture: true});
  document.addEventListener('pwb:mode', async () => {
    try {
      if (state.running || state.job?.id || state.export?.profile ||
          collectionsState.items.some(item => item.kind !== 'public' || item.members > 0)) return;
      if (state.sources?.sources_total) {
        // With sources present quick-start skips the existing-workspace checks.
        const [plans, keys] = await Promise.all([api('/api/schedules'), api('/api/api-keys')]);
        if (plans.pools?.length || plans.schedules?.length || keys.bootstrapped || keys.keys?.length) return;
      } else if ($('workspace-mode').getAttribute('aria-pressed') === 'true') return;
      if (await hasOwnSettings() || savedStartTab() || window.location.hash || begun) return;
      askFirst(true);
    } catch { /* Keep existing tools available if the local service is unavailable. */ }
    finally {
      clearTimeout(timeout);
      root.classList.remove('start-pending');
      for (const kind of ['pointerdown', 'keydown']) document.removeEventListener(kind, begin, {capture: true});
      if (!question.hidden) question.querySelector('h1').focus({preventScroll: true});
    }
  }, {once: true});
}

// The same connection control keeps its state, consent dialogs and safety warnings.
function setupSimpleView(page, toggle) {
  const key = 'proxy-workbench-simple-view-v1';
  function show(simple) {
    page.classList.toggle('ob-simple', simple);
    toggle.dataset.i18n = simple ? 'workspace.simpleView.full' : 'workspace.simpleView.simple';
    toggle.textContent = t(toggle.dataset.i18n);
    toggle.hidden = false;
  }
  let simple = false;
  try { simple = localStorage.getItem(key) === 'yes'; } catch {}
  show(simple);
  toggle.addEventListener('click', () => {
    simple = !simple;
    show(simple);
    try { localStorage.setItem(key, simple ? 'yes' : 'no'); } catch {}
    toggle.focus({preventScroll: true});
  });
}
