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
    actions.add_argument('--owner-vpn', action='store_true', help='Check if VPN visitors see the site or a check loop')
    actions.add_argument('--blacklist', action='store_true', help='Check your visible (or --ip) address in DNSBLs')
    command.add_argument('--ads', action='store_true', help='Compare ads, snippets and human checks')
    command.add_argument('--speed', action='store_true', help='Measure median site response time minus proxy lag')
    command.add_argument('--notify', choices=page_watch.CHANNELS, action='append', help='With --watch, default desktop')
    command.add_argument('--search', default='', help='Search query to compare beside the page (with --ads)')
    command.add_argument('--search-engine', choices=('duckduckgo', 'bing', 'google'), default='duckduckgo')
    command.add_argument('--search-url', default='', help='Custom public search URL (supports {q})')
    command.add_argument('--samples', type=int, default=3, help='Speed samples per country, 1..5')
    command.add_argument('--direct', action='store_true', help='With --owner-vpn, also check directly')
    command.add_argument('--ip', default='', help='With --blacklist, public IP to check instead of visible IP')
    command.add_argument('--no-robots', action='store_true', help='Skip robots.txt checks (only for sites you own)')
    return command


def main(argv=None):
    command = parser()
    args = command.parse_args(argv)
    if args.notify and not args.watch:
        command.error('--notify requires --watch')
    if args.direct and not args.owner_vpn:
        command.error('--direct requires --owner-vpn')
    if args.ip and not args.blacklist:
        command.error('--ip requires --blacklist')
    if (args.search or args.search_url) and not (args.ads or args.url):
        command.error('--search requires --url')
    if (args.ads or args.speed or args.search or args.search_url) and (
            args.watch or args.list or args.history is not None or args.stop is not None
            or args.owner_vpn or args.blacklist):
        command.error('Use --ads, --search and --speed only for a one-off comparison.')
    if args.format == 'csv' and (args.owner_vpn or args.ads or args.speed or args.search or args.search_url):
        command.error('CSV is for a page check, --watch and --history. Leave out --format here.')
    if args.blacklist:
        if args.url or args.country or args.format == 'csv':
            command.error('--blacklist does not use --url, --country or CSV output.')
        body = dict(action='blacklist', ip=args.ip)
    elif args.list or args.history is not None or args.stop is not None:
        if args.url or args.country or (args.format == 'csv' and args.history is None):
            command.error('Use --url and --country for checks only. CSV requires results.')
        body = dict(action='list')
        if args.history is not None:
            body = dict(action='history', id=args.history)
        if args.stop is not None:
            body = dict(action='stop', id=args.stop)
    elif args.owner_vpn:
        if not args.url:
            command.error('--owner-vpn requires --url.')
        body = dict(action='owner_vpn', url=args.url, countries=args.country,
                    compare_direct=args.direct, respect_robots=not args.no_robots)
    elif args.ads or args.search or args.search_url:
        if not args.url:
            command.error('--ads requires --url.')
        body = dict(action='compare', url=args.url, countries=args.country,
                    search_query=args.search, search_engine=args.search_engine,
                    search_url=args.search_url, measure_speed=args.speed,
                    samples=args.samples, respect_robots=not args.no_robots)
    elif args.speed:
        if not args.url:
            command.error('--speed requires --url.')
        body = dict(action='speed', url=args.url, countries=args.country,
                    samples=args.samples, respect_robots=not args.no_robots)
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
