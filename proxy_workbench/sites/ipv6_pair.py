"""Check one HTTPS URL on both of your fixed IP addresses through each trusted private access."""
from __future__ import annotations

import asyncio
from collections import Counter
from contextlib import closing, nullcontext
import json
import os
import sqlite3
import sys
import threading
import time

import httpx

from . import integrity, integrity_pair
from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as personal_check_ipv6
from proxy_workbench.proxies.own import history_family as family
from proxy_workbench.proxies.checks import engine as proxytool
from . import reference_pack, reference_store
from proxy_workbench.base import secrets
from .reference_store import ReferenceError


MAX_ROWS = 20
BODY_BYTES = 64 * 1024
RATE = 4
DEADLINE = 120
_COLUMNS = ('ipv4', 'ipv6')


def _parser():
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair', description=__doc__, allow_abbrev=False,
                                     epilog='See ipv6-pair site --help for a site and a separate IPv6 echo, '
                                            'ipv6-pair domain --help to choose one IPv6 address from local DNS, '
                                            'ipv6-pair serve-echo --help for a peer-family endpoint, '
                                            'ipv6-pair history --help for saved profile results, '
                                            'ipv6-pair compare --help for changes between site checkpoints or '
                                            'ipv6-pair export --help for offline selection from saved checks.')
    parser.add_argument('--data', required=True, help='Existing local data directory for denylist.txt')
    parser.add_argument('--input', required=True, help=f'Private proxy file, one access per line (1–{MAX_ROWS})')
    parser.add_argument('--target', required=True, help='Your HTTPS URL without credentials or query')
    parser.add_argument('--ipv4', required=True, help='Your public IPv4 literal')
    parser.add_argument('--ipv6', required=True, help='Your public IPv6 literal without brackets')
    parser.add_argument('--confirm-owned', required=True, nargs=3, metavar=('URL', 'IP4', 'IP6'),
                        help='Repeat the URL and both addresses you control in this order')
    parser.add_argument('--trust-proxies', action='store_true', required=True,
                        help='Confirm you trust and are authorized to use every access for two GETs')
    parser.add_argument('--target-echo', action='store_true',
                        help='Compare the reported client IP or peer family with each pinned destination')
    return parser


def _configs(args):
    if not args.trust_proxies or args.confirm_owned != [args.target, args.ipv4, args.ipv6]:
        raise ReferenceError('confirmation_mismatch')
    try:
        return configs_for(args.target, args.ipv4, args.ipv6, args.confirm_owned, target_echo=args.target_echo)
    except ValueError:
        raise ReferenceError('invalid_target') from None


def configs_for(target, ipv4, ipv6, confirmation, *, target_echo=False):
    """Apply the same URL, pin, body and TLS requirements on both entry points."""
    config = _base_config(target, target_echo)
    rules = personal_check_ipv6.pair_rules(config['targets'][0], ipv4, ipv6, confirmation)
    return [dict(config, targets=[rule]) for rule in rules]


def _base_config(target, target_echo):
    if type(target) is not str or '?' in target:
        raise ValueError('invalid_target')
    config = personal_check.check_config(target, status=200)
    if target_echo and personal_check.content_reference(config):
        raise ValueError('invalid_target')
    return dict(config, max_bytes=BODY_BYTES, exit_lookup=target_echo)


def _pin_ipv6(config, address):
    rule = config['targets'][0]
    target = rule['url']
    consent = dict(address=address, confirm_owned=dict(target=target, address=address))
    rule.update(ipv6_pin=personal_check_ipv6.pin(dict(rule, target=target, ipv6_pin=consent)),
                _family_pair=True)


class _PairRun(personal._PrivateCheckRun):
    """Distinguish a pause before admission from a response that caused it."""

    def __init__(self, configs, jobs):
        targets = [config['targets'][0] for config in configs]
        uses = [dict(proxy=endpoint.canonical) for endpoint, _ in jobs for _ in configs]
        super().__init__(RATE, dict(configs[0], targets=targets), threading.Event(), uses)
        self.started = set()

    def dispatched(self):
        super().dispatched()
        self.started.add(asyncio.current_task())


async def _check(row, key, store, endpoint, access, config, limiter, rules, *, address=None):
    try:
        if address is None:
            result = await personal_check.check_one(store, access, endpoint, config, limiter, rules)
        else:
            result = await personal_check._single(store, access, endpoint, config, limiter, rules, address=address)
    except asyncio.CancelledError:
        if asyncio.current_task() in limiter.started:
            row[key] = family.outcome('interrupted', time.time())
        raise
    except (OSError, httpx.TransportError):
        row[key] = family.outcome('unknown', time.time())
        return
    if limiter.backoff and asyncio.current_task() not in limiter.started:
        return
    # As in the private desk, a TCP deadline alone cannot blame an access.
    status = 'timeout' if result[3] == 'proxy_timeout' else result[3]
    observed = result[5] if config['exit_lookup'] and status == 'passed' else None
    row[key] = dict(family.outcome(status, time.time(), observed), ms=result[1], body_bytes=result[4])
    if 'echo' in row:
        # Keep a refusal from either HTTPS service separate from a rejected CONNECT.
        lesson = getattr(result, 'lesson', None) or {}
        code = None if lesson.get('proxy_status') else lesson.get('status')
        row[key]['http_status'] = code
        if code in (401, 403, 451) or status in ('blocked', 'verification_required'):
            limiter.pause_window(code)


