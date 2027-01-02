(() => {
  'use strict';
  const anchor = document.getElementById('vpn-preview');
  if (!anchor) return;
  const text = key => uiLabel('phoneDesk.' + key);
  const ops = key => uiLabel('phoneOps.' + key);
  const post = data => api('/api/phone-control', data);
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const hint = content => node('p', 'hint', content);
  function button(caption, action) {
    const control = node('button', 'button light', caption);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }
  const title = node('summary');
  const controls = node('div');
  const secret = node('div');
  const message = hint('');
  message.setAttribute('role', 'status');
  const panel = node('details', 'advanced-accordion', title, controls, secret, message);
  const root = node('section', 'card', panel);
  root.id = 'phone-control';
  anchor.after(root);
  let epoch = 0, pending = false, timer;

  function hide() {
    clearTimeout(timer);
    secret.replaceChildren();
  }
  function reset() {
    ++epoch;
    hide();
    title.textContent = text('title');
    controls.replaceChildren();
    controls.inert = pending = false;
    message.textContent = '';
  }
  function qr(link, seconds, suffix) {
    if (typeof link !== 'string' || !Number.isInteger(seconds) || seconds < 1 || seconds > 300) throw new Error();
    const parsed = new URL(link);
    const [a, b] = parsed.hostname.split('.').map(Number);
    if (parsed.protocol !== 'https:' || !/^[0-9]+(?:\.[0-9]+){3}$/.test(parsed.hostname) ||
        !(a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
          parsed.hostname === '127.0.0.1') || Number(parsed.port) < 1024 ||
        !/^#[A-Za-z0-9_-]{43}$/.test(parsed.hash) || link !== parsed.origin + '/phone' + parsed.hash) {
      throw new Error();
    }
    // Only the local vector encoder receives the private URL.
    const template = document.createElement('template');
    template.innerHTML = makeQR(link);
    const svg = template.content.firstElementChild;
    if (svg?.localName !== 'svg') throw new Error();
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', text('qr'));
    svg.setAttribute('width', '320');
    svg.setAttribute('height', '320');
    secret.replaceChildren(node('h3', '', text('qr') + ' · ' + suffix), svg,
      hint(text('scan')), button(text('hide'), hide));
    timer = setTimeout(hide, seconds * 1000);
  }
  function draw(model) {
    controls.replaceChildren(hint(text('hint')), hint(ops('hint')), button(text('refresh'), () => update()));
    if (!model.devices.length) controls.append(hint(text('empty')));
    for (const device of model.devices) {
      const suffix = device.id.slice(-8);
      const expires = new Date(device.expires_at * 1000).toLocaleString(document.documentElement.lang);
      const selection = suffix + ' · ' + text('expires') + ' ' + expires;
      const row = node('div', 'button-row', node('strong', '', selection));
      const right = device.permission;
      const port = device.port_control;
      const country = device.country_control;
      const options = country && [
        ops('countryCurrent') + ' · ' + (country.selected || ops('countryOriginal')),
        ops('countryAvailable') + ' · ' + (country.available.join(', ') || '—')
      ].join('\n');
      if (country) row.append(hint(options.replaceAll('\n', ' · ')));
      if (port) {
        row.append(hint(ops(port.state)));
        if (port.state === 'stopped') {
          row.append(button(ops('start'), () => {
            if (window.confirm(selection + '\n' + ops('startConfirm'))) {
              update({action:'start-port', id:device.id, binding:port.binding, revision:model.revision, confirm:true});
            }
          }));
        } else if (port.paused) {
          row.append(button(ops('resume'), () => {
            if (window.confirm(selection + '\n' + ops('resumeConfirm'))) {
              update({action:'resume-port', id:device.id, binding:port.binding, revision:model.revision, confirm:true});
            }
          }));
        }
      }
      if (right) {
        const scope = right.can_power ? ops('powerScope') : right.can_country ? ops('countryScope') :
          right.can_pause ? ops('scope') : text(right.can_revoke ? 'canRevoke' : 'readOnly');
        const withdraw = right.can_power ? ops('powerWithdraw') : right.can_country ? ops('countryStop') :
          right.can_pause ? ops('stopConfirm') : text('stopConfirm');
        row.append(hint([scope, text(right.opened ? 'used' : 'pending'), text('seconds') + ' ' + right.seconds].join(' · ')));
        row.append(button(text('stop'), () => {
          if (window.confirm(selection + '\n' + withdraw)) {
            update({action:'cancel', id:device.id, permission:right.id, confirm:true});
          }
        }));
      } else {
        for (const can_revoke of [false, true]) {
          const caption = can_revoke ? 'revoke' : 'view';
          row.append(button(text(caption), () => {
            if (window.confirm(selection + '\n' + text(caption + 'Confirm'))) {
              update({action:'allow', id:device.id, revision:model.revision, can_revoke, confirm:true});
            }
          }));
        }
        if (country) {
          row.append(button(ops('countryAllow'), () => {
            if (window.confirm([selection, options, ops('countryConfirm')].join('\n'))) {
              update({action:'allow-country', id:device.id, binding:country.binding, revision:model.revision, confirm:true});
            }
          }));
        }
        if (port && port.state !== 'paused') {
          row.append(button(ops('powerAllow'), () => {
            if (window.confirm(selection + '\n' + ops('powerConfirm'))) {
              update({action:'allow-power', id:device.id, binding:port.binding, revision:model.revision, confirm:true});
            }
          }));
        }
        if (port && port.state !== 'stopped') {
          row.append(button(ops('allow'), () => {
            if (window.confirm(selection + '\n' + ops('allowConfirm'))) {
              update({action:'allow-port', id:device.id, binding:port.binding, revision:model.revision, confirm:true});
            }
          }));
        }
      }
      controls.append(row);
    }
  }
  async function update(change) {
    if (pending || !panel.open || !root.isConnected) return;
    hide();
    const view = epoch;
    const live = () => epoch === view && root.isConnected && panel.open && !document.hidden;
    pending = controls.inert = true;
    message.textContent = '';
    let issued;
    try {
      if (change) {
        const reply = await post(change);
        if (['allow','allow-port','allow-country','allow-power'].includes(change.action)) issued = reply;
      }
      if (!live()) return;
      const model = await post({action:'status'});
      if (!live()) return;
      draw(model);
      if (issued) {
        const row = model.devices.find(item => item.id === change.id);
        const portRole = change.action === 'allow-port';
        const powerRole = change.action === 'allow-power';
        const countryRole = change.action === 'allow-country';
        if (!row?.permission || row.permission.id !== issued.permission || row.permission.opened ||
            row.permission.can_revoke !== (change.can_revoke === true) ||
            row.permission.can_pause !== portRole || row.permission.can_power !== powerRole ||
            row.permission.can_country !== countryRole ||
            (countryRole && row.country_control?.binding !== change.binding) ||
            ((portRole || powerRole) && row.port_control?.binding !== change.binding)) throw new Error();
        qr(issued.link, row.permission.seconds, change.id.slice(-8));
        issued = null;
      }
    } catch {
      if (live()) {
        hide();
        controls.replaceChildren(button(text('refresh'), () => update()));
        message.textContent = text('failed');
      }
    } finally {
      if (issued) {
        // A permission whose QR was never displayed should not stay active.
        const permission = issued.permission;
        issued = null;
        post({action:'cancel', id:change.id, permission, confirm:true}).catch(() => {});
      }
      if (view === epoch) pending = controls.inert = false;
    }
  }
  function close() {
    panel.open = false;
    reset();
  }
  panel.addEventListener('toggle', () => {
    reset();
    if (panel.open) update();
  });
  for (const name of ['pwb:language', 'pwb:tab', 'pwb:personal-change', 'pwb:provider-change', 'pwb:vault-change']) {
    document.addEventListener(name, close);
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden) close(); });
  window.addEventListener('pagehide', close);
  reset();
})();
