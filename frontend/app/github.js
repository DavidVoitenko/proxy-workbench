// The project behind the program: one invitation after real help, a page "About the project", the report of a
// failure and one line after an update. Everything opens GitHub in the browser. Nothing is sent from here, and
// no function of the program waits for it.
const GITHUB_PROJECT = 'https://github.com/DavidVoitenko/proxy-workbench';
const projectWords = (key, values) => uiLabel('github.' + key, values);
const askProject = (action, fields = {}) => api('/api/project', {action, ...fields}, {timeoutMs: 15000});
const releasePage = version => GITHUB_PROJECT + '/releases/tag/v' + version;

function projectNode(tag, cls = '', text = '') {
  const item = document.createElement(tag);
  if (cls) item.className = cls;
  if (text) item.textContent = text;
  if (tag === 'button') item.type = 'button';
  return item;
}
function projectLink(href, cls, text) {
  const link = projectNode('a', cls, text);
  link.href = href;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}
async function copyProjectText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast(t('results.copied'));
  } catch { toast(t('toast.copyFailed'), true); }
}

// ---- About the project --------------------------------------------------------

const aboutProject = (() => {
  const dialog = $('gh-about');
  if (!dialog) return {open() {}};
  const views = [...dialog.querySelectorAll('[data-gh-view]')];
  let facts = null, view = 'home', opener = null;

  function show(name) {
    view = name;
    for (const part of views) part.hidden = part.dataset.ghView !== name;
    $('gh-about-back').hidden = name === 'home';
    $('gh-about-title').textContent = projectWords({home: 'about', share: 'tell', lists: 'lists'}[name]);
    dialog.scrollTop = 0;
  }
  function render() {
    if (!dialog.open) return;
    show(view);
    const owner = GITHUB_PROJECT.split('/')[3];
    const [before, after = ''] = projectWords('who', {owner: '\n'}).split('\n');
    $('gh-who').replaceChildren(before, projectLink('https://github.com/' + owner, '', owner), after);
    $('gh-version').textContent = projectWords('version', {version: PRODUCT_VERSION});
    $('gh-message').textContent = projectWords('message', {url: GITHUB_PROJECT});
    // Where the tab of the connection is off, its two sections are not there either.
    const unblock = document.querySelector('.nav[data-tab="unblock"]:not([data-unavailable])');
    $('gh-works').hidden = $('gh-closed').hidden = !unblock;
    if (!facts) return;
    $('gh-qr').src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(facts.qr_svg);
    $('gh-qr').alt = projectWords('qrAlt');
    $('gh-qr').hidden = false;
    $('gh-people').hidden = !facts.people.length;
    $('gh-names').replaceChildren(...facts.people.map(name => {
      const row = projectNode('li');
      row.append(projectLink('https://github.com/' + name, '', name));
      return row;
    }));
  }
  async function open(name = 'home') {
    const sheet = $('shell-menu');
    if (sheet?.open) sheet.close();
    if (!dialog.open) {
      opener = document.activeElement;
      dialog.showModal();
    }
    view = name;
    render();
    $('gh-about-title').focus({preventScroll: true});
    if (facts) return;
    try {
      const reply = await askProject('about');
      if (reply?.ok && Array.isArray(reply.people)) facts = reply;
    } catch { /* The links and the texts need no answer. */ }
    render();
  }
  // The finder knows how to reach a folded section. This does the same without its list.
  function openSection(tab, target) {
    opener = null;                      // The place on the page takes the focus, not the button that led here.
    dialog.close();
    document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab, target}, cancelable: true}));
    showTab(tab);
    revealToolTarget(target);
    if (!target.matches('summary, button')) target.tabIndex = -1;
    target.focus({preventScroll: true});
    const show = () => target.scrollIntoView({block: 'center', behavior: 'instant'});
    show();
    if (tab !== 'sources') return;
    // The catalogue above it comes a moment later and pushes the form away. Whoever moves takes over.
    const grows = new ResizeObserver(show), moved = new AbortController();
    const end = () => { grows.disconnect(); moved.abort(); };
    grows.observe($('page-' + tab));
    for (const type of ['wheel', 'touchstart', 'pointerdown', 'keydown']) window.addEventListener(type, end, {signal: moved.signal, passive: true});
    setTimeout(end, 5000);
  }

  for (const [id, path] of [['gh-star', ''], ['gh-news-link', '/releases/tag/v' + PRODUCT_VERSION], ['gh-ideas', '/discussions/categories/ideas'],
    ['gh-words', '/issues/new?template=translation.yml'], ['gh-link', ''], ['gh-servers', '/issues/new?template=list.yml'],
    ['ob-report-short', '/issues/new?template=where-it-works.yml']]) if ($(id)) $(id).href = GITHUB_PROJECT + path;
  $('gh-link').textContent = GITHUB_PROJECT.replace('https://', '');
  $('gh-tell').onclick = () => open('share');
  $('gh-lists').onclick = () => open('lists');
  $('gh-works').onclick = () => openSection('unblock', $('ob-report').querySelector('summary'));
  $('gh-handoff').onclick = () => openSection('unblock', $('ob-handoff').querySelector('summary'));
  $('gh-proxies').onclick = () => {
    if ($('catalog-add-form').hidden) $('catalog-add-toggle').click();
    openSection('sources', $('source-proposal').querySelector('h3') || $('source-proposal'));
  };
  $('gh-copy-link').onclick = () => copyProjectText(GITHUB_PROJECT);
  $('gh-copy-text').onclick = () => copyProjectText($('gh-message').textContent);
  $('gh-problem-open').onclick = () => {
    dialog.close();
    reportProblem('general');
  };
  $('gh-about-back').onclick = () => open('home');
  $('gh-about-close').onclick = () => dialog.close();
  $('sidebar-about').onclick = () => open();
  dialog.addEventListener('click', event => {
    const r = dialog.getBoundingClientRect();
    if (event.target === dialog && (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom)) dialog.close();
  });
  dialog.addEventListener('close', () => {
    if (opener?.isConnected && opener.checkVisibility?.()) opener.focus({preventScroll: true});
    opener = null;
  });
  document.addEventListener('pwb:language', render);
  document.addEventListener('click', event => {
    const link = event.target.closest('[data-gh-open]');
    if (link) open(link.dataset.ghOpen || 'home');
  });
  return {open};
})();

