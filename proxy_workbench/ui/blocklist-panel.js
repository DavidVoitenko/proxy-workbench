(() => {
  'use strict';
  const anchor = document.getElementById('personal-proxies');
  if (!anchor || document.getElementById('blocklist-panel')) return;
  const text = (key, values) => uiLabel('blockDesk.' + key, values);
  const root = document.createElement('section');
  root.id = 'blocklist-panel';
  root.className = 'card';
  anchor.after(root);

  function node(tag, name = '', ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const hint = value => node('p', 'hint', value);
  const row = (...items) => node('div', 'button-row', ...items);
  const field = (key, control) => node('label', '', node('span', '', text(key)), control);
  const check = (key, control) => node('label', 'check-label', control, node('span', '', text(key)));
  function input(type) {
    const item = node('input');
    item.type = type;
    item.autocomplete = 'off';
    item.spellcheck = false;
    return item;
  }
  function button(title, action) {
    const item = node('button', 'button light', title);
    item.type = 'button';
    item.addEventListener('click', action);
    return item;
  }
  function failure(code) {
    return Object.assign(new Error(), {code});
  }
  const errors = {
    invalid_sources:'limits', file_too_large:'limits', invalid_file:'badFile', invalid_exception:'badException',
    invalid_target:'badTarget', preview_expired:'expired', invalid_base:'badPolicy',
    exception_inside_subdomain_block:'cannotMerge', too_many_rules:'cannotMerge',
    incompatible_result:'cannotMerge', disconnect_first:'running', blocklist_changed:'changed',
  };
  async function post(payload) {
    if (new Blob([JSON.stringify(payload)]).size > 4 * 1024 * 1024) throw failure('file_too_large');
    const result = await api('/api/blocklist-panel', payload, {timeoutMs:90000});
    if (!result?.ok) throw failure(result?.code);
    return result;
  }
  async function read(file) {
    try {
      return new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer());
    } catch {
      throw failure('invalid_file');
    }
  }
  function download(name, content) {
    const link = node('a');
    link.download = name;
    link.href = URL.createObjectURL(new Blob([content], {type:name.endsWith('.txt') ? 'text/plain;charset=utf-8' : 'application/json'}));
    try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 5000); }
  }
  function discard(ticket) {
    if (ticket) post({action:'discard', ticket}).catch(() => {});
  }
  const fingerprint = digest => node('code', '', 'SHA-256 · ' + digest.slice(0, 16));
  const title = () => node('h2', '', text('title'));
  let version = 0, ticket = '';
  function close() {
    ++version;
    discard(ticket);
    ticket = '';
    root.replaceChildren(node('div', 'card-title', title(), button(text('open'), open)));
  }

  function open() {
    const session = ++version;
    const area = node('div'), status = hint(''), gateway = node('div'), report = node('div');
    status.setAttribute('role', 'status');
    const lists = input('file'), exceptions = input('file'), names = node('textarea'), subdomains = input('checkbox');
    lists.multiple = exceptions.multiple = true;
    names.rows = 3;
    names.autocomplete = 'off';
    names.spellcheck = false;
    names.maxLength = 65536;
    const preview = button(text('preview'), prepare);
    preview.disabled = true;
    function clear() {
      discard(ticket);
      ticket = '';
      report.replaceChildren();
      status.textContent = '';
      preview.disabled = !lists.files.length;
    }
    for (const control of [lists, exceptions, subdomains]) control.addEventListener('change', clear);
    names.addEventListener('input', clear);
    root.replaceChildren(node('div', 'card-title', title(), button(uiLabel('personal.close'), close)), area);
    area.append(gateway, hint(text('scope')), hint(text('limits')),
      node('div', 'field-grid two', field('lists', lists), field('exceptions', exceptions)),
      check('subdomains', subdomains), field('names', names), hint(text('syntax')), row(preview), status, report);

    async function run(task, done) {
      if (session !== version || area.inert) return;
      area.inert = true;
      status.textContent = uiLabel('personal.working');
      try {
        const data = await task();
        if (session !== version) { discard(data?.ticket); return; }
        status.textContent = '';
        done(data);
      } catch (error) {
        if (session !== version) return;
        if (error?.code === 'preview_expired' || error?.code === 'blocklist_changed') clear();
        status.textContent = text(Object.hasOwn(errors, error?.code) ? errors[error.code] : 'error');
      } finally {
        area.inert = false;
      }
    }
    function showGateway(data) {
      const refresh = button(text('refresh'), () => run(() => post({action:'status'}), showGateway));
      gateway.replaceChildren(row(node('strong', '', text('gateway')), refresh));
      if (data.base.state === 'ready') gateway.append(row(text('base'), fingerprint(data.base.digest)));
      if (data.selected) {
        const restore = button(text('restore'), () => {
          if (!confirm(text('undo') + '\nSHA-256 · ' + data.selected.slice(0, 16))) return;
          run(() => post({action:'restore', digest:data.selected, confirm:true}), result => {
            clear();
            showGateway(result);
            status.textContent = text('restored');
          });
        });
        restore.disabled = data.running;
        gateway.append(row(text('selected'), fingerprint(data.selected), restore));
        if (data.gateway.state === 'ready') gateway.append(row(text('combined'), fingerprint(data.gateway.digest)),
          hint(text('next', {review:uiLabel('blocklist.review'), use:uiLabel('blocklist.use')})));
      } else {
        gateway.append(hint(text('none')));
      }
      if (data.running) gateway.append(hint(text('running')));
      if (data.gateway.state === 'unavailable') gateway.append(hint(text('changed')));
    }
    function prepare() {
      clear();
      const sources = [...lists.files], extra = [...exceptions.files], local = names.value.trim();
      const files = sources.concat(extra);
      run(async () => {
        if (!sources.length || files.length + Number(!!local) > 32 ||
            files.reduce((sum, file) => sum + file.size, new Blob([local]).size) > 3 * 1024 * 1024) {
          throw failure('invalid_sources');
        }
        const contents = await Promise.all(files.map(read));
        if (session !== version) return;
        if (local) contents.push(local);
        return post({action:'preview', sources:contents.slice(0, sources.length),
          exceptions:contents.slice(sources.length), plain:subdomains.checked ? 'subdomains' : 'exact'});
      }, showReport);
    }
    function showReport(data) {
      ticket = data.ticket;
      showGateway(data.status);
      const {result, coverage, exceptions:applied, sources} = data.report;
      const counters = (entries) => node('div', 'imp-counters', ...Object.entries(entries).map(([key, n]) =>
        node('span', 'imp-counter', text(key), node('b', '', String(n)))));
      report.append(row(node('strong', '', text('summary')), fingerprint(data.digest)),
        counters({exact:result.exact, wild:result.subdomain_patterns, duplicates:result.duplicates,
          redundant:result.redundant, skipped:coverage.unsupported_rules}),
        counters({removed:result.excepted, kept:applied.kept_inside_subdomain_blocks, unused:applied.unused}));
      const details = node('details', '', node('summary', '', text('details')));
      for (const source of sources) {
        details.append(hint(text('source', source)));
        for (const [reason, info] of Object.entries(source.unsupported)) {
          details.append(hint(reason + ' × ' + info.count + ' · ' + text('lines') + ' ' + info.lines.join(', ')));
        }
      }
      if (coverage.unsupported_rules) details.open = true;
      report.append(details);
      if (data.sample.length) report.append(hint(text('sample') + ' · ' + data.sample.join(', ')));
      if (data.exception_sample.length) report.append(hint(text('holes') + ' · ' + data.exception_sample.join(', ')));
      const target = input('text'), verdict = hint('');
      target.maxLength = 254;
      verdict.setAttribute('role', 'status');
      target.oninput = () => { verdict.textContent = ''; };
      const test = button(text('check'), () => {
        verdict.textContent = '';
        run(() => post({action:'check', ticket, target:target.value.trim()}), ({match}) => {
          verdict.textContent = [match.host, text(match.reason), match.rule, match.exception].filter(Boolean).join(' · ');
        });
      });
      report.append(row(field('target', target), test), verdict);
      if (!result.patterns) { report.append(hint(text('empty'))); return; }

      if (!data.status.selected && !data.status.running && data.status.base.state !== 'unavailable') {
        const consent = input('checkbox');
        const select = button(text('select'), () => {
          if (!consent.checked || !ticket) return;
          run(() => post({action:'select', ticket, digest:data.digest, confirm:true}), result => {
            consent.checked = false;
            consent.disabled = select.disabled = true;
            showGateway(result);
            gateway.scrollIntoView({block:'nearest'});
          });
        });
        select.disabled = true;
        consent.onchange = () => { select.disabled = !consent.checked; };
        report.append(check('consent', consent), row(select));
      }
      const family = input('file'), note = hint('');
      family.accept = '.json,application/json';
      const save = button(text('download'), () => {
        run(() => post({action:'export', ticket, confirm:true}), result => download('blocklist.json', result.content));
      });
      const dns = button('AdGuard Home · DNS (.txt)', () => {
        run(() => post({action:'dns-export', ticket, confirm:true}), result => download('workbench-dns.txt', result.content));
      });
      const merge = button(text('merge'), () => {
        const file = family.files[0];
        note.textContent = '';
        run(async () => {
          if (!file || file.size > 128 * 1024) throw failure('invalid_base');
          const base = await read(file);
          if (session === version) return post({action:'policy', base, ticket, confirm:true});
        }, result => {
          note.textContent = text('merged', result.report);
          download('family-filtered.json', result.content);
        });
      });
      merge.disabled = true;
      family.onchange = () => { merge.disabled = !family.files.length; note.textContent = ''; };
      report.append(node('h3', '', text('family')), hint(text('privacy')), row(save, dns),
        row(field('policy', family), merge), note);
    }
    run(() => post({action:'status'}), showGateway);
  }
  document.addEventListener('pwb:language', close);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') close(); });
  window.addEventListener('pagehide', close);
  close();
})();
