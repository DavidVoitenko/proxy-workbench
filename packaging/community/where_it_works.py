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
from proxy_workbench.unblock.diagnosis import field_data, field_report
from proxy_workbench.unblock.nodes.model import UnblockError
from report_form import countries, questions


TABLE = ROOT / 'packaging' / 'readme' / 'works.json'
SITE_TABLE = ROOT / 'docs' / 'works.json'
NETWORKS_TABLE = ROOT / 'docs' / 'networks.json'
NETWORKS_SCHEMA = 1
MAX_INPUT_BYTES = 32 * 1024 * 1024
MAX_ISSUES = field_data.MAX_REPORTS
MAX_NETWORK_ROWS = 5000
STATUSES = ('works', 'unstable', 'fails')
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


def site_payload(table, names=None, *, minimum=MINIMUM):
    """Build the JSON payload served to the live page, enforcing `minimum` people per cell."""
    names = countries() if names is None else names
    rows = []
    for item in (table or {}).get('rows') or ():
        if not isinstance(item, dict):
            continue
        country = item.get('country')
        if not isinstance(country, str) or not country.strip():
            continue
        clean = {'country': country, 'country_ru': names.get(country, country)}
        has_network = False
        for network in ('mobile', 'home'):
            pair = item.get(network)
            if (
                isinstance(pair, (list, tuple))
                and len(pair) == 2
                and type(pair[0]) is int
                and type(pair[1]) is int
                and pair[1] >= minimum
                and 0 <= pair[0] <= pair[1]
            ):
                clean[network] = [pair[0], pair[1]]
                has_network = True
        if not has_network:
            continue
        way = item.get('way')
        clean['way'] = way if way in ('direct', 'server', 'tor') else None
        rows.append(clean)
    return dict(updated=(table or {}).get('updated') if rows else None, rows=rows)


def _clean_network_row(item, minimum, few):
    """Validate one operator-method aggregate row from a Cell or untrusted dict."""
    if isinstance(item, field_data.Cell):
        data = item.row()
    elif isinstance(item, dict):
        data = item
    else:
        return None
    country = data.get('country')
    operator = data.get('operator')
    region = data.get('region')
    network = data.get('network')
    whitelist = data.get('whitelist')
    method = data.get('method')
    works = data.get('works')
    unstable = data.get('unstable')
    fails = data.get('fails')
    latency = data.get('latency')
    first = data.get('first')
    last = data.get('last')
    last_works = data.get('last_works')
    if (
        type(country) is not str
        or country not in field_report.COUNTRIES
        or (operator is not None and (type(operator) is not str or operator.endswith('-other') or operator not in field_report.operators(country)))
        or (region is not None and (operator is None or type(region) is not str or region not in field_report.regions(country)))
        or type(network) is not str
        or network not in field_report.NETWORKS
        or type(whitelist) is not str
        or whitelist not in field_report.WHITELIST
        or type(method) is not str
        or method not in field_report.METHODS
        or type(latency) not in (str, type(None))
        or (latency is not None and latency not in field_report.LATENCY)
        or any(type(val) is not int or not 0 <= val <= field_data.MAX_REPORTS for val in (works, unstable, fails))
        or type(first) is not str
        or type(last) is not str
        or type(last_works) not in (str, type(None))
    ):
        return None
    reports = works + unstable + fails
    if reports < minimum:
        return None
    try:
        first_day = field_data._week(first)
        last_day = field_data._week(last)
        if first_day > last_day:
            return None
        if (last_works is None) != (works == 0):
            return None
        if last_works is not None:
            lw_day = field_data._week(last_works)
            if not first_day <= lw_day <= last_day:
                return None
    except ValueError:
        return None
    return {
        'country': country,
        'operator': operator,
        'region': region,
        'network': network,
        'whitelist': whitelist,
        'method': method,
        'status': field_data.cell_status(works, unstable, fails),
        'works': works,
        'unstable': unstable,
        'fails': fails,
        'reports': reports,
        'few': reports < few,
        'latency': latency,
        'first': first,
        'last': last,
        'last_works': last_works,
    }