// ---- Something did not work ------------------------------------------------------

/** One quiet link for a failure. `codes` are the closed codes of the application, never a text of a server. */
function problemLink(area, ...codes) {
  const link = projectNode('button', 'gh-problem-link', uiLabel('issue.title'));
  link.addEventListener('click', () => reportProblem(area, ...codes));
  return link;
}
/** Shows the whole text first. Only the link in the dialog opens GitHub, and only the person sends the form. */
async function reportProblem(area, ...codes) {
  const dialog = $('gh-problem');
  const open = $('gh-problem-form'), text = $('gh-problem-text');
  const clean = [...new Set(codes)].filter(code => /^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(code || '')).slice(0, 6);
  if (codes.length && !clean.length) clean.push('unknown_error');
  text.textContent = t('diag.loading');
  open.removeAttribute('href');
  $('gh-problem-copy').disabled = true;
  if (!dialog.open) dialog.showModal();
  try {
    const reply = await askProject('problem', {area, codes: clean});
    if (!reply?.ok || !String(reply.url).startsWith(GITHUB_PROJECT + '/issues/new?')) throw new Error();
    text.textContent = reply.text;
    open.href = reply.url;
  } catch {
    // The service is gone. What the page itself knows is enough for a report.
    text.textContent = ['Proxy Workbench ' + PRODUCT_VERSION, 'Place: ' + area, ...(clean.length ? ['Code: ' + clean.join(', ')] : [])].join('\n');
    open.href = GITHUB_PROJECT + '/issues/new?template=bug_report.yml&version=' + PRODUCT_VERSION + '&logs=' + encodeURIComponent(text.textContent);
  }
  $('gh-problem-copy').disabled = false;
}
if ($('gh-problem')) {
  const dialog = $('gh-problem');
  $('gh-problem-close').onclick = () => dialog.close();
  $('gh-problem-copy').onclick = () => copyProjectText($('gh-problem-text').textContent);
  $('gh-problem-form').addEventListener('click', () => dialog.close());
}

// ---- One invitation, once ----------------------------------------------------------

