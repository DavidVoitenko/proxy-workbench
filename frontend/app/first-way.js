// The better way of each newly opened site: two ticks that are saved at once, and the list of ways.
// The service compares and forgets. This page only shows what it has found out.
function setupFirstWay(refresh) {
  const box = $('ob-first-way');
  if (!box) return () => {};
  const el = id => $('ob-first-way-' + id);
  const label = (key, values) => uiLabel('firstWay.' + key, values);
  const ticks = {first_way: el('on'), first_way_blocked: el('blocked')};
  const waits = {country: 'waitCountry', protected: 'waitProtected', without_server: 'waitWithout', others: 'waitOthers',
    programs: 'waitPrograms', weak: 'waitWeak'};
  const together = document.createElement('p');
  together.className = 'hint';
  el('list').before(together);
  let shown = null, asked = {}, busy = false, failed = false;
  const write = (node, text) => {
    if (node.textContent !== text) node.textContent = text;
  };
  const names = value => Array.isArray(value) ? value.filter(item => typeof item === 'string') : [];
  const time = found => found?.ok === true
    ? uiLabel('netUi.video.ms', {value: new Intl.NumberFormat(lang).format(Math.max(0, Number(found.ms) || 0))}) : label('closed');

  async function send(fields) {
    if (busy) return;
    busy = true;
    render();
    try {
      failed = (await api('/api/unblock', fields, {timeoutMs: 15000}))?.ok !== true;
      await refresh();
    } catch {
      failed = true;
    } finally {
      busy = false;
      asked = {};
      render();
    }
  }

  function row(site, text, action, keep) {
    const item = document.createElement('li'), name = document.createElement('b'), more = document.createElement('small');
    const button = document.createElement('button');
    name.textContent = site;
    name.dir = 'ltr';
    more.textContent = text;
    button.type = 'button';
    button.className = 'button light compact';
    button.textContent = label(action);
    button.setAttribute('aria-label', label(action) + ': ' + site);
    button.disabled = busy;
    button.addEventListener('click', () => send({action: 'first_way.keep', site, keep}));
    item.append(name, more, button);
    return item;
  }

  function render() {
    box.hidden = !shown;
    if (!shown) return;
    const on = asked.first_way ?? shown.enabled === true;
    ticks.first_way.checked = on;
    ticks.first_way_blocked.checked = asked.first_way_blocked ?? shown.blocked === true;
    for (const tick of Object.values(ticks)) tick.disabled = busy;
    el('more').hidden = !on;
    el('blocked-box').hidden = shown.usual === 'direct';        // There they open directly anyway.
    const failedText = failed ? label('failed') : '';
    write(el('message'), failedText);
    el('message').hidden = !failedText;
    if (!on) return;
    const items = Array.isArray(shown.items) ? shown.items.filter(item => typeof item?.site === 'string') : [];
    const kept = names(shown.kept), wait = waits[shown.paused], count = Number(shown.waiting) || 0;
    const stateText = wait ? label(wait) : count ? label('asking', {count}) : items.length ? '' : label('empty');
    write(el('state'), stateText);
    el('state').hidden = !stateText;
    el('forget').hidden = !items.length;
    el('forget').disabled = busy;
    el('forget').parentElement.hidden = !items.length;
    const list = el('list'), signature = JSON.stringify([lang, busy, kept, items.map(item => [item.site, item.way, item.direct, item.vpn])]);
    if (list.dataset.signature === signature) return;
    list.dataset.signature = signature;
    list.hidden = !items.length && !kept.length;
    together.hidden = !items.length;
    write(together, label('together'));
    list.replaceChildren(
      ...items.map(item => row(item.site, label(item.way === 'direct' ? 'goesDirect' : 'goesVpn',
        {direct: time(item.direct), vpn: time(item.vpn)}), 'keep', true)),
      ...kept.map(site => row(site, label('kept'), 'again', false)));
  }

  for (const [name, tick] of Object.entries(ticks)) {
    tick.addEventListener('change', () => {
      asked = {[name]: tick.checked};
      send({action: 'save_options', [name]: tick.checked});
    });
  }
  el('forget').addEventListener('click', () => send({action: 'first_way.forget'}));
  document.addEventListener('pwb:language', render);
  return reply => {
    globalThis.pwbSiteDoctor?.();       // It reads the same state, see site-doctor.js.
    shown = reply?.first_way && typeof reply.first_way === 'object' ? reply.first_way : null;
    render();
  };
}
