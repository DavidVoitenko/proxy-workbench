(() => {
  'use strict';
  const toggle = $('gateway-lan-toggle');
  if (!toggle) return;
  const badge = $('gateway-lan-badge');
  const status = $('gateway-lan-status');
  const tr = (en, ru) => lang === 'ru' ? ru : en;
  let busy = false;

  function render() {
    const gateway = state.gateway;
    const on = Boolean(gateway?.lan);
    badge.hidden = !on;
    toggle.disabled = busy || !gateway;
    toggle.setAttribute('aria-checked', String(on));
    toggle.classList.toggle('danger', on);
    toggle.textContent = on ? tr('Turn off LAN access', 'Отключить доступ из сети')
      : gateway?.lan_reset ? tr('Allow again', 'Разрешить снова') : tr('Allow LAN access', 'Доступ из сети');
    if (!gateway) status.textContent = t('gateway.offline');
    else if (on) status.textContent = tr('Password required. Only share the QR code with trusted devices.',
      'Для подключения нужен пароль. Показывайте QR-код только доверенным устройствам.');
    else if (gateway.lan_reset) status.textContent = tr(
      'The network changed. LAN access was closed. Allow access on the new network?',
      'Сеть сменилась. Доступ закрыт. Разрешить доступ в новой сети?');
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
        if (!confirm(tr(
          'Move the gateway to ' + address + '? Devices that can reach this address can connect with the new password. Current connections will close. Only allow access on a trusted network.',
          'Переключить шлюз на ' + address + '? Устройства, которым доступен этот адрес, смогут подключиться с новым паролем. Текущие соединения закроются. Разрешайте доступ только в доверенной сети.'
        ))) return;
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
