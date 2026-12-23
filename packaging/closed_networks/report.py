#!/usr/bin/env python3
"""The table of the laboratory: filter by application by servers. report.py FOLDER... prints Markdown."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from lab import PROFILES, SCENARIOS

APPS = {'computer-with-core': 'computer', 'computer': 'computer, component not in the package', 'phone': 'phone'}


def cell(row):
    if row is None:
        return ''
    if row.get('error'):
        return 'the laboratory failed'
    if not row.get('connected'):
        told = row.get('told')
        return f'no: {told} after {row.get("told_after", 0):.0f} s' if told else 'no, and nothing said in time'
    words = [f'{row.get("way") or "?"}, {row["seconds"]:.0f} s']
    pages = row.get('pages') or {}
    opened = sum(int(item.split('/')[0]) for item in pages.values())
    asked = sum(int(item.split('/')[1]) for item in pages.values())
    words.append(f'pages {opened}/{asked}')
    words.append('1 MB whole' if row.get('big_whole') else f'1 MB cut at {row.get("big_bytes", 0) // 1024} KB')
    if 'long_whole' in row:
        words.append('12 s in one piece' if row['long_whole'] else f'a long connection cut after {row["long_seconds"]:.0f} s')
    if row.get('scenario') != 'none':
        words.append('address hidden' if row.get('address_hidden') else 'ADDRESS SEEN')
        if row.get('sites_saw_person'):
            words.append(f'{len(row["sites_saw_person"])} direct requests')
    return ', '.join(words)


def main():
    rows, kinds = {}, {}
    for folder in map(Path, sys.argv[1:]):
        for path in sorted(folder.rglob('*--*--*.json')):
            row = json.loads(path.read_text('utf-8'))
            if row['app'] == 'kinds':
                kinds[row['profile']] = row.get('kinds') or {}
            else:
                rows[row['profile'], row['app'], row['scenario']] = row
    if kinds:
        names = [name for name in PROFILES if name in kinds]
        print('| Server | ' + ' | '.join(names) + ' |\n|---|' + '---|' * len(names))
        for label in dict.fromkeys(label for name in names for label in kinds[name]):
            cells = []
            for name in names:
                seen = kinds[name].get(label) or {}
                cells.append('whole' if seen.get('big') else f'cut at {seen.get("big_bytes", 0) // 1024} KB' if seen.get('answers') else '-')
            print(f'| {label} | ' + ' | '.join(cells) + ' |')
        print()
    print('| Filter | Application | ' + ' | '.join(SCENARIOS) + ' |\n|---|---|' + '---|' * len(SCENARIOS))
    for profile in PROFILES:
        for app, title in APPS.items():
            cells = [cell(rows.get((profile, app, scenario))) for scenario in SCENARIOS]
            if any(cells):
                print(f'| {profile} | {title} | ' + ' | '.join(cells) + ' |')


if __name__ == '__main__':
    main()
