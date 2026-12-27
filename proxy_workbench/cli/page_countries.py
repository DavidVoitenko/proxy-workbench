"""Compare a public page through current proxies and manage hourly watches."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from proxy_workbench.base import paths
from proxy_workbench.base.storage import db
from proxy_workbench.sites.regions import page_watch


def parser():
    command = argparse.ArgumentParser(prog='proxy-workbench page-from-countries', description=__doc__,
                                      allow_abbrev=False)
    command.add_argument('--data', type=Path)
    command.add_argument('--url', help='Public HTTP or HTTPS page without private details')
    command.add_argument('--country', action='append', help='Two-letter code, repeat up to 20 times')
    command.add_argument('--format', choices=('json', 'csv'), default='json')
    actions = command.add_mutually_exclusive_group()
    actions.add_argument('--watch', action='store_true', help='Save the page and repeat hourly while the worker runs')
    actions.add_argument('--list', action='store_true', help='Show available countries and saved pages')
    actions.add_argument('--history', type=int, metavar='ID')
    actions.add_argument('--stop', type=int, metavar='ID', help='Remove this watch and its history')
    command.add_argument('--notify', choices=page_watch.CHANNELS, action='append', help='With --watch, default desktop')
    return command


def main(argv=None):
    command = parser()
    args = command.parse_args(argv)
    if args.notify and not args.watch:
        command.error('--notify requires --watch')
    if args.list or args.history is not None or args.stop is not None:
        if args.url or args.country or (args.format == 'csv' and args.history is None):
            command.error('Use --url and --country for checks only. CSV requires results.')
        body = dict(action='list')
        if args.history is not None:
            body = dict(action='history', id=args.history)
        if args.stop is not None:
            body = dict(action='stop', id=args.stop)
    else:
        if not args.url:
            command.error('Supply --url or use --list.')
        body = dict(action='watch' if args.watch else 'check', url=args.url, countries=args.country)
        if args.notify:
            body['channels'] = args.notify
    try:
        report = page_watch.action((args.data or paths.default_data()).resolve(), body)
    except (ValueError, OSError, RuntimeError, sqlite3.Error, db.DbError):
        print('Check the public page address, internet connection, countries, saved pages and data folder.', file=sys.stderr)
        return 2
    table = report.pop('csv', None)
    if args.format == 'csv':
        sys.stdout.write(table.replace('\r\n', '\n'))
    else:
        print(json.dumps(report, ensure_ascii=False))
    return 0
