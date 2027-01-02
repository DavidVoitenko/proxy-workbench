// These actions never run from the periodic refresh. Only the DNS selection is read on opening.
function setupNetworkChoices({el, click, node, task, work, notice, copy, picture, siteName, forgetOwn, label, jobs, dirty, ownBusy}) {
  const text = (key, values) => uiLabel('networkChoice.' + key, values);
  const say = (area, key, tone = '', values) => notice(area, {text: text(key, values), tone});
  const busy = new Set();
  const reasons = {
    address_visible: 'protected', busy: 'stopped', invalid_selection: 'pin', invalid_mode: 'blocked',
    no_working_resolver: 'dnsFailed', go_build_failed: 'buildFailed', firewall_required: 'firewall',
    program_missing: 'noGo', source_checkout_required: 'noSources',
  };
  function run(area, action) {
    if (busy.has(area)) return;
    busy.add(area);
    return work(area, async () => {
      try { await action(); }
      catch (error) {
        const why = reasons[error.code];
        if (!why) throw error;
        say(area, why, 'bad');
      }
    }).finally(() => { busy.delete(area); render(); });
  }

  let offer = '';
  function clearOffer() {
    offer = '';
    el('stealth-offer').hidden = true;
  }
  function result(reply) {
    const why = {sni_blocked: 'sni', udp_blocked: 'udp', fingerprint: 'fingerprint',
      cut: 'cut', throttled: 'cut', dns_poisoned: 'poisoned'}[reply.suspect];
    const how = {original: 'original', records: 'records', encrypted_dns: 'encrypted',
      chrome: 'browser', firefox: 'browser'}[reply.method] || 'other';
    const values = {browser: reply.method === 'chrome' ? 'Chrome' : 'Firefox', port: reply.trials?.at(-1)?.port};
    return [why && text(why), text(how, values)].filter(Boolean).join(' ');
  }
  click('stealth-find', () => run('stealth', async () => {
    clearOffer();
    if (dirty()) return say('stealth', 'saveFirst');
    say('stealth', 'findBusy');
    const reply = await task('stealth.find', {agree: true, offer: true, async: true});
    if (reply.code !== 'found') return say('stealth', 'failed', 'bad');
    notice('stealth', {text: result(reply), tone: 'good'});
    offer = reply.confirm;
    el('stealth-offer').hidden = !offer;
    if (offer) el('stealth-use').focus({preventScroll: true});
  }));
  click('stealth-use', () => offer && run('stealth', async () => {
    if (dirty()) return say('stealth', 'saveFirst');
    const confirm = offer;
    clearOffer();
    await task('stealth.use', {confirm, agree: true});
    say('stealth', 'started', 'good');
  }));
  click('stealth-forget', () => run('stealth', async () => {
    clearOffer();
    await task('stealth.forget');
    say('stealth', 'forgot');
  }));

  const dns = el('dnsguard-service');
  let saved = 'off';
  function dnsLabel() {
    el('dnsguard-save').hidden = dns.value === 'off' && saved === 'off';
    el('dnsguard-filter').hidden = dns.value !== 'quad9';
    el('dnsguard-save').textContent = text(dns.value === 'off' ? 'dnsOff' : 'dnsSave');
  }
  el('dns').addEventListener('toggle', () => {
    if (!el('dns').open) return;
    run('dnsguard', async () => {
      try {
        const current = await task('dnsguard.status');
        dns.value = saved = current.provider || 'off';
      } catch (error) {
        // A damaged saved choice must still be removable.
        saved = null;
        dns.value = 'off';
        throw error;
      } finally { dnsLabel(); }
    });
  });
  dns.addEventListener('change', () => {
    notice('dnsguard');
    dnsLabel();
  });
  click('dnsguard-save', () => run('dnsguard', async () => {
    const provider = dns.value;
    if (provider !== 'off') say('dnsguard', 'dnsBusy');
    try {
      const reply = await task('dnsguard.set', {provider, agree: provider !== 'off'});
      saved = reply.provider;
      say('dnsguard', reply.checked ? 'dnsOk' : 'dnsDefault', 'good', {name: dns.selectedOptions[0].textContent, ms: reply.ms});
    } finally {
      dns.value = saved || 'off';
      dnsLabel();
    }
  }));

  const variant = el('own-variant'), form = el('own-form');
  const strong = () => variant.value === 'strong';
  let reviewed = '', generation = 0, available = false;
  function reset() {
    generation++;
    reviewed = '';
    el('strong-review').hidden = true;
    el('strong-agree').checked = false;
    el('strong-install').disabled = true;
  }
  function hide() {
    el('strong-kits').replaceChildren();
    el('strong-folder').textContent = '';
    el('strong-result').hidden = true;
  }
  function choose() {
    forgetOwn();
    reset();
    hide();
    available = false;
    notice('strong');
    notice('own');               // What the other kind of server has said does not belong to this one.
    el('strong').hidden = !strong();
    el('strong-normal').hidden = true;
    el('strong-direct').hidden = true;
    for (const id of ['own-domain', 'own-extra']) el(id).closest('label').hidden = strong();
    for (const id of ['own-status', 'own-remove']) el(id).hidden = strong();
    form.hidden = strong();
    if (strong()) run('strong', async () => {
      try {
        const status = await task('strong.status');
        available = Boolean(status.available);
      } finally {
        form.hidden = !available;
        el('strong-normal').hidden = available;
        el('strong-direct').hidden = !available;
      }
    });
  }
  variant.addEventListener('change', choose);
  click('strong-normal', () => { variant.value = 'normal'; choose(); variant.focus(); });
  form.addEventListener('input', reset);
  el('strong-agree').addEventListener('change', () => {
    el('strong-install').disabled = !reviewed || !el('strong-agree').checked;
  });
  function preview() {
    if (!available) return;
    reset();
    hide();
    const id = generation, cover = el('own-cover').value.trim();
    return run('strong', async () => {
      const reply = await task('strong.preview', {host: el('own-host').value.trim(), user: el('own-user').value.trim(),
        identity: el('own-identity').value.trim(), ssh_port: Number(el('own-port').value), agree: true,
        host_key: el('own-host-key').value.trim(), cover: siteName(cover) || cover, async: true});
      if (id !== generation || !strong() || !reply.confirm) return;
      reviewed = reply.confirm;
      el('own-cover').value = reply.cover;
      el('strong-changes').replaceChildren(...[
        text('programs', {version: reply.version}), text('ports', {port: reply.port, awg: reply.awg_port, cover: reply.cover}),
        text('build'),
      ].map(line => node('li', '', line)));
      el('strong-compare').textContent = label('own.compare', {fingerprint: reply.fingerprint});
      el('strong-review').hidden = false;
      el('strong-agree').focus({preventScroll: true});
      el('strong-review').scrollIntoView({block: 'nearest'});
    });
  }
  function showKits(reply) {
    const boxes = ['computer', 'phone'].map(device => {
      const kit = reply.kits[device], box = node('div', 'ob-strong-kit');
      const button = node('button', 'button light compact', text('copy'));
      button.type = 'button';
      button.addEventListener('click', () => copy('own', kit.text));
      box.append(node('b', '', text(device)), picture(kit.qr, text(device)), button);
      return box;
    });
    el('strong-kits').replaceChildren(...boxes);
    el('strong-folder').textContent = text('folder', {folder: reply.folder});
    el('strong-result').hidden = false;
    el('strong-result').scrollIntoView({block: 'nearest'});
  }
  click('strong-install', () => {
    if (!reviewed || !strong() || !el('strong-agree').checked) return;
    const confirm = reviewed;
    reset();
    run('strong', async () => {
      const reply = await task('strong.install', {confirm, agree: true});
      if (el('own').open) showKits(reply);
      else say('own', 'folder', 'good', {folder: reply.folder});
    });
  });
  click('strong-hide', hide);
  el('own').addEventListener('toggle', () => {
    if (!el('own').open) { hide(); reset(); }
  });
  dnsLabel();
  document.addEventListener('pwb:language', dnsLabel);

  function render() {
    for (const id of ['stealth-find', 'stealth-use', 'stealth-forget']) el(id).disabled = busy.has('stealth');
    dns.disabled = el('dnsguard-save').disabled = busy.has('dnsguard');
    variant.disabled = busy.has('strong') || ownBusy();
    form.inert = strong() && busy.has('strong');
    form.querySelector('button[type="submit"]').disabled = strong() && (!available || busy.has('strong') || ownBusy());
    const job = jobs().find(row => row.action === 'strong.install' && row.state === 'running');
    el('strong-progress').hidden = !job;
    if (job) el('strong-progress').textContent = text(['inspecting', 'building', 'saving', 'uploading'][job.done] || 'uploading');
  }
  return {render, strong, preview, reset};
}
