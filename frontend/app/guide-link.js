// Built-in offline guides helper. Links to packed guides stay inside the program;
// unpacked guides and the interactive demo keep leading to proxyworkbench.com.
const PACKED_GUIDES = new Set([
  'it-does-not-work',
  'connect',
  'connected-but-nothing-opens',
  'fix-internet',
  'hotel-wifi',
  'messages',
  'turn-off-vpn',
  'remove-the-app',
  'is-it-safe',
  'choose',
  'check-connection',
  'site-does-not-open',
  'phone-android',
  'phone-iphone',
  'iphone',
  'android-tv',
  'tv-console-router',
  'tv-brands',
  'family',
  'help-relatives',
  'home-exit',
  'before-a-trip',
  'without-internet',
  'own-server',
  'buy-own-vpn',
  'i-have-a-key',
  'ai-services',
  'whole-computer',
  'allowed-sites-only',
  'wireguard-linux-window',
  'free-vpn-windows',
  'free-vpn-mac',
  'free-vpn-linux',
  'android-permissions',
  'playstation',
  'nintendo-switch',
  'xbox',
  'extension',
  'find-free-proxies',
  'check-my-list',
  'program/everyday-help',
  'program/when-something-breaks',
]);

function inDemoMode() {
  return typeof DEMO === 'object' && DEMO !== null;
}

function guideSiteUrl(name, anchor = '', code = lang) {
  const siteCode = code === 'zh' ? 'zh-CN' : code;
  const suffix = !code || code === 'en' ? '' : '.' + siteCode;
  const programSuffix = code === 'ru' ? '.ru' : '';
  const path = name.startsWith('program/')
    ? '/' + name.slice('program/'.length) + programSuffix + '.html'
    : '/start/' + name + suffix + '.html';
  return 'https://proxyworkbench.com' + path + (anchor || '');
}

function guideLink(name, anchor = '', code = lang) {
  if (!inDemoMode() && PACKED_GUIDES.has(name)) {
    return '/guide/' + name + '?lang=' + encodeURIComponent(code || 'en') + (anchor || '');
  }
  return guideSiteUrl(name, anchor, code);
}

function guideIndexLink(code = lang) {
  if (inDemoMode()) {
    const siteCode = code === 'zh' ? 'zh-CN' : code;
    const suffix = !code || code === 'en' ? '' : '.' + siteCode;
    return 'https://proxyworkbench.com/guides' + suffix + '.html';
  }
  return '/guide/?lang=' + encodeURIComponent(code || 'en');
}

function syncGuideDoor() {
  const door = $('help-guides-link');
  if (!door) return;
  door.href = guideIndexLink();
}

syncGuideDoor();
document.addEventListener?.('pwb:language', syncGuideDoor);
