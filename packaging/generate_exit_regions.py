"""Generate offline report metadata from installed tzdata and Node's bundled ICU.

Run from the repository root. Generation needs Node with full ICU. The app
reads the packaged JSON without starting Node or looking up any addresses.
"""
from collections import defaultdict
from importlib.resources import files
import json
from pathlib import Path
import subprocess

import tzdata


# For countries spanning multiple clock regions, prefer a zone representing
# the capital area. The other multi-zone entries use the first zone.tab entry.
REPRESENTATIVE = {
    'AU': 'Australia/Sydney',
    'BR': 'America/Sao_Paulo',
    'CA': 'America/Toronto',
    'FM': 'Pacific/Pohnpei',
    'PS': 'Asia/Hebron',
    'RU': 'Europe/Moscow',
    'UA': 'Europe/Kyiv',
    'UZ': 'Asia/Tashkent',
}
NO_DEFAULT = {'AQ', 'BV', 'HM', 'TF', 'UM'}


def generate():
    groups = defaultdict(list)
    for line in files('tzdata.zoneinfo').joinpath('zone.tab').read_text(encoding='utf-8').splitlines():
        if line.startswith('#') or not line:
            continue
        country, _, zone, *_ = line.split('\t')
        if country not in NO_DEFAULT:
            groups[country].append(zone)
    code = """
    const countries = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    const languages = {};
    for (const country of countries) {
      const language = new Intl.Locale('und-' + country).maximize().language;
      languages[country] = language === 'und' ? null : language + '-' + country;
    }
    console.log(JSON.stringify({cldr: process.versions.cldr, languages}));
    """
    intl = json.loads(subprocess.check_output(
        ['node', '-e', code], text=True, input=json.dumps(sorted(groups))))
    regions = {}
    for country, zones in sorted(groups.items()):
        default = REPRESENTATIVE.get(country, zones[0])
        if default not in zones:
            raise ValueError(f'No {default} in {country}')
        regions[country] = [intl['languages'][country], default, *sorted(set(zones) - {default})]
    return dict(tzdb=tzdata.IANA_VERSION, cldr=intl['cldr'], regions=regions)


if __name__ == '__main__':
    data = generate()
    lines = [json.dumps(k) + ': ' + json.dumps(v) for k, v in data.pop('regions').items()]
    body = json.dumps(data)[:-1] + ', "regions": {\n  ' + ',\n  '.join(lines) + '\n}}\n'
    dest = Path(__file__).resolve().parents[1] / 'proxy_workbench/data/exit-regions.json'
    dest.write_text(body, encoding='utf-8')
