// Helpers for the 24-language registry, script aliases, and RTL direction.
const RTL_LANGS = new Set(['fa', 'ar', 'ur']);
const LANG_ALIASES = Object.freeze({in: 'id', prs: 'fa', pes: 'fa', azb: 'az'});

// Function declarations are hoisted across the classic bundle, so keep alias
// lookup self-contained in case initialLang() runs before this section.
function resolveLangCode(raw) {
  if (raw === null || raw === undefined) return '';
  const primary = String(raw).trim().toLowerCase().split(/[-_]/)[0];
  if (!primary) return '';
  const aliases = {in: 'id', prs: 'fa', pes: 'fa', azb: 'az'};
  const code = Object.hasOwn(aliases, primary) ? aliases[primary] : primary;
  return LANGS.some(item => item.code === code) ? code : '';
}

function isRtlLang(code) {
  return RTL_LANGS.has(code);
}

function langDisplayName(code) {
  const dict = langDict(code);
  const translated = dict && typeof dict['lang.currentName'] === 'string' ? dict['lang.currentName'].trim() : '';
  if (translated) return translated;
  const entry = LANGS.find(item => item.code === code);
  return entry ? entry.name : String(code || 'en').toUpperCase();
}

function applyLangDirection(code) {
  if (!document.documentElement) return;
  document.documentElement.lang = code;
  document.documentElement.dir = isRtlLang(code) ? 'rtl' : 'ltr';
}
