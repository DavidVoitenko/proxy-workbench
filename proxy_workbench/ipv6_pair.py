"""Check one HTTPS URL on both of your fixed IP addresses through each trusted private access."""
from __future__ import annotations

import asyncio
from collections import Counter
from contextlib import closing
import json
import sqlite3
import sys
import threading
import time

import httpx

from . import integrity, integrity_pair, personal, personal_check, personal_check_ipv6
from . import personal_history_family as family, proxytool, reference_pack, reference_store, secrets
from .reference_store import ReferenceError


MAX_ROWS = 20
BODY_BYTES = 64 * 1024
RATE = 4
DEADLINE = 120
_COLUMNS = ('ipv4', 'ipv6')


def _parser():
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Existing local data directory for denylist.txt')
    parser.add_argument('--input', required=True, help=f'Private proxy file, one access per line (1–{MAX_ROWS})')
    parser.add_argument('--target', required=True, help='Your HTTPS URL without credentials or query')
    parser.add_argument('--ipv4', required=True, help='Your public IPv4 literal')
    parser.add_argument('--ipv6', required=True, help='Your public IPv6 literal without brackets')
    parser.add_argument('--confirm-owned', required=True, nargs=3, metavar=('URL', 'IP4', 'IP6'),
                        help='Repeat the URL and both addresses you control in this order')
    parser.add_argument('--trust-proxies', action='store_true', required=True,
                        help='Confirm you trust and are authorized to use every access for two GETs')
    return parser


def _configs(args):
    if not args.trust_proxies or args.confirm_owned != [args.target, args.ipv4, args.ipv6]:
        raise ReferenceError('confirmation_mismatch')
    try:
        return configs_for(args.target, args.ipv4, args.ipv6, args.confirm_owned)
    except ValueError:
        raise ReferenceError('invalid_target') from None


def configs_for(target, ipv4, ipv6, confirmation):
    """Apply the same URL, pin, body and TLS requirements on both entry points."""
    if type(target) is not str or '?' in target:
        raise ValueError('invalid_target')
    config = personal_check.check_config(target, status=200)
    rules = personal_check_ipv6.pair_rules(config['targets'][0], ipv4, ipv6, confirmation)
    return [dict(config, targets=[rule], max_bytes=BODY_BYTES, exit_lookup=False) for rule in rules]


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


async def _check(row, key, store, endpoint, access, config, limiter, rules):
    try:
        result = await personal_check.check_one(store, access, endpoint, config, limiter, rules)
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
    row[key] = dict(family.outcome(status, time.time()), ms=result[1], body_bytes=result[4])


async def _measure(rows, store, jobs, configs, rules):
    limiter = _PairRun(configs, jobs)
    try:
        async with asyncio.timeout(DEADLINE):
            for row, (endpoint, access) in zip(rows, jobs):
                if limiter.backoff:
                    break
                # One pair at a time. Both tasks use the same credentials,
                # in-flight proxy lookup, service pause and dispatch clock.
                await asyncio.gather(*(_check(row, key, store, endpoint, access, config, limiter, rules)
                                       for key, config in zip(_COLUMNS, configs)))
    except TimeoutError:
        return 'deadline'
    return limiter.backoff.get('stop_reason')


def _run(args):
    configs = _configs(args)
    data = reference_pack._local(args.data)
    if not data.is_dir():
        raise ReferenceError('invalid_data')
    entries = integrity_pair._addresses(reference_pack._local(args.input))
    if len(entries) > MAX_ROWS:
        raise ReferenceError('too_many_accesses')
    rules = proxytool.load_local_denylist(data)
    if rules.error or rules.invalid:
        raise ReferenceError('invalid_denylist')
    rows = [dict(line=i, ipv4=dict(result='missing'), ipv6=dict(result='missing'))
            for i in range(1, len(entries) + 1)]
    with closing(personal._connect(':memory:')) as conn, closing(secrets.SessionVault()) as vault:
        store = secrets.AccessStore(conn, vault)
        ids, _ = personal._import_endpoints(store, entries)
        jobs = [(item.endpoint, store.create(ids[item.endpoint.canonical], item.endpoint.scheme,
                                             username=item.username, password=item.password)) for item in entries]
        try:
            stop = asyncio.run(_measure(rows, store, jobs, configs, rules))
        except KeyboardInterrupt:
            stop = 'interrupted'
    for row in rows:
        row['verdict'] = family.verdict(row['ipv4'], row['ipv6'])
    return dict(stop_reason=stop, counts=dict(Counter(row['verdict'] for row in rows)), rows=rows,
                limits=dict(requests=2 * len(rows), starts_per_second=RATE, seconds=DEADLINE,
                            body_bytes=BODY_BYTES, response_bytes=personal_check_ipv6.PAIR_RESPONSE_BYTES))


def main(argv=None):
    try:
        report = _run(_parser().parse_args(argv))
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
    return integrity.EXIT_CONSISTENT if set(report['counts']) == {'both_passed'} else integrity.EXIT_DIFFERENCE
