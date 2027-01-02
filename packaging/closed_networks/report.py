#!/usr/bin/env python3
"""The table of the laboratory: filter by application by servers, and what has changed since the last one.

    python3 packaging/closed_networks/report.py results [--write table.json] [--strict]

prints Markdown. The last table lies in docs/_data/closed_networks.json, and the page about networks shows it. With
--strict the end is red when something passes no longer, or when a site has seen the address of a person who hides it.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import sys
import time

from lab import DAYS, PROFILES, SCENARIOS

LAST = Path(__file__).resolve().parents[2] / 'docs/_data/closed_networks.json'
APPS = {'computer-with-core': 'computer', 'computer': 'computer, component not in the package', 'phone': 'phone'}
#: These filters throw dice for these servers, so a single run says nothing.
CHANCE = {('entropy-and-poison', kind) for kind in ('ss-2022', 'ss-aead', 'snell', 'mieru')}
#: These filters reset a connection with a foreign name some seconds after it has begun, whatever is in it. So a page is lost there
#: now and then, and a person loads it again. With more lost pages than this of the twelve the way does not pass.
RESETS, LOST_PAGES = ('reassembling', 'reassembling-hard'), 2


def _pages(row):
    """(opened, asked) of all pages."""
    rows = [list(map(int, item.split('/'))) for item in (row.get('pages') or {}).values()]
    return sum(opened for opened, _ in rows), sum(asked for _, asked in rows)


def _opens(row):
    opened, asked = _pages(row)
    return bool(row.get('pages_open')) or row['profile'] in RESETS and asked > 0 and asked - opened <= LOST_PAGES


def cell(row):
    if row is None:
        return ''
    if row.get('error'):
        return 'the laboratory failed'
    if not row.get('connected'):
        told = row.get('told')
        return f'no: {told} after {row.get("told_after", 0):.0f} s' if told else 'no, and nothing said in time'
    words = [f'{row.get("way") or "?"}, {row["seconds"]:.0f} s']
    words.append('pages {}/{}'.format(*_pages(row)))
    words.append('1 MB whole' if row.get('big_whole') else f'1 MB cut at {row.get("big_bytes", 0) // 1024} KB')
    if 'long_whole' in row:
        words.append('12 s in one piece' if row['long_whole'] else f'a long connection cut after {row["long_seconds"]:.0f} s')
    if row.get('scenario') != 'none':
        words.append('address hidden' if row.get('address_hidden') else 'ADDRESS SEEN')
        if row.get('sites_saw_person'):
            words.append(f'{len(row["sites_saw_person"])} direct requests')
    if row.get('repeated'):
        words.append('second try')
    return ', '.join(words)


def summary(rows):
    """What a person cares about, small enough for the page: does it open, in which way and how soon."""
    found = {'kinds': {}, 'presses': {}}
    for row in rows:
        profile = row['profile']
        if row['scenario'] in DAYS:
            continue
        if row['app'] == 'kinds':
            found['kinds'][profile] = {
                label: 'chance' if (profile, label.partition(' ')[0]) in CHANCE else 'yes' if seen.get('big') else 'cut' if seen.get('answers') else 'no'
                for label, seen in (row.get('kinds') or {}).items()}
            continue
        seen = found['presses'].setdefault(profile, {}).setdefault(row['app'], {})
        if not row.get('connected'):
            seen[row['scenario']] = {'opens': 'no', **({'broken': True} if row.get('error') else {})}
            continue
        seen[row['scenario']] = {'opens': 'yes' if _opens(row) and row.get('big_whole') else 'partly', 'way': row.get('way'),
                                 'seconds': round(row['seconds']), 'hidden': bool(row.get('address_hidden'))}
    return found


def last(path=LAST):
    """The table before this one. Without it nothing can be lost."""
    try:
        found = json.loads(Path(path).read_text('utf-8'))
    except FileNotFoundError:
        return {'kinds': {}, 'presses': {}}
    if found.get('schema') != 1:
        raise SystemExit(f'{path}: unknown schema')
    return found


_WORTH = {'no': 0, 'cut': 1, 'partly': 1, 'chance': 1, 'yes': 2}


def _changes(now, before):
    """(place, earlier, present, note) of everything that both tables know."""
    for profile, kinds in now['kinds'].items():
        for label, passes in kinds.items():
            earlier = before['kinds'].get(profile, {}).get(label)
            if earlier and 'chance' not in (passes, earlier):
                yield f'{profile}: a server {label}', earlier, passes, ''
    for profile, apps in now['presses'].items():
        for app, scenarios in apps.items():
            for scenario, seen in scenarios.items():
                if earlier := before['presses'].get(profile, {}).get(app, {}).get(scenario):
                    yield f'{profile}: {APPS.get(app, app)}, {scenario}', earlier['opens'], seen['opens'], (
                        ' (the laboratory failed)' if seen.get('broken') else '')


def lost(now, before):
    """What passed the last time and does not now, one line each. A seen address is always a fault."""
    found = [f'{place}: was "{earlier}" and is "{present}"{note}' for place, earlier, present, note in _changes(now, before)
             if _WORTH[present] < _WORTH[earlier]]
    for profile, apps in now['presses'].items():
        for app, scenarios in apps.items():
            found += [f'{profile}: {APPS.get(app, app)}, {scenario}: a site has seen the address' for scenario, seen in scenarios.items()
                      if scenario != 'none' and seen['opens'] != 'no' and seen['way'] != 'without_server' and not seen['hidden']]
    return found


def missing(now, before):
    """Entries present in the last table and absent from this run."""
    found = []
    for profile, kinds in before.get('kinds', {}).items():
        seen = now['kinds'].get(profile, {})
        for label in kinds:
            if label not in seen:
                found.append(f'{profile}: a server {label}: missing from this run')
    for profile, apps in before.get('presses', {}).items():
        seen_apps = now['presses'].get(profile, {})
        for app, scenarios in apps.items():
            seen_scenarios = seen_apps.get(app, {})
            for scenario in scenarios:
                if scenario not in seen_scenarios:
                    found.append(f'{profile}: {APPS.get(app, app)}, {scenario}: missing from this run')
    return found


def gained(now, before):
    """The other direction, for whoever puts the new table in the place of the last one."""
    return [f'{place}: was "{earlier}" and is "{present}"' for place, earlier, present, _ in _changes(now, before)
            if _WORTH[present] > _WORTH[earlier]]


def read(folders):
    rows = []
    for folder in map(Path, folders):
        rows += [json.loads(path.read_text('utf-8')) for path in sorted(folder.rglob('*--*--*.json'))]
    return rows


def days(results):
    """How long it took on both days until a server worked, with the memory of hosting companies and without it."""
    rows = [row for row in results if row['scenario'] in DAYS]
    lines = ['', 'Seconds until a server works where one hosting company is closed and another is cut:', ''] if rows else []
    for name in DAYS if rows else ():
        for day, title in enumerate(('first day', 'next day, other servers of the same companies')):
            seen = [row['days'][day] for row in rows if row['scenario'] == name and len(row.get('days') or ()) > day]
            took = sorted(one['seconds'] for one in seen if one.get('connected'))
            lines.append(f'- {name}, {title}: ' + (', '.join(f'{one:.1f}' for one in took) or 'never')
                         + (f' (middle {statistics.median(took):.1f})' if len(took) > 1 else '')
                         + (f', {len(seen) - len(took)} times nothing' if len(seen) > len(took) and took else ''))
    return lines


def tables(results):
    rows = {(row['profile'], row['app'], row['scenario']): row for row in results if row['app'] != 'kinds'}
    kinds = {row['profile']: row.get('kinds') or {} for row in results if row['app'] == 'kinds'}
    lines = []
    if kinds:
        names = [name for name in PROFILES if name in kinds]
        lines += ['| Server | ' + ' | '.join(names) + ' |', '|---|' + '---|' * len(names)]
        for label in dict.fromkeys(label for name in names for label in kinds[name]):
            cells = []
            for name in names:
                seen = kinds[name].get(label) or {}
                cells.append('whole' if seen.get('big') else f'cut at {seen.get("big_bytes", 0) // 1024} KB' if seen.get('answers') else '-')
            lines.append(f'| {label} | ' + ' | '.join(cells) + ' |')
        lines.append('')
    lines += ['| Filter | Application | ' + ' | '.join(SCENARIOS) + ' |', '|---|---|' + '---|' * len(SCENARIOS)]
    for profile in PROFILES:
        for app, title in APPS.items():
            cells = [cell(rows.get((profile, app, scenario))) for scenario in SCENARIOS]
            if any(cells):
                lines.append(f'| {profile} | {title} | ' + ' | '.join(cells) + ' |')
    lines += days(results)
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('folders', nargs='+')
    parser.add_argument('--last', type=Path, default=LAST)
    parser.add_argument('--write', type=Path, help='the new table, for docs/_data/closed_networks.json')
    parser.add_argument('--strict', action='store_true')
    args = parser.parse_args(argv)
    results = read(args.folders)
    if not results:
        raise SystemExit('no results')
    now, before = summary(results), last(args.last)
    print('\n'.join(tables(results)))
    worse, absent = lost(now, before), missing(now, before)
    if args.write and not (args.strict and absent):
        args.write.write_text(json.dumps(dict(schema=1, date=time.strftime('%Y-%m-%d'), **now), indent=1, ensure_ascii=False) + '\n', 'utf-8')
    for title, rows in (('Passes no longer', worse), ('Missing from this run', absent), ('Passes better than the last time', gained(now, before))):
        if rows:
            print(f'\n**{title}**\n\n' + '\n'.join(f'- {row}' for row in rows))
    if (worse or absent) and args.strict:
        for row in worse + absent:
            print(f'::error title=Closed networks::{row}', file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
