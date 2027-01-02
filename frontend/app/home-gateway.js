// Home gateway card inside "Other devices -> TV and console" (no router required).
(() => {
  const road = $('ob-road-tv');
  const template = $('ob-homegw-template');
  if (!road || !template) return;

  const anchor = $('ob-tv-screen');
  const frag = template.content.cloneNode(true);
  const stepNode = frag.getElementById('ob-tv-gateway-step');
  const cardNode = frag.getElementById('ob-tv-gateway');
  if (anchor && anchor.parentNode === road) {
    road.insertBefore(cardNode, anchor);
  } else {
    road.append(cardNode);
  }
  const other = $('ob-tv-other');
  if (other && other.parentNode === road) {
    other.after(stepNode);
  } else {
    road.append(stepNode);
  }

  const el = id => $('ob-homegw-' + id);
  const label = (key, values) => uiLabel('unblock.homegw.' + key, values);
  let busy = false, pollTimer = null, currentStatus = null, lastDevices = [], lastIssues = [], lastMessage = null;

  const issueText = issue => {
    const code = issue?.code || 'error';
    if (code === 'port_taken') {
      const ports = Array.isArray(issue.ports) && issue.ports.length ? issue.ports : [53, 80, 443];
      return label(ports.length > 1 ? 'refusal.ports_taken' : 'refusal.port_taken', {ports: ports.join(', ')});
    }
    return label('refusal.' + code) || label('refusal.error');
  };

  function setMessage(key, values) {
    lastMessage = key ? {key, values} : null;
    el('message').textContent = key ? label(key, values) : '';
  }

  function showRefusals(issues) {
    const box = el('refusals');
    lastIssues = Array.isArray(issues) ? issues : [];
    if (!lastIssues.length) {
      box.replaceChildren();
      box.hidden = true;
      return;
    }
    const list = document.createElement('ul');
    for (const item of lastIssues) {
      const li = document.createElement('li');
      li.textContent = issueText(item);
      list.append(li);
    }
    box.replaceChildren(list);
    box.hidden = false;
  }

  function formatSeen(lastSeen) {
    const vals = Object.values(lastSeen || {}).filter(v => typeof v === 'number' && v >= 0);
    if (!vals.length) return label('seenNone');
    const sec = Math.min(...vals);
    if (sec < 60) return label('seenSec', {count: Math.floor(sec)});
    if (sec < 3600) return label('seenMin', {count: Math.floor(sec / 60)});
    return label('seenHour', {count: Math.floor(sec / 3600)});
  }

  function fillServers(servers) {
    const select = el('server');
    const previous = select.value;
    select.replaceChildren();
    const list = Array.isArray(servers) ? servers : [];
    if (!list.length) {
      select.append(new Option(label('noOwnServer'), ''));
      el('stranger-warn').hidden = false;
      return;
    }
    el('stranger-warn').hidden = true;
    for (const item of list) {
      const title = item.port ? `${item.name} (:${item.port})` : item.name;
      select.append(new Option(title, item.id));
    }
    if (list.some(item => item.id === previous)) select.value = previous;
  }

  function fillDevices(devices) {
    const select = el('device');
    const previous = select.value;
    select.replaceChildren();
    const list = Array.isArray(devices) ? devices : [];
    lastDevices = list;
    select.append(new Option(label('chooseDevice'), ''));
    for (const item of list) {
      const tag = item.label ? ` · ${item.label}` : '';
      select.append(new Option(`${item.address}${tag}`, item.address));
    }
    if (list.some(item => item.address === previous)) select.value = previous;
  }

  function renderModeNote(status) {
    const modeSelect = el('mode');
    const allOpt = modeSelect.querySelector('option[value="everything"]');
    const supported = Boolean(status?.everything_supported);
    if (allOpt) allOpt.disabled = !supported;
    if (!supported && modeSelect.value === 'everything') modeSelect.value = 'web';
    const note = el('mode-note');
    if (!supported) {
      note.textContent = label('everythingPending');
      note.hidden = false;
    } else {
      note.textContent = '';
      note.hidden = true;
    }
  }

  function renderStatus(status) {
    currentStatus = status;
    renderModeNote(status);
    fillServers(status?.own_servers || []);
    const on = Boolean(status?.running);
    const needsRestore = Boolean(status?.needs_restore && !on);
    const numWrap = el('numbers-wrap');
    if (numWrap) numWrap.hidden = !on;
    el('on').hidden = !(on || needsRestore);
    el('restore').hidden = !(on || needsRestore);
    el('start').hidden = on;
    el('tv-note').hidden = on || !status?.tv_note;
    if (on) {
      const first = (status.numbers || [])[0] || {};
      el('n-ip').textContent = first.device_ip || (status.devices || [])[0] || '';
      el('n-mask').textContent = first.subnet_mask || status.subnet_mask || '';
      el('n-gw').textContent = first.gateway || status.host || '';
      el('n-dns').textContent = first.dns || status.host || '';
      el('seen').textContent = formatSeen(status.last_seen);
      showRefusals([]);
      startPoll();
    } else {
      stopPoll();
      if (status?.issues?.length) showRefusals(status.issues);
    }
  }

  function stopPoll() {
    if (pollTimer) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }

  function startPoll() {
    stopPoll();
    pollTimer = setTimeout(async () => {
      if ($('ob-tv-gateway-step').hidden) return;
      try {
        const reply = await api('/api/unblock', {action: 'home_gateway.status'}, {timeoutMs: 10000});
        if (reply?.ok) renderStatus(reply);
      } catch { /* retry on next view */ }
    }, 3000);
  }

  async function refreshStatus() {
    try {
      const reply = await api('/api/unblock', {action: 'home_gateway.status'}, {timeoutMs: 10000});
      if (reply?.ok) renderStatus(reply);
    } catch {
      setMessage('refusal.error');
    }
  }

  async function discover() {
    if (busy) return;
    busy = true;
    el('find').disabled = true;
    setMessage('finding');
    try {
      const reply = await api('/api/unblock', {action: 'home_gateway.discover', agree: true}, {timeoutMs: 30000});
      if (!reply?.ok) throw new Error('discover');
      fillDevices(reply.devices || []);
      fillServers(reply.own_servers || []);
      showRefusals(reply.issues || []);
      if ((reply.devices || []).length) setMessage('found', {count: reply.devices.length});
      else setMessage('foundNone');
    } catch {
      setMessage('refusal.error');
    } finally {
      el('find').disabled = false;
      busy = false;
    }
  }

  async function start() {
    if (busy) return;
    const deviceIp = (el('ip').value.trim() || el('device').value).trim();
    const serverId = el('server').value || null;
    const mode = el('mode').value || 'web';
    const ipv4Ok = el('ipv4-ok').checked;
    if (!deviceIp) {
      showRefusals([{code: 'invalid_device'}]);
      return;
    }
    busy = true;
    el('start').disabled = true;
    setMessage('starting');
    try {
      const reply = await api('/api/unblock', {
        action: 'home_gateway.start',
        devices: [deviceIp],
        server_id: serverId,
        mode,
        ipv4_confirmed: ipv4Ok,
        accept_strangers: false,
      }, {timeoutMs: 45000});
      if (!reply?.ok) throw new Error('start');
      if (reply.refused || !reply.started) {
        showRefusals(reply.issues || [{code: 'error'}]);
        setMessage('');
        return;
      }
      setMessage('started');
      await refreshStatus();
    } catch {
      setMessage('refusal.error');
    } finally {
      el('start').disabled = false;
      busy = false;
    }
  }

  async function restore() {
    if (busy) return;
    busy = true;
    el('restore').disabled = true;
    setMessage('restoring');
    try {
      const reply = await api('/api/unblock', {action: 'home_gateway.stop'}, {timeoutMs: 30000});
      if (!reply?.ok) throw new Error('stop');
      setMessage('');
      await refreshStatus();
      el('tv-note').hidden = false;
    } catch {
      setMessage('refusal.error');
    } finally {
      el('restore').disabled = false;
      busy = false;
    }
  }

  fillDevices([]);
  el('find').addEventListener('click', discover);
  el('start').addEventListener('click', start);
  el('restore').addEventListener('click', restore);
  el('device').addEventListener('change', () => {
    if (el('device').value) el('ip').value = el('device').value;
  });
  cardNode.addEventListener('click', () => {
    setTimeout(refreshStatus, 50);
  });
  document.addEventListener('pwb:language', () => {
    if (currentStatus) renderStatus(currentStatus);
    fillDevices(lastDevices);
    if (lastIssues.length) showRefusals(lastIssues);
    if (lastMessage) el('message').textContent = label(lastMessage.key, lastMessage.values);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopPoll();
    else if (!$('ob-tv-gateway-step').hidden && currentStatus?.running) refreshStatus();
  });
})();