async def _measure(rows, store, jobs, configs, rules, columns):
    limiter = _PairRun(configs, jobs)
    echo = len(columns) == 2 and configs[0]['exit_lookup']
    try:
        async with asyncio.timeout(DEADLINE):
            for row, (endpoint, access) in zip(rows, jobs):
                if limiter.backoff:
                    break
                # One pair at a time. Both tasks use the same credentials,
                # in-flight proxy lookup, service pause and dispatch clock.
                with personal_check_ipv6.PairNetwork(None) if echo else nullcontext() as network:
                    try:
                        await asyncio.gather(*(_check(row, key, store, endpoint, access, config, limiter, rules)
                                               for key, config in zip(columns, configs)))
                    finally:
                        if echo:
                            tag = network.proof(sum(row[k]['result'] != 'missing' for k in columns))
                            row['_route'] = tag
                if echo and network.changed:
                    return 'network_changed'
    except TimeoutError:
        return 'deadline'
    return limiter.backoff.get('stop_reason')


def _local(value):
    path = reference_pack._local(value)
    if os.name == 'nt':
        # The offline export refuses junctions, including in parent directories.
        # Reject them before a lookup or checkpoint write, too.
        from proxy_workbench.workspace import transfer as workspace_transfer
        try:
            return workspace_transfer._local_path(path)
        except workspace_transfer.WorkspaceTransferError as exc:
            raise ReferenceError(exc.code) from None
    return path


def _inputs(args):
    data = _local(args.data)
    if not data.is_dir():
        raise ReferenceError('invalid_data')
    entries = integrity_pair._addresses(_local(args.input))
    if len(entries) > MAX_ROWS:
        raise ReferenceError('too_many_accesses')
    return data, entries, _denylist(data)


def _denylist(data):
    rules = proxytool.load_local_denylist(data, path=_local(str(data / 'denylist.txt')))
    if rules.error or rules.invalid:
        raise ReferenceError('invalid_denylist')
    return rules


def _execute(entries, configs, rules, columns, *, checkpoint=None):
    rows = [dict(line=i, **{key: dict(result='missing') for key in columns}) for i in range(1, len(entries) + 1)]
    if checkpoint:
        rows = checkpoint.load(rows)
    with closing(personal._connect(':memory:')) as conn, closing(secrets.SessionVault()) as vault:
        store = secrets.AccessStore(conn, vault)
        ids, _ = personal._import_endpoints(store, entries)
        jobs = [(item.endpoint, store.create(ids[item.endpoint.canonical], item.endpoint.scheme,
                                             username=item.username, password=item.password)) for item in entries]
        try:
            measure = checkpoint.measure if checkpoint else _measure
            stop = asyncio.run(measure(rows, store, jobs, configs, rules, columns))
        except KeyboardInterrupt:
            stop = 'interrupted'
    limits = dict(requests=len(configs) * len(rows), starts_per_second=RATE, seconds=DEADLINE,
                  body_bytes=BODY_BYTES, response_bytes=personal_check_ipv6.PAIR_RESPONSE_BYTES)
    return dict(stop_reason=stop, rows=rows, limits=limits)


def _run(args):
    configs = _configs(args)
    _, entries, rules = _inputs(args)
    started = time.time()
    report = _execute(entries, configs, rules, _COLUMNS)
    rows = report['rows']
    now = time.time()
    if args.target_echo:
        current = personal_check_ipv6.route_tag(None)
    for row in rows:
        row['verdict'] = family.verdict(row['ipv4'], row['ipv6'])
        if args.target_echo:
            tag = row.pop('_route', None)
            network = 'same' if tag == current else 'changed' if tag == b'' else 'unverified'
            family.compare(row, network, started, now)
    report['counts'] = dict(Counter(row['verdict'] for row in rows))
    if args.target_echo:
        report['matching_lines'] = family.matching_rows(rows, 'line')
    return report


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == 'serve-echo':
        from . import ipv6_pair_echo
        return ipv6_pair_echo.main(argv[1:])
    if argv and argv[0] in ('export', 'history', 'compare'):
        from . import ipv6_pair_export
        return ipv6_pair_export.main(argv[1:], history=argv[0] == 'history', compare=argv[0] == 'compare')
    try:
        if argv and argv[0] == 'site':
            from . import ipv6_pair_site
            return ipv6_pair_site.run(argv[1:])
        if argv and argv[0] == 'domain':
            from . import ipv6_pair_domain
            return ipv6_pair_domain.run(argv[1:])
        report = _run(_parser().parse_args(argv))
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError, sqlite3.Error, personal.PersonalError, secrets.SecretError,
            proxytool.WorkbenchError) as exc:
        code = str(exc) if isinstance(exc, ReferenceError) else 'unavailable'
        print(json.dumps(dict(error=code)), file=sys.stderr)
        return integrity.EXIT_ERROR
    print(json.dumps(report))
    if report['stop_reason'] == 'interrupted':
        return 130
    if report['stop_reason'] or set(report['counts']) - {'both_passed', 'ipv4_failed', 'ipv6_failed', 'both_failed'}:
        return integrity.EXIT_INSUFFICIENT
    for row in report['rows']:
        if 'comparison' in row:
            comparison = row['comparison']
            if (comparison['network'] != 'same' or not comparison['fresh']
                    or any(row[k]['result'] == 'passed' and not row[k]['exit_family'] for k in _COLUMNS)):
                return integrity.EXIT_INSUFFICIENT
    if any(row.get('comparison', {}).get('mismatches') for row in report['rows']):
        return integrity.EXIT_DIFFERENCE
    return integrity.EXIT_CONSISTENT if set(report['counts']) == {'both_passed'} else integrity.EXIT_DIFFERENCE
