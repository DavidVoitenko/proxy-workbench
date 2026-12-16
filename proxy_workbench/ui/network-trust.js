(() => {
  'use strict';
  const anchor = document.getElementById('vpn-preview');
  if (!anchor) return;
  const text = key => uiLabel('vpn.trust' + key);
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const root = node('section', 'card');
  root.id = 'network-trust';
  anchor.after(root);
  const panel = node('details', 'advanced-accordion');
  const title = node('summary');
  const content = node('div');
  const message = node('p', 'hint');
  message.setAttribute('role', 'status');
  panel.append(title, content, message);
  root.append(panel);
  let epoch = 0, pending = false;
  function button(caption, fn) {
    const control = node('button', 'button light', caption);
    control.type = 'button';
    control.addEventListener('click', fn);
    return control;
  }
  const hint = value => node('p', 'hint', value);
  const medium = value => value === 'wifi' ? 'Wi-Fi' : 'Ethernet';
  const rule = value => text(value === 'optional' ? 'Optional' : 'Blocked');
  function describe(state) {
    if (state.reason === 'name_only_match') return text('Mismatch');
    if (state.reason === 'offline') return text('Offline');
    if (state.state === 'paused') return text('Login');
    if (state.state === 'trusted') return text('Trusted');
    if (state.state === 'protect') return text('Unknown') + ' · ' + text('Required');
    return text('Waiting');
  }
  function controls() {
    return node('div', 'button-row',
      button(text('Refresh'), () => request({action:'status'})),
      button(text('Observe'), () => {
        if (window.confirm(text('ObserveConfirm'))) request({action:'observe', confirm:true});
      }));
  }
  function draw(state) {
    const last = new Map([['network','Network'], ['vault-lock','Lock'], ['sleep','Sleep'], ['wake','Wake']]);
    content.replaceChildren(hint(text('Hint')), hint(text(state.watching ? 'Watching' : 'Manual')), controls(),
      node('h3', '', text('Current')),
      hint([state.medium ? medium(state.medium) : '', describe(state)].filter(Boolean).join(' · ')),
      hint(text('LastStop') + ' · ' + text(last.get(state.interruption) || 'None')));
    if (state.failed) message.textContent = text('Error');
    if (state.can_trust === true) {
      const select = node('select');
      select.autocomplete = 'off';
      select.setAttribute('aria-label', text('Add'));
      for (const vpn of ['optional', 'blocked_only']) {
        const option = node('option', '', rule(vpn));
        option.value = vpn;
        select.append(option);
      }
      content.append(node('div', 'button-row', select, button(text('Add'), () => {
        if (window.confirm(text('AddConfirm') + '\n' + rule(select.value))) {
          request({action:'trust', confirm:true, revision:state.revision, vpn:select.value});
        }
      })));
    }
    content.append(node('h3', '', text('Rules')));
    if (!state.rules.length) content.append(hint(text('Empty')));
    state.rules.forEach((item, index) => {
      const parts = ['#' + (index + 1), medium(item.medium), rule(item.vpn)];
      if (item.current) parts.push(text('Current'));
      if (item.pinned) parts.push(text('Pinned'));
      const description = parts.join(' · ');
      content.append(node('div', 'button-row', hint(description), button(text('Remove'), () => {
        if (window.confirm(text('RemoveConfirm') + '\n' + description)) {
          request({action:'forget', confirm:true, revision:state.revision, index});
        }
      })));
    });
  }
  async function request(payload) {
    if (pending || !panel.open || !root.isConnected) return;
    const view = epoch;
    pending = true;
    content.inert = true;
    message.textContent = '';
    try {
      const result = await api('/api/network-trust', payload);
      if (epoch === view && panel.open) draw(result);
    } catch {
      if (epoch === view) {
        content.replaceChildren(controls());
        message.textContent = text('Error');
      }
    } finally {
      if (epoch === view) content.inert = pending = false;
    }
  }
  function reset() {
    ++epoch;
    content.inert = pending = false;
    title.textContent = text('Title');
    content.replaceChildren();
    message.textContent = '';
  }
  panel.addEventListener('toggle', () => {
    reset();
    if (panel.open) request({action:'status'});
  });
  function close() {
    panel.open = false;
    reset();
  }
  for (const event of ['pwb:language', 'pwb:tab', 'pwb:vault-change']) {
    document.addEventListener(event, close);
  }
  window.addEventListener('pagehide', close);
  reset();
})();
