// The names of countries in the languages for which Chrome and Edge have none. Written from the CLDR data inside Node.js:
//
//     node packaging/region_names.mjs > frontend/app/region-names.js
//
// Look for a language that a browser has learned meanwhile: new Intl.DisplayNames(['kk'], {type: 'region'}).of('NL')
const LANGUAGES = ['az', 'kk', 'my', 'uz'];
const LEFT_OUT = new Set(['AN', 'BU', 'CS', 'DD', 'EU', 'EZ', 'FX', 'NT', 'QO', 'QU', 'SU', 'TP', 'UK', 'UN', 'XA', 'XB', 'YD', 'YU', 'ZR', 'ZZ']);
const english = new Intl.DisplayNames(['en'], {type: 'region', fallback: 'none'}), letters = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'];
const codes = letters.flatMap(one => letters.map(two => one + two)).filter(code => !LEFT_OUT.has(code) && english.of(code));
const rows = LANGUAGES.map(language => {
  const names = new Intl.DisplayNames([language], {type: 'region', fallback: 'none'});
  if (names.resolvedOptions().locale !== language) throw new Error(`This Node.js has no names in ${language}`);
  return `  ${language}: '${codes.filter(code => names.of(code)).map(code => code + names.of(code).replaceAll("'", '’')).join('|')}'`;
});
process.stdout.write(`// Written by packaging/region_names.mjs, do not edit. Chrome and Edge know no country in these languages and would show its name
// in the language of the browser. The names come from the Unicode CLDR, version ${process.versions.cldr}.
(() => {
  const NAMES = {
  ${rows.join(',\n  ')}
  };
  const tables = new Map(), Known = Intl.DisplayNames;
  const table = language => {
    if (!tables.has(language)) tables.set(language, new Map(NAMES[language].split('|').map(row => [row.slice(0, 2), row.slice(2)])));
    return tables.get(language);
  };
  Intl.DisplayNames = class extends Known {
    #own;
    constructor(locales, options) {
      super(locales, options);
      const language = String([].concat(locales)[0] || '').toLowerCase().split('-')[0];
      if (options?.type === 'region' && Object.hasOwn(NAMES, language)) this.#own = table(language);
    }
    of(code) { return this.#own?.get(String(code).toUpperCase()) ?? super.of(code); }
  };
})();
`);
