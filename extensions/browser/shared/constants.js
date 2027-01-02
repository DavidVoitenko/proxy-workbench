// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  const mod = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = mod;
  }
  root.PwbConstants = mod;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const PROXY_LIST_URLS = Object.freeze([
    'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt',
    'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/proxies.txt',
    'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt',
  ]);

  const COUNTRY_URLS = Object.freeze(PROXY_LIST_URLS.map((url) =>
    url.replace('proxies.txt', 'proxies/countries.json')));

  const METADATA_URLS = Object.freeze([
    'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.json',
    'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.json',
    'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.json',
    'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.json',
  ]);

  const DEFAULT_TEST_URL = 'https://www.gstatic.com/generate_204';
  const PROBE_TIMEOUT_MS = 6000;
  const MAX_CANDIDATES = 12;
  const LIST_CACHE_MS = 30 * 60 * 1000;
  const HEALTH_ALARM = 'pwb_ext_health_v1';
  const HEALTH_PERIOD_MIN = 1;
  const MAX_LIST_BYTES = 2 * 1024 * 1024;
  const FETCH_TIMEOUT_MS = 8000;

  const LOCAL_GATEWAY_DEFAULT = Object.freeze({
    scheme: 'http',
    host: '127.0.0.1',
    port: 8899,
  });

  const SITE_PRESETS = Object.freeze([
    Object.freeze({
      id: 'video',
      labelKey: 'group_video',
      domains: Object.freeze([
        'youtube.com', 'youtu.be', 'googlevideo.com', 'ytimg.com', 'ggpht.com', 'vimeo.com', 'vimeocdn.com',
      ]),
    }),
    Object.freeze({
      id: 'ai',
      labelKey: 'group_ai',
      domains: Object.freeze([
        'chatgpt.com', 'openai.com', 'oaistatic.com', 'oaiusercontent.com', 'claude.ai', 'gemini.google.com',
      ]),
    }),
    Object.freeze({
      id: 'social',
      labelKey: 'group_social',
      domains: Object.freeze([
        'instagram.com', 'cdninstagram.com', 'fbcdn.net', 'x.com', 'twitter.com', 'twimg.com', 't.co', 'facebook.com',
      ]),
    }),
    Object.freeze({
      id: 'youtube',
      label: 'YouTube',
      domains: Object.freeze(['youtube.com', 'youtu.be', 'googlevideo.com', 'ytimg.com', 'ggpht.com']),
    }),
    Object.freeze({
      id: 'instagram',
      label: 'Instagram',
      domains: Object.freeze(['instagram.com', 'cdninstagram.com', 'fbcdn.net']),
    }),
    Object.freeze({
      id: 'x',
      label: 'X',
      domains: Object.freeze(['x.com', 'twitter.com', 'twimg.com', 't.co']),
    }),
    Object.freeze({
      id: 'chatgpt',
      label: 'ChatGPT',
      domains: Object.freeze(['chatgpt.com', 'openai.com', 'oaistatic.com', 'oaiusercontent.com']),
    }),
    Object.freeze({
      id: 'discord',
      label: 'Discord',
      domains: Object.freeze(['discord.com', 'discord.gg', 'discordapp.com', 'discordapp.net']),
    }),
    Object.freeze({
      id: 'spotify',
      label: 'Spotify',
      domains: Object.freeze(['spotify.com', 'scdn.co', 'spotifycdn.com']),
    }),
  ]);

  const SUPPORTED_LANGS = Object.freeze([
    'en', 'ru', 'uk', 'pl', 'de', 'fr', 'es', 'pt_BR', 'it',
    'tr', 'ja', 'zh_CN', 'fa', 'ar', 'hi', 'id', 'vi', 'ko',
    'ur', 'bn', 'uz', 'kk', 'az', 'my',
  ]);

  const RTL_LANGS = Object.freeze(['fa', 'ar', 'ur']);

  const LANG_OPTIONS = Object.freeze([
    Object.freeze({ code: 'en', label: 'English', shortLabel: 'EN' }),
    Object.freeze({ code: 'ru', label: 'Русский', shortLabel: 'RU' }),
    Object.freeze({ code: 'uk', label: 'Українська', shortLabel: 'UK' }),
    Object.freeze({ code: 'pl', label: 'Polski', shortLabel: 'PL' }),
    Object.freeze({ code: 'de', label: 'Deutsch', shortLabel: 'DE' }),
    Object.freeze({ code: 'fr', label: 'Français', shortLabel: 'FR' }),
    Object.freeze({ code: 'es', label: 'Español', shortLabel: 'ES' }),
    Object.freeze({ code: 'pt_BR', label: 'Português (Brasil)', shortLabel: 'PT-BR' }),
    Object.freeze({ code: 'it', label: 'Italiano', shortLabel: 'IT' }),
    Object.freeze({ code: 'tr', label: 'Türkçe', shortLabel: 'TR' }),
    Object.freeze({ code: 'ja', label: '日本語', shortLabel: 'JA' }),
    Object.freeze({ code: 'zh_CN', label: '简体中文', shortLabel: 'ZH-CN' }),
    Object.freeze({ code: 'fa', label: 'فارسی', shortLabel: 'FA' }),
    Object.freeze({ code: 'ar', label: 'العربية', shortLabel: 'AR' }),
    Object.freeze({ code: 'hi', label: 'हिन्दी', shortLabel: 'HI' }),
    Object.freeze({ code: 'id', label: 'Bahasa Indonesia', shortLabel: 'ID' }),
    Object.freeze({ code: 'vi', label: 'Tiếng Việt', shortLabel: 'VI' }),
    Object.freeze({ code: 'ko', label: '한국어', shortLabel: 'KO' }),
    Object.freeze({ code: 'ur', label: 'اردو', shortLabel: 'UR' }),
    Object.freeze({ code: 'bn', label: 'বাংলা', shortLabel: 'BN' }),
    Object.freeze({ code: 'uz', label: 'Oʻzbekcha', shortLabel: 'UZ' }),
    Object.freeze({ code: 'kk', label: 'Қазақша', shortLabel: 'KK' }),
    Object.freeze({ code: 'az', label: 'Azərbaycanca', shortLabel: 'AZ' }),
    Object.freeze({ code: 'my', label: 'မြန်မာ', shortLabel: 'MY' }),
  ]);

  const SUPPORTED_LANG_SET = new Set(SUPPORTED_LANGS);
  const LANG_OPTION_MAP = Object.freeze(
    Object.fromEntries(LANG_OPTIONS.map((opt) => [opt.code, opt]))
  );

  const DEFAULT_SETTINGS = Object.freeze({
    source: 'free',
    country: 'auto',
    mode: 'all',
    protectWebRTC: true,
    disableWebRTC: false,
    presets: Object.freeze([]),
    customSites: Object.freeze([]),
    bypass: Object.freeze([]),
    siteCountries: Object.freeze([]),
    ownProxy: Object.freeze({
      scheme: 'http',
      host: '',
      port: 8080,
      username: '',
      password: '',
    }),
    gateway: Object.freeze({
      scheme: 'http',
      host: '127.0.0.1',
      port: 8899,
      username: '',
      password: '',
    }),
    consentAccepted: false,
    theme: 'auto',
    lang: 'auto',
  });

  const COUNTRY_NAMES_EN = Object.freeze({
    AR: 'Argentina', AT: 'Austria', AU: 'Australia', BE: 'Belgium', BG: 'Bulgaria',
    BR: 'Brazil', CA: 'Canada', CH: 'Switzerland', CL: 'Chile', CN: 'China',
    CO: 'Colombia', CZ: 'Czechia', DE: 'Germany', DK: 'Denmark', EE: 'Estonia',
    ES: 'Spain', FI: 'Finland', FR: 'France', GB: 'United Kingdom', GR: 'Greece',
    HK: 'Hong Kong', HR: 'Croatia', HU: 'Hungary', ID: 'Indonesia', IE: 'Ireland',
    IL: 'Israel', IN: 'India', IT: 'Italy', JP: 'Japan', KR: 'South Korea',
    KZ: 'Kazakhstan', LT: 'Lithuania', LV: 'Latvia', MX: 'Mexico', MY: 'Malaysia',
    NL: 'Netherlands', NO: 'Norway', NZ: 'New Zealand', PE: 'Peru', PH: 'Philippines',
    PL: 'Poland', PT: 'Portugal', RO: 'Romania', RS: 'Serbia', RU: 'Russia',
    SE: 'Sweden', SG: 'Singapore', SI: 'Slovenia', SK: 'Slovakia', TH: 'Thailand',
    TR: 'Turkey', TW: 'Taiwan', UA: 'Ukraine', US: 'United States', VN: 'Vietnam',
    ZA: 'South Africa',
  });

  const COUNTRY_NAMES_RU = Object.freeze({
    AR: 'Аргентина', AT: 'Австрия', AU: 'Австралия', BE: 'Бельгия', BG: 'Болгария',
    BR: 'Бразилия', CA: 'Канада', CH: 'Швейцария', CL: 'Чили', CN: 'Китай',
    CO: 'Колумбия', CZ: 'Чехия', DE: 'Германия', DK: 'Дания', EE: 'Эстония',
    ES: 'Испания', FI: 'Финляндия', FR: 'Франция', GB: 'Великобритания', GR: 'Греция',
    HK: 'Гонконг', HR: 'Хорватия', HU: 'Венгрия', ID: 'Индонезия', IE: 'Ирландия',
    IL: 'Израиль', IN: 'Индия', IT: 'Италия', JP: 'Япония', KR: 'Южная Корея',
    KZ: 'Казахстан', LT: 'Литва', LV: 'Латвия', MX: 'Мексика', MY: 'Малайзия',
    NL: 'Нидерланды', NO: 'Норвегия', NZ: 'Новая Зеландия', PE: 'Перу', PH: 'Филиппины',
    PL: 'Польша', PT: 'Португалия', RO: 'Румыния', RS: 'Сербия', RU: 'Россия',
    SE: 'Швеция', SG: 'Сингапур', SI: 'Словения', SK: 'Словакия', TH: 'Таиланд',
    TR: 'Турция', TW: 'Тайвань', UA: 'Украина', US: 'США', VN: 'Вьетнам',
    ZA: 'ЮАР',
  });

  const STORAGE_KEYS = Object.freeze({
    SETTINGS: 'pwb_ext_settings_v1',
    STATE: 'pwb_ext_state_v1',
    LIST_CACHE: 'pwb_ext_list_cache_v1',
    TEST_OVERRIDE: 'pwb_test_override',
  });

  function cloneDefaultSettings() {
    return {
      source: DEFAULT_SETTINGS.source,
      country: DEFAULT_SETTINGS.country,
      mode: DEFAULT_SETTINGS.mode,
      protectWebRTC: DEFAULT_SETTINGS.protectWebRTC,
      disableWebRTC: false,
      presets: [],
      customSites: [],
      bypass: [],
      siteCountries: [],
      ownProxy: { ...DEFAULT_SETTINGS.ownProxy },
      gateway: { ...DEFAULT_SETTINGS.gateway },
      consentAccepted: false,
      theme: DEFAULT_SETTINGS.theme,
      lang: DEFAULT_SETTINGS.lang,
    };
  }

  function normalizeLangPref(value) {
    if (typeof value !== 'string') return 'auto';
    const trimmed = value.trim();
    if (!trimmed) return 'auto';
    if (trimmed.toLowerCase() === 'auto') return 'auto';
    return SUPPORTED_LANG_SET.has(trimmed) ? trimmed : 'auto';
  }

  function matchBrowserLang(rawTag) {
    if (typeof rawTag !== 'string') return 'en';
    const tag = rawTag.trim().replace(/_/g, '-').toLowerCase();
    if (!tag) return 'en';
    const parts = tag.split('-');
    const primary = parts[0];
    if (primary === 'pt') return 'pt_BR';
    if (primary === 'zh') {
      if (parts.length === 1 || parts.includes('hans') || parts.includes('cn') || parts.includes('sg')) {
        return 'zh_CN';
      }
      return 'en';
    }
    if (primary === 'in' || primary === 'id') return 'id';
    if (SUPPORTED_LANG_SET.has(primary)) return primary;
    return 'en';
  }

  function resolveLang(pref, browserLang) {
    const norm = normalizeLangPref(pref);
    if (norm !== 'auto') return norm;
    return matchBrowserLang(browserLang);
  }

  function toBcp47Lang(code) {
    const norm = normalizeLangPref(code);
    if (norm === 'auto') return 'en';
    return norm.replace(/_/g, '-');
  }

  function isRtlLang(code) {
    return RTL_LANGS.includes(normalizeLangPref(code));
  }

  function getLangOption(code) {
    return LANG_OPTION_MAP[normalizeLangPref(code)] || LANG_OPTION_MAP.en;
  }

  function getCountryName(code, lang) {
    const cc = String(code || '').toUpperCase();
    if (!/^[A-Z]{2}$/.test(cc)) return cc;
    const bcp47 = lang ? toBcp47Lang(matchBrowserLang(lang)) : 'en';
    try {
      if (typeof Intl !== 'undefined' && typeof Intl.DisplayNames === 'function') {
        const display = new Intl.DisplayNames([bcp47], { type: 'region' });
        const name = display.of(cc);
        if (name && name !== cc) return name;
      }
    } catch (_) {
      // Fall back to static map below.
    }
    const table = bcp47.startsWith('ru') ? COUNTRY_NAMES_RU : COUNTRY_NAMES_EN;
    return table[cc] || cc;
  }

  function formatNumber(value, lang) {
    const num = Number(value);
    if (!Number.isFinite(num)) return String(value);
    const bcp47 = lang ? toBcp47Lang(matchBrowserLang(lang)) : 'en';
    try {
      if (typeof Intl !== 'undefined' && typeof Intl.NumberFormat === 'function') {
        return new Intl.NumberFormat(bcp47).format(num);
      }
    } catch (_) {
      // Fall back to plain string below.
    }
    return String(num);
  }

  function expandSiteDomains(presets, customSites) {
    const set = new Set();
    const chosen = Array.isArray(presets) ? presets : [];
    for (const id of chosen) {
      const preset = SITE_PRESETS.find((item) => item.id === id);
      if (preset) {
        for (const d of preset.domains) set.add(d);
      }
    }
    const custom = Array.isArray(customSites) ? customSites : [];
    for (const d of custom) {
      if (typeof d === 'string' && d) set.add(d.toLowerCase());
    }
    return Array.from(set);
  }

  return {
    PROXY_LIST_URLS,
    COUNTRY_URLS,
    METADATA_URLS,
    DEFAULT_TEST_URL,
    PROBE_TIMEOUT_MS,
    MAX_CANDIDATES,
    LIST_CACHE_MS,
    HEALTH_ALARM,
    HEALTH_PERIOD_MIN,
    MAX_LIST_BYTES,
    FETCH_TIMEOUT_MS,
    LOCAL_GATEWAY_DEFAULT,
    SITE_PRESETS,
    DEFAULT_SETTINGS,
    COUNTRY_NAMES_EN,
    COUNTRY_NAMES_RU,
    SUPPORTED_LANGS,
    RTL_LANGS,
    LANG_OPTIONS,
    STORAGE_KEYS,
    cloneDefaultSettings,
    normalizeLangPref,
    matchBrowserLang,
    resolveLang,
    toBcp47Lang,
    isRtlLang,
    getLangOption,
    getCountryName,
    formatNumber,
    expandSiteDomains,
  };
});
