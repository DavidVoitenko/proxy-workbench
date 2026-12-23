(() => {
  'use strict';
  const page = document.getElementById('page-gateway');
  if (!page) return;

  const label = (key, values) => uiLabel('sys.' + key, values);
  const restore = key => uiLabel('restoreOwn.' + key);
  const post = body => api('/api/system-proxy', body);
  const visible = () => currentTab === 'gateway' && !document.hidden;
  const validPort = value => Number.isInteger(value) && value > 0 && value <= 65535;
  const phases = ['off', 'starting', 'active', 'stopping', 'recovery', 'error'];
  function problem(code) {
    if (snapshot?.state === 'recovery' && !snapshot.personal_only) {
      switch (code) {
        case 'scope_changed': return 'otherScope';
        case 'settings_changed': return 'otherRoute';
        case 'session_busy': return 'sessionBusy';
        case 'invalid_recovery_journal':
        case 'unsafe_storage': return 'badRecord';
        case 'stale_review': return 'checkAgain';
        default: return 'cannotVerify';
      }
    }
    switch (code) {
      case 'gateway_unavailable': return 'gateway';
      case 'gateway_changed': return 'gateway';
      case 'watch_failed': return 'watch';
      case 'stale_review': return 'stale';
      case 'settings_changed':
      case 'scope_changed': return 'conflict';
      case 'read_failed':
      case 'unsupported_settings':
        if (snapshot?.personal_only) return snapshot.state === 'recovery' ? 'gnomeRestore' : 'gnomeUnavailable';
        return code === 'read_failed' ? 'error' : 'unavailable';
      default: return 'error';
    }
  }
  const explain = key => key === 'watch' ? restore('watch') : label(key);
  function node(tag, className = '') {
    const element = document.createElement(tag);
    element.className = className;
    return element;
  }
  function button(action) {
    const element = node('button', 'button light');
    element.type = 'button';
    element.id = 'system-proxy-' + action;
    element.addEventListener('click', () => perform(action));
    return element;
  }

  const panel = node('section', 'card');
  panel.id = 'system-proxy';
  const title = node('h2'), hint = node('p', 'hint'), status = node('p', 'hint');
  status.setAttribute('role', 'status');
  const controls = node('div', 'button-row');
  const choice = node('label', 'check-label'), consent = node('input'), publicText = node('span');
  consent.type = 'checkbox';
  consent.id = 'system-proxy-public';
  consent.autocomplete = 'off';
  choice.append(consent, publicText);
  const start = button('start'), stop = button('stop'), inspect = button('inspect'), recover = button('recover');
  controls.append(choice, start, stop);
  panel.append(title, hint, status, controls);
  page.querySelector('.page-heading').after(panel);

  const banner = node('div', 'card');
  banner.id = 'system-proxy-recovery';
  banner.hidden = true;
  banner.setAttribute('role', 'alert');
  const warning = node('strong'), actions = node('div', 'button-row');
  actions.append(warning, inspect, recover);
  banner.append(actions);
  document.querySelector('main > header').after(banner);

  let snapshot, errorKey = '', busy = false, timer, generation = 0;
  let plan, expiry;
  function clearPlan() {
    clearTimeout(expiry);
    plan = null;
  }
  const describe = () => label(plan.plan, {port:plan.port});
  function render() {
    const phase = snapshot?.state;
    const available = snapshot?.available === true;
    const idle = phase === 'off' || phase === 'error';
    const error = errorKey || ((phase === 'error' || phase === 'recovery') && snapshot.code
      ? problem(snapshot.code) : '');
    title.textContent = label('name');
    const personalOnly = snapshot?.personal_only === true;
    hint.textContent = [label('hint'), personalOnly && label('gnome')].filter(Boolean).join(' ');
    publicText.textContent = restore('public');
    start.textContent = restore('start');
    stop.textContent = label('stop');
    inspect.textContent = label('inspect');
    inspect.hidden = personalOnly;
    recover.textContent = label(plan?.plan === 'retire' ? 'finish' : 'recover');
    recover.hidden = !personalOnly && !plan;
    start.hidden = !idle;
    choice.hidden = !idle || personalOnly;
    stop.hidden = phase !== 'active';
    start.disabled = busy || !available || !idle;
    consent.disabled = start.disabled || personalOnly;
    stop.disabled = busy || stop.hidden;
    banner.hidden = phase !== 'recovery';
    inspect.disabled = busy || !available || banner.hidden || inspect.hidden;
    recover.disabled = busy || !available || banner.hidden || recover.hidden;
    warning.textContent = [label('recovery'), personalOnly && !available && label('gnomeRestore'),
      plan && describe(), error && explain(error)].filter(Boolean).join(' · ');
    const summary = !snapshot ? '' : idle && !available ? (snapshot.code === 'session_busy' && snapshot.holder === 'open_internet' ? label('heldByOpen', {tab:t('nav.unblock')}) :
      label(snapshot.code === 'session_busy' ? 'sessionBusy' : personalOnly ? 'gnomeUnavailable' : 'unavailable')) : label(phase, {port:snapshot.port});
    status.textContent = [summary, error && explain(error)].filter((s, i, all) => s && all.indexOf(s) === i).join(' · ');
  }
  function accept(value) {
    if (!phases.includes(value?.state) || typeof value.available !== 'boolean' ||
        (value.state === 'active' && !validPort(value.port))) throw new Error();
    if (snapshot?.state !== value.state) errorKey = '';
    if (value.state !== 'recovery' || !value.available || value.code) clearPlan();
    snapshot = {state:value.state, port:value.port, available:value.available, code:value.code, holder:value.holder,
                personal_only:value.personal_only === true};
    if (value.state !== 'off' && value.state !== 'error') consent.checked = false;
  }
  function schedule() {
    clearTimeout(timer);
    // Recovery can be confirmed from the banner on any tab. Follow it
    // through completion even if the state stream was temporarily unavailable.
    if (busy || document.hidden || (!visible() && !['stopping', 'recovery'].includes(snapshot?.state))) return;
    if (snapshot?.state === 'recovery') timer = setTimeout(refresh, 3000);
    if (snapshot?.state === 'active') timer = setTimeout(refresh, 3000);
    if (['starting', 'stopping'].includes(snapshot?.state)) timer = setTimeout(refresh, 650);
  }
  async function refresh() {
    if (busy) return;
    const ticket = ++generation;
    clearTimeout(timer);
    try {
      const result = await post({action:'status'});
      if (ticket !== generation) return;
      accept(result);
    } catch (error) {
      if (ticket !== generation) return;
      errorKey = problem(error.code);
    }
    render();
    schedule();
  }
  async function perform(action) {
    if (busy || document.hidden || (!['inspect', 'recover'].includes(action) && !visible())) return;
    if ({start, stop, inspect, recover}[action].disabled) return;
    const ticket = ++generation;
    clearTimeout(timer);
    busy = true;
    errorKey = '';
    if (action === 'inspect') clearPlan();
    const allow_public = !snapshot?.personal_only && consent.checked;
    render();
    try {
      let payload = {action};
      if (action === 'start') {
        const review = await post({action:'prepare', allow_public});
        if (ticket !== generation || !visible()) return;
        if (review?.available !== true || !['off', 'error'].includes(review.state) ||
            !validPort(review.port) || review.personal !== !allow_public ||
            typeof review.review !== 'string' || !review.review) throw new Error();
        const notice = (review.personal_only ? label('gnome') + '\n\n' : '') +
          (allow_public ? restore('public') + '\n\n' : '') +
          label('confirm', {port:review.port}) + '\n\n' + restore('consent');
        if (!window.confirm(notice)) return;
        payload = {action, confirm:true, review:review.review, allow_public};
      } else if (action === 'inspect') {
        const result = await post(payload);
        if (ticket !== generation || document.hidden) return;
        if (result?.plan === 'blocked' && typeof result.code === 'string') {
          snapshot.code = result.code;
          return;
        }
        if (!['restore', 'revert_saved', 'refresh', 'retire'].includes(result?.plan) ||
            !validPort(result.port) || typeof result.review !== 'string' || !result.review) throw new Error();
        snapshot.code = '';
        plan = result;
        expiry = setTimeout(() => {
          clearPlan();
          errorKey = 'checkAgain';
          render();
        }, 30000);
        return;
      } else if (action === 'recover') {
        if (snapshot.personal_only) {
          if (!window.confirm(label('askRestore'))) return;
        } else {
          if (!plan || !window.confirm(describe() + '\n\n' + label('approvePlan'))) return;
          payload.review = plan.review;
          clearPlan();
        }
        payload.confirm = true;
      }
      if (ticket !== generation) return;
      accept(await post(payload));
    } catch (error) {
      errorKey = problem(error.code);
    } finally {
      consent.checked = false;
      busy = false;
      render();
      schedule();
    }
  }

  function follow() {
    ++generation;
    clearTimeout(timer);
    if (document.hidden) clearPlan();
    consent.checked = false;
    if (visible() || (!document.hidden && ['recovery', 'stopping'].includes(snapshot?.state))) refresh();
  }
  document.addEventListener('pwb:tab', follow);
  document.addEventListener('visibilitychange', follow);
  document.addEventListener('pwb:language', () => {
    ++generation;
    consent.checked = false;
    render();
    schedule();
  });
  // Reuse the app's normal state updates for off-tab recovery and tray actions.
  document.addEventListener('pwb:state', () => {
    const next = state.system_proxy;
    if (busy || !next || (snapshot && next.state === snapshot.state && next.available === snapshot.available &&
        next.port === snapshot.port && next.code === snapshot.code)) return;
    try { accept(next); } catch { return; }
    render();
    schedule();
  });
  window.addEventListener('pagehide', () => { ++generation; clearTimeout(timer); clearPlan(); consent.checked = false; });
  render();
  refresh();
})();
