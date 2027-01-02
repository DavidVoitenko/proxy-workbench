// "Other devices" of the Internet tab: a television or a console, a router, and everybody who goes online through
// this computer. `unblock.js` owns the page and the two roads for phones; it hands its helpers over in `host`.
(() => {
  'use strict';

  window.homeDevices = host => {
    const {el, label, node, button, write, work, act, inThisNetwork, refresh, quoted} = host;
    const TV = ['app', 'address', 'gateway', 'screen'], ROUTERS = ['wireguard', 'openclash', 'none'];
    let tvWay = '', routerWay = '', listed = '', installed = '';

    const list = value => Array.isArray(value) ? value : [];
    const wifi = () => host.wifi() || {};
    const open = () => wifi().running === true && wifi().state !== 'paused';
    /** Why nobody gets through now. Behind a new address the devices would wait for ever, so that is said. */
    const pause = () => wifi().moved && host.connected() ? 'devices.moved' : 'devices.paused';

    // ---- Television and console -------------------------------------------------

    let hotMessage = '', hotPage = 0;
    function forgetHotspot() {
      write(el('winhot-ssid'), '');
      write(el('winhot-password'), '');
      el('winhot-details').hidden = true;
    }
    function renderHotspot() {
      const state = host.winhot()?.status;
      el('winhot').hidden = !state || host.road() !== 'tv';
      if (state !== 'on' || el('winhot').hidden) forgetHotspot();
      if (el('winhot').hidden) return;
      if (state !== 'off' && hotMessage && hotMessage !== 'wait') hotMessage = '';
      const action = state === 'off' ? 'start' : 'stop';
      write(el('winhot-toggle'), label('winhot.' + action));
      el('winhot-toggle').disabled = host.busy();
      write(el('winhot-network'), label('winhot.network'));
      write(el('winhot-pass'), label('winhot.pass'));
      const note = state === 'on' && el('winhot-details').hidden ? 'hidden' : state;
      write(el('winhot-state'), label('winhot.' + (hotMessage || note)));
    }
    el('winhot-toggle').addEventListener('click', () => {
      const page = hotPage;
      work(async () => {
        const operation = host.winhot()?.status === 'off' ? 'start' : 'stop';
        forgetHotspot();
        hotMessage = 'wait';
        renderHotspot();
        try {
          const reply = await act('winhot', {operation});
          if (page !== hotPage || host.road() !== 'tv') return;
          if (reply.status === 'on' && host.winhot()?.status === 'on' && reply.ssid && reply.password) {
            write(el('winhot-ssid'), reply.ssid);
            write(el('winhot-password'), reply.password);
            el('winhot-details').hidden = false;
          }
          hotMessage = ['adapter', 'admin', 'busy', 'failed', 'unsupported', 'vpn'].includes(reply.status) ? reply.status : '';
        } finally {
          if (hotMessage === 'wait') hotMessage = '';
        }
      });
    });

    function openTv(way) {
      if (way !== 'app') forgetTv();
      tvWay = way;
      host.notice();
      if (way === 'app') loadPage();
      host.render();
      if (way) el('tv-' + way + '-step').scrollIntoView({block: 'nearest', behavior: 'instant'});
    }
    /** All packages of the release stand on one page: a television often needs another one than a phone. */
    async function loadPage() {
      const app = installed ? null : await host.ownApp().catch(() => null);
      installed ||= String(app?.install_url || '').replace(/\/download\/([^/]+)\/[^/]+$/, '/tag/$1');
      el('tv-page').hidden = !installed.startsWith('https://');
      if (!el('tv-page').hidden) el('tv-page').href = installed;
    }
    function showAddress(accepted = false) {
      if (!host.connected()) return host.connectFirst('devices.first');
      return work(async () => {
        if (await inThisNetwork('share.home', accepted ? {accept_public: true} : {}, () => showAddress(true))) await refresh();
      });
    }
    function renderTv() {
      renderHotspot();
      renderInstall();
      for (const way of TV) {
        el('tv-' + way).setAttribute('aria-pressed', String(tvWay === way));
        el('tv-' + way + '-step').hidden = tvWay !== way;
      }
      el('road-tv').classList.toggle('ob-picked', Boolean(tvWay));
      el('tv-other').hidden = !tvWay;
      const {host: address, port, devices} = wifi(), on = open(), paused = wifi().running && !on;
      el('tv-start').hidden = on;
      el('tv-start').disabled = host.busy();
      el('tv-on').hidden = !on;
      write(el('tv-host'), on ? String(address ?? '') : '');
      write(el('tv-port'), on ? String(port ?? '') : '');
      // The line speaks about the device that was let in last. The list below names each of them.
      const mine = list(devices).filter(item => item.by === 'hand'), last = mine.at(-1);
      el('tv-silent').hidden = !on || mine.length > 0 || list(wifi().asking).length > 0;
      write(el('tv-state'), paused ? label(pause()) : !on ? '' : [label(!last ? 'devices.tvWait' : last.state === 'working' ? 'devices.tvWorks' : 'devices.tvAgain'),
        wifi().sites_only && label('devices.sitesOnly')].filter(Boolean).join(' '));
    }

    // ---- One installation on a TV ------------------------------------------------

    const tv = id => el('tvinstall-' + id);
    const say = key => label('tvinstall.' + key);
    const failures = {
      unauthorized: 'refused', invalid_pin: 'refused', device_changed: 'refused',
      no_adb: 'tools', unsupported_adb: 'tools', adb_command_failed: 'refused',
      shield_on: 'protected', public_network: 'network', no_home_network: 'network',
      port_map_failed: 'network', address_changed: 'network', not_a_home_address: 'network',
      invalid_target: 'unsupported', android_too_old: 'unsupported', unsupported_abi: 'unsupported',
      primary_user_required: 'owner', already_installed: 'present', cancelled: 'cancelled',
      apk_signature_failed: 'unsafe', signer_mismatch: 'unsafe', invalid_apk: 'unsafe',
      file_changed: 'unsafe', altered: 'unsafe', unverified: 'unsafe', mirrors_failed: 'unsafe',
      installation_unconfirmed: 'unknown', android_install_refused: 'failed', confirm_expired: 'expired',
    };
    let choice = null, stage = '', pending = '', visit = 0;
    function forgetTv() {
      visit++;
      choice = null;
      stage = '';
      tv('list').replaceChildren();
      for (const name of ['code', 'port', 'ip']) tv(name).value = '';
    }
    function pairing() {
      return choice?.devices.some(row => row.address === tv('list').value && row.pairing);
    }
    function renderInstall() {
      const pair = pairing(), address = tv('list').value || tv('ip').value.trim();
      const portText = tv('port').value.trim(), codeText = tv('code').value.trim();
      tv('find').disabled = Boolean(pending);
      tv('target').hidden = !choice;
      tv('address').hidden = Boolean(tv('list').value);
      tv('pair').hidden = !pair;
      tv('install').disabled = !choice || !address || Boolean(pending) || Boolean(pair && (
        !/^[0-9]{4,5}$/.test(portText) || !/^[0-9]{6}$/.test(codeText)));
      const job = host.jobs().findLast(item => item.action === 'tvinstall.install' && item.state === 'running');
      const state = pending === 'install' && job ? ({2: 'checking', 3: 'sending'}[job.done] || stage) : stage;
      write(tv('state'), state ? say(state) : '');
      tv('tools').hidden = state !== 'tools';
    }
    async function runInstall(action) {
      if (pending || tv(action).disabled) return;
      const searching = action === 'find', pair = pairing();
      const portText = tv('port').value.trim(), codeText = tv('code').value.trim();
      const fields = searching ? {consent: true, async: true} : {
        address: tv('list').value || tv('ip').value.trim(), confirm: choice.confirm,
        ...(pair && {pair_port: Number(portText), code: codeText}),
      };
      forgetTv();
      const here = visit;
      pending = action;
      stage = searching ? 'looking' : pair ? 'pairing' : 'allow';
      renderInstall();
      try {
        const reply = await host.task('tvinstall.' + action, fields);
        if (here !== visit) return;
        if (searching) {
          const devices = list(reply.devices);
          choice = {devices, confirm: reply.confirm};
          tv('list').replaceChildren(...devices.map(row => new Option(
            [row.address + ':' + row.port, row.name && quoted(row.name)].filter(Boolean).join(' · '), row.address)),
            new Option(say('manual'), ''));
          stage = devices.length ? 'found' : 'empty';
        } else stage = reply.installed === true ? 'done' : 'unknown';
      } catch (error) {
        if (here === visit) stage = failures[error.code] || 'failed';
      } finally {
        pending = '';
        renderInstall();
      }
    }
    tv('list').addEventListener('change', () => {
      for (const name of ['code', 'port', 'ip']) tv(name).value = '';
      renderInstall();
    });
    for (const name of ['ip', 'code', 'port']) tv(name).addEventListener('input', renderInstall);
    for (const name of ['find', 'install']) tv(name).addEventListener('click', () => runInstall(name));

    // ---- Router -----------------------------------------------------------------

    const fitting = () => host.ownKeys().filter(item => routerWay !== 'wireguard' || item.kind === 'wireguard');
    function openRouter(way) {
      if (way === 'none') return host.takeRoad('tv');
      routerWay = way;
      host.notice();
      host.render();
      if (way) el('router-step').scrollIntoView({block: 'nearest', behavior: 'instant'});
    }
    function renderRouter() {
      for (const way of ROUTERS) el('router-' + way).setAttribute('aria-pressed', String(routerWay === way));
      el('road-router').classList.toggle('ob-picked', Boolean(routerWay));
      el('router-step').hidden = el('router-other').hidden = !routerWay;
      if (!routerWay) return;
      const keys = fitting(), select = el('router-key'), before = select.value;
      // OpenClash changes to the next server by itself, so it gets all of them. WireGuard knows only one.
      const single = routerWay === 'wireguard' && keys.length > 1;
      const names = keys.map(item => [item.id, host.nameOf(item)]), mark = JSON.stringify([routerWay, names]);
      if (select.dataset.mark !== mark) {
        select.dataset.mark = mark;
        select.replaceChildren(...names.map(([id, name]) => new Option(name, id)));
        if (names.some(([id]) => id === before)) select.value = before;
      }
      select.closest('label').hidden = !single;
      el('router-ready').hidden = !keys.length;
      el('router-empty').hidden = Boolean(keys.length);
      write(el('router-empty-text'), label(routerWay === 'wireguard' ? 'devices.noWireguard' : 'devices.noServer'));
      el('router-save').disabled = host.busy();
      write(el('router-2'), label('devices.r2.' + routerWay));
      write(el('router-3'), label('devices.r3.' + routerWay));
    }
    function saveRouter() {
      const keys = fitting(), chosen = el('router-key').value;
      const ids = routerWay === 'wireguard' ? [keys.some(item => item.id === chosen) ? chosen : keys[0].id] : host.goodKeys(keys);
      return work(async () => {
        const reply = await act('share', {ids, client: 'router-' + routerWay});
        const code = list(reply.skipped)[0]?.code;
        if (!reply.file?.content) {
          if (['unsupported_amnezia', 'unsupported_reserved'].includes(code)) return host.notice({key: 'devices.masked', tone: 'bad', code});
          throw host.fault(code || 'unsupported_node');
        }
        host.saveFile(reply.file);
        const left = list(reply.skipped).length;
        host.notice({text: [label('devices.saved', {file: quoted(reply.file.name)}), left ? label('phone.skipped', {count: left}) : ''].filter(Boolean).join(' ')});
      });
    }

    // ---- Everybody who goes through this computer ---------------------------------

    const says = item => item.says ? quoted(item.says) : '';
    function question(item) {
      const box = node('div', 'ob-step ob-asks'), row = node('div', 'ob-actions');
      const yes = () => work(async () => { await act('share.allow', {address: item.address}); await refresh(); });
      const no = () => work(async () => { await act('share.forget', {address: item.address}); await refresh(); });
      box.append(node('p', '', label('devices.asks', {address: quoted(item.address)}) + ' ' + label(host.road() === 'tv' && !/^(Windows|Mac|iPhone|iPad)$/.test(item.says || '') ? 'devices.isTv' : 'devices.isYours')));
      if (item.says) box.append(node('small', 'hint', label('devices.says', {name: says(item)})));
      row.append(button('devices.yes', yes, 'button primary'), button('devices.no', no));
      box.append(row);
      return box;
    }
    function member(item) {
      const row = node('li'), text = node('span');
      text.append(node('b', '', says(item) || label(item.by === 'code' ? 'devices.aPhone' : 'devices.aDevice')),
        node('small', '', [quoted(item.address), label(item.state === 'working' ? 'devices.works' : 'devices.idle')].join(' · ')));
      row.append(text, button('devices.remove', () => work(async () => {
        await act('share.forget', {address: item.address});
        await refresh();
        host.notice({key: 'devices.removed'});
      }), 'button light compact'));
      return row;
    }
    /** A no by mistake must not be the end: such a device is not asked about again, but it can still be let in. */
    function refusal(item) {
      const row = node('li'), text = node('span');
      text.append(node('b', '', says(item) || label('devices.aDevice')), node('small', '', [quoted(item.address), label('devices.refused')].join(' · ')));
      row.append(text, button('devices.allow', () => work(async () => { await act('share.allow', {address: item.address}); await refresh(); }), 'button light compact'));
      return row;
    }
    function renderList() {
      const {running, asking, devices, refused} = wifi(), road = host.road();
      const known = running ? list(devices) : [], asks = open() ? list(asking) : [], denied = open() ? list(refused) : [];
      // A profile "Home Wi-Fi" has its own card, and its phone stands in this list as well.
      const own = road === 'ios' && !host.iosWay();
      const here = !road || own || road === 'tv' && tvWay === 'address' || road === 'ios' && host.iosWay() === 'wifi';
      el('home-list').hidden = !running || !here || (!road || own) && !known.length;
      // The rows are built again only after a change, so that a poll never takes a button from under the finger.
      const mark = JSON.stringify([asks, known, denied, road, lang]);
      if (mark === listed) return;
      listed = mark;
      const before = el('home-asks').childElementCount;
      el('home-asks').replaceChildren(...asks.map(question));
      if (asks.length > before) el('home-asks').scrollIntoView({block: 'nearest', behavior: 'instant'});
      el('home-members').replaceChildren(...known.map(member), ...denied.map(refusal));
      write(el('home-count'), known.length ? label('devices.count', {count: known.length}) : '');
    }
    function stop() {
      const some = list(wifi().devices).length > 0;
      return work(async () => {
        await act('share.wifi_stop');
        host.forgetIos();
        await refresh();
        if (some) host.notice({key: 'devices.stopped'});
      });
    }

    // ---- What the page calls ------------------------------------------------------

    /** The start page says it too: a console asks again after its address has changed, and nobody looks in here then. */
    function renderTile() {
      const asked = open() && list(wifi().asking).length > 0;
      el('tile-asking').hidden = !asked;
      el('home-asking').hidden = !asked;
      el('home-devices').hidden = asked;
    }
    function render() {
      renderTv();
      renderRouter();
      renderList();
    }
    function leave() {
      hotPage++;
      hotMessage = '';
      forgetHotspot();
      forgetTv();
      tvWay = routerWay = '';
    }
    for (const way of TV) el('tv-' + way).addEventListener('click', () => openTv(way));
    for (const way of ROUTERS) el('router-' + way).addEventListener('click', () => openRouter(way));
    el('tv-other').addEventListener('click', () => openTv(''));
    el('router-other').addEventListener('click', () => openRouter(''));
    el('tv-start').addEventListener('click', () => showAddress());
    for (const id of ['tv-router', 'tv-router-too']) el(id).addEventListener('click', () => host.takeRoad('router'));
    el('router-save').addEventListener('click', saveRouter);
    el('home-stop').addEventListener('click', stop);
    return {render, renderTile, leave, pause};
  };
})();
