// One-button self-check, hotel Wi-Fi sign-in, simulated break check and programs going past the VPN.
// Mounts its own section without touching unblock.js or unblock.html.
(() => {
  const panel = $('ob-health');
  if (!panel) return;
  const label = (key, values) => uiLabel('unblock.health.' + key, values);
  const el = id => $('ob-health-' + id);

  let lastView = null;
  let lastReport = null;
  let lastSignIn = null;
  let lastBreak = null;
  let lastOutside = null;
  let busy = '';
  let signInBtn = null;
  let signInTimer = null;

  function make(tag, cls = '', text = '') {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  function mountPanel() {
    const anchor = $('ob-home') || $('ob-main');
    if (anchor && anchor.parentElement && panel.parentElement !== anchor.parentElement) {
      anchor.after(panel);
    }
    panel.hidden = false;
  }

  function mountEntrances() {
    // Entrance 1: from "Not yet" trouble buttons (#ob-helps)
    const helps = $('ob-helps');
    if (helps && !$('ob-health-from-helps')) {
      const btn = make('button', 'ob-glass ob-place');
      btn.type = 'button';
      btn.id = 'ob-health-from-helps';
      const chip = make('span', 'ob-chip ob-green');
      chip.setAttribute('aria-hidden', 'true');
      chip.textContent = '✓';
      const textWrap = make('span', 'ob-place-text');
      const title = make('b', '', label('title'));
      const sub = make('small', '', label('entranceSub'));
      textWrap.append(title, sub);
      btn.append(chip, textWrap);
      btn.addEventListener('click', () => openHealthPanel());
      helps.append(btn);
    }

    // Entrance 2: from "How it works" help page (#page-help)
    const helpTree = $('help-tree');
    if (helpTree && !$('ob-health-from-help')) {
      const card = make('section', 'card pw-health-entrance-card');
      card.id = 'ob-health-from-help';
      const body = make('div');
      const heading = make('h2', '', label('title'));
      const lead = make('p', 'hint', label('lead'));
      body.append(heading, lead);
      const btn = make('button', 'button light', label('run'));
      btn.type = 'button';
      btn.addEventListener('click', () => openHealthPanel(true));
      card.append(body, btn);
      helpTree.before(card);
    }

    // Sign-in button inside the main trouble card when reason === 'sign_in_first'
    const again = $('ob-again');
    if (again && !$('ob-signin-hero-btn')) {
      signInBtn = make('button', 'ob-go pw-health-signin-hero', label('signin.open'));
      signInBtn.type = 'button';
      signInBtn.id = 'ob-signin-hero-btn';
      signInBtn.hidden = true;
      signInBtn.addEventListener('click', () => runSignInStart(true));
      again.after(signInBtn);
    }
  }

  function refreshEntranceLabels() {
    const helpsBtn = $('ob-health-from-helps');
    if (helpsBtn) {
      const b = helpsBtn.querySelector('b');
      const s = helpsBtn.querySelector('small');
      if (b) b.textContent = label('title');
      if (s) s.textContent = label('entranceSub');
    }
    const helpCard = $('ob-health-from-help');
    if (helpCard) {
      const h = helpCard.querySelector('h2');
      const p = helpCard.querySelector('p');
      const b = helpCard.querySelector('button');
      if (h) h.textContent = label('title');
      if (p) p.textContent = label('lead');
      if (b) b.textContent = label('run');
    }
    if (signInBtn) signInBtn.textContent = label('signin.open');
  }

  function openHealthPanel(switchTab = false) {
    mountPanel();
    if (switchTab && typeof showTab === 'function') {
      showTab('unblock');
    }
    panel.open = true;
    panel.scrollIntoView({block: 'start'});
    el('run')?.focus({preventScroll: true});
  }

  async function call(action, fields = {}) {
    return api('/api/unblock', {action, ...fields}, {timeoutMs: 60000});
  }

  function isHiddenAddress() {
    const opts = lastView?.options || {};
    return Boolean(
      opts.hide_address
      || (opts.shield && opts.shield !== 'one')
      || lastView?.truth?.sealed === true
      || lastView?.session?.sites === 'closed'
    );
  }

  function updateConsentVisibility() {
    const wrap = el('consent-wrap');
    if (!wrap) return;
    wrap.hidden = !(isHiddenAddress() || lastReport?.direct_skipped);
  }

  function renderReport() {
    const firstBox = el('first');
    const firstBtn = el('first-btn');
    const rowsBox = el('rows');
    const copyBtn = el('copy');
    const reportBox = el('report-box');
    const reportText = el('report-text');
    if (!rowsBox) return;

    if (!lastReport) {
      if (firstBox) firstBox.hidden = true;
      if (copyBtn) copyBtn.hidden = true;
      if (reportBox) reportBox.hidden = true;
      rowsBox.replaceChildren();
      return;
    }

    rowsBox.replaceChildren(...(lastReport.rows || []).map(row => {
      const item = make('li', 'pw-health-row');
      item.dataset.level = row.level;
      item.dataset.item = row.item;
      const dot = make('span', 'pw-health-dot');
      dot.setAttribute('aria-hidden', 'true');
      const body = make('div', 'pw-health-row-body');
      const head = make('div', 'pw-health-row-head');
      head.append(
        make('b', '', label('item.' + row.item)),
        make('span', 'pw-health-badge', label('level.' + row.level))
      );
      body.append(head, make('p', '', label('msg.' + row.item + '.' + row.code, row.extra || {})));
      item.append(dot, body);
      return item;
    }));

    const first = lastReport.first_issue;
    if (firstBox) {
      firstBox.hidden = false;
      el('summary').textContent = first
        ? label('summary.first', {item: label('item.' + first.item), text: label('msg.' + first.item + '.' + first.code, first.extra || {})})
        : label('summary.ok');
      const action = lastReport.first_action;
      if (action && action.action && action.action !== 'none') {
        firstBtn.hidden = false;
        firstBtn.textContent = label('btn.' + action.action);
        firstBtn.onclick = () => performHealthAction(action.action);
      } else {
        firstBtn.hidden = true;
        firstBtn.onclick = null;
      }
    }

    if (copyBtn) copyBtn.hidden = false;
    if (reportBox) reportBox.hidden = false;
    if (reportText) reportText.textContent = lastReport.plain_text || '';
    updateConsentVisibility();
  }

  function openUnblockTarget(id) {
    if (typeof showTab === 'function') {
      showTab('unblock');
    }
    const target = $(id);
    if (!target) return false;
    document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab: 'unblock', target}}));
    return true;
  }

  function openHelpSection(id) {
    if (typeof showTab === 'function') {
      showTab('help');
    }
    const target = $(id);
    if (!target) return false;
    queueMicrotask(() => {
      target.scrollIntoView({behavior: 'smooth', block: 'start'});
    });
    return true;
  }

  async function performHealthAction(action) {
    if (action === 'open_sign_in') return runSignInStart(true);
    if (action === 'open_clock') {
      const reply = await call('clock.open');
      if (!reply?.ok) toast?.(label('failed'), true);
      return reply;
    }
    if (action === 'check_network_consent') {
      const agree = el('agree');
      if (agree) agree.checked = true;
      return runHealthCheck(true);
    }
    if (action === 'open_networks' || action === 'open_vpn_settings' || action === 'open_repair') {
      openUnblockTarget('ob-repair');
      return;
    }
    if (action === 'open_closed_net') {
      openUnblockTarget('ob-entry');
      return;
    }
    if (action === 'open_keys') {
      if (!openUnblockTarget('ob-keys')) openUnblockTarget('ob-more-keys');
      return;
    }
    if (action === 'refresh_lists') {
      if (lastView?.options?.allow_public) {
        const reply = await call('public.collect', {consent: true});
        if (!reply?.ok) {
          toast?.(label('failed'), true);
          return reply;
        }
        return runHealthCheck(false);
      }
      openUnblockTarget('ob-free');
      return;
    }
    if (action === 'recover_settings') {
      await call('check.break_recover').catch(() => null);
      const reply = await call('recover');
      if (!reply?.ok) {
        toast?.(label('failed'), true);
        return reply;
      }
      return runHealthCheck(false);
    }
    if (action === 'start_connection' || action === 'install_core') {
      $('ob-connect')?.scrollIntoView({behavior: 'smooth', block: 'center'});
      $('ob-connect')?.focus({preventScroll: true});
      return;
    }
    if (action === 'open_guard') {
      openUnblockTarget('ob-guard');
      return;
    }
    if (action === 'open_storage') {
      openHelpSection('help-storage');
      return;
    }
    if (action === 'open_updates') {
      openHelpSection('version-settings');
      return;
    }
  }

  async function runHealthCheck(forceAgree = false) {
    if (busy) return;
    busy = 'health';
    el('run').disabled = true;
    try {
      const agree = forceAgree || Boolean(el('agree')?.checked);
      const reply = await call('health.check', {agree});
      if (reply?.ok) {
        lastReport = reply;
        renderReport();
      } else {
        toast?.(label('failed'), true);
      }
    } catch {
      toast?.(label('failed'), true);
    } finally {
      busy = '';
      el('run').disabled = false;
    }
  }

  function stopSignInPoll() {
    if (signInTimer !== null) {
      clearInterval(signInTimer);
      signInTimer = null;
    }
  }

  function startSignInPoll() {
    stopSignInPoll();
    signInTimer = setInterval(async () => {
      try {
        const reply = await call('sign_in.status');
        if (reply?.ok) {
          lastSignIn = reply;
          renderSignIn();
          if (!reply.active) stopSignInPoll();
        } else {
          stopSignInPoll();
        }
      } catch {
        stopSignInPoll();
      }
    }, 2000);
  }

  function renderSignIn() {
    const status = $('ob-signin-status');
    const startBtn = $('ob-signin-start');
    const stopBtn = $('ob-signin-stop');
    if (!status) return;
    if (!lastSignIn || lastSignIn.state === 'idle') {
      status.textContent = '';
      if (startBtn) startBtn.hidden = false;
      if (stopBtn) stopBtn.hidden = true;
      return;
    }
    const mins = Math.max(0, Math.ceil((lastSignIn.remaining_seconds || 0) / 60));
    if (lastSignIn.active) {
      status.textContent = lastSignIn.browser_found
        ? label('signin.running', {minutes: mins})
        : label('signin.noBrowser', {port: lastSignIn.port || ''});
      if (startBtn) startBtn.hidden = true;
      if (stopBtn) stopBtn.hidden = false;
    } else {
      status.textContent = label('signin.state.' + lastSignIn.state);
      if (startBtn) startBtn.hidden = false;
      if (stopBtn) stopBtn.hidden = true;
    }
  }

  async function runSignInStart(revealPanel = false) {
    if (busy) return;
    const agree = !isHiddenAddress() || window.confirm(label('signin.confirmHidden'));
    if (!agree) return;
    busy = 'signin';
    try {
      const reply = await call('sign_in.start', {agree});
      if (reply?.ok) {
        lastSignIn = reply;
        renderSignIn();
        if (revealPanel) {
          mountPanel();
          panel.open = true;
          $('ob-signin-box')?.scrollIntoView({behavior: 'smooth', block: 'center'});
        }
        if (reply.active) startSignInPoll();
        else stopSignInPoll();
      } else {
        toast?.(label('failed'), true);
      }
    } catch {
      toast?.(label('failed'), true);
    } finally {
      busy = '';
    }
  }

  async function runSignInStop() {
    stopSignInPoll();
    try {
      const reply = await call('sign_in.stop');
      if (reply?.ok) {
        lastSignIn = reply;
        renderSignIn();
      } else {
        toast?.(label('failed'), true);
      }
    } catch {
      toast?.(label('failed'), true);
    }
  }

  function renderBreak() {
    const box = $('ob-break-result');
    if (!box) return;
    if (!lastBreak) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    box.hidden = false;
    const verdict = make('b', '', label('break.verdict.' + lastBreak.status));
    const details = make('p', 'hint', ['ipv4', 'ipv6', 'dns'].map(ch =>
      label('break.channel', {name: ch.toUpperCase(), state: label('break.chState.' + (lastBreak.channels?.[ch] || 'unavailable'))})
    ).join(' · '));
    const nodes = [verdict, details];
    if (lastBreak.fixes?.length) {
      const fixText = lastBreak.fixes.map(item => label('break.fix.' + item)).join(', ');
      nodes.push(make('p', '', label('break.fixes', {settings: fixText})));
    }
    box.replaceChildren(...nodes);
  }

  async function runBreakCheck() {
    if (busy || !$('ob-break-confirm')?.checked) return;
    busy = 'break';
    const runBtn = $('ob-break-run');
    if (runBtn) runBtn.disabled = true;
    try {
      const reply = await call('check.break', {confirm: true});
      if (reply?.ok) {
        lastBreak = reply;
        renderBreak();
      } else if (reply?.code === 'not_running') {
        toast?.(label('break.needConnection'), true);
      } else {
        toast?.(label('failed'), true);
      }
    } catch {
      toast?.(label('failed'), true);
    } finally {
      busy = '';
      if (runBtn) runBtn.disabled = !$('ob-break-confirm')?.checked;
    }
  }

  function renderOutside() {
    const status = $('ob-outside-status');
    const list = $('ob-outside-list');
    const whole = $('ob-outside-whole');
    if (!status || !list) return;
    if (!lastOutside) {
      status.textContent = '';
      list.replaceChildren();
      if (whole) whole.hidden = true;
      return;
    }
    if (lastOutside.limited) {
      status.textContent = label('outside.limited');
      list.replaceChildren();
      if (whole) whole.hidden = true;
      return;
    }
    const items = lastOutside.programs || [];
    const appsMode = lastOutside.apps_mode || lastView?.options?.apps_mode || 'direct';
    status.textContent = items.length ? label('outside.found', {count: items.length}) : label('outside.none');
    if (whole) whole.hidden = !items.length || lastOutside.device || !lastOutside.can_device;
    list.replaceChildren(...items.map(prog => {
      const row = make('li', 'pw-health-outside-item');
      row.append(make('b', '', prog.name));
      if (prog.can_rule && lastOutside.can_rules && prog.path) {
        let btnLabel = '';
        let onClick = null;
        if (prog.in_direct_rules) {
          btnLabel = label('outside.removeRule');
          onClick = () => runOutsideRule(prog);
        } else if (appsMode === 'only') {
          btnLabel = label('outside.addRule');
          onClick = () => runOutsideRule(prog);
        } else {
          btnLabel = label('outside.openRules');
          onClick = () => openUnblockTarget('ob-routes');
        }
        const btn = make('button', 'button light compact', btnLabel);
        btn.type = 'button';
        btn.addEventListener('click', onClick);
        row.append(btn);
      }
      return row;
    }));
  }

  async function runOutsideCheck() {
    if (busy) return;
    busy = 'outside';
    try {
      const reply = await call('outside.check');
      if (reply?.ok) {
        lastOutside = reply;
        renderOutside();
      } else {
        toast?.(label('failed'), true);
      }
    } catch {
      toast?.(label('failed'), true);
    } finally {
      busy = '';
    }
  }

  async function runOutsideRule(prog) {
    const current = [...(lastView?.options?.direct_apps || [])];
    const next = prog.in_direct_rules
      ? current.filter(item => item !== prog.path)
      : [...new Set([...current, prog.path])];
    const reply = await call('save_options', {direct_apps: next});
    if (!reply?.ok) {
      toast?.(label('failed'), true);
      return;
    }
    if (lastView?.options) lastView.options.direct_apps = next;
    await runOutsideCheck();
  }

  function wire() {
    el('run')?.addEventListener('click', () => runHealthCheck(false));
    el('copy')?.addEventListener('click', async () => {
      if (!lastReport?.plain_text) return;
      try {
        await navigator.clipboard.writeText(lastReport.plain_text);
        toast?.(label('copied'));
      } catch {
        toast?.(label('failed'), true);
      }
    });
    $('ob-signin-start')?.addEventListener('click', () => runSignInStart(false));
    $('ob-signin-stop')?.addEventListener('click', runSignInStop);
    $('ob-break-confirm')?.addEventListener('change', event => {
      const runBtn = $('ob-break-run');
      if (runBtn) runBtn.disabled = !event.target.checked || busy === 'break';
    });
    $('ob-break-run')?.addEventListener('click', runBreakCheck);
    $('ob-outside-run')?.addEventListener('click', runOutsideCheck);
    $('ob-outside-whole')?.addEventListener('click', async () => {
      const reply = await call('start', {device: true});
      if (!reply?.ok) toast?.(label('failed'), true);
    });
  }

  globalThis.pwbOpenHealth = openHealthPanel;
  globalThis.pwbHealthState = view => {
    lastView = view;
    mountPanel();
    mountEntrances();
    updateConsentVisibility();
    if (signInBtn) {
      const needsSignIn = view?.session?.reason === 'sign_in_first' && view?.session?.phase !== 'connected';
      signInBtn.hidden = !needsSignIn;
    }
  };

  document.addEventListener('pwb:language', () => {
    refreshEntranceLabels();
    renderReport();
    renderSignIn();
    renderBreak();
    renderOutside();
  });

  mountPanel();
  mountEntrances();
  wire();
})();