(() => {
  const card = $('gh-invite'), line = $('gh-updated');
  if (!card || !line) return;
  const HELPED = 60, SEEN = 4000;       // Seconds that a connection must hold, milliseconds until something counts as seen.
  let due = '', over = false, wish = null, seenTimer, sent = '', failure = null;

  const close = what => askProject('close', {what}).catch(() => {});
  function answer() {
    over = true;
    if (card.contains(document.activeElement)) {
      const title = $('page-' + currentTab)?.querySelector('h1');
      if (title) title.tabIndex = -1;
      title?.focus({preventScroll: true});
    }
    hide();
    close('invite');
  }
  function hide() {
    wish = null;
    clearTimeout(seenTimer);
    eye.unobserve(card);
    card.hidden = true;
  }
  // Seen is what stood in the window for a while. A card below its edge still waits.
  // Who left at once has not seen it either. Afterwards it never returns, with or without an answer.
  const eye = new IntersectionObserver(looks => {
    clearTimeout(seenTimer);
    if (over || looks.at(-1).intersectionRatio < .6) return;
    seenTimer = setTimeout(() => {
      if (document.hidden || !card.checkVisibility()) return hide();
      over = true;
      close('invite');
    }, SEEN);
  }, {threshold: .6});
  /** The card comes under the state that shows a success and goes with it. */
  function offer(kind, host, calm) {
    wish = [kind, host, calm];
    if (over || !card.hidden || due !== kind || !calm || !host || document.hidden || !line.hidden) return;
    host.append(card);
    card.hidden = false;
    eye.observe(card);
  }
  async function worked(kind, mark) {
    if (sent === kind + mark) return;
    sent = kind + mark;
    try { due = (await askProject('worked', {kind, mark: String(mark)}))?.invite || due; } catch { /* It counts the next time. */ }
    if (wish) offer(...wish);
  }

  $('gh-invite-star').href = GITHUB_PROJECT;
  for (const id of ['gh-invite-star', 'gh-star']) $(id).addEventListener('click', answer);     // Also from the page about the project.
  $('gh-invite-later').onclick = answer;
  $('gh-invite-tell').onclick = () => { answer(); aboutProject.open('share'); };

  // unblock.js tells about every state of the connection. `since` is 0 without one that opens closed sites.
  document.addEventListener('pwb:connection', event => {
    const {since, calm, host} = event.detail;
    const held = since > 0 && Date.now() / 1000 - since >= HELPED;
    if (held) worked('connection', Math.round(since));
    if (currentTab !== 'unblock') return;
    if (held) offer('connection', host, calm);
    else hide();
  });
  // Under the result of a search, in the simple view and in the advanced one.
  const found = projectNode('div', 'gh-found');
  function place() {
    if (document.documentElement.dataset.shellLayout !== 'advanced') $('shell-feedback')?.after(found);
    else $('phase')?.closest('.card, section')?.after(found);
    return found;
  }
  // The network or the site has stopped it, and the page says so. A report about that would help nobody.
  const theirs = ['LOCAL_NETWORK_UNAVAILABLE', 'NETWORK_UNCERTAIN', 'TARGET_UNAVAILABLE', 'RATE_LIMITED'];
  // A search has helped when it is over and its list of working proxies is not empty.
  document.addEventListener('pwb:state', () => {
    const {job, running, progress} = state, list = state.export || {}, ended = !running && Boolean(job?.id) && job.action !== 'collect';
    const good = ended && job.exit_code === 0 && list.published && !list.stale && list.available > 0 &&
      Boolean(progress?.generation) && progress.generation === list.generation;
    if (good) worked('search', job.id);
    const failed = ended && ![0, 130, null, undefined].includes(job.exit_code) && !theirs.includes(progress?.stop_reason) ? job.id : null;
    if (failure?.id !== failed) {
      failure?.link.remove();
      failure = failed && {id: failed, link: problemLink('search', 'search_failed', progress?.stop_reason)};
      if (failure) place().append(failure.link);
    }
    if (currentTab !== 'scan') return;
    if (good) offer('search', place(), true);
    else hide();
  });
  document.addEventListener('pwb:mode', () => { if (found.childElementCount) setTimeout(place); });
  document.addEventListener('pwb:tab', hide);
  document.addEventListener('pwb:language', () => { if (failure) failure.link.textContent = uiLabel('issue.title'); });

  // ---- One line after an update --------------------------------------------------

  function told() {
    line.hidden = true;
    close('update');
  }
  function tell(here) {
    const draw = () => {
      const end = projectNode('button', 'gh-close');
      end.innerHTML = pwIcon('x', 16);
      end.setAttribute('aria-label', t('common.close'));
      end.onclick = told;
      const news = projectLink(releasePage(PRODUCT_VERSION), '', projectWords('updatedNews'));
      news.addEventListener('click', told);
      const thanks = projectNode('button', 'gh-thanks', here.length && here.length < 4 ? projectWords('thanks', {names: here.join(', ')}) : projectWords('thanksAll'));
      thanks.onclick = () => { told(); aboutProject.open(); };
      const words = projectNode('span');
      words.append(projectWords('updated', {version: PRODUCT_VERSION}) + ' ', news);
      line.replaceChildren(words, thanks, end);
    };
    draw();
    line.hidden = false;
    document.addEventListener('pwb:language', draw);
    // It stays while this page is open. The next time it is no news any more.
    setTimeout(() => { if (!document.hidden) close('update'); }, SEEN);
  }

  askProject('status').then(reply => {
    if (!reply?.ok) return;
    due ||= reply.invite;
    if (reply.updated) tell(Array.isArray(reply.here) ? reply.here : []);
  }).catch(() => {});
})();
