# SPDX-License-Identifier: GPL-3.0-only
"""The lists of free proxies for the phone: those that the computer reads first, from its own catalogue.

    python3 -I -B release/proxy_lists.py <target>

The order and the choice stay in proxy_workbench/source-catalog.json, where the reason is written beside the set "quick" in
proxies/sources/catalog.py. The phone gets only the addresses and what a line without a word about its kind is.
"""
import json
from pathlib import Path
import re
import sys

CATALOG = Path(__file__).resolve().parents[3] / 'proxy_workbench/source-catalog.json'
GITHUB = re.compile(r'https://raw\.githubusercontent\.com/([^/]+/[^/]+)/([^/]+)/(.+)')


def addresses(row):
    """The list itself, and for GitHub the delivery network under its three names, which stand at different companies."""
    found = [*row['data_urls'][:1], *row['fallback_urls']]
    for url in found[:]:
        if place := GITHUB.fullmatch(url):
            found += [f'https://{host}.jsdelivr.net/gh/{place[1]}@{place[2]}/{place[3]}' for host in ('cdn', 'fastly', 'gcore')]
    return list(dict.fromkeys(found))


def kind(row):
    kinds = {'http' if name == 'https' else name for name in row['protocols']}
    return next(iter(kinds)) if len(kinds) == 1 and kinds <= {'http', 'socks5'} else ''


def lists(catalog):
    rows = {row['id']: row for row in catalog['sources']}
    quick = next(chosen['members'] for chosen in catalog['sets'] if chosen['id'] == 'quick')
    return [dict(id=name, homepage=rows[name]['homepage'], kind=kind(rows[name]), addresses=addresses(rows[name])) for name in quick]


if __name__ == '__main__':
    text = json.dumps(dict(schema=1, lists=lists(json.loads(CATALOG.read_text('utf-8')))), ensure_ascii=True, separators=(',', ':'))
    Path(sys.argv[1]).write_text(text + '\n', 'utf-8')
