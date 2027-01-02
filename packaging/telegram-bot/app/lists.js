// The phone page and both Telegram views use the same validated profile list.
export function ranked(body) {
  const data = parseFresh(body);
  if (!data || !data.ready || !object(body.iphone_profiles)) return;
  data.latency = Object.fromEntries(Object.entries(data.latency).filter(([, ms]) => count(ms) && ms > 0));
  const delay = cc => data.latency[cc] ?? Infinity;
  data.countries = new Map([...data.countries].sort(([a], [b]) => delay(a) - delay(b)));
  return data;
}

// A search asks for hundreds of names, and a new formatter for each would freeze a phone at every letter.
const names = {};
export function countryName(lang, cc, style = 'short') {
  try {
    names[lang + style] ??= new Intl.DisplayNames(lang, {type: 'region', style, fallback: 'none'});
    return names[lang + style].of(cc) || cc;
  } catch { return cc; }
}

export function flag(cc) {
  return String.fromCodePoint(...[...cc].map(c => 0x1f1e6 + c.charCodeAt(0) - 65));
}

const ALIASES = {
  US: ['usa', 'america', 'америка'],
  GB: ['uk', 'england', 'britain', 'англия', 'британия', 'великобритания'],
  AE: ['uae', 'emirates', 'оаэ', 'эмираты'],
  NL: ['holland', 'голландия'],
  CZ: ['czech', 'czechia', 'чехия'],
  KR: ['korea', 'south korea', 'корея'],
};

function foldText(value) {
  return String(value ?? '').trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[’‘`]/g, "'").replace(/\s+/g, ' ').replace(/^[!?.,;:\s]+|[!?.,;:\s]+$/g, '');
}

function candidates(lang, cc) {
  const names = [];
  for (const l of [lang, 'en']) {
    for (const style of ['short', 'long']) {
      const folded = foldText(countryName(l, cc, style));
      if (folded && !names.includes(folded)) names.push(folded);
    }
  }
  for (const alias of ALIASES[cc] || []) {
    const folded = foldText(alias);
    if (folded && !names.includes(folded)) names.push(folded);
  }
  return names;
}

function editDistance(a, b, limit) {
  if (Math.abs(a.length - b.length) > limit) return limit + 1;
  const rows = a.length + 1, cols = b.length + 1;
  const dp = Array.from({length: rows}, (_, i) => {
    const row = new Uint16Array(cols);
    row[0] = i;
    return row;
  });
  for (let j = 1; j < cols; j++) dp[0][j] = j;
  for (let i = 1; i < rows; i++) {
    let rowMin = limit + 1;
    for (let j = 1; j < cols; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let val = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        val = Math.min(val, dp[i - 2][j - 2] + 1);
      }
      dp[i][j] = val;
      if (val < rowMin) rowMin = val;
    }
    if (rowMin > limit) return limit + 1;
  }
  return dp[a.length][b.length];
}

export function matches(lang, cc, text) {
  const q = foldText(text);
  if (!q) return true;
  if (cc.toLowerCase() === q) return true;
  return candidates(lang, cc).some(name => name.includes(q));
}

export function fuzzyMatches(lang, cc, text) {
  const q = foldText(text);
  if (q.length < 4) return false;
  const limit = q.length >= 7 ? 2 : 1;
  for (const name of candidates(lang, cc)) {
    if (editDistance(q, name, limit) <= limit) return true;
    const words = name.split(/[\s'-]+/);
    if (words.length > 1 && words.some(w => w.length >= 4 && editDistance(q, w, limit) <= limit)) return true;
  }
  return false;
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
export const LINKS = {
  channel: 'https://t.me/ProxyWorkbench', site: 'https://proxyworkbench.com/', github: GITHUB,
  youtube: 'https://www.youtube.com/@ProxyWorkbench', tiktok: 'https://www.tiktok.com/@proxyworkbench',
  instagram: 'https://www.instagram.com/proxyworkbench/',
};
export const shareUrl = ui => 'https://t.me/share/url?url=' + encodeURIComponent(BOT + '?start=home') +
  '&text=' + encodeURIComponent(ui.intro);