def networks_payload(source, *, minimum=MINIMUM, few=field_data.FEW, weeks=WEEKS, max_rows=MAX_NETWORK_ROWS):
    """Build the open JSON table for docs/networks.html, strictly validating every field."""
    if type(minimum) is not int:
        raise ValueError('invalid minimum')
    if type(few) is not int:
        raise ValueError('invalid few threshold')
    if type(weeks) is not int or not 1 <= weeks <= 52:
        raise ValueError('invalid window')
    if type(max_rows) is not int or max_rows < 1:
        raise ValueError('invalid max_rows')
    minimum = max(MINIMUM, minimum)
    few = max(minimum, few)

    if isinstance(source, field_data.Merged):
        summary_obj = source.summary
        raw_rows = summary_obj.cells
        candidate_updated = summary_obj.date
    elif isinstance(source, field_data.Summary):
        raw_rows = source.cells
        candidate_updated = source.date
    elif isinstance(source, dict):
        raw_rows = source.get('rows')
        if not isinstance(raw_rows, (list, tuple)):
            raw_rows = ()
        candidate_updated = source.get('updated')
    else:
        raw_rows = ()
        candidate_updated = None

    dedup = {}
    for item in raw_rows:
        cleaned = _clean_network_row(item, minimum, few)
        if cleaned is None:
            continue
        place = (
            cleaned['country'],
            cleaned['operator'],
            cleaned['region'],
            cleaned['network'],
            cleaned['whitelist'],
            cleaned['method'],
        )
        dedup.setdefault(place, cleaned)

    rows = list(dedup.values())
    if len(rows) > max_rows:
        rows.sort(key=lambda r: (-r['reports'], -r['works'], r['country'], r['operator'] or '', r['region'] or '', r['method']))
        rows = rows[:max_rows]
    rows.sort(
        key=lambda r: (
            r['country'],
            r['operator'] or '',
            r['region'] or '',
            r['network'],
            r['whitelist'],
            STATUSES.index(r['status']),
            -r['works'],
            -r['reports'],
            field_report.METHODS.index(r['method']),
        )
    )

    updated = None
    if rows and type(candidate_updated) is str:
        try:
            updated = field_data._day(candidate_updated).isoformat()
        except ValueError:
            updated = None

    return {
        'schema': NETWORKS_SCHEMA,
        'updated': updated,
        'minimum': minimum,
        'few': few,
        'window_weeks': weeks,
        'rows': rows,
    }


def count_operators(issues, *, now=None, minimum=MINIMUM, weeks=WEEKS):
    """Aggregate accepted app field reports into the open operator table payload."""
    if not isinstance(issues, (list, tuple)):
        raise ValueError('issues must be a list')
    if len(issues) > MAX_ISSUES:
        raise ValueError('too many issues')
    now = field_report.clock(now)
    oldest = now - timedelta(weeks=weeks)
    summary = Counter()
    items = []
    ordered = []
    for issue in issues:
        if type(issue) is not dict or type(issue.get('number')) is not int:
            summary['unreadable'] += 1
            continue
        ordered.append(issue)
    ordered.sort(key=lambda item: item['number'])

    for issue in ordered:
        labels = issue.get('labels') or ()
        if isinstance(labels, (list, tuple)) and any(
            type(label) is dict and label.get('name') in ('invalid', 'duplicate') for label in labels
        ):
            summary['taken out'] += 1
            continue
        created_raw = issue.get('createdAt')
        if type(created_raw) is not str:
            summary['older'] += 1
            continue
        try:
            created = datetime.fromisoformat(created_raw.replace('Z', '+00:00'))
            if created.tzinfo is None:
                raise ValueError
            created = created.astimezone(timezone.utc)
        except ValueError:
            summary['older'] += 1
            continue
        if not oldest <= created <= now + timedelta(days=1):
            summary['older'] += 1
            continue
        body = issue.get('body')
        if type(body) is not str or not body.strip() or len(body) > field_report.MAX_TEXT * 2:
            summary['unreadable'] += 1
            continue
        if not body.lstrip().startswith(field_report.TITLE):
            summary['short_form'] += 1
            continue
        author = issue.get('author')
        login = author.get('login') if type(author) is dict and type(author.get('login')) is str else ''
        items.append((body, f"github:{(login or 'ghost').lower()}"))

    merged = field_data.merge(items, now=now, minimum=minimum, weeks=weeks)
    payload = networks_payload(merged, minimum=minimum, weeks=weeks)
    skipped = {**merged.skipped}
    for key, val in summary.items():
        if val:
            skipped[key] = skipped.get(key, 0) + val
    op_summary = {
        'used': merged.used,
        'cells': len(payload['rows']),
        'skipped': skipped,
        'review': list(merged.review),
    }
    return payload, op_summary


def _write_if_changed(path: Path, payload: dict) -> bool:
    meta_keys = ('schema', 'minimum', 'few', 'window_weeks')
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(existing, dict) and existing.get('rows') == payload['rows']:
                if all(existing.get(k) == payload.get(k) for k in meta_keys if k in payload):
                    return False
        except (OSError, UnicodeError, ValueError):
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    return True


def _read_issues_file(path: Path):
    with open(path, 'rb') as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError('reports file too large')
    return json.loads(raw.decode('utf-8'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('reports', type=Path, help='the answer of gh issue list')
    parser.add_argument('--write', action='store_true', help='write packaging/readme/works.json, docs/works.json and docs/networks.json')
    parser.add_argument('--out', type=Path, default=TABLE, help='output path for README works.json')
    parser.add_argument('--site-out', type=Path, default=SITE_TABLE, help='output path for site docs/works.json')
    parser.add_argument('--networks-out', type=Path, default=NETWORKS_TABLE, help='output path for site docs/networks.json')
    args = parser.parse_args(argv)
    issues = _read_issues_file(args.reports)
    table, summary = count(issues)
    networks, op_summary = count_operators(issues)
    text = json.dumps(table, ensure_ascii=False, indent=1) + '\n'
    print(json.dumps(summary), file=sys.stderr)
    if not args.write:
        print(text, end='')
        return 0
    if _write_if_changed(args.out, table):       # a new date alone is no news
        print(f'Written: {args.out}')
    site = site_payload(table)
    if _write_if_changed(args.site_out, site):
        print(f'Written: {args.site_out}')
    if _write_if_changed(args.networks_out, networks):
        print(f'Written: {args.networks_out}')
    print(json.dumps({'operators': op_summary}), file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
