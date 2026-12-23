"""Count what people wrote about their networks for the table "Where it works" of the README.

    gh issue list --state all --limit 1000 --label "network report" \\
        --json number,author,body,createdAt,labels > reports.json
    python packaging/community/where_it_works.py reports.json            show the table
    python packaging/community/where_it_works.py reports.json --write    put it into packaging/readme/works.json

Two kinds of reports are read: the form .github/ISSUE_TEMPLATE/where-it-works.yml, where every answer is a choice,
and the text that the app itself writes (proxy_workbench/unblock/diagnosis/field_report.py). Nothing else on a page is
read, and no name, number or link of a page gets into the table.

A person counts once for a network of a country, with the newest answer. A number is shown when at least five
people stand behind it, so that nobody can be guessed from it. The label "invalid" takes a report out. What this
cannot see: one patient person with five accounts. The workflow "Where it works" runs it every week.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging' / 'community')]
from proxy_workbench.unblock.diagnosis import field_report
from proxy_workbench.unblock.nodes.model import UnblockError
from report_form import questions


TABLE = ROOT / 'packaging' / 'readme' / 'works.json'
MINIMUM = 5
WEEKS = 8
#: The answers of the form, by the English half of the choice.
NETWORKS = {'Mobile internet': 'mobile', 'Home internet': 'home', 'Work, school or a public network': 'other'}
RESULTS = {'Yes': True, 'Sometimes': True, 'No': False}
WAYS = {'Without a server': 'direct', 'Free server': 'server', 'Free proxy': 'server', 'My own server or proxy': 'server',
        'Tor': 'tor', 'I do not know': None, 'Nothing': None}
#: Not a place: people of different countries would be added up.
NOWHERE = 'Another country'


def from_form(body, asked):
    """(country, network, helped, way) of a filled form, or None when an answer is not one of the choices."""
    known = {label: (name, choices) for name, (label, choices) in asked.items()}
    parts = re.split(r'^### (.+)$', body.replace('\r\n', '\n'), flags=re.MULTILINE)
    found = {}
    for label, answer in zip(parts[1::2], parts[2::2]):
        name, choices = known.get(label.strip(), (None, ()))
        if name and answer.strip() in choices and name not in found:
            found[name] = answer.strip().partition(' / ')[0]
    if found.keys() != asked.keys() or found['country'] == NOWHERE:
        return None
    helped = RESULTS[found['result']]
    return found['country'], NETWORKS[found['network']], helped, WAYS[found['way']] if helped else None


def way_of(method):
    return 'tor' if method.startswith('tor_') else 'direct' if method.startswith('desync:') or method == 'telegram_ws' else 'server'


def from_app(body, now):
    """The same four answers out of the text that the app has written."""
    report = field_report.parse(body.replace('\r\n', '\n'), now=now)
    good = [line for line in report.lines if line.result != 'fails']
    ways = Counter(way_of(line.method) for line in good if line.result == 'works') or Counter(way_of(line.method) for line in good)
    # Several ways can work at once. The one that needs least is named: it is the first the app tries.
    way = next((name for name in ('direct', 'server', 'tor') if ways[name]), None)
    return field_report.COUNTRIES[report.country], report.network, bool(good), way


def read(issue, asked, now):
    body = issue.get('body') or ''
    if body.lstrip().startswith(field_report.TITLE):
        try:
            return from_app(body.strip() + '\n', now)
        except UnblockError:
            return None
    return from_form(body, asked)


def count(issues, *, now=None, minimum=MINIMUM, weeks=WEEKS):
    """(table, summary). The table holds only numbers with `minimum` people behind them."""
    now = now or datetime.now(timezone.utc)
    oldest, asked = now - timedelta(weeks=weeks), questions()
    voices, summary = {}, Counter()
    for issue in sorted(issues, key=lambda item: item['number']):
        if any(label['name'] in ('invalid', 'duplicate') for label in issue.get('labels') or ()):
            summary['taken out'] += 1
        elif not oldest <= datetime.fromisoformat(issue['createdAt'].replace('Z', '+00:00')) <= now + timedelta(days=1):
            summary['older'] += 1
        elif (answer := read(issue, asked, now)) is None:
            summary['unreadable'] += 1
        else:
            person = ((issue.get('author') or {}).get('login') or 'ghost').lower()
            summary['repeated'] += (person, *answer[:2]) in voices
            voices[person, *answer[:2]] = answer
    summary['people'] = len({person for person, _, _ in voices})
    rows = []
    for country in sorted({answer[0] for answer in voices.values()}):
        row, ways = {}, Counter()
        for network in ('mobile', 'home'):
            answers = [answer for answer in voices.values() if answer[:2] == (country, network)]
            if len(answers) >= minimum:
                row[network] = [sum(answer[2] for answer in answers), len(answers)]
                ways.update(answer[3] for answer in answers if answer[3])
        if row:
            best = ways.most_common(1)
            rows.append(dict(country=country, **row, way=best[0][0] if best and best[0][1] >= minimum else None))
    rows.sort(key=lambda row: (-sum(row[name][1] for name in ('mobile', 'home') if name in row), row['country']))
    return dict(updated=now.date().isoformat() if rows else None, rows=rows), dict(summary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('reports', type=Path, help='the answer of gh issue list')
    parser.add_argument('--write', action='store_true', help='write packaging/readme/works.json')
    args = parser.parse_args(argv)
    table, summary = count(json.loads(args.reports.read_text(encoding='utf-8')))
    text = json.dumps(table, ensure_ascii=False, indent=1) + '\n'
    print(json.dumps(summary), file=sys.stderr)
    if not args.write:
        print(text, end='')
    elif json.loads(TABLE.read_text(encoding='utf-8'))['rows'] != table['rows']:       # a new date alone is no news
        TABLE.write_text(text, encoding='utf-8', newline='\n')
        print('Written: packaging/readme/works.json')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
