"""Choose one IPv6 destination for your HTTPS domain from a single local DNS lookup."""
from __future__ import annotations

from collections import Counter
import json
import queue
import socket
import sys
import threading
import time

from . import integrity, ipv6_pair as pair, personal, personal_check_ipv6, reference_store
from .reference_store import ReferenceError


def _parser():
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair domain', description=__doc__,
                                     allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Existing local data directory for denylist.txt')
    parser.add_argument('--input', required=True, help=f'Private proxy file, one access per line (1–{pair.MAX_ROWS})')
    parser.add_argument('--target', required=True, help='Your HTTPS domain URL without credentials or query')
    parser.add_argument('--confirm-owned', required=True, metavar='URL',
                        help='Repeat your URL to allow local DNS, then choose an address you control in the terminal')
    parser.add_argument('--trust-proxies', action='store_true', required=True,
                        help='Confirm you trust and are authorized to use every access for one GET')
    parser.add_argument('--target-echo', action='store_true', help='Read the peer family from your own HTTPS echo')
    return parser


def _lookup(host, port, timeout):
    # A stalled OS lookup must not keep the CLI alive or later trigger a request.
    result = queue.SimpleQueue()

    def resolve():
        try:
            rows = socket.getaddrinfo(host + '.', port, socket.AF_UNSPEC, socket.SOCK_STREAM, socket.IPPROTO_TCP)
        except (OSError, ValueError):
            rows = ()
        result.put(rows)

    threading.Thread(target=resolve, daemon=True).start()
    try:
        rows = result.get(timeout=timeout)
    except queue.Empty:
        rows = ()
    if not rows:
        raise ReferenceError('target_dns_error')
    return rows


def _choices(rows, port, rules):
    """Validate all A and AAAA results before displaying any address."""
    choices = []
    try:
        for family, _, _, _, peer in rows:
            if family == socket.AF_INET6 and len(peer) == 4 and peer[2:] == (0, 0):
                version = 6
            elif family == socket.AF_INET and len(peer) == 2:
                version = 4
            else:
                raise ValueError
            address = personal_check_ipv6.public_address(peer[0], version)
            literal = f'[{address}]' if version == 6 else address
            if peer[1] != port or rules.match(f'https://{literal}:{port}'):
                raise ValueError
            if version == 6 and address not in choices:
                choices.append(address)
                if len(choices) > 32:
                    raise ValueError
    except (TypeError, ValueError, IndexError):
        raise ReferenceError('unsafe_dns_answer') from None
    if not choices:
        raise ReferenceError('no_aaaa')
    return choices


def _select(host, port, choices, count):
    until = time.monotonic() + personal.PREVIEW_SECONDS
    print(f'{host}:{port} — up to {count} HTTPS GETs through your selected proxies', file=sys.stderr)
    for index, address in enumerate(choices, 1):
        print(f'  {index}  {address}', file=sys.stderr)
    print('Enter the number of one address you control, or press Enter to cancel: ',
          end='', flush=True, file=sys.stderr)
    answer = sys.stdin.readline(8)
    if time.monotonic() >= until:
        raise ReferenceError('selection_expired')
    for index, address in enumerate(choices, 1):
        if answer == f'{index}\n':
            return address
    raise ReferenceError('selection_cancelled')


def _check(args):
    if args.confirm_owned != args.target:
        raise ReferenceError('confirmation_mismatch')
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ReferenceError('terminal_required')
    try:
        config = pair._base_config(args.target, args.target_echo)
        host, port = personal_check_ipv6.domain(args.target)
    except ValueError:
        raise ReferenceError('invalid_target') from None
    data, entries, rules = pair._inputs(args)
    if rules.match(f'https://{host}:{port}'):
        raise ReferenceError('target_denied')
    if any(entry.endpoint.host == host for entry in entries):
        raise ReferenceError('proxy_matches_target')
    rows = _lookup(host, port, config['connect_timeout'])
    choices = _choices(rows, port, rules)
    selected = _select(host, port, choices, len(entries))
    if not data.is_dir() or pair._denylist(data).digest != rules.digest:
        raise ReferenceError('denylist_changed')
    consent = dict(address=selected, confirm_owned=dict(target=args.target, address=selected))
    rule = config['targets'][0]
    rule.update(ipv6_pin=personal_check_ipv6.pin(dict(rule, target=args.target, ipv6_pin=consent)),
                _family_pair=True)
    return pair._execute(entries, [config], rules, ('ipv6',))


def run(argv):
    args = _parser().parse_args(argv)
    report = _check(args)
    matches = dict(target_ipv6=[], exit_ipv4=[], exit_ipv6=[])
    insufficient = bool(report['stop_reason'])
    for row in report['rows']:
        check = row['ipv6']
        passed = check['result'] == 'passed'
        check['target_family'] = 6 if passed else None
        observed = check.setdefault('exit_family', None)
        if passed:
            matches['target_ipv6'].append(row['line'])
            if observed:
                matches[f'exit_ipv{observed}'].append(row['line'])
            elif args.target_echo:
                insufficient = True
        elif check['result'] != 'site_failure':
            insufficient = True
    report['counts'] = dict(Counter(row['ipv6']['result'] for row in report['rows']))
    report['matching_lines'] = matches
    print(json.dumps(report))
    if report['stop_reason'] == 'interrupted':
        return 130
    if insufficient:
        return integrity.EXIT_INSUFFICIENT
    if matches['exit_ipv4'] or 'site_failure' in report['counts']:
        return integrity.EXIT_DIFFERENCE
    return integrity.EXIT_CONSISTENT
