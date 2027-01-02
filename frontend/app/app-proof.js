// One line under the choice of an application of somebody else: which version of it has opened a page with a key of ours,
// and when (unblock/sharing/app_proof.py). Where nobody has looked, nothing is said.
const appProofNames = {vless: 'VLESS', vmess: 'VMess', trojan: 'Trojan', ss: 'Shadowsocks', hysteria2: 'Hysteria 2', tuic: 'TUIC', anytls: 'AnyTLS', wireguard: 'WireGuard'};
let appProofShown = null;
function appProof(before, app) {
  if (!before) return;
  appProofShown = [before, app];
  let line = document.getElementById('ob-phone-proof');
  if (!line) {
    line = document.createElement('p');
    line.id = 'ob-phone-proof';
    line.className = 'hint';
    before.before(line);
  }
  const seen = app?.proof, kinds = Array.isArray(seen?.opens) ? seen.opens : [];
  const version = typeof seen?.version === 'string' ? seen.version.trim() : '';
  const when = typeof seen?.checked === 'string' ? new Date(seen.checked + 'T12:00') : null;
  const valid = Boolean(kinds.length && version && app?.name && when && !Number.isNaN(when.getTime()));
  line.hidden = !valid;
  line.textContent = valid ? uiLabel('appProof.seen', {
    app: String(app.name), version, keys: kinds.map(kind => appProofNames[kind] || kind).join(', '),
    day: when.toLocaleDateString(lang, {dateStyle: 'long'}),
  }) : '';
}
document.addEventListener('pwb:language', () => { if (appProofShown) appProof(...appProofShown); });
