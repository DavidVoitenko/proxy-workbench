// Pause, the server from before and the icon next to the clock. `kit` is described in `unblock.js`, where the cards are made.
function createDeskControls(kit) {
  const {el, label, write, act, task, work, notice, state, session, clockTime} = kit;
  const click = (id, run) => el(id).addEventListener('click', run);
  const slot = kit.slot('desk');
  // On the first screen, among its other rows. The page of the pause goes to the other pages.
  slot.before(el('silent'));
  el('pills').prepend(el('previous'), el('pause-open'));
  el('panel-body').append(el('pause'));
  el('tip').after(el('tray-offer'));

  // ---- The pause ----------------------------------------------------------------
  const lengths = [...el('pause-times').querySelectorAll('[data-minutes]')];
  let asked = 0;                                  // The length that waits for the answer of a person who wants to stay hidden.
  function choose(minutes, agree = false) {
    if (state()?.pause?.asks && !agree) {
      asked = minutes;
      render();
      return el('pause-no').focus({preventScroll: true});      // Enter pressed once more must not open the address.
    }
    asked = 0;
    return work('pause', async () => {
      await act('pause.start', {minutes, ...(agree && {agree})});
      kit.goTo('', false, true);
    });
  }
  for (const item of lengths) item.addEventListener('click', () => choose(Number(item.dataset.minutes)));
  click('pause-yes', () => choose(asked, true));
  click('pause-no', () => {
    const minutes = asked;
    asked = 0;
    render();
    lengths.find(item => Number(item.dataset.minutes) === minutes)?.focus({preventScroll: true});
  });
  click('pause-off', () => work('pause', () => act(state()?.pause?.kind === 'off' ? 'pause.cancel' : 'pause.later')));
  // The menu next to the clock cannot ask a question, so it opens the page with it. Any page on the internet can open this
  // address too, so it never starts a pause by itself.
  let wanted = Number(/^pause-(5|15|60)$/.exec(new URL(location.href).searchParams.get('ob') || '')?.[1]) || 0;

  function renderPause() {
    const pause = state()?.pause || {}, resting = kit.paused(), off = pause.kind === 'off';
    el('pause-open').hidden = !(pause.can && session().phase === 'connected');
    write(el('pause-soon'), off ? label('pause.offAt', {time: clockTime(pause.until)}) : '');
    if (!pause.can || !pause.asks) asked = 0;
    el('pause-ask').hidden = !asked;
    el('pause-times').hidden = Boolean(asked) || !pause.can;
    for (const item of lengths) item.disabled = !pause.can || kit.busy('pause');
    // The tools lead here without a connection too. A reason stands there instead of buttons that do nothing.
    const why = pause.can ? kit.tools().wifi?.running === true && 'pause.wifi' : pause.shared ? 'pause.shared' : session().phase !== 'connected' && 'ip.off';
    el('pause-why').hidden = !why;
    write(el('pause-why'), why ? label(why) : '');
    const hideOff = Boolean(asked) || resting || !pause.can;
    el('pause-off').hidden = hideOff;
    el('pause-later').hidden = hideOff;
    el('pause-off-hint').hidden = off || hideOff;
    write(el('pause-off'), label(off ? 'pause.offCancel' : 'pause.off60'));
    el('pause-off-at').hidden = !off;
    write(el('pause-off-at'), off ? label('pause.offAt', {time: clockTime(pause.until)}) : '');
    if (wanted && state()) {
      const minutes = wanted;
      wanted = 0;
      if (pause.can && !resting) {
        kit.openSection('pause');
        if (pause.asks) choose(minutes);
      }
    }
  }

  // ---- The server from before ----------------------------------------------------
  click('previous', () => work('main', async () => {
    try {
      await task('countries.back');
      notice('main', {key: 'previous.done', tone: 'good'});
    } catch (error) {
      if (!['node_unavailable', 'no_other_server'].includes(error?.code)) throw error;
      notice('main', {key: 'previous.gone'});
    }
  }));
  function renderPrevious() {
    const found = state()?.previous;
    el('previous').hidden = !found || session().phase !== 'connected';
    write(el('previous-name'), !found ? '' : found.own && found.name ? kit.quoted(found.name) : /^[A-Z]{2}$/.test(found.country || '') ? kit.countryName(found.country) : '');
  }

  // ---- A silent server in the game mode: nothing goes on by itself, so the reason stands on the first page ----------
  const answer = choice => work('main', () => act('game.answer', {choice}));
  click('silent-switch', () => answer('switch'));
  click('silent-wait', () => answer('wait'));
  click('silent-stop', () => work('main', () => act('stop')));
  function renderSilent() {
    const silent = !kit.paused() && state()?.game?.silent;      // Its card says that the protection is still on. In a pause it is not.
    el('silent').hidden = !silent;
    write(el('silent-text'), silent ? uiLabel('gameUi.silent.' + (silent.waiting ? 'waiting' : 'text'), {name: kit.quoted(silent.name || uiLabel('gameUi.silent.unknownServer'))}) : '');
    el('silent-wait').hidden = silent?.waiting === true;
  }

  // ---- The icon next to the clock ------------------------------------------------
  // Nothing appears there without a press, neither for a new person nor after an update.
  const CLOSED = 'proxy-workbench-tray-offer';
  let tray = null, reading = false, pressed = false, timer;
  const closed = () => { try { return localStorage.getItem(CLOSED) === 'no'; } catch { return false; } };
  async function look(payload = {action: 'status'}) {
    if (reading) return;
    reading = true;
    try {
      const reply = await api('/api/tray-settings', payload, {timeoutMs: 15000});
      tray = reply?.ok ? reply : {...tray, status: reply?.code === 'desktop_required' ? 'desktop_required' : 'failed'};
    } catch { tray = {...tray, status: 'failed'}; } finally { reading = false; }
    clearTimeout(timer);
    // The icon comes up on a thread of its own, and a panel may take some seconds to accept it.
    if (tray.status === 'starting') timer = setTimeout(look, 1000);
    renderTray();
  }
  click('tray-offer-yes', () => {
    if (!tray) return;
    pressed = true;
    tray = {...tray, status: 'starting'};
    renderTray();
    // The choices about the start with the computer stay as they are.
    look({action: 'save', enabled: true, autostart: tray.autostart === true, gateway: tray.gateway === true, confirmed: true});
  });
  click('tray-offer-close', () => {
    try { localStorage.setItem(CLOSED, 'no'); } catch { /* Then it is asked again after a restart. */ }
    pressed = false;
    renderTray();
    el('connect').focus({preventScroll: true});
  });
  const troubles = {display: 'display', packages: 'packages', backend: 'backend', icon: 'icon', disabled: 'disabled', explorer: 'failed', failed: 'failed', desktop_required: 'desktopRequired'};
  function renderTray() {
    const on = session().phase === 'connected';
    if (on && tray === null && !reading) look();
    const status = tray?.status, wantedOne = pressed || tray?.enabled === true;
    const trouble = wantedOne && troubles[status];
    const offered = tray?.supported === true && !tray.enabled && status === 'off';
    const show = on && !closed() && (offered || pressed || Boolean(trouble));
    el('tray-offer').hidden = !show;
    if (!show) return;
    el('tray-offer-yes').hidden = !offered || pressed;
    write(el('tray-offer-text'), trouble ? label('trayOffer.none') + ' ' + uiLabel('trayPrefs.' + trouble) :
      status === 'starting' ? uiLabel('trayPrefs.starting') : status === 'running' ? label('trayOffer.done') : label('trayOffer.text'));
  }

  function render() {
    renderPause();
    renderPrevious();
    renderSilent();
    renderTray();
  }
  return {render, icon: {shown: () => tray?.status === 'running'}};
}
