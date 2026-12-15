(() => {
  'use strict';
  const toggle = $('gateway-lan-toggle');
  if (!toggle) return;
  const badge = $('gateway-lan-badge');
  const status = $('gateway-lan-status');
  let busy = false;

  function render() {
    const gateway = state.gateway;
    const on = Boolean(gateway?.lan);
    badge.hidden = !on;
    toggle.disabled = busy || !gateway;
    toggle.setAttribute('aria-checked', String(on));
    toggle.classList.toggle('danger', on);
    toggle.textContent = on ? uiLabel('lan.turnOffLanAccess')
      : gateway?.lan_reset ? uiLabel('lan.allowAgain') : uiLabel('lan.allowLanAccess');
    if (!gateway) status.textContent = t('gateway.offline');
    else if (on) status.textContent = uiLabel('lan.passwordRequiredOnlyShareTheQr');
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
        const address = preview.address + ':' + preview.port;
        if (!confirm(uiLabel('lan.moveTheGatewayToAddressDevices', {address}))) return;
        body.confirmation = preview.confirmation;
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
