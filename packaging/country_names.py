"""Write the names of countries for the menu next to the clock in every language of the page.

The page asks its browser for them, and Python knows none. The names are those of Unicode CLDR as `node` brings them, so
the menu and the page say the same. Russian and English stay in `proxies/checks/geography/geo.py`.

    python packaging/country_names.py --write
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'proxy_workbench' / 'tray' / 'countries.json'
_SCRIPT = """
const {codes, languages} = JSON.parse(require('fs').readFileSync(0, 'utf8')), names = {};
for (const language of languages) {
  const known = new Intl.DisplayNames([language], {type: 'region', fallback: 'none'});
  names[language] = codes.map(code => known.of(code) || '').join('|');
}
process.stdout.write(JSON.stringify(names));
"""


def wanted():
    sys.path.insert(0, str(ROOT))
    from proxy_workbench.desktop.tray_texts import LANGUAGES
    from proxy_workbench.proxies.checks.geography.geo import COUNTRIES
    from proxy_workbench.unblock.service.countries import USUAL
    codes = sorted({*(item.code for item in COUNTRIES), *USUAL})
    return codes, sorted(LANGUAGES - {'en', 'ru'})


def build():
    codes, languages = wanted()
    done = subprocess.run(['node', '-e', _SCRIPT], input=json.dumps(dict(codes=codes, languages=languages)),
                          capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
    names = json.loads(done.stdout)
    return json.dumps(dict(codes=' '.join(codes), names=names), ensure_ascii=False, indent=1) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0], allow_abbrev=False)
    parser.add_argument('--write', action='store_true', help='replace the file')
    args = parser.parse_args()
    text = build()
    if args.write:
        TARGET.write_text(text, encoding='utf-8')
    elif not TARGET.exists() or TARGET.read_text(encoding='utf-8') != text:
        print(f'{TARGET.relative_to(ROOT)} differs from the names of this node', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
