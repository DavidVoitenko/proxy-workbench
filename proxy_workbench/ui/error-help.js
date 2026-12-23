(() => {
  'use strict';
  const open = document.getElementById('recent-errors');
  if (!open) return;
  const text = (key, vars) => uiLabel('helpErrors.' + key, vars);
  const maxAge = 15 * 60 * 1000;
  let entries = [], expiry, selected;
  function element(tag, value, cls) {
    const node = document.createElement(tag);
    if (value) node.textContent = value;
    if (cls) node.className = cls;
    return node;
  }
  const dialog = document.getElementById('recent-errors-dialog');
  const title = document.getElementById('recent-errors-title');
  if (!dialog || !title) return;
  const close = element('button', '', 'button light');
  const clear = element('button', '', 'button light');
  close.type = clear.type = 'button';
  close.onclick = () => dialog.close();
  clear.onclick = () => {
    entries = [];
    selected = null;
    render();
    close.focus();
  };
  const top = element('div', '', 'card-title');
  top.append(title, close);
  const note = element('p', '', 'hint');
  const history = element('div');
  dialog.append(top, note, history, clear);


  // Convert the request name immediately. Never retain a path, query, payload,
  // server prose, exception, credential, ID or reference to a network response.
  function areaOf(path) {
    if (/^\/api\/(?:personal\/vpn|vpn-|grants-|phone-|device-|observe-|host-vpn|tailnet-)/.test(path)) return 'devices';
    if (/^\/api\/(?:personal|provider-|purchase-|renewal-)/.test(path)) return 'private';
    if (/^\/api\/(?:gateway|group-|system-proxy|connection-review)/.test(path)) return 'gateway';
    if (/^\/api\/(?:results|export|attempt-report|download)/.test(path)) return 'results';
    if (/^\/api\/(?:source|import|catalog|gallery)/.test(path)) return 'import';
    if (/^\/api\/(?:settings|views|workspace|profile|tray)/.test(path)) return 'settings';
    if (/^\/api\/(?:job|scan|check|start|desktop-batch|collection-find|outage)/.test(path)) return 'jobs';
    return 'request';
  }
  const aliases = {
    session_required:'session', E_AUTH_EXPIRED:'session', E_AUTH_REVOKED:'session',
    E_AUTH_RATE_LIMITED:'rate', provider_rate:'rate', check_cooldown:'rate', cooldown:'rate',
    busy:'busy', E_STATE_JOB_RUNNING:'busy', E_CONFLICT_BUSY:'busy', explanation_busy:'busy',
    invalid_plan:'plan', invalid_target:'plan', invalid_profile:'plan', invalid_scope:'plan',
    preview_expired:'changed', check_selection_changed:'changed', check_profile_changed:'changed',
    stale:'changed', stale_record:'changed', stale_review:'changed', stale_trial:'changed',
    invalid_selection:'changed', changed:'changed', selection_changed:'changed', scope_changed:'changed',
    collection_changed:'changed', measurement_changed:'changed', E_CONFLICT_REVISION:'changed',
    E_CONFLICT_ACCESS_REVISION:'changed', E_STALE_SELECTION:'changed',
    vault_locked:'store', vault_unavailable:'store', vault_password:'store',
    vault_unauthorized:'store', E_SECRET_VAULT_LOCKED:'store',
    storage_failed:'storage', storage_unavailable:'storage', E_DATA_BACKUP_FAILED:'storage',
    E_DATA_READ:'storage', E_DATA_WRITE:'storage', vault_write:'storage',
    invalid_request:'invalid', invalid_limit:'invalid', invalid_source:'invalid',
    invalid_size:'limit', limit:'limit', budget_exhausted:'limit', E_LIMIT_BODY:'limit',
    E_LIMIT_BUDGET:'limit', E_LIMIT_QUEUE:'limit', too_many_rows:'limit',
    LOCAL_TIMEOUT:'timeout', LOCAL_DISCONNECTED:'offline', LOCAL_INVALID_REPLY:'badReply',
    LOCAL_ERROR:'unknown'
  };
  // The saved language pack can still be loading when the first request fails.
  // Classify against the built-in catalog and translate only when displaying.
  function catalogCode(code) {
    return /^[A-Z][A-Z0-9_]{0,63}$/.test(code) &&
      Object.hasOwn(messages.en, 'workspace.failure.' + code + '.title');
  }
  function classify(code, status) {
    if (Object.hasOwn(aliases, code)) return aliases[code];
    if (catalogCode(code)) return 'catalog';
    if (code === 'HTTP_429' || status === 429) return 'rate';
    if (code === 'HTTP_407' || status === 407) return 'proxyAuth';
    if (status === 401 || status === 403 || code === 'HTTP_403' || code === 'HTTP_401') return 'access';
    if (status === 408 || status === 504) return 'timeout';
    if (status === 413) return 'limit';
    if (status === 409) return 'changed';
    if (status === 400 || status === 422) return 'invalid';
    if (status >= 500) return 'service';
    return 'unknown';
  }
  function advice(item) {
    const {code, kind} = item;
    if (kind === 'catalog') {
      const key = 'failure.' + code;
      return [uiLabel(key + '.title'), uiLabel(key + '.action')];
    }
    const hint = key => t('targetHealth.tip.' + key);
    switch (kind) {
      case 'session': return [text('expired'), t('error.session')];
      case 'busy': return [text('busy'), text('wait')];
      case 'plan': return [text('plan'), t('plan.incomplete')];
      case 'changed': return [text('changed'), text('reselect')];
      case 'storage': return [text('storage'), t('error.storage')];
      case 'store': return [text('privateStore'), text('unlock')];
      case 'rate': return [text('service'), hint('rate_limit')];
      case 'limit': return [text('limit'), text('smaller')];
      case 'access': return [text('credentials'), text('permission')];
      case 'proxyAuth': return [t('targetHealth.proxy_auth'), hint('proxy_auth')];
      case 'invalid': return [text('invalid'), serverCodeText(code) || t('error.input')];
      case 'timeout': return [t('error.timeout'), text('reconnect')];
      case 'offline': return [text('disconnected'), text('reconnect')];
      case 'badReply': return [text('invalidReply'), text('reconnect')];
      case 'service': return [text('service'), hint('http_5xx')];
      default: return [serverCodeText(code) || text('unknown'), text('report')];
    }
  }
  function trim() {
    clearTimeout(expiry);
    const now = Date.now();
    entries = entries.filter(row => now >= row.at && now - row.at < maxAge);
    if (!entries.includes(selected)) selected = entries[0] || null;
    if (entries.length) expiry = setTimeout(render, Math.max(50, entries.at(-1).at + maxAge - now));
  }
  function record(path, value, status=0, retryAt=0, line=0) {
    const known = typeof value === 'string' && value.length <= 64 &&
      (Object.hasOwn(aliases, value) || catalogCode(value) || serverCodeText(value));
    // The open internet page explains its refusals next to the button, and this panel has no words for them.
    if (!known && value && path === '/api/unblock') return;
    const code = known ? value : 'UNCLASSIFIED';
    const area = areaOf(path);
    if (!Number.isInteger(status) || status < 100 || status > 599) status = 0;
    const kind = classify(code, status);
    const retry = Number.isFinite(retryAt) && retryAt > 0 && retryAt < 253402300800 ? retryAt : 0;
    const row = area === 'import' && Number.isSafeInteger(line) && line > 0 && line <= 1000000 ? line : 0;
    const now = Date.now();
    const last = entries[0];
    if (last && last.code === code && last.kind === kind && last.area === area &&
        last.status === status && last.line === row && now >= last.at && now - last.at < 30000) {
      last.count++;
      last.at = now;
      last.retry = retry;
    } else {
      entries.unshift({area, kind, status, code, line:row, retry, count:1, at:now});
      entries.length = Math.min(20, entries.length);
    }
    render();
  }
  function copyAction(row, reason, next) {
    // All fields here come from the closed vocabulary in record() or a number.
    // In particular no request URL, response body or exception can reach the clipboard.
    const action = element('div', '', 'button-row');
    const copy = element('button', uiLabel('issue.copy'), 'button light');
    copy.type = 'button';
    const feedback = element('span', '', 'hint');
    feedback.setAttribute('role', 'status');
    const fallback = element('textarea');
    fallback.hidden = fallback.readOnly = true;
    fallback.rows = 7;
    fallback.spellcheck = false;
    fallback.setAttribute('aria-label', text('code'));
    copy.onclick = async () => {
      if (!entries.includes(row) || Date.now() - row.at >= maxAge || !dialog.open) {
        render();
        return;
      }
      const payload = JSON.stringify({
        time: new Date(row.at).toISOString(), area:row.area, code:row.code || 'UNCLASSIFIED',
        http_status:row.status || null, import_line:row.line || null, occurrences:row.count,
        reason, next
      }, null, 2);
      copy.disabled = true;
      try {
        await navigator.clipboard.writeText(payload);
        fallback.value = '';
        fallback.hidden = true;
        feedback.textContent = t('results.copied');
      } catch {
        if (!dialog.open || !copy.isConnected) return;
        feedback.textContent = uiLabel('issue.manual');
        fallback.value = payload;
        fallback.hidden = false;
        fallback.focus();
        fallback.select();
      } finally {
        copy.disabled = false;
      }
    };
    action.append(copy, feedback, fallback);
    // The other kinds say what the reader can do about them.
    if (['unknown', 'service', 'badReply', 'storage'].includes(row.kind) && globalThis.problemLink) action.append(problemLink(row.area, row.code));
    return action;
  }
  function render() {
    trim();
    open.hidden = !entries.length;
    open.textContent = open.title = text('open', {count:entries.length});
    if (!dialog.open) return;
    title.textContent = text('title');
    close.textContent = t('common.close');
    note.textContent = text('info');
    clear.textContent = text('clear');
    clear.hidden = !entries.length;
    const focus = history.contains(document.activeElement) ? document.activeElement?.closest('details') : null;
    const focusItem = focus ? focus._row : null;
    history.replaceChildren();
    if (!entries.length) history.append(element('p', text('empty')));
    for (const row of entries) {
      const details = element('details', '', 'advanced-accordion');
      const [reason, next] = advice(row);
      const time = new Date(row.at).toLocaleTimeString(lang);
      const summary = element('summary', time + ' · ' + text(row.area) + ' · ' + reason);
      const body = element('div', '', 'accordion-content');
      details._row = row;
      details.open = selected === row;
      details.addEventListener('toggle', () => {
        if (!details.isConnected || !details.open) return;
        selected = row;
        for (const other of history.children) if (other !== details) other.open = false;
      });
      body.append(element('strong', text('next')), element('p', next));
      if (row.line) body.append(element('p', t('fix.first', {line:row.line})));
      if (row.retry * 1000 > Date.now()) {
        body.append(element('p', text('delay', {time:new Date(row.retry * 1000).toLocaleString(lang)})));
      }
      const fields = [text(row.area), row.code, row.status ? 'HTTP ' + row.status : '',
        row.count > 1 ? text('count', {count:row.count}) : ''].filter(Boolean);
      body.append(element('strong', text('code')), element('p', fields.join(' · '), 'hint'));
      body.append(copyAction(row, reason, next));
      details.append(summary, body);
      history.append(details);
      if (focusItem === row) summary.focus({preventScroll:true});
    }
  }
  function show() {
    selected = entries[0] || null;
    if (!dialog.open) dialog.showModal();
    render();
    close.focus();
  }
  open.addEventListener('click', show);
  dialog.addEventListener('close', () => history.replaceChildren());
  document.addEventListener('pwb:language', render);
  window.addEventListener('pagehide', () => {
    entries = [];
    if (dialog.open) dialog.close();
    render();
  });
  window.pwbErrorHelp = Object.freeze({record, show});
})();
