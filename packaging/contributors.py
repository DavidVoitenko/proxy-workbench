"""Write down who has taken part in the project, for the page "About the project" and the line after an update.

    python packaging/contributors.py            ask GitHub and write proxy_workbench/contributors.json
    python packaging/contributors.py --check    only compare; 1 when the names differ or belong to another version

Run it shortly before a release and commit the file, so that every package and the source archive hold the same names.
It reads only what everybody can see on GitHub: whose changes were merged and who stands among the contributors.
Robots and the owner are left out. The names are sorted by the alphabet, because this is a thank-you and no ranking.
Whoever helped without a change stands in packaging/readme/people.json by hand, and whoever does not want to be named
stands there under "hidden".
A token in GITHUB_TOKEN is not needed. It only raises the limit of requests.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proxy_workbench.base.branding import PRODUCT_ID, PRODUCT_VERSION, PROJECT_URL     # noqa: E402

FILE = ROOT / 'proxy_workbench' / 'contributors.json'
REPOSITORY = PROJECT_URL.removeprefix('https://github.com/')
OWNER = REPOSITORY.partition('/')[0]
WISHES = ROOT / 'packaging' / 'readme' / 'people.json'
ASSISTANTS = {'claude', 'codex', 'copilot', 'cursoragent', 'web-flow'}      # Accounts of programs that GitHub does not mark as robots.
LOGIN = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})')


def ask(path):
    headers = {'User-Agent': PRODUCT_ID, 'Accept': 'application/vnd.github+json'}
    if token := os.environ.get('GITHUB_TOKEN'):
        headers['Authorization'] = f'Bearer {token}'
    request = urllib.request.Request(f'https://api.github.com/repos/{REPOSITORY}/{path}', headers=headers)
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


def pages(path, ask=ask):
    for number in range(1, 101):
        rows = ask(f'{path}per_page=100&page={number}')
        yield from rows
        if len(rows) < 100:
            return


def person(user):
    """The login of a person, or None for the owner, a robot and an account that is gone."""
    name = (user or {}).get('login') or ''
    return name if user and user.get('type') == 'User' and LOGIN.fullmatch(name) \
        and name != OWNER and name.lower() not in ASSISTANTS else None


def wishes(path=WISHES):
    """(names added by hand, names that nobody may show), both from the list of the README."""
    try:
        found = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return set(), set()
    return {row['login'] for row in found['people'] if LOGIN.fullmatch(row['login'])}, {name.lower() for name in found['hidden']}


def collect(ask=ask, wishes=wishes):
    """Everybody, and those whose changes were merged since the last release of another version."""
    released = max((row['published_at'] for row in ask('releases?per_page=100')
                    if not row['draft'] and not row['prerelease'] and row['tag_name'] != f'v{PRODUCT_VERSION}'), default='')
    everybody = {person(row) for row in pages('contributors?', ask)}
    here = set()
    for row in pages('pulls?state=closed&', ask):
        if row['merged_at'] and (name := person(row['user'])):
            everybody.add(name)
            if row['merged_at'] > released:
                here.add(name)
    added, hidden = wishes()
    shown = lambda names: sorted((name for name in names if name and name.lower() not in hidden), key=str.lower)
    return dict(version=PRODUCT_VERSION, people=shown(everybody | added), here=shown(here))


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0], allow_abbrev=False)
    parser.add_argument('--check', action='store_true', help='compare without writing')
    args = parser.parse_args(arguments)
    found = collect()
    try:
        known = json.loads(FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        known = {}
    if args.check:
        fresh = known.get('version') == found['version'] and set(found['people']) == set(known.get('people', ()))
        print('The names are up to date.' if fresh else 'Run python packaging/contributors.py and commit the file.')
        return 0 if fresh else 1
    FILE.write_text(json.dumps(found, indent=1) + '\n', encoding='utf-8')
    print(f'{len(found["people"])} people, {len(found["here"])} of them in {PRODUCT_VERSION}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
