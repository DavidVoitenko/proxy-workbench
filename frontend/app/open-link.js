// A file of OpenVPN, a server link that was clicked, and the switch that makes this app open such links.
// `kit` is described in `unblock.js`, where the cards are made.
function createOpenLink(kit) {
  const {el, label, node, write, notice, report, act, look, work, list, running, place} = kit;
  const LIMIT = 256 * 1024, MOST = 5;
  let file = null, turn = 0, link = null, seen = 0, asked = false, links = null;
  el('ways').querySelector('[data-ob-open="buy"]').after(el('links-open'));
  el('wg-conf-preview').after(el('ovpn-job'), el('ovpn'));
  el('panel-body').append(el('open-link'), el('links'));
  const chooser = el('wg-conf-file'), card = el('wg-conf');
  chooser.accept = '.conf,.ovpn,.crt,.cer,.pem,.key,.ca,.txt,.auth,.ta';
  chooser.multiple = true;

  // What is wrong with a file, in words. A code without a sentence here has one of the whole page.
  const FAULTS = {
    ovpn_script: 'script', ovpn_tap: 'tap', ovpn_static_key: 'staticKey', ovpn_server_file: 'serverFile', ovpn_key_elsewhere: 'keyElsewhere',
    ovpn_through_proxy: 'throughProxy', ovpn_code: 'code', ovpn_setting: 'setting', ovpn_files: 'files', ovpn_beside: 'files',
    ovpn_certificate: 'certificate', ovpn_certificate_expired: 'expired', ovpn_key: 'key', ovpn_key_password: 'keyPassword', ovpn_login: 'login',
    ovpn_no_remote: 'noServer', ovpn_not_file: 'notFile', ovpn_damaged: 'damaged', ovpn_tls_key: 'tlsKey', unsupported_cipher: 'cipher',
    invalid_server: 'noServer', invalid_port: 'noServer', file_too_large: 'large', empty_file: 'damaged',
  };
  const tell = error => {
    let name = FAULTS[error?.code];
    if (!name) return report('wg-conf', error);
    const detail = String(error.reason || '');
    if (name === 'setting' && !/^[a-z][a-z0-9-]{1,40}$/.test(detail)) name = 'settings';
    const day = /^\d{4}-\d\d-\d\d$/.test(detail) ? new Date(detail + 'T12:00').toLocaleDateString(lang) : '—';
    notice('wg-conf', {key: 'ovpn.err.' + name, tone: 'bad', values: () => ({name: detail, date: day})});
  };

  function server(item) {
    const box = node('div', 'ob-wg-server'), facts = node('dl', 'ob-facts');
    const code = /^[A-Z]{2}$/.test(item.country || '') ? item.country : '';
    if (item.name && item.name !== item.address) {
      const head = node('div', 'ob-wg-server-head'), title = node('strong', '', item.name);
      title.dir = 'auto';
      head.append(title);
      box.append(head);
    }
    const where = node('span', 'ob-wg-country'), flag = node('span', 'ob-flag'), address = node('span', 'ob-wg-addr', String(item.address || ''));
    kit.putFlag(flag, code);
    flag.classList.toggle('ob-globe', !code);
    where.append(flag, node('span', '', code ? kit.countryName(code) : label('wgConf.countryUnknown')));
    address.dir = 'ltr';
    for (const [key, value] of [['home.country', where], ['d.server', address], ['d.kind', node('span', '', String(item.method || ''))]]) {
      const cell = node('dd');
      cell.append(value);
      facts.append(node('dt', '', label(key)), cell);
    }
    box.append(facts);
    if (['unverified', 'plain'].includes(item.way)) box.append(node('p', 'ob-risk', label('openLink.' + item.way)));
    if (item.duplicate) box.append(node('p', 'hint', label('wgConf.alreadyAdded')));
    return box;
  }
  function servers(items, count) {
    const rest = count - Math.min(items.length, MOST);
    return [...items.slice(0, MOST).map(server), ...(rest > 0 ? [node('p', 'hint', label('openLink.more', {count: rest}))] : [])];
  }

  // ---- A file ----------------------------------------------------------------
  function drawFile() {
    el('ovpn').hidden = !file;
    if (!file) {
      el('ovpn-servers').replaceChildren();
      for (const id of ['ovpn-user', 'ovpn-password', 'ovpn-key']) el(id).value = '';
      return;
    }
    el('wg-conf-drop').hidden = true;
    el('ovpn-servers').replaceChildren(...servers(list(file.servers), list(file.servers).length));
    const notes = [...list(file.notes).filter(name => ['name_not_checked', 'old_cipher', 'many_servers'].includes(name)), ...(file.inside ? ['inside'] : [])];
    el('ovpn-notes').hidden = !notes.length;
    el('ovpn-notes').replaceChildren(...notes.map(name => node('li', '', label('ovpn.note.' + name))));
    for (const id of ['ovpn-user-box', 'ovpn-password-box']) el(id).hidden = !file.login;
    el('ovpn-key-box').hidden = !file.key_password;
    el('ovpn-ask').hidden = !file.login && !file.key_password;
    write(el('ovpn-ask'), label(file.login ? 'ovpn.ask' : 'ovpn.askKey'));
    write(el('ovpn-connect'), kit.withSize('connect')());
  }
  function forgetFile() {
    turn += 1;
    if (file?.confirm) act('openvpn.cancel', {confirm: file.confirm}).catch(() => {});
    if (file) el('wg-conf-drop').hidden = false;
    file = null;
    drawFile();
  }
  async function readFiles(chosen) {
    kit.clearConf();
    forgetFile();
    notice('wg-conf');
    const mine = turn, main = chosen.filter(item => /\.ovpn$/i.test(item.name));
    if (main.length > 1) return notice('wg-conf', {key: 'ovpn.err.one', tone: 'bad'});
    if (chosen.reduce((sum, item) => sum + item.size, 0) > LIMIT) return notice('wg-conf', {key: 'ovpn.err.large', tone: 'bad'});
    return work('wg-conf', async () => {
      try {
        const files = {};
        for (const item of chosen) if (item !== main[0]) files[item.name] = await item.text();
        const reply = await act('openvpn.preview', {text: await main[0].text(), name: main[0].name, files});
        if (mine !== turn || place() !== 'wg-conf') return void act('openvpn.cancel', {confirm: reply.confirm}).catch(() => {});
        file = reply;
        drawFile();
        if (file.login || file.key_password) el(file.login ? 'ovpn-user' : 'ovpn-key').focus();
      } catch (error) { tell(error); }
    });
  }
  /** Files with an .ovpn among them come here before the card of WireGuard sees them. */
  function mine(event, chosen) {
    if (!chosen.some(item => /\.ovpn$/i.test(item.name || ''))) {
      if (chosen.length) forgetFile();
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    for (const id of ['wg-conf-drop', 'wg-conf-preview']) el(id).classList.remove('ob-wg-drop-over');
    chooser.value = '';
    readFiles(chosen);
  }
  card.addEventListener('change', event => { if (event.target === chooser) mine(event, [...chooser.files]); }, true);
  card.addEventListener('drop', event => mine(event, [...event.dataTransfer?.files || []]), true);
  card.addEventListener('toggle', () => { if (!card.open) forgetFile(); });
  el('ovpn').addEventListener('dragover', event => event.preventDefault());
  function saveFile(connect) {
    if (!file?.confirm) return;
    if (file.login && (!el('ovpn-user').value.trim() || !el('ovpn-password').value)) return tell({code: 'ovpn_login'});
    if (file.key_password && !el('ovpn-key').value) return tell({code: 'ovpn_key_password'});
    return work('wg-conf', async () => {
      try {
        const reply = await act('openvpn.add', {confirm: file.confirm, username: file.login ? el('ovpn-user').value : '',
          password: file.login ? el('ovpn-password').value : '', key_password: file.key_password ? el('ovpn-key').value : ''});
        if (reply.again) {
          file.confirm = reply.confirm;
          return tell({code: reply.again});
        }
        file = null;
        el('wg-conf-drop').hidden = false;
        drawFile();
        await added('wg-conf', reply, connect);
      } catch (error) {
        if (['confirm_expired', 'confirm_required'].includes(error?.code)) forgetFile();
        tell(error);
      }
    });
  }
  el('ovpn').addEventListener('submit', event => { event.preventDefault(); saveFile(true); });
  el('ovpn-add').addEventListener('click', () => saveFile(false));
  el('ovpn-other').addEventListener('click', () => { forgetFile(); notice('wg-conf'); chooser.click(); });

  /** The connection to what was added. Of a server with several places the one that answers now: only one is taken along. */
  async function start(ids, shieldOn) {
    if (ids.length > 1 && !shieldOn) {
      try {
        if (!kit.state()?.core?.installed) await kit.task('core.install', {confirm: true});
        ids = [(await kit.task('servers.first', {ids})).id];
      } catch (error) { if (error?.code === 'cancelled') throw error; }       // Whatever else it was, the connection says it better.
    }
    return kit.connectAdded(ids, shieldOn);
  }
  /** What is said after a server was added, and the connection when it was asked for. */
  async function added(area, reply, connect) {
    const {options = {}, shield = {}} = kit.state() || {}, ids = list(reply.ids);
    const shieldOn = Boolean((options.shield && options.shield !== 'one') || (shield.level && shield.level !== 'one'));
    if (connect && !(shieldOn && running())) return start(ids, shieldOn);
    notice(area, {...(reply.added ? {key: 'added', values: {count: reply.added}, tone: 'good'} : {key: 'addedDuplicate'}),
      buttons: running() ? [] : [[kit.withSize('connect'), () => work(area, () => start(ids, shieldOn))]]});
  }

  // ---- A link ----------------------------------------------------------------
  function drawLink() {
    el('open-link-box').hidden = !link;
    el('open-link-servers').replaceChildren(...(link ? servers(list(link.servers), link.count) : []));
    write(el('open-link-connect'), kit.withSize('openLink.connect')());
  }
  const ask = () => work('open-link', async () => {
    asked = true;
    link = null;
    drawLink();
    try { link = await act('link.preview'); } catch (error) {
      const known = {link_gone: 'openLink.gone', subscription_link: 'openLink.subscription'}[error?.code];
      if (!known) return report('open-link', error);
      notice('open-link', {key: known, buttons: known === 'openLink.subscription' ? [['own.link', kit.openAdd]] : []});
    }
    drawLink();
  });
  const addLink = connect => work('open-link', async () => {
    let reply;
    try {
      reply = await act('link.add', {confirm: link?.confirm || ''});
    } catch (error) {
      if (['confirm_expired', 'confirm_required'].includes(error?.code)) {
        link = null;
        drawLink();
        notice('open-link', {key: 'openLink.gone'});
        return;
      }
      throw error;
    }
    link = null;
    drawLink();
    await added('open-link', reply, connect);
  });
  el('open-link-connect').addEventListener('click', () => addLink(true));
  el('open-link-add').addEventListener('click', () => addLink(false));
  el('open-link-no').addEventListener('click', () => {
    act('link.cancel', {confirm: link?.confirm || ''}).catch(() => {});
    link = null;
    drawLink();
    kit.goTo('', false, true);
  });
  el('open-link').addEventListener('toggle', () => {
    if (el('open-link').open) return;
    if (link) act('link.cancel', {confirm: link.confirm}).catch(() => {});
    link = null;
    asked = false;
    notice('open-link');
    drawLink();
  });
  /** A page that waits behind another one leaves the link to the page that the person sees. */
  function lookForLink() {
    const waiting = kit.tools().links?.waiting, here = place() === 'open-link';
    if (document.visibilityState !== 'visible' || kit.busy('open-link')) return;
    if (waiting && waiting.id !== seen && (here || waiting.open)) {
      seen = waiting.id;
      if (!here) kit.goTo('open-link', false);
      ask();
    } else if (here && !waiting && !asked && !link && kit.state()) ask();
  }

  // ---- The switch ------------------------------------------------------------
  /** From left to right also inside a sentence in Arabic. Otherwise the end of "ss://" comes first. */
  const row = (names, between) => '\u2066' + names.join(between) + '\u2069';
  function drawLinks() {
    const on = links?.on === true, others = list(links?.other);
    el('links-switch').disabled = !links?.supported || kit.busy('links');
    el('links-switch').setAttribute('aria-checked', String(on));
    const reason = {portable: 'portable', bundle: 'bundle'}[links?.reason] || 'system';
    write(el('links-state'), !links ? '' : label('links.' + (!links.supported ? reason : on ? 'on' : links.stale ? 'moved' : 'off')));
    el('links-other').hidden = !others.length || !links?.supported;
    write(el('links-other'), others.length ? label('links.other', {kinds: row(others, ', ')}) : '');
    const kinds = list(links?.schemes).filter(name => !others.includes(name));
    el('links-kinds').hidden = !kinds.length;
    write(el('links-kinds'), kinds.length ? label('links.kinds', {kinds: row(kinds.map(name => name + '://'), ' ')}) : '');
  }
  el('links').addEventListener('toggle', () => {
    if (!el('links').open) return notice('links');
    look('links', async () => { links = await act('links.status'); drawLinks(); });
  });
  el('links-switch').addEventListener('click', () => work('links', async () => {
    try { links = await act('links.turn', {on: links?.on !== true}); } catch (error) {
      if (error?.code !== 'links_not_changed') throw error;
      notice('links', {key: 'links.failed', tone: 'bad'});
    }
  }).then(drawLinks));

  return {
    render() {
      if (file) el('wg-conf-drop').hidden = true;         // The card of WireGuard shows it again with every state.
      lookForLink();
      if (place() === 'links') drawLinks();
    },
    language() { drawFile(); drawLink(); drawLinks(); },
  };
}
