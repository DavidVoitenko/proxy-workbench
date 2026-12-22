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
  const question = $('first-run');
  if (question) question.hidden = true;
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
    chooseStartTab(button.dataset.start);
    showTab(button.dataset.start);
    const title = $('page-' + button.dataset.start)?.querySelector('h1');
    if (title) { title.tabIndex = -1; title.focus({preventScroll: true}); }
  }));
  // quick-start.js already tells an empty workspace from a used one and opens its panel only
  // there. Asking the server the same questions again would race with it. Lists are checked
  // here too: an own list, or a filled one, belongs to somebody who has worked already. The
  // two empty public lists do not count, the application makes them itself.
  $('quick-start')?.addEventListener('toggle', async event => {
    let used = true;
    try { used = localStorage.getItem('proxy-workbench-advanced-v1') || localStorage.getItem('proxy-workbench-start-guide-v1'); } catch {}
    const simple = $('workspace-mode')?.getAttribute('aria-pressed') === 'false';
    // A link to a certain page is an answer in itself, so the question waits for the next start.
    const lists = collectionsState.items.some(item => item.kind !== 'public' || item.members > 0);
    if (!event.target.open || !simple || used || lists || savedStartTab() || window.location.hash) return;
    if (await hasOwnSettings() || savedStartTab() || window.location.hash) return;
    question.hidden = false;
    question.querySelector('h1').focus({preventScroll: true});
  }, {once: true});
  // Going somewhere through the menu answers the question too.
  document.addEventListener('pwb:tab', () => {
    if (!question.hidden) chooseStartTab(currentTab === 'unblock' ? 'unblock' : 'scan');
  });
  if (tabFromLocation() === 'unblock') renderTab('unblock');
}
