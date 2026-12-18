"""Check an ordinary HTTPS page and a separate IPv6 peer echo through each private access."""
from __future__ import annotations

import json
import time

import httpx

from . import integrity, ipv6_pair as pair, personal_check_ipv6, personal_history_family, reference_store
from .reference_store import ReferenceError


def _parser():
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair site', description=__doc__,
                                     allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Existing local data directory for denylist.txt')
    parser.add_argument('--input', required=True, help=f'Private file, one trusted access per line (1–{pair.MAX_ROWS})')
    parser.add_argument('--target', required=True, help='Your HTTPS page returning HTTP 200')
    parser.add_argument('--ipv6', required=True, help='Fixed public IPv6 address of your site')
    parser.add_argument('--echo', required=True, help='Your separate HTTPS peer-family or client IP echo URL')
    parser.add_argument('--echo-ipv6', required=True, help='Fixed public IPv6 address of your echo service')
    parser.add_argument('--confirm-owned', required=True, nargs=4, metavar=('URL', 'IP6', 'ECHO', 'ECHO_IP6'),
                        help='Repeat the two URLs and addresses you control in this order')
    parser.add_argument('--trust-proxies', action='store_true', required=True,
                        help='Confirm trust and permission for both GETs through every access')
    return parser


def _check(args):
    if args.confirm_owned != [args.target, args.ipv6, args.echo, args.echo_ipv6]:
        raise ReferenceError('confirmation_mismatch')
    _, entries, rules = pair._inputs(args)
    configs = []
    for url, address, echo in ((args.echo, args.echo_ipv6, True), (args.target, args.ipv6, False)):
        try:
            host, port = personal_check_ipv6.domain(url)
            config = pair._base_config(url, echo)
            pair._pin_ipv6(config, address)
        except ValueError:
            raise ReferenceError('invalid_target') from None
        ip = config['targets'][0]['ipv6_pin']['address']
        if rules.match(f'https://{host}:{port}') or rules.match(f'https://[{ip}]:{port}'):
            raise ReferenceError('target_denied')
        if any(entry.endpoint.host in (host, ip) for entry in entries):
            raise ReferenceError('proxy_matches_target')
        configs.append(config)
    if httpx.URL(args.target) == httpx.URL(args.echo):
        raise ReferenceError('distinct_urls_required')
    return pair._execute(entries, configs, rules, ('echo', 'ipv6'))


def run(argv):
    args = _parser().parse_args(argv)
    started = time.time()
    report = _check(args)
    current = personal_check_ipv6.route_tag(None)
    now = time.time()
    matches = dict(exit_ipv4=[], exit_ipv6=[], target_ipv6=[], both_ipv6=[])
    insufficient = bool(report['stop_reason'])
    for row in report['rows']:
        echo, site = row['echo'], row['ipv6']
        peer = echo.setdefault('exit_family', None)
        site['target_family'] = 6 if site['result'] == 'passed' else None
        tag = row.pop('_route', None)
        row['network'] = 'same' if tag == current else 'changed' if tag is not None else 'unverified'
        row['fresh'] = now - personal_history_family._MAX_GAP <= started <= now and all(
            side['result'] == 'missing' or started <= side['checked_at'] <= now for side in (site, echo))
        # Never interpret a site body as a peer report, or a successful echo as a site pass.
        if row['network'] != 'same' or not row['fresh']:
            insufficient = True
            continue
        if peer:
            matches[f'exit_ipv{peer}'].append(row['line'])
        if site['target_family']:
            matches['target_ipv6'].append(row['line'])
            if peer == 6:
                matches['both_ipv6'].append(row['line'])
        if not peer or site['result'] not in ('passed', 'site_failure'):
            insufficient = True
    report['matching_lines'] = matches
    print(json.dumps(report))
    if report['stop_reason'] == 'interrupted':
        return 130
    if insufficient:
        return integrity.EXIT_INSUFFICIENT
    if len(matches['both_ipv6']) != len(report['rows']):
        return integrity.EXIT_DIFFERENCE
    return integrity.EXIT_CONSISTENT
