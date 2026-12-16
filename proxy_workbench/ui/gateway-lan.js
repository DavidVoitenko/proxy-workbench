(() => {
  'use strict';
  const toggle = $('gateway-lan-toggle');
  if (!toggle) return;
  const badge = $('gateway-lan-badge');
  const status = $('gateway-lan-status');
  let busy = false;
  let recoveryPanel, recoveryKey, recoveryAt;
  let picker;

  function describe(item, port) {
    return [item.adapter, item.network, item.address + ':' + port].filter(Boolean).join(' · ');
  }

  function choose(preview) {
    const choices = preview.interfaces || [preview];
    if (choices.length === 1) return choices[0];
    return new Promise(resolve => {
      const dialog = picker = document.createElement('dialog');
      dialog.className = 'card';
      const title = document.createElement('h2');
      title.id = 'gateway-lan-choice';
      title.textContent = uiLabel('lanScope.choose');
      dialog.setAttribute('aria-labelledby', title.id);
      dialog.append(title);
      let selected;
      for (const item of choices) {
        const row = document.createElement('p');
        const option = document.createElement('button');
        option.type = 'button';
        option.className = 'button light';
        option.textContent = describe(item, preview.port);
        option.onclick = () => {
          selected = item;
          dialog.close();
        };
        row.append(option);
        dialog.append(row);
      }
      const cancel = document.createElement('button');
      cancel.type = 'button';
      cancel.className = 'button text';
      cancel.textContent = t('common.cancel');
      cancel.onclick = () => dialog.close();
      dialog.append(cancel);
      const expiry = setTimeout(() => {
        dialog.close();
        toast(uiLabel('lanScope.expired'), true);
      }, 60000);
      dialog.onclose = () => {
        clearTimeout(expiry);
        dialog.remove();
        picker = null;
        resolve(selected);
      };
      document.body.append(dialog);
      dialog.showModal();
      cancel.focus();
    });
  }

  function renderRecovery() {
    const notice = state.gateway_recovery;
    if (!notice) {
      recoveryPanel?.remove();
      recoveryKey = null;
      return;
    }
    const {code, port, at} = notice;
    const key = [code, port, at, lang, busy].join('/');
    if (recoveryKey === key) return;
    recoveryKey = key;
    const message = uiLabel('gatewayRecovery.' + code, {port});
    const retry = code === 'occupied' || code === 'failed';
    const problem = retry || code === 'stalled';
    if (!recoveryPanel) recoveryPanel = document.createElement('div');
    recoveryPanel.className = 'button-row';
    recoveryPanel.setAttribute('role', problem ? 'alert' : 'status');
    const text = document.createElement('strong');
    text.textContent = message;
    recoveryPanel.replaceChildren(text);
    if (retry) {
      for (const free_port of [false, true]) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'button light';
        button.textContent = free_port ? uiLabel('gatewayRecovery.free') : t('results.retry');
        button.disabled = busy;
        button.onclick = async () => {
          if (busy) return;
          busy = true;
          render();
          try {
            await api('/api/gateway/recover', {port, free_port});
          } catch (error) {
            toast(error.message, true);
          } finally {
            await poll();
            busy = false;
            render();
          }
        };
        recoveryPanel.append(button);
      }
    }
    status.parentElement.after(recoveryPanel);
    if (at !== recoveryAt) {
      recoveryAt = at;
      toast(message, problem);
    }
  }

  function render() {
    renderRecovery();
    const gateway = state.gateway;
    const on = Boolean(gateway?.lan);
    if (!gateway || on) picker?.close();
    badge.hidden = !on;
    badge.title = on ? uiLabel('lanScope.active', {address:gateway.address}) : '';
    toggle.disabled = busy || !gateway;
    toggle.setAttribute('aria-checked', String(on));
    toggle.classList.toggle('danger', on);
    toggle.textContent = on ? uiLabel('lan.turnOffLanAccess')
      : gateway?.lan_reset ? uiLabel('lan.allowAgain') : uiLabel('lan.allowLanAccess');
    if (!gateway) status.textContent = t('gateway.offline');
    else if (on) status.textContent = badge.title + ' ' + uiLabel('lan.passwordRequiredOnlyShareTheQr');
    else if (gateway.lan_reset) status.textContent = uiLabel('lan.theNetworkChangedLanAccessWas');
    else status.textContent = t('connect.lanOptIn');
  }

  toggle.addEventListener('click', async () => {
    if (busy || !state.gateway) return;
    const enabled = !state.gateway.lan;
    busy = true;
    render();
    try {
      const body = {enabled};
      if (enabled) {
        const preview = await api('/api/gateway/lan/preview', {});
        const item = await choose(preview);
        const accepted = item && state.gateway && !state.gateway.lan && confirm([
          uiLabel('lan.moveTheGatewayToAddressDevices', {address:describe(item, preview.port)}),
          uiLabel('lanScope.visibility'),
          uiLabel('lanScope.local'),
          uiLabel('lanScope.password'),
        ].join('\n\n'));
        if (!accepted) {
          if (preview.interfaces?.length) {
            await api('/api/gateway/lan', {enabled:false, cancel:preview.interfaces[0].confirmation});
          }
          return;
        }
        body.address = item.address;
        body.confirmation = item.confirmation;
      }
      await api('/api/gateway/lan', body);
    } catch (error) {
      toast(error.message, true);
    } finally {
      busy = false;
      await poll();
      render();
    }
  });
  document.addEventListener('pwb:state', render);
  document.addEventListener('pwb:language', render);
  render();
})();
