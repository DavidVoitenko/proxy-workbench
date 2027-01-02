#!/usr/bin/env python3
"""The table "what each application understands", out of the results of the checks.

    python packaging/client_apps/table.py results [--write] [--strict]

The table lies in proxy_workbench/unblock/sharing/app_proof_table.py. The window shows it beside an application when a key is
given out. With --strict the end is red when something opened a page the last time and does not now.
"""
from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path
import sys

from common import ROOT
import cores
import phone

from proxy_workbench.unblock.sharing import app_proof


def good(row):
    return phone.good(row) if row['system'] == 'android' else cores.good(row)


def build(rows, today):
    """{program: {system: {version, opens: [kinds], ways: [...]}}} of what has opened a page."""
    found = {}
    for row in rows:
        if row.get('refused') or not good(row):
            continue
        place = found.setdefault(row['program'], {}).setdefault(row['system'], dict(version=row['version'], opens=[], ways=[]))
        for name, value in (('opens', row['kind']), ('ways', row['way'])):
            if value not in place[name]:
                place[name].append(value)
    return dict(schema=1, checked=today, programs={name: dict(sorted(found[name].items())) for name in sorted(found)})


def lost(now, before, looked):
    """What opened the last time and was looked at now in vain, one line each. `looked` are (program, system)."""
    found = []
    for name, systems in before.get('programs', {}).items():
        for system, row in systems.items():
            if (name, system) not in looked:
                continue
            seen = now['programs'].get(name, {}).get(system, dict(opens=[], ways=[]))
            found += [f'{name} on {system}: {value} opened a page with version {row["version"]} and does not now'
                      for key in ('opens', 'ways') for value in row[key] if value not in seen[key]]
    return found


def missing(before, looked):
    """(program, system) pairs present in the last table and absent from this run."""
    return [f'{name} on {system}: missing from this run'
            for name, systems in before.get('programs', {}).items()
            for system in systems if (name, system) not in looked]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--strict', action='store_true')
    args = parser.parse_args(argv)
    rows = [row for path in sorted(args.folder.rglob('*.json')) for row in json.loads(path.read_text('utf-8'))]
    if not rows:
        raise SystemExit('no results')
    now, before = build(rows, datetime.datetime.now(datetime.timezone.utc).date().isoformat()), app_proof.table()
    print('| Program | System | Opens a page with | How |\n|---|---|---|---|')
    for name, systems in now['programs'].items():
        for system, row in systems.items():
            print(f'| {name} {row["version"]} | {system} | {", ".join(row["opens"])} | {", ".join(row["ways"])} |')
    looked = {(row['program'], row['system']) for row in rows}
    worse = lost(now, before, looked)
    absent = missing(before, looked)
    for line in worse + absent:
        print(f'::error title=Our keys in other applications::{line}', file=sys.stderr)
    if args.write and not (args.strict and absent):
        text = ('"""Written by packaging/client_apps/table.py from what its checks have seen. Not by hand."""\n\nTABLE = '
                + json.dumps(now, indent=1, ensure_ascii=False) + '\n')
        (ROOT / 'proxy_workbench/unblock/sharing/app_proof_table.py').write_text(text, 'utf-8')
    return int(args.strict and bool(worse or absent))


if __name__ == '__main__':
    raise SystemExit(main())
