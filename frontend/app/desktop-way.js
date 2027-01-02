// A Linux desktop whose proxy settings only some browsers follow. This page knows which browser it is open in.
function createDesktopWay({el, label, node, button, write, act, work, view, session, quoted, connected}) {
  const agent = navigator.userAgent, own = /Firefox\//.test(agent) ? 'firefox' : /Chrom(e|ium)\//.test(agent) ? 'chrome' : '';
  const names = {firefox: 'Firefox', chrome: 'Chrome, Chromium, Edge'};
  const way = () => connected() && session().device !== true && view()?.desktop_way || null;
  const card = node('div', 'ob-review ob-glass'), text = node('p'), actions = node('div', 'ob-actions'), hint = node('p', 'hint');
  card.id = 'ob-desktop-way';
  card.hidden = true;
  card.setAttribute('role', 'status');
  const whole = button('check.whole', () => el('device-switch').click());
  const apart = button('', () => work('main', () => act('desktop.window')));
  actions.append(whole, apart);
  card.append(text, actions, hint);
  el('shield').after(card);

  /** Whether the browser of this page goes past the connection. Nobody else can see that. */
  const past = () => session().sites !== 'closed' && Boolean(own && way()?.[own] === false);
  function render() {
    const found = way(), direct = session().sites === 'direct', follows = found && !direct ? Object.keys(names).filter(name => found[name]) : [];
    // Without the other browser on this computer nobody goes past, and there is nothing to say.
    card.hidden = !found || session().sites === 'closed' || !past() && !direct && !found.window;
    if (card.hidden) return;
    write(text, !follows.length ? label('desktopWay.none') : label(past() ? 'desktopWay.this' : 'desktopWay.other',
      {browser: quoted(found.window), names: quoted(follows.map(name => names[name]).join(', '))}));
    write(whole, label('check.whole'));
    whole.hidden = view()?.capabilities?.device !== true;
    apart.hidden = hint.hidden = !found.window;
    write(apart, found.window ? label('desktopWay.window', {browser: quoted(found.window)}) : '');
    write(hint, label('desktopWay.windowHint'));
  }
  return {past, render};
}
