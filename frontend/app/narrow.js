// The same controls serve both layouts. Moving them preserves form state,
// validation, event handlers and the user's position in the desktop setup.
if (window.matchMedia && document.querySelector('aside.sidebar nav')) {
  const narrow = window.matchMedia('(width < 768px)');
  const menu = $('shell-menu'), filters = $('shell-filters');
  const goal = $('quick-goal'), address = $('quick-url'), options = $('shell-check-options');
  const nav = document.querySelector('aside.sidebar nav');
  const primary = ['unblock', 'scan', 'results', 'gateway', 'sources'];
  const places = new Map();

  function move(node, to, first = false) {
    // A page child may also be promoted from its fold into the main view.
    if (!places.has(node)) {
      const place = document.createComment(node.id || 'desktop');
      node.before(place);
      places.set(node, place);
    }
    if (first) to.prepend(node);
    else to.append(node);
  }

  function label(node, key) {
    node.dataset.i18n = key;
    node.textContent = t(key);
  }

  function layout() {
    if (!narrow.matches && !places.size) return;
    closeLangMenu();
    for (const dialog of [menu, filters]) if (dialog.open) dialog.close();
    for (const [node, place] of places) place.replaceWith(node);
    places.clear();
    const small = narrow.matches;
    for (const button of nav.querySelectorAll('.nav')) {
      const tab = button.dataset.tab;
      if (primary.includes(tab)) label(button.querySelector('[data-i18n]'), (small ? 'shell.' : 'nav.') + tab);
      else if (small) move(button, $('shell-extra'));
    }
    label(document.querySelector('#first-run p'), small ? 'shell.startNote' : 'workspace.unblock.first.note');
    label($('quick-run'), small ? 'shell.find' : 'monitor.start');
    label($('collect'), small ? 'shell.collect' : 'own.collect');
    if (!small) {
      renderConnectPath(state);
      previousTab = undefined;
      address.removeAttribute('placeholder');
      address.removeAttribute('aria-label');
      return;
    }
    move(document.querySelector('.brand'), document.querySelector('main > header'), true);
    move(document.querySelector('.header-actions'), $('shell-actions'));
    move($('lang-menu'), menu);
    move(document.querySelector('main > footer'), $('shell-preferences'));
    move($('start-guide'), $('shell-preferences'));

    for (const tab of ['scan', 'results', 'gateway', 'sources']) {
      const page = $('page-' + tab), home = $('shell-' + tab);
      const group = tab === 'results' ? $('shell-tools') : home.querySelector('.shell-fold');
      for (const child of [...page.children]) move(child, group);
      move(home, page, true);
    }

    move($('quick-address'), $('shell-site'));
    move($('quick-run'), $('shell-submit'));
    move($('phase'), $('shell-phase'));
    move($('stop'), $('shell-phase'));
    move($('quick-status'), $('shell-feedback'));
    move($('quick-output'), options);
    move($('quick-form'), options);
    options.querySelector('summary').after($('quick-form'), $('quick-output'));
    if (!goal.value) goal.value = 'site';
    goal.dispatchEvent(new Event('change'));
    move($('connect-disconnect'), $('shell-gateway-action'));
    move(document.querySelector('.gateway-heading-row'), $('shell-endpoint'));
    move($('collect'), $('shell-source-action'));
    renderConnectPath(state);
    move($('collect-status'), $('shell-collection'), true);
    move($('result-pagination'), $('shell-pages'));
    move($('row-recheck-queue'), $('shell-pages'));
    move($('result-read-warning'), $('shell-pages'));
    const common = $('shell-common');
    move(document.querySelector('.results-tb-search'), common);
    move(document.querySelector('.results-tb-country'), common);
    for (const id of ['result-protocol', 'result-sort', 'result-max-latency']) {
      move($(id).closest('label'), common);
    }
    move($('result-filter-summary'), common);
    move($('result-filter-help'), common);
    move($('export'), $('shell-downloads'));
    for (const file of ['proxies.txt', 'ranked.csv', 'ranked.json']) {
      move(document.querySelector('.results-tb-downloads [data-download="' + file + '"]'), $('shell-downloads'));
    }
    refresh();
  }

  function openSheet(dialog) {
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  }
  $('shell-gear').onclick = () => openSheet(menu);
  $('shell-filter').onclick = () => openSheet(filters);
  for (const dialog of [menu, filters]) {
    dialog.querySelector('.shell-sheet-head button').onclick = () => dialog.close();
    dialog.addEventListener('click', event => {
      if (event.target === dialog && event.clientY < dialog.getBoundingClientRect().top) dialog.close();
    });
  }
  menu.addEventListener('close', closeLangMenu);
  menu.addEventListener('click', event => {
    if (event.target.closest('.nav, #open-tool-finder, #recent-errors, [data-guide="jump"]')) menu.close();
  }, true);
  document.addEventListener('invalid', event => {
    if (narrow.matches && options.contains(event.target)) options.open = true;
  }, true);
  $('shell-preset').onclick = () => {
    goal.value = 'site';
    goal.dispatchEvent(new Event('change'));
    address.focus();
  };
  function showGoal() {
    if (!narrow.matches) return;
    if (!goal.value) {
      goal.value = 'site';
      goal.dispatchEvent(new Event('change'));
      return;
    }
    const preset = $('shell-preset');
    preset.hidden = !['telegram', 'youtube'].includes(goal.value);
    preset.textContent = goal.selectedOptions[0].textContent;
    address.placeholder = t('shell.website');
    address.setAttribute('aria-label', address.placeholder);
  }
  goal.addEventListener('change', showGoal);
  // URL fields validate before submit. Complete a bare host before that step.
  function completeHost() {
    const value = address.value.trim();
    if (narrow.matches && /^[^\s/:?#]+(?::[0-9]+)?(?:[/?#]\S*)?$/.test(value)) address.value = 'https://' + value;
  }
  $('quick-run').addEventListener('click', completeHost);
  address.addEventListener('keydown', event => { if (event.key === 'Enter') completeHost(); });

  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let run, samples = [0];
  function progress() {
    if (!narrow.matches || document.hidden || currentTab !== 'scan') return;
    const job = state.job || {}, reading = state.progress || {};
    const current = state.export?.published && !state.export.stale;
    const count = state.running ? (reading.found ?? reading.passed ?? 0)
      : current ? (state.export.available ?? 0) : (reading.passed ?? 0);
    const visible = state.running || (job.action !== 'collect' && (count > 0 || job.id));
    $('shell-progress').hidden = !visible;
    $('shell-phase').hidden = !state.running && (!job.id || Boolean($('quick-status').textContent));
    $('shell-scan').classList.toggle('checking', Boolean(state.running));
    if (!visible) return;
    if (run !== job.id) { run = job.id; samples = [0]; }
    $('shell-working').setAttribute('aria-label', t('shell.working') + ' ' + fmt(count) + ' · ' + t('shell.results'));
    if (samples.length > 1 && samples.at(-1) === count) return;
    samples.push(count);
    samples = samples.slice(-20);
    const high = Math.max(...samples, 1);
    const points = samples.map((v, i) => [4 + 154 * i / Math.max(1, samples.length - 1), 41 - 35 * v / high]);
    let path = 'M' + points[0];
    for (let i = 1; i < points.length; i++) {
      const [x, y] = points[i], [previous, last] = points[i - 1];
      const mid = (previous + x) / 2;
      path += ' C' + [mid, last, mid, y, x, y];
    }
    const [x, y] = points.at(-1);
    $('shell-line').setAttribute('d', path);
    if (!reduce.matches) {
      $('shell-line').animate([{strokeDashoffset:1}, {strokeDashoffset:0}], {duration:400, easing:'ease-out'});
    }
    $('shell-area').setAttribute('d', path + ' V48 H4 Z');
    $('shell-tip').setAttribute('cx', x);
    $('shell-tip').setAttribute('cy', y);
    animateNumber($('shell-number'), count);
  }

  function sources() {
    if (!narrow.matches || currentTab !== 'sources') return;
    const list = $('shell-address'), selected = list.value;
    const urls = [...new Set($('sources').value.split('\n').map(line => line.trim().split(/\s+/).at(-1)).filter(Boolean))];
    list.replaceChildren(...urls.map(url => new Option(url, url)));
    if (urls.includes(selected)) list.value = selected;
    list.title = list.value;
    list.parentElement.hidden = !urls.length;
    $('shell-source-status').textContent = t('sources.public') + ' · ' +
      ($('use_sources').checked ? fmt(urls.length) : t('sources.off'));
  }
  $('shell-address').onchange = event => { event.target.title = event.target.value; };
  $('shell-copy-source').onclick = async () => {
    try {
      await navigator.clipboard.writeText($('shell-address').value);
      toast(t('results.copied'));
    } catch { toast(t('toast.copyFailed'), true); }
  };
  new MutationObserver(sources).observe($('source-count'), {childList:true});

  function updateCopy() {
    $('shell-copy').disabled = resultState.loading || !resultData?.total || !resultState.digest || state.running;
  }

  let displayedOffset = 0;
  function results() {
    if (!narrow.matches || currentTab !== 'results') return;
    const data = resultData, list = $('shell-list');
    const busy = resultState.loading;
    list.inert = busy;
    list.setAttribute('aria-busy', String(busy));
    updateCopy();
    if (busy) return;
    const view = document.querySelector('#results-view-tabs .active [data-i18n]');
    $('shell-total').textContent = resultState.view === 'fresh' || !view ? fmt(data?.total)
      : view.textContent + ' · ' + fmt(data?.total);
    $('shell-pages').classList.toggle('single-page', !data || data.total <= resultPageSize);
    const rows = data?.rows || [];
    $('shell-copy-bar').hidden = !rows.length;
    if (!rows.length) {
      displayedOffset = 0;
      const empty = document.createElement('p');
      empty.textContent = $('result-rows').querySelector('.empty-table-title')?.textContent || t('results.empty');
      const action = document.createElement('button');
      const retry = $('results-retry');
      action.type = 'button';
      action.textContent = t(retry ? 'results.retry' : 'shell.title');
      action.onclick = () => retry ? loadResults() : showTab('scan');
      list.replaceChildren(empty, action);
      return;
    }
    // Disabling the pager while loading clears its focus. Use the published
    // offset to land on the first new row even when the last page is shorter.
    const fromPager = !filters.open && data.offset !== displayedOffset;
    displayedOffset = data.offset;
    list.replaceChildren(...rows.map(row => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'shell-proxy';
      button.setAttribute('aria-haspopup', 'dialog');
      const proxy = String(row.proxy), protocol = row.protocol || proxy.match(/^([\w+.-]+):\/\//)?.[1] || 'http';
      const valid = Number.isFinite(row.latency_ms);
      const latency = valid ? ms(Math.round(row.latency_ms)) : '—';
      const country = row.country || row.exit_country;
      button.innerHTML = '<span class="shell-flag">' + getCountryFlag(country) + '</span>' +
        '<span class="shell-host">' + esc(proxy.replace(/^[\w+.-]+:\/\//, '')) + '</span>' +
        '<span class="shell-speed"><meter min="0" max="100" low="70" high="90" optimum="0" aria-hidden="true"></meter>' +
        esc(latency) + '</span><span class="shell-protocol">' + esc(protocol.toUpperCase()) + '</span>';
      button.querySelector('meter').value = valid ? 100 * row.latency_ms / (100 + row.latency_ms) : 0;
      button.setAttribute('aria-label', [t('results.details'), country, proxy, latency].filter(Boolean).join(' · '));
      button.onclick = () => details(row);
      return button;
    }));
    if (fromPager) {
      list.firstElementChild.focus({preventScroll:true});
      list.scrollIntoView({block:'start', behavior:'instant'});
    }
  }
  $('shell-copy').onclick = () => bulkAction('copy', {scope:'all_matching', button:$('shell-copy')});
  const resultObserver = new MutationObserver(results);
  resultObserver.observe($('result-rows'), {childList:true});
  resultObserver.observe($('result-table'), {attributes:true, attributeFilter:['aria-busy']});

  let previousTab;
  function highlight() {
    const tabs = [...nav.querySelectorAll('.nav:not([hidden])')];
    const index = tabs.findIndex(node => node.classList.contains('active'));
    if (index >= 0 && tabs[previousTab] && index !== previousTab && !reduce.matches && !document.hidden) {
      const distance = tabs[previousTab].offsetLeft - tabs[index].offsetLeft;
      tabs[index].querySelector('svg').animate([
        {translate:distance + 'px', opacity:.25}, {translate:'0px', opacity:1}
      ], {duration:400, easing:'cubic-bezier(.16,1,.3,1)'});
    }
    previousTab = index;
    nav.style.setProperty('--tab-count', tabs.length);
    nav.style.setProperty('--tab-offset', index * 100 + '%');
    nav.classList.toggle('has-current', index >= 0);
  }
  function refresh() {
    if (!narrow.matches) return;
    highlight();
    showGoal();
    sources();
    progress();
    results();
  }
  document.addEventListener('pwb:tab', refresh);
  document.addEventListener('pwb:language', refresh);
  document.addEventListener('pwb:state', () => {
    if (narrow.matches) {
      updateCopy();
      progress();
    }
  });
  function visibility() {
    document.documentElement.classList.toggle('shell-paused', document.hidden);
    if (document.hidden) {
      for (const element of [...nav.querySelectorAll('svg'), $('shell-line')]) {
        for (const animation of element.getAnimations()) animation.cancel();
      }
    } else progress();
  }
  document.addEventListener('visibilitychange', visibility);
  visibility();
  narrow.addEventListener('change', layout);
  // The other deferred scripts insert their own actions beside Quick start.
  document.addEventListener('DOMContentLoaded', layout, {once:true});
}
