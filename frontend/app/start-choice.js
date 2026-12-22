// The first launch asks once what the person came for. The answer chooses the page
// that opens at start and can be changed at the bottom of the window.
const START_TAB_KEY = 'proxy-workbench-start-tab-v1';

function savedStartTab() {
  try {
    const saved = localStorage.getItem(START_TAB_KEY);
    return saved === 'unblock' || saved === 'scan' ? saved : '';
  } catch { return ''; }
}

function chooseStartTab(name) {
  try { localStorage.setItem(START_TAB_KEY, name); } catch {}
  const field = $('start-tab');
  if (field) field.value = name;
  const question = $('first-run');
  if (question) question.hidden = true;
}

function setupStartChoice() {
  const field = $('start-tab'), question = $('first-run');
  if (!field || !question) return;
  field.value = savedStartTab() || 'scan';
  field.addEventListener('change', () => chooseStartTab(field.value));
  question.querySelectorAll('[data-start]').forEach(button => button.addEventListener('click', () => {
    chooseStartTab(button.dataset.start);
    showTab(button.dataset.start);
    const title = $('page-' + button.dataset.start)?.querySelector('h1');
    if (title) { title.tabIndex = -1; title.focus({preventScroll: true}); }
  }));
  // quick-start.js already tells an empty workspace from one with data, and opens its panel
  // only in an empty one. Asking the server the same questions again would only race with it.
  $('quick-start')?.addEventListener('toggle', event => {
    let used = true;
    try { used = localStorage.getItem('proxy-workbench-advanced-v1') || localStorage.getItem('proxy-workbench-start-guide-v1'); } catch {}
    const simple = $('workspace-mode')?.getAttribute('aria-pressed') === 'false';
    // A link to a certain page is an answer in itself, so the question waits for the next start.
    if (!event.target.open || !simple || used || savedStartTab() || window.location.hash) return;
    question.hidden = false;
    question.querySelector('h1').focus({preventScroll: true});
  }, {once: true});
  // Going somewhere through the menu answers the question too.
  document.addEventListener('pwb:tab', () => {
    if (!question.hidden) chooseStartTab(currentTab === 'unblock' ? 'unblock' : 'scan');
  });
  if (tabFromLocation() === 'unblock') renderTab('unblock');
}
