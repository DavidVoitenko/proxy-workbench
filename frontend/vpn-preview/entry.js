(() => {
  'use strict';
  const anchor = document.getElementById('personal-providers');
  if (!anchor) return;
  const root = document.createElement('section');
  root.id = 'vpn-preview';
  root.className = 'card';
  anchor.after(root);
  const title = key => uiLabel('vpn.' + key);
  const post = data => api('/api/personal/vpn-preview', data, {timeoutMs:30000});
  // Keep the entire retry surface here. No caller-supplied payloads, URLs,
  // confirmations or client downloads can enter this loop.
  let visibility = 0;
  document.addEventListener('visibilitychange', () => ++visibility);
  async function readDeviceStatus(kind, current) {
    const vpn = kind === 'vpn';
    if (!vpn && !['status', 'refresh-status', 'hours-status'].includes(kind)) throw new Error();
    const view = visibility;
    const visible = () => view === visibility && !document.hidden && current();
    const delays = [150, 350, 800];
    for (let attempt = 0; visible(); attempt++) {
      try {
        const state = vpn ? await post({action:'status'}) :
          await api('/api/grants-panel', {action:kind}, {timeoutMs:30000});
        if (!visible() || !state || state.ok === false) throw new Error();
        if (vpn) {
          if (!state.core || !Array.isArray(state.candidates) || !Array.isArray(state.devices?.served))
            throw new Error();
        } else if (state.ok !== true || !Array.isArray(state.rows)) throw new Error();
        return state;
      } catch (error) {
        if (error?.status !== 409 || error.code !== 'busy' || !visible() || attempt >= delays.length) throw error;
        await new Promise(resolve => setTimeout(resolve, delays[attempt]));
      }
    }
    throw new Error();
  }
  window.pwbReadDeviceStatus = readDeviceStatus;
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(label, fn) {
    const control = node('button', 'button light', label);
    control.type = 'button';
    control.addEventListener('click', fn);
    return control;
  }
  function checkbox(text, tag = 'span') {
    const input = node('input');
    input.type = 'checkbox';
    input.autocomplete = 'off';
    return {input, label:node('label', 'check-label', input, node(tag, '', text))};
  }
  const hint = text => node('p', 'hint', text);
  const release = text => typeof text === 'string' &&
    /^(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}$/.test(text);
  async function serverPolicy(file) {
    if (!file?.size || file.size > 4096) throw new Error();
    const raw = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(await file.arrayBuffer());
    const doc = JSON.parse(raw), limits = doc.minClientVer;
    // Keep unrelated files and overwritten duplicate values out of the request.
    // No accepted key or value contains a colon. Python checks the original JSON again.
    if (Object.keys(doc).length !== 3 || doc.schema !== 1 || !release(doc.serverVersion) ||
        !limits || typeof limits !== 'object' || Array.isArray(limits) ||
        raw.split(':').length !== 4 + Object.keys(limits).length ||
        Object.entries(limits).some(([key, value]) =>
          !['mihomo', 'sing-box', 'hiddify-core'].includes(key) || !release(value))) throw new Error();
    return raw;
  }
  // The owner reads an in-memory snapshot. Never fetch the subscription itself.
  window.pwbRegionalReceipts = function(review, devices) {
    const {release} = review;
    const label = (key, values) => uiLabel('regionDelivery.' + key, values);
    const refresh = (key, values) => uiLabel('deviceRefresh.' + key, values);
    const ids = devices.map(d => d.grant.id);
    const check = button(label('receipts'), read);
    const result = node('div');
    const panel = node('div', '', check, result);
    const valid = event => event && Number.isSafeInteger(event.number) && event.number > 0 &&
      (event.at === null || Number.isSafeInteger(event.at) && event.at > 0);
    const when = event => event.at === null ? '' : ' · ' + new Date(event.at * 1000).toLocaleString(lang);
    function details(row, i) {
      const ended = ['revoked', 'expired'].includes(row.status);
      if (row.id_suffix !== ids[i].slice(-8) || row.format !== devices[i].kind ||
          !ended && (!['ready', 'current', 'paused'].includes(row.status) ||
            !Number.isSafeInteger(row.revision) || row.revision < 1 || row.revision > release.revision) ||
          !['waiting', 'started', 'sent', 'refused', 'not_modified', 'write_failed'].includes(row.result) ||
          (row.result === 'waiting' ? row.attempt !== null : !valid(row.attempt)) ||
          row.full !== null && (row.status !== 'current' || row.revision !== release.revision ||
            !valid(row.full) || !row.attempt || row.full.number > row.attempt.number ||
            (row.full.number === row.attempt.number) !== (row.result === 'sent'))) throw new Error();
      const line = node('li', '', node('strong', '', row.id_suffix + ' · ' + row.format));
      if (ended) {
        line.append(hint(uiLabel('vpn.grant_' + row.status)));
        return line;
      }
      if (row.status === 'paused') {
        line.append(hint(row.reason.startsWith('core_') ? refresh(row.reason) : label('impact.' + row.reason)));
      } else {
        line.append(hint(row.full ? refresh('lastFile') + ' #' + row.full.number + when(row.full) : refresh('noFile')));
      }
      if (row.attempt) {
        const outcome = refresh(row.result === 'not_modified' ? 'noBody' : row.result);
        line.append(hint(refresh('request', row.attempt) + when(row.attempt) + ' · ' + outcome));
      } else line.append(hint(refresh('waitNone')));
      return line;
    }
    async function read() {
      if (!panel.isConnected || check.disabled) return;
      check.disabled = true;
      result.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const reply = await post({action:'subscription-region-receipts', ids, country:release.country,
          revision:release.revision, digest:release.digest, public_key:review.key, delivery_revision:review.delivery});
        if (!panel.isConnected) return;
        const rows = reply.devices;
        if (reply.country !== release.country || reply.revision !== release.revision ||
            reply.digest !== release.digest || reply.publisher_sha256 !== release.publisher ||
            !Array.isArray(rows) || rows.length !== ids.length) throw new Error();
        const lines = rows.map(details);
        result.replaceChildren(node('strong', '', label('receiptCount', {country:release.country,
          revision:release.revision, count:rows.filter(r => r.full).length, total:rows.length,
          requested:rows.filter(r => r.attempt).length})),
          hint(label('receiptScope')), node('ul', '', ...lines));
      } catch {
        result.replaceChildren(hint(label('impact.stale')));
      } finally {
        check.disabled = false;
      }
    }
    return panel;
  };
  // Called from the installed country review, separate from first-time opt-in.
  window.pwbRegionalAdvance = function(review, deviceLabel, fullText, restrictions, ports, protocols) {
    const {release, following} = review;
    const label = (key, values) => uiLabel('regionDelivery.' + key, values);
    const panel = node('fieldset', '', node('legend', '', label('compare')), hint(label('impact.scope')));
    const result = node('div');
    const compare = button(label('compare'), () => request());
    const selected = new Set();
    const boxes = [];
    const receipts = node('div');
    function updateReceipts() {
      const rules = following.filter(d => selected.has(d.grant.id) && d.grant.region_updates === 'rules' &&
        d.grant.region_country === release.country);
      receipts.replaceChildren();
      if (rules.length) receipts.append(window.pwbRegionalReceipts(review, rules));
    }
    for (const device of following) {
      const grant = device.grant;
      const check = checkbox([deviceLabel(device), grant.region_country,
        uiLabel('deviceRefresh.activeRevision', {revision:grant.region_revision})].join(' · '));
      check.input.addEventListener('change', () => {
        if (check.input.checked) selected.add(grant.id);
        else selected.delete(grant.id);
        compare.disabled = !selected.size;
        result.replaceChildren();
        updateReceipts();
      });
      boxes.push(check.input);
      panel.append(check.label);
    }
    compare.disabled = true;
    panel.append(compare, result, receipts);
    function describe(row) {
      const reason = row.reason;
      if (row.status !== 'paused') return label(row.status, {revision:release.revision});
      if (reason.startsWith('core_')) return uiLabel('deviceRefresh.' + reason);
      if (reason === 'group') return label('group');
      return label('impact.' + reason, {transport:row.dns_lab?.transport.toUpperCase()});
    }
    function details(row, device) {
      const line = node('li', '', node('strong', '', deviceLabel(device), ' · ', row.country, ' · r' + row.revision));
      line.append(node('p', row.status === 'paused' ? 'text-muted-warn' : '', describe(row)));
      if (row.mode === 'rules') {
        line.append(hint(label('accepted', {positions:row.accepted.join(', ') || '—'})));
        if (row.accepted_ports !== undefined || row.rules?.allowed_ports !== undefined) {
          line.append(hint(uiLabel('regionOptions.current') + ' · ' + ports(row.accepted_ports)));
        }
        if (row.exit_protocols) {
          line.append(hint(protocols(row.exit_protocols, true)),
            hint(uiLabel('regionOptions.current') + ' · ' + protocols(row.accepted_protocols)));
          if (row.rules && row.rules.allowed_protocols === undefined)
            line.append(hint(uiLabel('regionOptions.proposed') + ' · ' + protocols()));
        }
        if (row.rules) line.append(hint(restrictions(row.rules)));
        if (row.added && (row.added.length || row.allowed_ports === undefined && row.allowed_protocols === undefined))
          line.append(hint(label('impact.' + (row.added.length ? 'restrict' : 'unchanged'),
          {positions:row.added.join(', ')})));
      } else if (row.profile) {
        const dns = value => value ? value.profile + ' · ' + value.transport.toUpperCase() : '—';
        line.append(hint([dns(row) + ' → ' + dns(row.dns_lab), row.client_version].filter(Boolean).join(' · ')),
          node('p', 'hint', uiLabel('dnsGateway.ca'), ' ', fullText(row.ca_sha256)));
        if (row.binding_sha256) line.append(node('p', 'hint', uiLabel('dnsGateway.pin'), ' ', fullText(row.binding_sha256)));
      }
      return line;
    }
    async function request(plan) {
      if (!panel.isConnected || !selected.size || compare.disabled) return;
      const devices = following.filter(d => selected.has(d.grant.id));
      const ids = devices.map(d => d.grant.id);
      const body = {action:plan ? 'subscription-region-advance' : 'subscription-region-compare', ids,
        country:release.country, revision:release.revision, digest:release.digest, public_key:review.key,
        delivery_revision:review.delivery};
      if (plan) {
        if (!window.confirm([label('advance', release), label('impact.scope'),
          ...new Set(plan.devices.filter(d => d.mode === 'rules').map(d => restrictions(d.rules))),
          ...devices.map(deviceLabel),
          release.digest].join('\n'))) return;
        body.confirm = true;
        body.preview_sha256 = plan.preview_sha256;
      }
      for (const control of [...boxes, compare]) control.disabled = true;
      receipts.replaceChildren();
      result.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const reply = await post(body);
        if (!panel.isConnected) return;
        if (reply.country !== release.country || reply.revision !== release.revision) throw new Error();
        if (plan) {
          if (JSON.stringify(reply.ids) !== JSON.stringify(ids) ||
              JSON.stringify(reply.advanced) !== JSON.stringify(plan.devices.filter(r => r.status === 'ready')
                .map(r => r.id))) throw new Error();
          for (const d of devices) d.grant.region_revision = release.revision;
          updateReceipts();
          panel.replaceChildren(node('strong', '', label('advanced', release)), ...devices.map(d => hint(deviceLabel(d))),
            receipts);
          return;
        }
        if (reply.digest !== release.digest || reply.publisher_sha256 !== release.publisher ||
            !Array.isArray(reply.devices) || reply.devices.length !== devices.length ||
            !reply.devices.every((row, i) => row.id === ids[i] && row.format === devices[i].kind &&
              row.credentials === devices[i].credentials && row.mode === devices[i].grant.region_updates &&
              row.country === devices[i].grant.region_country && ['ready', 'current', 'paused'].includes(row.status) &&
              Number.isSafeInteger(row.revision) && row.revision > 0 && row.revision <= release.revision)) throw new Error();
        result.replaceChildren(node('ul', '', ...reply.devices.map((row, i) => details(row, devices[i]))));
        if (reply.can_advance === true && /^[a-f0-9]{64}$/.test(reply.preview_sha256) &&
            reply.devices.some(r => r.status === 'ready') && reply.devices.every(r => r.status !== 'paused')) {
          result.append(button(label('advance', release), () => request(reply)));
        }
        updateReceipts();
        for (const control of [...boxes, compare]) control.disabled = false;
      } catch {
        panel.replaceChildren(hint(label('impact.stale')));
      }
    }
    return panel;
  };
  window.pwbDeviceHandoff = function(cut, {revision, files}) {
    const label = (key, values) => uiLabel('deviceRefresh.' + key, values);
    const when = item => 'r' + item.revision + ' · ' +
      (Number.isSafeInteger(item.at) ? new Date(item.at * 1000).toLocaleString(lang) : '—');
    const summary = node('div', '', node('strong', '', cut + ' · ' + label('activeRevision', {revision})));
    const variants = [
      ['profile', label('profileRequest')],
      ['page_profile', label('pageRequest')],
      ['startup', label('startupRequest')],
      ['page_startup', label('pageRequest') + ' · ' + label('startupRequest')]
    ];
    for (const [key, name] of variants) {
      const attempt = files[key];
      if (!attempt && key !== 'profile') continue;
      const parts = [name];
      if (attempt && attempt.result !== 'sent') {
        parts.push(label(attempt.result === 'not_modified' ? 'noBody' : attempt.result), when(attempt));
      }
      const full = attempt?.full;
      if (full) {
        parts.push(label(full.current ? 'currentFile' : 'olderFile'), when(full));
        if (full.members?.length) parts.push(full.members.join(', '));
      } else parts.push(label('noFile'));
      summary.append(hint(parts.join(' · ')));
    }
    return summary;
  };
  // @include application-rules.js
  // @include local-checks.js
  // @include destinations.js
  function networkPause(state) {
    switch (state) {
      case 'captive_portal': return title('portalSignIn');
      case 'network_limited': return title('portalLimited');
      case 'network_unsettled': return title('portalWaiting');
      default: return '';
    }
  }
  function restoreHint(code) {
    switch (code) {
      case 'country_unverified': case 'country_minimum': return title('countryMismatch');
      case 'invalid_policy': return title('domainMismatch');
      case 'sleeping': return title('sleeping');
      case 'network_limited': return title('portalLimited');
      case 'network_offline': case 'captive_portal': case 'network_unsettled': return title('restoreOffline');
      case 'vault_locked': case 'vault_unavailable': return title('restoreUnlock');
      case 'clock_rollback': case 'clock_unavailable': return title('restoreClock');
      case 'too_many_grants': return title('restoreLimit');
      case 'preview_expired': case 'confirmation_stale': case 'busy': return title('restoreExpired');
      case 'owner_changed': case 'record_expired': case 'unknown_restore': case 'format_incompatible':
        return title('restoreUnavailable');
      case 'store_unavailable': return title('storageProblem');
      case 'not_checked': return uiLabel('personal.unchecked');
      case 'check_failed': return uiLabel('personal.checkFailed');
      case 'access_expired': case 'check_expired': return uiLabel('personal.expired');
      case 'quarantined': return uiLabel('personal.quarantined');
      case 'over_limit': return uiLabel('personal.limitReached');
      case 'denylisted': return uiLabel('personal.blocked');
      case 'access_missing': case 'deleting': return uiLabel('personal.unavailable');
      default: return title('restoreCheck');
    }
  }

  let generation = 0, cancelMac;
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancelMac?.(); });
  let wakeTimer, wakeSoon;
  function stopWake() {
    cancelMac?.();
    cancelMac = null;
    clearTimeout(wakeTimer);
    wakeSoon = null;
  }
  window.addEventListener('online', () => wakeSoon?.());
  window.addEventListener('offline', () => wakeSoon?.());
  document.addEventListener('visibilitychange', () => wakeSoon?.());
  let udpExpiryTimer;
  let routerExpiryTimer, routerToken;
  function cancelRouterReview(token = routerToken) {
    if (!token) return;
    if (routerToken === token) routerToken = null;
    // The local review disappears immediately. The server also expires tokens independently.
    post({action:'router-revoke', preview_token:token}).catch(() => {});
  }
  let activeLink, disposeInvite;
  function clearLink() {
    disposeInvite?.();
    disposeInvite = null;
    if (!activeLink) return;
    clearTimeout(activeLink.timer);
    activeLink.field.value = '';
    activeLink.container.replaceChildren();
    activeLink = null;
  }
  function reset() {
    stopWake();
    clearLink();
    clearTimeout(udpExpiryTimer);
    clearTimeout(routerExpiryTimer);
    cancelRouterReview();
    generation++;
    root.replaceChildren(button(title('open'), load));
  }
  // @include installed-tunnels.js
  async function load() {
    stopWake();
    clearLink();
    clearTimeout(udpExpiryTimer);
    clearTimeout(routerExpiryTimer);
    cancelRouterReview();
    const current = ++generation;
    const message = hint(uiLabel('provider.loading'));
    message.setAttribute('role', 'status');
    const details = node('div');
    const linux = anchor.dataset?.linuxTun === '1';
    const macos = anchor.dataset?.macosTun === '1';
    const off = hint('');
    root.replaceChildren(node('div', 'card-title', node('h2', '', title('title')),
      node('div', 'button-row', button(uiLabel('traffic.refresh'), load),
        button(uiLabel('personal.close'), reset))), ...(linux || macos ? [] : [off]), hint(title('use')), details, message);
    const active = () => current === generation && root.isConnected;
    let status;
    try {
      status = await readDeviceStatus('vpn', active);
    } catch (error) {
      if (active()) message.textContent = error?.code === 'busy' ? uiLabel('grantDesk.busy') : title('failed');
      return;
    }
    if (!active()) return;
    async function deviceSnapshot(control) {
      const latest = await readDeviceStatus('vpn', () => active() && control.isConnected);
      if (!active() || !control.isConnected) throw new Error();
      if (latest.delivery?.revision !== status.delivery?.revision || latest.delivery?.sleeping) {
        reset();
        throw new Error();
      }
      if (!['ok', 'not_created'].includes(latest.devices.store)) throw new Error();
      return latest;
    }
    message.textContent = '';
    const windows = ['windows-amd64', 'windows-arm64'].includes(status.core.platform);
    off.textContent = windows ? uiLabel('windowsRoutes.scope') : title('off');
    const pause = networkPause(status.delivery?.network_state);
    if (status.delivery?.reason && (status.delivery.sleeping || (!pause && !status.restore?.has_pending))) {
      details.append(hint(title(status.delivery.sleeping ? 'sleeping' : 'interrupted')));
    }
    function confirmed(body) {
      if (status.delivery?.revision) body.delivery_revision = status.delivery.revision;
      return body;
    }
    details.append(hint(title('core') + ' · ' + (status.core.ok ? status.core.version : title('notInstalled'))));
    const inventory = node('div');
    inventory.setAttribute('role','status');
    const review = button(title('reviewCore'), async () => {
      review.disabled = true;
      inventory.replaceChildren(hint(uiLabel('personal.working')));
      try {
        const report = await post({action:'inventory', cpu_info:true});
        if (current !== generation) return;
        inventory.replaceChildren();
        for (const [label, item] of [['activeVersion',report.active], ['previousVersion',report.previous]]) {
          inventory.append(hint(title(label) + ' · ' + (item.version || '—') + ' · ' +
            (item.verified ? title('verified') : item.code)));
        }
        const cpu = report.cpu_info;
        if (cpu?.selected === 'compatible') inventory.append(hint(title('baselineBuild')));
        if (cpu?.selected === 'standard') inventory.append(hint(title('standardBuild')));
        if (cpu?.suggestion === 'arm64') inventory.append(hint(title('armCore')));
        if (cpu?.suggestion === 'compatible') inventory.append(hint(title('baselineSuggested')));
        if (cpu?.avx2 === 'reported') inventory.append(hint(title('avxReported')));
        if (cpu?.avx2 === 'unknown' && report.platform?.endsWith('-amd64')) inventory.append(hint(title('avxUnknown')));
        if (report.repair_available) inventory.append(hint(title('repair')));
        if (report.rollback_available) inventory.append(hint(title('rollback')));
        if (!report.ok && !report.repair_available && !report.rollback_available) {
          inventory.append(hint(title(report.code === 'not_installed' ? 'notInstalled' : 'storageProblem')));
        }
      } catch {
        if (current === generation) inventory.replaceChildren(hint(title('storageProblem')));
      } finally {
        review.disabled = false;
      }
    });
    details.append(review, inventory, localRoutesPanel(current, windows));
    if (status.core.ok && ['darwin-amd64', 'darwin-arm64'].includes(status.core.platform))
      details.append(macAppCheck(status, active));
    if (anchor.dataset?.tunSession === '1') details.append(offerInstalledTunnel(current));
    if (anchor.dataset?.windowsTun === '1') details.append(windowsTunPanel(current));
    if (macos) details.append(macosTunPanel(current));
    if (linux) details.append(linuxTunPanel(current));
    const devices = node('div'), secretLink = node('div'), restores = node('div');
    let removing = false;
    // @include device-policy.js
    // @include client-review.js
    // @include share-and-restore.js

    // Observe the visible panel only. A browser event is a hint to read the
    // desktop state, never evidence of connectivity or consent to issue.
    let checking = false, changed = false;
    function scheduleWake(delay) {
      if (current !== generation) return;
      clearTimeout(wakeTimer);
      if (!document.hidden) wakeTimer = setTimeout(checkWake, delay);
    }
    wakeSoon = () => {
      if (checking) changed = true;
      else scheduleWake(250);
    };
    async function checkWake() {
      const idle = () => current === generation && !document.hidden &&
        !details.inert && !restores.inert && !removing;
      try {
        if (!idle()) return;
        checking = true;
        const next = await post({action:'wake-status'});
        if (!idle() || changed || !next.delivery || !Array.isArray(next.network_blockers)) return;
        if (next.delivery.revision !== status.delivery.revision) {
          load();
        } else if (lastRestore?.has_pending &&
                   next.network_blockers.join() !== status.network_blockers?.join()) {
          // A baseline observation or expiry can change a blocker without
          // rotating the revision. Leave unrelated devices and links alone.
          status.network_blockers = next.network_blockers;
          drawRestore(lastRestore);
        }
        if (idle()) await checkClients?.();
        if (idle()) await watched?.refresh();
      } catch {
        // A busy or unreachable host is not a transition. Retry only this read.
      } finally {
        checking = false;
        scheduleWake(changed ? 250 : 2500);
        changed = false;
      }
    }
    if (status.delivery) scheduleWake(2500);
    drawDevices(status.devices);
    drawRestore(status.restore);
    details.append(restores, timeZonePanel(current));
    if (window.pwbRtcReview) details.append(window.pwbRtcReview());
    if (window.pwbReachHistory) details.append(window.pwbReachHistory());
    details.append(evidencePanel(current), evidencePanel(current, true), platformPanel(current), devices, secretLink);
    if (status.delivery?.sleeping) return;
    if (!pause && status.share === 'ready' && window.pwbReachability) {
      details.append(window.pwbReachability(status.delivery?.revision));
    }
    // @include ports-and-udp.js
    const issue = button(title('issue'), () => submit('issue'));
    const invite = button(title('inviteCreate'), () => submit('invite'));
    const budget = node('input');
    Object.assign(budget, {type:'number', min:'1', max:'1000000', step:'1', autocomplete:'off'});
    const exportApps = button(title('appSave'), () => submit('app-export'));
    const application = appEditor(policyChanged, exportApps);
    const routerCount = node('input'), routerSize = node('input');
    Object.assign(routerCount, {type:'number', min:'1', max:'30', step:'1', value:'8', required:true});
    Object.assign(routerSize, {type:'number', min:'1', max:'262144', step:'1', value:'65536', required:true});
    const routerTarget = node('select');
    routerTarget.id = 'vpn-router-target';
    routerTarget.autocomplete = 'off';
    routerTarget.append(new Option('OpenClash', 'openclash'), new Option('HomeProxy', 'homeproxy'),
      new Option('Passwall2', 'passwall2'), new Option('Podkop · Outbound Config', 'podkop'));
    const nodeTarget = () => ['homeproxy', 'passwall2', 'podkop'].includes(routerTarget.value);
    const passwall = () => routerTarget.value === 'passwall2';
    const podkop = () => routerTarget.value === 'podkop';
    const countField = node('label', '', title('routerMaxExits'), routerCount);
    const maxExits = () => podkop() ? 1 : routerCount.valueAsNumber;
    const importHint = () => podkop() ? uiLabel('podkop.import') :
      passwall() ? uiLabel('passwall.import') : uiLabel('homeRouter.import');
    const policyHint = () => podkop() ? uiLabel('podkop.policy') :
      passwall() ? uiLabel('passwall.policy') : uiLabel('homeRouter.policy');
    const policyLoss = () => podkop() ? uiLabel('podkop.single') : uiLabel('homeRouter.loss');
    const homeConsent = checkbox(uiLabel('homeRouter.consent'));
    const homeChecks = checkbox(uiLabel('homeRouter.checks'));
    const homeReview = node('div'), routerExplanation = node('div');
    homeReview.setAttribute('role', 'status');
    let routerTicket = 0;
    const routerSecrets = checkbox(uiLabel('personal.includePasswords'));
    const routerSave = button(title('routerSave'), () => {
      if (nodeTarget()) return previewNodes();
      if (routerTarget.value === 'openclash') return submit('router-export');
    });
    const routerNote = hint('');
    routerSave.id = 'vpn-router-export';
    const minutes = node('input');
    minutes.type = 'number';
    minutes.min = '1';
    minutes.max = '1440';
    minutes.value = '15';
    minutes.step = '1';
    const restrict = checkbox(title('domainLimit')), byCountry = checkbox(title('countryRouting'));
    const directSubscription = checkbox(title('directSubscription'));
    directSubscription.input.addEventListener('change', update);
    const ruleArea = node('div'), modeNote = hint('');
    const sites = siteList(false, policyChanged), routes = siteList(false, policyChanged, true, selected);
    const portableRules = () => output.value === 'clash' || output.value === 'sing-box';
    // @include router-and-tunnel.js
    function policyChanged() {
      forgetHomeReview();
      homeConsent.input.checked = false;
      clearLink();
      showTransport(null);
      trust.input.checked = include.input.checked = false;
      routerSecrets.input.checked = false;
      udpPasswords.input.checked = false;
      udpFile.value = '';
      message.textContent = '';
      report.replaceChildren();
      update();
    }
    function chooseRules(current, other, editor) {
      current.input.addEventListener('change', () => {
        other.input.checked = false;
        sites.field.value = '';
        routes.clear();
        ruleArea.replaceChildren();
        if (current.input.checked) ruleArea.append(editor.box);
        policyChanged();
      });
    }
    routerCount.addEventListener('input', policyChanged);
    routerSize.addEventListener('input', policyChanged);
    routerTarget.addEventListener('change', () => {
      routerMode();
      policyChanged();
    });
    for (const box of [routerSecrets, homeConsent, homeChecks]) box.input.addEventListener('change', () => {
      forgetHomeReview();
      report.replaceChildren();
      update();
    });
    budget.addEventListener('input', policyChanged);
    chooseRules(restrict, byCountry, sites);
    chooseRules(byCountry, restrict, routes);
    const choices = node('div','imp-counters');
    const keep = node('input');
    Object.assign(keep, {type:'number', min:'1', max:'30', step:'1', required:true, value:'1'});
    const rank = button(title('rankApply'), async () => {
      if (current !== generation || controls.inert || rank.disabled || !keep.reportValidity()) return;
      const selection = [...selected.values()], limit = keep.valueAsNumber;
      controls.inert = restores.inert = true;
      policyChanged();
      try {
        const result = await post({action:'rank', selection, limit});
        if (current !== generation) return;
        const chosen = result.selection.map(key => candidateFor(status, key));
        if (chosen.length !== Math.min(limit, selection.length) || new Set(chosen).size !== chosen.length ||
            !chosen.every(item => selected.has(item))) throw new Error();
        selected.clear();
        for (const item of chosen) {
          const {id, revision, storage} = item;
          selected.set(item,{id, revision, storage});
        }
        boxes.forEach((box, i) => {
          box.checked = selected.has(status.candidates[i]);
          box.disabled = selected.size >= 30 && !box.checked;
        });
        policyChanged();
        message.textContent = title('rankReview');
      } catch {
        if (current === generation) message.textContent = title('rankUnavailable');
      } finally {
        controls.inert = restores.inert = false;
      }
    });
    if (status.candidates.some(item => item.exit_quality)) details.append(hint(title('exitQualityScope')));
    function update() {
      const confirmed = trust.input.checked && selected.size && selected.size <= 30;
      updateUdp(confirmed);
      updatePair(confirmed);
      splitTun.update(confirmed);
      defaultTun.update(confirmed);
      startPort.disabled = !confirmed || selected.size !== 1 || !!status.private_port || !!pause ||
        application.active() || restrict.input.checked || byCountry.input.checked || budget.value !== '';
      if (!confirmed) udpPasswords.input.checked = false;
      const incompatible = (restrict.input.checked || byCountry.input.checked) && !portableRules();
      const single = byCountry.input.checked && selected.size < 2;
      const direct = byCountry.input.checked && routes.direct();
      rank.disabled = keep.disabled = byCountry.input.checked || selected.size < 2;
      const hasApps = application.active();
      modeNote.textContent = hasApps ? uiLabel('appRules.separate') :
        incompatible ? title('domainFormats') : single ? title('countryMinimum') : direct ? title('directFileOnly') : '';
      download.disabled = !confirmed || incompatible || hasApps;
      directSubscription.label.hidden = !direct || incompatible || single;
      directSubscription.input.disabled = !confirmed;
      if (!confirmed || directSubscription.label.hidden) directSubscription.input.checked = false;
      issue.disabled = !!pause || download.disabled || single || (direct && !directSubscription.input.checked);
      invite.disabled = status.share !== 'ready' || issue.disabled || direct;
      application.update(selected.size === 1 ? selected.keys().next().value : null,
        !restrict.input.checked && !byCountry.input.checked && output.value === 'clash' && budget.value === '', confirmed);
      const nodesOnly = nodeTarget();
      const blocked = nodesOnly ? homeBlocker() : hasApps ? title('routerNoApps') : direct ? title('directFileOnly') : '';
      homeConsent.input.disabled = !confirmed || !!blocked;
      homeChecks.input.disabled = podkop() || !confirmed || !!blocked;
      routerSecrets.input.disabled = nodesOnly && !confirmed;
      routerSave.disabled = !confirmed || !!blocked || (nodesOnly && !homeConsent.input.checked);
      routerNote.textContent = blocked;
      if (!confirmed) {
        forgetHomeReview();
        homeConsent.input.checked = homeChecks.input.checked = false;
      }
      formats.disabled = !confirmed || hasApps;
      check.disabled = !confirmed || !status.core.ok || hasApps;
      count.textContent = uiLabel('personal.selected') + ' ' + selected.size + ' / 30';
    }
    const boxes = [];
    for (const candidate of status.candidates) {
      const {id, revision, storage} = candidate;
      const entry = checkbox(candidateLabel(candidate));
      entry.input.addEventListener('change', () => {
        udpFile.value = '';
        report.replaceChildren();
        reversed = false;
        if (entry.input.checked) selected.set(candidate, {id, revision, storage});
        else selected.delete(candidate);
        if (byCountry.input.checked) routes.review();
        showTransport(null);
        trust.input.checked = include.input.checked = false;
        routerSecrets.input.checked = false;
        for (const box of boxes) box.disabled = selected.size >= 30 && !box.checked;
        message.textContent = '';
        update();
      });
      boxes.push(entry.input);
      choices.append(entry.label);
    }
    trust.input.addEventListener('change', () => {
      forgetHomeReview();
      if (!trust.input.checked) include.input.checked = routerSecrets.input.checked = false;
      update();
    });
    include.input.addEventListener('change', () => report.replaceChildren());
    output.addEventListener('change', () => {
      forgetHomeReview();
      homeConsent.input.checked = false;
      include.input.checked = false;
      routerSecrets.input.checked = false;
      report.replaceChildren();
      showTransport(transport);
      if (restrict.input.checked || byCountry.input.checked || application.active()) policyChanged();
      else update();
    });
    // @include router-export.js

    function resetConsents() {
      trust.input.checked = include.input.checked = routerSecrets.input.checked = false;
      update();
    }
    async function submit(action) {
      if (current !== generation || controls.inert || !trust.input.checked || !selected.size || selected.size > 30) return;
      if (application.active() && action !== 'app-export') return;
      const body = {action, selection:[...selected.values()], confirm:true};
      const router = action === 'router-export';
      if (router) {
        if (routerTarget.value !== 'openclash' || routerSave.disabled ||
            !routerCount.reportValidity() || !routerSize.reportValidity()) return;
        body.max_exits = routerCount.valueAsNumber;
        body.max_bytes = routerSize.valueAsNumber;
        if (restrict.input.checked) {
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
      }
      if (action === 'app-export') {
        const plan = application.plan();
        if (exportApps.disabled || !plan?.apps.length || selected.size !== 1 || output.value !== 'clash' ||
            restrict.input.checked || byCountry.input.checked || budget.value !== '') return;
        const notice = dropsScheme() ? title('socks5hLost') + '\n\n' : '';
        const direct = plan.direct_apps.length > 0;
        const credentials = include.input.checked;
        if (!confirm(notice + uiLabel('appRules.scope') + '\n\n' + uiLabel('appRules.defaultBlock')) ||
            (direct && !confirm(uiLabel('appRules.exposure') + '\n\n' + plan.direct_apps.join('\n') +
              '\n\n' + uiLabel('appRules.confirm'))) ||
            (credentials && !confirm(title('passwordWarning')))) {
          resetConsents();
          return;
        }
        Object.assign(body, plan, {format:'clash', confirm_direct:direct,
          include_credentials:credentials, confirm_credentials:credentials});
      }
      if (byCountry.input.checked && action !== 'check') {
        if (!router && action !== 'formats' && !portableRules()) return;
        const rules = routes.policy();
        if (!rules) return;
        const countries = new Set(rules.map(row => row.country));
        countries.delete('DIRECT');
        const codes = new Set([...selected.keys()].map(row => row.verified_country));
        if (codes.size !== selected.size || countries.size !== codes.size ||
            [...countries].some(code => !codes.has(code))) {
          message.textContent = title('countryMismatch');
          return;
        }
        const direct = rules.filter(row => row.country === 'DIRECT').map(row => row.domain);
        if (direct.length) {
          if (!['export', 'formats', 'issue'].includes(action) || (action === 'issue' && issue.disabled)) return;
          const consent = directConsent(direct, action === 'issue');
          if (!consent) {
            resetConsents();
            return;
          }
          Object.assign(body, consent);
        }
        body.country_routes = rules;
        if (action === 'export') body.action = 'country-export';
      }
      if (router) {
        const credentials = routerSecrets.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        body.include_credentials = body.confirm_credentials = credentials;
      }
      if (action === 'formats') {
        if (restrict.input.checked) {
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
        const credentials = include.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {include_credentials:credentials, confirm_credentials:credentials});
      }
      if (action === 'export' || action === 'issue' || action === 'invite') {
        if (action === 'invite') {
          if (invite.disabled || !budget.reportValidity()) return;
          if (budget.value !== '') {
            if (selected.size !== 1) {
              message.textContent = title('inviteSize');
              return;
            }
            body.device_limit_mb = budget.valueAsNumber;
          }
          body.confirm_share = true;
        }
        if (restrict.input.checked) {
          if (!portableRules()) return;
          const policy = sites.policy();
          if (!policy) return;
          body.destination_policy = policy;
        }
        if (action === 'issue' || action === 'invite') {
          if (!minutes.reportValidity() || !Number.isInteger(minutes.valueAsNumber)) return;
          body.minutes = minutes.valueAsNumber;
        }
        const notice = dropsScheme() ? title('socks5hLost') + '\n\n' : '';
        if (!confirm(notice + udpWarning(output.value, status, transport) + '\n\n' +
                     title(action === 'invite' ? 'inviteConfirm' : action === 'issue' ? 'grantWarning' : 'note'))) return;
        const credentials = include.input.checked;
        if (credentials && !confirm(title('passwordWarning'))) return;
        Object.assign(body, {format:output.value, include_credentials:credentials, confirm_credentials:credentials});
      }
      controls.inert = restores.inert = true;
      if (action !== 'formats') clearLink();
      else showTransport(null);
      report.replaceChildren();
      message.textContent = uiLabel('personal.working');
      try {
        const result = await post(confirmed(body));
        if (current !== generation) {
          if (action === 'issue' || action === 'invite') post({action:'revoke',id:result.grant.id,confirm:true}).catch(() => {});
          return;
        }
        if (router) {
          const info = result.report;
          const file = new Blob([result.content], {type:'application/octet-stream'});
          if (result.filename !== 'openclash.yaml' || typeof result.content !== 'string' ||
              info.source_exits !== body.selection.length || !Number.isInteger(info.exits) ||
              info.exits < 1 || info.exits > body.max_exits || info.bytes !== file.size || file.size > body.max_bytes ||
              typeof info.credentials !== 'boolean' || (info.credentials && !body.include_credentials) ||
              !Array.isArray(info.omitted_positions) || new Set(info.omitted_positions).size !== info.source_exits - info.exits ||
              info.omitted_positions.length !== info.source_exits - info.exits ||
              (body.country_routes && info.omitted_positions.length)) throw new Error();
          const summary = [
            title('routerIncluded') + ' · ' + info.exits + ' / ' + info.source_exits,
            title('routerBytes') + ' · ' + info.bytes,
            udpWarning('clash', status, transport)
          ];
          const omitted = info.omitted_positions.map(i => {
            if (!Number.isInteger(i) || i < 0 || i >= body.selection.length) throw new Error();
            return candidateLabel(candidateFor(status, body.selection[i]));
          });
          if (omitted.length) summary.push(title('routerOmitted') + ' · ' + omitted.length, ...omitted);
          if (!info.credentials) summary.push(title('routerNoPasswords'));
          if (losesSocks5h('clash', status, body.selection)) summary.push(title('socks5hLost'));
          report.append(node('strong', '', title('routerTitle')), ...summary.map(hint));
          message.textContent = '';
          if (!confirm(summary.join('\n') + '\n\n' + title('routerConfirm')) || current !== generation) return;
          await saveAsFallback(file, result.filename);
        } else if (action === 'app-export') {
          if (result.filename !== 'workbench-apps.yaml' || typeof result.content !== 'string') throw new Error();
          const profile = JSON.parse(result.content), tag = profile.proxies[0].name;
          const rules = ['NETWORK,UDP,REJECT',
            ...body.blocked_apps.map(name => 'PROCESS-NAME,' + name + ',REJECT'),
            ...body.apps.map(name => 'PROCESS-NAME,' + name + ',' + tag),
            ...body.direct_apps.map(name => 'PROCESS-NAME,' + name + ',DIRECT'), 'MATCH,REJECT'];
          if (!/^exit-[a-f0-9]{64}$/.test(tag) || profile.proxies.length !== 1 || profile.mode !== 'rule' ||
              profile['find-process-mode'] !== 'always' || JSON.stringify(profile.rules) !== JSON.stringify(rules)) {
            throw new Error();
          }
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
          message.textContent = uiLabel('appRules.import');
        } else if (action === 'formats') {
          showTransport(result.transport);
          report.append(hint(title('formatNote')));
          for (const option of output.options) {
            const info = result.formats[option.value];
            if (info.refusal === 'unsupported_policy') {
              report.append(node('strong','',option.textContent), hint(title('domainFormats')));
              continue;
            }
            report.append(node('strong','',option.textContent), hint(title('supported') + ' ' + info.included +
              ' · ' + title('skipped') + ' ' + info.skipped + (info.refusal ? ' · ' + info.refusal : '')));
            if (info.credentials_omitted) report.append(hint(uiLabel('personal.includePasswords') +
              ' · ' + info.credentials_omitted + ' (credentials_omitted)'));
            for (const [reason,n] of Object.entries(info.reasons)) report.append(hint(reason + ' × ' + n));
          }
          message.textContent = '';
        } else if (action === 'check') {
          message.textContent = result.ok ? title('checked') : title('failed') + ' · ' + result.code;
        } else if (action === 'issue' || action === 'invite') {
          await publish(result, body);
        } else {
          await saveAsFallback(new Blob([result.content], {type:'application/octet-stream'}), result.filename);
          message.textContent = '';
        }
      } catch (error) {
        message.textContent = error?.code === 'https_exit_required' ? uiLabel('deviceRefresh.httpsOnly') :
          title(error?.code === 'preview_expired' ? 'interrupted' :
          action === 'app-export' ? 'appError' :
          ['invalid_share_settings', 'share_unavailable'].includes(error?.code) ? 'inviteInvalidConfig' :
          error?.code === 'country_unverified' ? 'countryMismatch' :
          error?.code === 'country_minimum' ? 'countryMinimum' :
          error?.code === 'invalid_policy' ? 'domainInvalid' :
          router && error?.code === 'incomparable_checks' ? 'rankUnavailable' :
          router && ['invalid_limit', 'profile_too_large', 'pinned_routes_exceed_limit'].includes(error?.code) ?
            'routerLimits' : router ? 'routerFailed' : 'failed');
      } finally {
        controls.inert = restores.inert = false;
        resetConsents();
      }
    }
    const ranking = node('div', 'vpn-rank', hint(title('rankNote')),
      node('label', '', title('rankLimit'), keep), rank);
    controls.append(hint(title('trust')), choices, count, ranking, trust.label, check, hint(title('note')),
      hint(portText('scope')), startPort,
      node('label', '', node('span', '', title('format')), output), udpReport, udpPanel, restrict.label, byCountry.label,
      ruleArea, modeNote, include.label, formats, transportReport, report, download,
      node('label', '', node('span', '', title('duration')), minutes), directSubscription.label, issue);
    routerMode();
    controls.append(node('details', 'advanced-accordion',
      node('summary', '', uiLabel('podkop.title')),
      node('label', '', uiLabel('homeRouter.format'), routerTarget), routerExplanation,
      countField,
      node('label', '', title('routerMaxBytes'), routerSize), routerSecrets.label, routerNote, routerSave, homeReview));
    controls.append(application.panel, pairPanel, splitTun.panel, defaultTun.panel);
    if (status.share === 'ready') {
      controls.append(node('strong', '', uiLabel('familyHelp.invite')), hint(title('inviteReady')), node('label', '', title('inviteBudget'), budget),
        hint(title('inviteBudgetHint')), invite);
    } else {
      controls.append(hint(title(status.share === 'invalid' ? 'inviteInvalidConfig' : 'inviteUnavailable')));
    }
    details.append(controls);
    update();
  }
  for (const event of ['pwb:language', 'pwb:vault-change', 'pwb:provider-change', 'pwb:personal-change']) {
    document.addEventListener(event, reset);
  }
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
