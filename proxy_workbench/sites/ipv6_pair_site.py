"""Check an ordinary HTTPS page and a separate IPv6 peer echo through each private access."""
from __future__ import annotations

import json
import time

import httpx

from . import integrity, ipv6_pair as pair, reference_store
from proxy_workbench.proxies.own import check_ipv6 as personal_check_ipv6, history_family as personal_history_family
from .reference_store import ReferenceError


def _parser():
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair site', description=__doc__,
                                     allow_abbrev=False,
                                     epilog='Use ipv6-pair compare to review changes between the last two checkpoints. '
                                            'Use ipv6-pair export --checkpoint NAME with the original input, '
                                            'URLs and pins to select saved matches without more requests.')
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
    progress = parser.add_mutually_exclusive_group()
    progress.add_argument('--checkpoint', metavar='NAME',
                          help='Save each side under --data (new name, e.g. morning)')
    progress.add_argument('--resume', metavar='NAME',
                          help='Continue with the same selection, network and confirmations within one hour')
    retry = parser.add_mutually_exclusive_group()
    retry.add_argument('--preview-recheck', action='store_true',
                       help='With --resume, list failed or uncertain sides without sending requests')
    retry.add_argument('--recheck', nargs='+', action='extend', metavar='TOKEN',
                       help='With --resume, repeat only the sides chosen from --preview-recheck')
    parser.add_argument('--confirm-unconfirmed', action='store_true',
                        help='Allow a possible duplicate GET for a selected unconfirmed side')
    parser.add_argument('--workers', type=int, choices=(1, 2, 3, 4),
                        help='Concurrent lines with --checkpoint (default 1). Resume keeps this limit.')
    return parser


def _check(args):
    if args.confirm_owned != [args.target, args.ipv6, args.echo, args.echo_ipv6]:
        raise ReferenceError('confirmation_mismatch')
    if ((args.preview_recheck or args.recheck) and args.resume is None
            or args.confirm_unconfirmed and not args.recheck):
        raise ReferenceError('invalid_arguments')
    if args.recheck and (len(args.recheck) > pair.MAX_ROWS * 2 or len(set(args.recheck)) != len(args.recheck)):
        raise ReferenceError('invalid_selection')
    if args.workers is not None and args.checkpoint is None and args.resume is None:
        raise ReferenceError('checkpoint_required')
    data, entries, rules = pair._inputs(args)
    configs = configs_for(args.target, args.ipv6, args.echo, args.echo_ipv6, rules,
                          {entry.endpoint.host for entry in entries})
    if args.checkpoint is not None or args.resume is not None:
        from . import ipv6_pair_checkpoint
        return ipv6_pair_checkpoint.execute(args, data, entries, configs, rules)
    return pair._execute(entries, configs, rules, ('echo', 'ipv6'))


def configs_for(target, ipv6, echo_url, echo_ipv6, rules, proxy_hosts):
    """Validate both destinations before any proxy lookup, on CLI and Desktop."""
    configs = []
    for url, address, echo in ((echo_url, echo_ipv6, True), (target, ipv6, False)):
        try:
            host, port = personal_check_ipv6.domain(url)
            config = pair._base_config(url, echo)
            pair._pin_ipv6(config, address)
        except ValueError:
            raise ReferenceError('invalid_target') from None
        ip = config['targets'][0]['ipv6_pin']['address']
        if rules.match(f'https://{host}:{port}') or rules.match(f'https://[{ip}]:{port}'):
            raise ReferenceError('target_denied')
        if host in proxy_hosts or ip in proxy_hosts:
            raise ReferenceError('proxy_matches_target')
        configs.append(config)
    if httpx.URL(target) == httpx.URL(echo_url):
        raise ReferenceError('distinct_urls_required')
    return configs


def run(argv):
    args = _parser().parse_args(argv)
    started = time.time()
    report = _check(args)
    if args.preview_recheck:
        print(json.dumps(report))
        return integrity.EXIT_CONSISTENT if report['rows'] else integrity.EXIT_INSUFFICIENT
    if 'progress' in report:
        started = report['progress']['started']
    else:
        current = personal_check_ipv6.route_tag(None)
        for row in report['rows']:
            tag = row.pop('_route', None)
            row['network'] = 'same' if tag == current else 'changed' if tag is not None else 'unverified'
    now = time.time()
    matches, incomplete = personal_history_family.site_matches(report['rows'], 'line', started, now)
    insufficient = incomplete or bool(report['stop_reason'])
    report['matching_lines'] = matches
    print(json.dumps(report))
    if report['stop_reason'] == 'interrupted':
        return 130
    if insufficient:
        return integrity.EXIT_INSUFFICIENT
    if len(matches['both_ipv6']) != len(report['rows']):
        return integrity.EXIT_DIFFERENCE
    return integrity.EXIT_CONSISTENT
