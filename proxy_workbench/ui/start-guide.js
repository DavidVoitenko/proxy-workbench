(() => {
  'use strict';
  const root = document.getElementById('start-guide');
  if (!root) return;

  const key = 'proxy-workbench-start-guide-v1';
  const routes = {
    results: [
      ['results', 'quality-dashboard', 'quality'],
      ['results', 'result-table', 'select'],
      ['results', 'compare-selected', 'compare'],
    ],
    errors: [
      ['results', 'results-view-tabs', 'failed'],
      ['help', 'diagnostics-card', 'diagnose'],
      ['results', 'export', 'export'],
    ],
    list: [
      ['sources', 'import-source-file', 'choose'],
      ['sources', 'import-mode', 'mode'],
      ['sources', 'import-preview', 'preview'],
    ],
    settings: [
      ['help', 'export-settings', 'backup'],
      ['help', 'open-settings-import', 'review'],
    ],
  };
  // The buttons that a step names have the words of the page.
  const named = {
    failed: {failed: 'view.failed', details: 'results.details'},
    export: {export: 'results.export'},
    preview: {apply: 'imp.apply'},
  };
  const word = (name, values) => t('guide.' + name, values);

  let route = '', step = 0, hidden = false;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    hidden = saved?.hidden === true;
    if (typeof saved?.route === 'string' && Object.hasOwn(routes, saved.route) &&
        Number.isInteger(saved.step) && routes[saved.route][saved.step]) {
      route = saved.route;
      step = saved.step;
    }
  } catch { /* The guide also works in memory when storage is blocked. */ }

  function button(action, label, style = 'light') {
    return `<button type="button" class="button compact ${style}" data-guide="${action}">${esc(label)}</button>`;
  }

  function render() {
    const demo = `<a class="button compact light" href="/demo.html?lang=${lang === 'ru' ? 'ru' : 'en'}"
      target="_blank" rel="noopener noreferrer" title="${esc(word('newTab'))}">${esc(word('demo'))}</a>`;
    root.setAttribute('role', 'region');
    root.setAttribute('aria-label', word('title'));
    if (hidden) {
      root.innerHTML = button('resume', word(route ? 'resume' : 'title'), 'text');
      return;
    }
    const hide = button('hide', word('hide'), 'text');
    if (!route) {
      root.innerHTML = `<strong>${esc(word('goal'))}</strong>${demo}
        ${Object.keys(routes).map(name => button(name, word(name))).join('')}${hide}`;
      return;
    }

    const [page, , hint] = routes[route][step];
    const total = routes[route].length;
    const jump = currentTab === page ? word('show') : word('open', {page: t('nav.' + page)});
    const names = Object.entries(named[hint] || {}).map(([name, key]) => [name, t(key)]);
    const instruction = word(hint, Object.fromEntries(names));
    root.innerHTML = `<div class="guide-step" aria-live="polite">
        <strong>${esc(word(route))} · ${step + 1}/${total}</strong>
        <span>${esc(instruction)}</span>
        ${hint === 'export' ? '<span id="guide-busy"></span>' : ''}
      </div>
      ${button('jump', jump)}${hint === 'quality' ? demo : ''}
      ${step ? button('back', word('back')) : ''}
      ${button('next', word(step + 1 === total ? 'finish' : 'next'), 'primary')}
      ${button('change', word('change'), 'text')}${hide}`;
    updateBusy();
  }

  function updateBusy() {
    const message = $('guide-busy');
    if (!message) return;
    const text = state.running ? t('results.exportRunning') : '';
    if (message.textContent !== text) message.textContent = text;
  }

  function jump() {
    const [page, id] = routes[route][step];
    if (currentTab !== page) showTab(page);
    if (currentTab !== page) return;
    let target = $(id);
    if (id === 'quality-dashboard') target = target?.querySelector('summary') || target;
    if (id === 'results-view-tabs') target = target?.querySelector('[data-view="failed"]') || target;
    if (!target || target.disabled || target.closest('[hidden], .hidden')) {
      // An empty selection hides comparison. A running job disables export.
      if (id === 'compare-selected') target = $('result-table');
      else if (page === 'results') target = $('result-search');
      else target = $('page-' + page);
    }
    if (!target) return;
    if (target.id === 'result-table') target = target.querySelector('.proxy-select-box') || target;
    if (typeof revealToolTarget === 'function') revealToolTarget(target);
    if (!target.matches('button, input, select, summary, [tabindex]')) target.tabIndex = -1;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: 'center', behavior: 'instant'});
  }

  root.addEventListener('click', event => {
    const action = event.target.closest('[data-guide]')?.dataset.guide;
    if (!action) return;
    if (action === 'jump') return jump();
    if (Object.hasOwn(routes, action)) {
      route = action;
      step = 0;
    } else if (action === 'hide' || action === 'resume') {
      hidden = action === 'hide';
    } else if (action === 'change') {
      route = '';
      step = 0;
    } else if (action === 'back' && step) {
      step--;
    } else if (action === 'next') {
      step++;
      if (step === routes[route].length) {
        route = '';
        step = 0;
        hidden = true;
      }
    }
    try { localStorage.setItem(key, JSON.stringify({route, step, hidden})); } catch {}
    render();
    root.querySelector('[data-guide], a')?.focus({preventScroll: true});
  });
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => { if (route && !hidden) render(); });
  document.addEventListener('pwb:state', updateBusy);
  render();
})();
