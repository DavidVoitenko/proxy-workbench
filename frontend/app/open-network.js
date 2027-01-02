// A network that answers for every address (#33): a page of a Wi-Fi network, a VPN program or an antivirus in the way.
// The check leaves its quick filter out by itself. These lines say why it takes longer and what may help.
(() => {
  function render() {
    const during = state?.progress?.open_network;
    const before = state?.export?.open_network;
    for (const [id, info] of [['open-network-scan', during], ['open-network-results', during?.detected ? during : before]]) {
      const line = $(id);
      if (!line) continue;
      const text = info?.detected ? t('openNetwork.warning', {opened: fmt(info.opened || 0), tested: fmt(info.tested || 0)}) +
        ' ' + t('openNetwork.advice') : '';
      // The same words again would make a screen reader repeat them with every state.
      if (line.textContent !== text) line.textContent = text;
      line.hidden = !text;
    }
  }
  document.addEventListener?.('pwb:state', render);
  document.addEventListener?.('pwb:language', render);
})();
