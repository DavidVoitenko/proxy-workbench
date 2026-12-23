// Proxies for an antidetect browser: a file for its import window, or records through its API.
(() => {
  'use strict';
  const path = '/api/antidetect';
  const own = key => 'workspace.antidetect.' + key;
  const text = (key, values) => t(own(key), values);
  const REASONS = {
    unsupported_scheme: 'rScheme', other_scheme: 'rType', other_layout: 'rLayout', ipv6_not_documented: 'rIpv6',
    incomplete_account: 'rAccount', reserved_character: 'rChars', formula: 'rChars',
    exists: 'rExists', password_hidden: 'rHidden', own_locked: 'rLocked', cancelled: 'rUnknown',
  };
  const ERRORS = {
    not_running: 'eRunning', key_required: 'eKey', bad_key: 'eKey', invalid_key: 'eKey', forbidden: 'eKey',
    plan_required: 'ePlan', confirm_changed: 'eChanged', confirm_required: 'eChanged', no_rows: 'eEmpty',
    no_groups: 'eGroups', address_not_allowed: 'eAddress', unreachable: 'eNet', timeout: 'eNet', connection_lost: 'eNet',
    rate_limited: 'eLimited', own_busy: 'rLocked',
  };
  let options = null, chosen = null, review = null, busy = false, timer, ticket = 0;

  function node(tag, className = '', ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }
  function said(tag, key, className = '') {
    const item = node(tag, className);
    item.dataset.i18n = key;
    item.textContent = t(key);
    return item;
  }
  function button(key, run, kind = 'light') {
    const item = said('button', key, 'button ' + kind);
    item.type = 'button';
    item.addEventListener('click', run);
    return item;
  }
  function field(name, type) {
    const item = node(type === 'select' ? 'select' : 'input');
    if (type !== 'select') item.type = type;
    item.id = 'antidetect-' + name;
    item.autocomplete = type === 'password' ? 'new-password' : 'off';
    return item;
  }
  const labelled = (key, item) => node('label', '', said('span', key), item);

  const dialog = node('dialog');
  dialog.id = 'antidetect-dialog';
  const heading = said('h2', own('title'));
  heading.id = 'antidetect-heading';
  dialog.setAttribute('aria-labelledby', heading.id);
  const source = field('source', 'select'), browser = field('browser', 'select'), kind = field('kind', 'select');
  const limit = field('limit', 'number'), prefix = field('prefix', 'text'), logins = field('logins', 'checkbox');
  limit.min = '1';
  limit.max = '5000';
  limit.value = '100';
  prefix.maxLength = 80;
  logins.checked = true;
  const limitBox = labelled(own('limit'), limit), kindBox = labelled('filter.protocol', kind);
  const loginBox = node('label', 'check-label', logins, said('span', own('logins')));
  const groupHint = said('p', own('groupsHint'), 'hint');
  const preview = button('imp.preview', () => run('preview'), 'primary');
  const save = button('workspace.unblock.phone.file', saveFile);
  const key = field('key', 'password'), address = field('address', 'text');
  const check = button(own('check'), () => run('check')), send = button(own('send'), sendRows, 'primary');
  const stop = button('monitor.stop', () => ask({action: 'cancel'}));
  const apiHint = said('p', own('keyHint'), 'hint'), noApi = said('p', own('noApi'), 'hint');
  const apiFields = node('div', '', node('div', 'field-grid two', labelled(own('key'), key), labelled(own('address'), address)),
    apiHint, node('div', 'button-row', check, send, stop));
  const apiBox = node('details', 'advanced-accordion', said('summary', own('apiTitle')), noApi, apiFields);
  const notice = node('p', 'hint'), table = node('div', 'table-wrap');
  notice.id = 'antidetect-notice';
  notice.setAttribute('role', 'status');
  table.id = 'antidetect-rows';
  for (const [item, name] of [[preview, 'preview'], [save, 'save'], [check, 'check'], [send, 'send'], [stop, 'stop']])
    item.id = 'antidetect-' + name;
  dialog.append(node('div', 'dialog-heading', heading, button('common.close', () => dialog.close())),
    said('p', own('intro'), 'hint'), node('div', 'field-grid two', labelled(own('source'), source), labelled(own('browser'), browser),
      limitBox, kindBox, labelled(own('prefix'), prefix)), loginBox, groupHint, node('div', 'button-row', preview, save),
    apiBox, notice, table);
  document.body.append(dialog);

  const format = () => options?.formats.find(item => item.id === browser.value);
  const service = () => options?.services.find(item => item.id === browser.value);

  function sources() {
    const names = [['results', text('srcResults')], ['personal', t('workspace.personal.myProxies')], ['groups', text('srcGroups')]];
    if (chosen) names.unshift(['chosen', text('srcChosen', {count: fmt(chosen.ids.length)})]);
    const before = source.value;
    source.replaceChildren(...names.map(([value, name]) => new Option(name, value)));
    if (names.some(([value]) => value === before)) source.value = before;
  }
  function sync() {
    const fmtNow = format(), groups = source.value === 'groups';
    limitBox.hidden = source.value !== 'results';
    // A group port speaks both HTTP and SOCKS5. Some files hold one type of proxy only.
    kindBox.hidden = !fmtNow || fmtNow.typed && !groups;
    const kinds = !fmtNow ? [] : groups ? fmtNow.schemes.filter(name => ['http', 'socks5'].includes(name)) : ['', ...fmtNow.schemes];
    const before = kind.value;
    kind.replaceChildren(...kinds.map(name => new Option(name || t('cat.all'), name)));
    kind.value = kinds.includes(before) ? before : groups && kinds.includes('socks5') ? 'socks5' : kinds[0] || '';
    groupHint.hidden = !groups;
    const server = service();
    noApi.hidden = Boolean(server);
    apiFields.hidden = !server;
    key.parentElement.hidden = server?.key === 'none';
    address.placeholder = server?.address || '';
    const wait = busy || !options;
    preview.disabled = save.disabled = check.disabled = wait;
    send.hidden = !review?.create;
    send.disabled = wait;
    stop.hidden = !sending;
  }
  let sending = false;
  function forget() {
    ++ticket;
    review = null;
    table.replaceChildren();
    notice.textContent = '';
    sync();
  }

  function payload(action) {
    const real = source.value === 'chosen' ? chosen.source : source.value;
    const body = {action, source: real, browser: browser.value, prefix: prefix.value.trim()};
    if (source.value === 'chosen') body.chosen = chosen.ids;
    if (source.value === 'results') body.limit = Number(limit.value);
    if (!kindBox.hidden && kind.value) body.type = kind.value;
    if (['preview', 'file'].includes(action)) body.logins = logins.checked;
    if (['check', 'send'].includes(action)) {
      body.key = key.value.trim();
      body.address = address.value.trim();
    }
    return body;
  }
  const ask = body => api(path, body, {timeoutMs: 180000});
  const failure = error => ERRORS[error.code] ? text(ERRORS[error.code]) : uiLabel('exitRotate.failed');

  const cause = code => ['duplicate', 'expired'].includes(code) ? uiLabel('personal.' + code) : text(REASONS[code] || 'rBad');

  function draw(rows) {
    const line = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
    const left = rows.filter(row => row.reason).sort((a, b) => a.address.localeCompare(b.address));
    const shown = [...left, ...rows.filter(row => !row.reason)].slice(0, 200);
    const why = row => row.reason ? cause(row.reason) :
      row.missing.includes('label') || row.missing.includes('name') ? text('rNoName') : '✓';
    table.replaceChildren(...(shown.length ? [node('table', 'imp-table',
      node('thead', '', line('th', [t('imp.proxy'), t('filter.protocol'), t('col.country'), t('details.status')])),
      node('tbody', '', ...shown.map(row => line('td', [node('code', '', row.address || '—'), row.scheme || '—',
        row.country || '—', why(row)]))))] : []));
    return left.length;
  }

  async function run(action) {
    if (busy || !options) return null;
    const id = ++ticket, body = payload(action);
    review = null;
    busy = true;
    notice.textContent = t('common.busy');
    sync();
    try {
      const reply = await ask(body);
      if (id !== ticket || !dialog.open) return null;
      const skipped = draw(reply.rows);
      if (action === 'check') {
        review = {create: reply.create, confirm: reply.confirm};
        notice.textContent = [text('willCreate', {count: fmt(reply.create)}), text('skipped', {count: fmt(skipped)}),
          reply.cloud ? text('cloud') : ''].filter(Boolean).join(' ');
      } else {
        const file = format();
        notice.textContent = [text('ready', {count: fmt(reply.count)}), text('skipped', {count: fmt(skipped)}),
          reply.scheme ? text('chooseType', {type: reply.scheme.toUpperCase()}) : '',
          reply.layout ? text('chooseLayout', {layout: reply.layout}) : '',
          reply.parts > 1 ? text('parts', {count: fmt(file.batch)}) : ''].filter(Boolean).join(' ');
      }
      return reply;
    } catch (error) {
      if (id === ticket) notice.textContent = failure(error);
      return null;
    } finally {
      busy = false;
      sync();
    }
  }

  async function saveFile() {
    const shown = await run('preview');
    if (!shown?.count || shown.logins && !confirm(text('saveConfirm'))) return;
    const said = notice.textContent, body = {...payload('file'), confirm: true};
    try {
      const reply = await ask(body);
      for (const [index, content] of reply.files.entries()) {
        const name = reply.files.length > 1 ? reply.filename.replace(/(\.\w+)$/, `-${index + 1}$1`) : reply.filename;
        await saveAsFallback(new Blob([content], {type: 'application/octet-stream'}), name);
      }
      notice.textContent = said;
    } catch (error) { notice.textContent = failure(error); }
  }

  async function sendRows() {
    if (!review || busy || !confirm(text('sendConfirm', {count: fmt(review.create), browser: service().title}))) return;
    const body = {...payload('send'), confirm: review.confirm};
    review = null;
    busy = sending = true;
    sync();
    try {
      await follow(await ask(body));
    } catch (error) { notice.textContent = failure(error); }
    busy = sending = false;
    sync();
  }
  async function follow(reply) {
    while (reply.state === 'running') {
      notice.textContent = text('sending', {count: fmt(reply.counts.created || 0)});
      await new Promise(resolve => { timer = setTimeout(resolve, 1000); });
      reply = await ask({action: 'state'});
    }
    const {created = 0, exists = 0, ...rest} = reply.counts;
    const failed = Object.values(rest).reduce((sum, count) => sum + count, 0);
    draw(reply.rows.map(row => ({...row, reason: row.reason || row.status, scheme: '', country: '', missing: []})));
    notice.textContent = [reply.state === 'cancelled' ? text('stopped') : reply.code ? failure(reply) : '',
      text('done', {created: fmt(created), exists: fmt(exists), failed: fmt(failed)})].filter(Boolean).join(' ');
  }

  async function open(selection = {}) {
    chosen = selection.ids?.length ? {source: selection.source, ids: selection.ids} : null;
    sources();
    source.value = chosen ? 'chosen' : selection.source || 'results';
    forget();
    if (!dialog.open) dialog.showModal();
    if (options) return;
    try {
      const reply = await ask({action: 'options'});
      options = reply;
      browser.replaceChildren(...options.formats.map(item => new Option(item.title, item.id)));
      sync();
    } catch (error) { notice.textContent = failure(error); }
  }
  for (const item of [source, browser, kind, limit, prefix, logins, key, address]) item.addEventListener('change', forget);
  dialog.addEventListener('close', () => { key.value = ''; forget(); });
  document.addEventListener('pwb:language', () => { if (dialog.open) { sources(); sync(); } });

  window.PWBAntidetect = {open};
  $('results-antidetect')?.addEventListener('click', () => open({source: 'results'}));
  $('action-antidetect-selected')?.addEventListener('click', () => open({source: 'results', ids: [...selectedProxies]}));
})();
