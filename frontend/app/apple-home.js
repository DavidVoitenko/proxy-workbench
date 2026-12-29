// The existing phone picker owns navigation. The Apple panel holds at most one private code.
const appleHomeState = (() => {
  const road = $('ob-road-ios');
  if (!road) return () => {};
  road.prepend($('ob-apple-template').content);
  const el = name => $('ob-apple-' + name);
  $('ob-phone-os-ios').querySelector('b').replaceWith(el('name'));
  const label = key => uiLabel('unblock.apple.' + key);
  const buttons = [...road.querySelectorAll('[data-apple]')];
  const send = (action, data = {}) => api('/api/unblock', {action: 'share.apple' + action, ...data});
  const revoke = delivery => send('_close', {delivery}).catch(() => null);
  let open = false, mode = '', delivery = '', revision = 0, timer, poll, sharing = false, chosen = false;
  const say = key => { el('status').textContent = key ? label(key) : ''; };

  function picture(box, svg) {
    if (typeof svg !== 'string' || svg.length > 200000 || !svg.startsWith('<svg ')) throw Error();
    const image = new Image();
    image.alt = label('qr');
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    box.replaceChildren(image);
  }

  function clear() {
    revision++;
    clearTimeout(timer);
    clearTimeout(poll);
    if (delivery) revoke(delivery);
    delivery = '';
    el('cancel').disabled = false;
    el('once').hidden = true;
    el('private').replaceChildren();
    el('cert').textContent = '';
    for (const form of [el('wifi'), el('own')]) {
      form.reset();
      form.querySelector('button').disabled = false;
    }
    upload();
    say('');
  }

  function upload() {
    const file = !el('device').value;
    el('upload').hidden = !file;
    el('file').required = file;
    if (!file) el('file').value = '';
  }

  function show(next) {
    clear();
    mode = next;
    for (const button of buttons) {
      const active = button.dataset.apple === mode;
      button.setAttribute('aria-pressed', String(active));
      el(button.dataset.apple).hidden = !active;
    }
    el('stop').hidden = !sharing || mode !== 'wifi';
    links();
  }

  function links() {
    const guide = name => 'https://proxyworkbench.com/start/' + name + (lang === 'ru' ? '.ru' : '') + '.html';
    el('guide').href = guide({auto: 'apple-tv', own: 'iphone-built-in-vpn', wifi: 'phone-iphone'}[mode]);
    el('guide').textContent = label(mode === 'auto' ? 'guide' : 'steps');
    el('shortcuts').href = guide('iphone-auto-vpn');
  }

  function leave() {
    open = false;
    clear();
    el('copy').disabled = true;
    el('copy').onclick = null;
    el('public').replaceChildren();
    el('device').replaceChildren();
    el('saved').hidden = true;
  }

  async function load() {
    show('auto');
    chosen = false;
    const turn = ++generation;
    try {
      const result = await send('');
      if (!open || turn !== generation) return;
      if (!result.ok || typeof result.url !== 'string' || !result.url.startsWith('https://')) throw Error();
      picture(el('public'), result.qr_svg);
      el('copy').disabled = false;
      el('copy').onclick = () => copyProjectText(result.url);
      const names = Array.isArray(result.devices) ? result.devices.slice(0, 100) : [];
      if (names.length) {
        el('device').replaceChildren(...names.map(name => new Option(name, name)), new Option(label('other'), ''));
        el('saved').hidden = false;
        if (!chosen) show('own');
        else if (!el('file').value) upload();
        else el('device').value = '';
      }
    } catch {
      if (open && turn === generation && mode === 'auto') say('failed');
    }
  }

  function finish(key) {
    show(mode);
    say(key);
  }

  // The main panel stops polling when the computer has no VPN session. IKEv2 can still be downloaded.
  function watch() {
    clearTimeout(poll);
    if (!delivery) return;
    const turn = revision;
    poll = setTimeout(async () => {
      try {
        const result = await api('/api/unblock', {action: 'state'}, {timeoutMs: 10000});
        if (turn !== revision) return;
        if (result?.tools) apply(result.tools);
      } catch { /* The local service may come back before the link expires. */ }
      if (turn === revision) watch();
    }, 2000);
  }

  async function offer(event) {
    event.preventDefault();
    const turn = ++revision, form = event.currentTarget;
    const button = form.querySelector('button');
    button.disabled = true;
    el('status').textContent = uiLabel('unblock.job.wait');
    try {
      let result;
      if (mode === 'wifi') {
        const data = {ssid: el('ssid').value, password: el('password').value, direct: el('direct').checked};
        el('password').value = '';
        result = await send('_wifi', data);
      } else {
        const device = el('device').value, file = el('file').files[0];
        el('file').value = '';
        if (!device && (!file?.size || file.size > 256 * 1024)) return say('invalid');
        const fields = device ? {device} : {profile: await file.text()};
        if (turn !== revision) return;
        result = await send('_ikev2', fields);
      }
      if (turn !== revision) {
        if (result?.delivery) revoke(result.delivery);
        return;
      }
      if (!result.ok) {
        const reasons = {invalid_profile: 'invalid', invalid_wifi_name: 'invalidWifi', invalid_password: 'invalidWifi',
          not_running: 'connect', invalid_mode: 'connect', public_network: 'network', port_map_failed: 'network',
          shield_on: 'shield', too_many_devices: 'full'};
        return say(reasons[result.code] || 'failed');
      }
      delivery = result.delivery;
      picture(el('private'), result.qr_svg);
      el('cert').textContent = result.address + '\nSHA-256\n' + result.fingerprint;
      form.reset();
      form.hidden = true;
      el('once').hidden = false;
      say('');
      timer = setTimeout(() => finish('ended'), Math.min(300, result.seconds) * 1000);
      watch();
      el('once').scrollIntoView({block: 'nearest'});
    } catch {
      if (turn === revision) finish('failed');
    } finally {
      if (turn === revision) button.disabled = false;
    }
  }

  let generation = 0;
  function sync() {
    const visible = !road.hidden && !road.classList.contains('ob-picked');
    if (visible === open) return;
    open = visible;
    if (open) load();
    else leave();
  }
  new MutationObserver(sync).observe(road, {attributes: true, attributeFilter: ['hidden', 'class']});
  document.addEventListener('pwb:language', () => { if (open) links(); });
  window.addEventListener('pagehide', leave);
  window.addEventListener('pageshow', sync);
  for (const button of buttons) button.onclick = () => {
    chosen = true;
    if (mode !== button.dataset.apple) show(button.dataset.apple);
  };
  el('device').onchange = upload;
  el('wifi').onsubmit = el('own').onsubmit = offer;
  el('cancel').onclick = async () => {
    const turn = revision;
    el('cancel').disabled = true;
    const result = await revoke(delivery);
    if (turn !== revision) return;
    if (!result?.ok) {
      el('cancel').disabled = false;
      return say('cancelFailed');
    }
    delivery = '';
    finish(result.state === 'delivered' ? 'received' : result.state === 'closed' ? 'cancelled' : 'ended');
  };
  el('stop').onclick = async () => {
    show(mode);
    const turn = revision;
    try {
      const result = await api('/api/unblock', {action: 'share.wifi_stop'});
      if (turn !== revision) return;
      if (result.ok) sharing = false;
      finish(result.ok ? 'stopped' : 'failed');
    } catch { if (turn === revision) say('failed'); }
  };
  function apply(tools) {
    sharing = Boolean(tools.wifi?.running);
    el('stop').hidden = !sharing || mode !== 'wifi';
    if (delivery && tools.apple?.delivery === delivery && !tools.apple.running) {
      delivery = '';
      finish(tools.apple.state === 'delivered' ? 'received' : 'ended');
    } else watch();
  }
  return apply;
})();
