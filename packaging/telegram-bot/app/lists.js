// The phone page and both Telegram views use the same validated profile list.
export function ranked(body) {
  const data = parseFresh(body);
  if (!data || !data.ready || !object(body.iphone_profiles)) return;
  const delay = cc => count(data.latency[cc]) && data.latency[cc] > 0 ? data.latency[cc] : Infinity;
  data.countries = new Map([...data.countries].sort(([a], [b]) => delay(a) - delay(b)));
  return data;
}

export function countryName(lang, cc, style = 'short') {
  try {
    return new Intl.DisplayNames(lang, {type: 'region', style, fallback: 'none'}).of(cc) || cc;
  } catch { return cc; }
}

export function flag(cc) {
  return String.fromCodePoint(...[...cc].map(c => 0x1f1e6 + c.charCodeAt(0) - 65));
}

export function matches(lang, cc, text) {
  const fold = value => value.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const q = fold(text);
  return cc.toLowerCase() === q || [lang, 'en'].some(l =>
    ['short', 'long'].some(style => fold(countryName(l, cc, style)).includes(q)));
}

export function proxyList(doc) {
  if (doc?.schema !== 1 || !Array.isArray(doc.proxies) || doc.proxies.length > 20 ||
      typeof doc.checked_at !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(doc.checked_at)) return;
  const time = Date.parse(doc.checked_at);
  if (!Number.isFinite(time) || time > Date.now() + 300000 ||
      new Date(time).toISOString() !== doc.checked_at.replace('Z', '.000Z')) return;
  const sorted = doc.proxies.filter(valid).sort((a, b) => a.latency_ms - b.latency_ms);
  const rows = sorted.filter((row, i) => sorted.findIndex(p => p.server === row.server) === i);
  if (!rows.length) return;
  return {rows, time, stale: Date.now() - time > 21600000};
}

export function proxyUrl(row) {
  const mt = row.kind === 'mtproto';
  return 'https://t.me/' + (mt ? 'proxy' : 'socks') + '?server=' + row.server + '&port=' + row.port +
    (mt ? '&secret=' + encodeURIComponent(row.secret) : '');
}

export const handoff = (ui, cc) => ui.page + '?step=open&app=sing-box&country=' + cc;
export const page = (ui, name) => ui.page.replace('/iphone', '/' + name);
export const BOT = 'https://t.me/ProxyWorkbenchBot';
export const GITHUB = 'https://github.com/DavidVoitenko/proxy-workbench';
export const shareUrl = ui => 'https://t.me/share/url?url=' + encodeURIComponent(BOT + '?start=home') +
  '&text=' + encodeURIComponent(ui.intro);
