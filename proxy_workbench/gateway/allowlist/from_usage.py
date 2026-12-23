"""Review a local application log and export exact rules. For a stopped group use plan, apply, rollback-plan, rollback or run."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import hmac
import json
import re
import sys

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from proxy_workbench.proxies.sources import domain_blocklist
from .. import stats as gateway_stats
from proxy_workbench.vpn.policy import policy as vpn_policy
from proxy_workbench.vpn import sensitive as vpn_sensitive


MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 20000
MAX_NAMES = 2048
_SENSITIVE = re.compile(
    r'(?:^|[.-])(?:password|passwd|bearer|secret|token|api-?key|authorization|sk|pwk|pwg)(?:[.-]|$)'
    r'|[a-z0-9]{32,}|(?:^|\.)(?:[0-9]{1,3}\.){4}')
_GROUP = re.compile(r'[0-9a-f]{16}')
_BINDING = re.compile(r'[0-9a-f]{32}')
_PIN = re.compile(r'[0-9a-f]{64}')


class UsageError(ValueError):
    """Fixed codes only. No raw fields, file paths or gateway diagnostics."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _name(value):
    if type(value) is not str or not 1 <= len(value) <= 254:
        raise UsageError('invalid_name')
    try:
        if gateway_stats.classify_target_host(value) != 'hostname':
            raise ValueError
        host = vpn_sensitive._name(value)
        if not vpn_policy._domain(host) or _SENSITIVE.search(host):
            raise ValueError
        return host
    except ValueError:
        raise UsageError('invalid_name') from None


def _selection(names):
    if type(names) is not list or not 1 <= len(names) <= route_policy.MAX_RULES:
        raise UsageError('invalid_selection')
    selected = sorted({_name(name) for name in names})
    if len(selected) != len(names):
        raise UsageError('invalid_selection')
    policy = route_policy.Policy(dict(schema=1, rules=[dict(match=name, action='allow') for name in selected]))
    vpn_policy._validate(policy.rules)
    return policy.document()


def _observations(rows, *, base=None, blocklist=None, exclude=(), group=None):
    if type(rows) is not list or len(rows) > MAX_ROWS:
        raise UsageError('invalid_input')
    skipped = dict(invalid=0, unsuccessful=0, excluded=0)
    counts = Counter()
    for row in rows:
        if type(row) is not dict or 'host' not in row:
            raise UsageError('missing_destinations')
        if row.get('transport') not in gateway_stats.CLIENT_PROTOCOLS:
            skipped['invalid'] += 1
            continue
        if row.get('outcome', 'ok') != 'ok' or row.get('ok', True) is not True:
            skipped['unsuccessful'] += 1
            continue
        try:
            host = _name(row['host'])
        except UsageError:
            skipped['invalid'] += 1
            continue
        if (any(host.endswith(name[1:]) if name.startswith('*.') else host == name for name in exclude)
                or base is not None and base._decide(host)['action'] != 'allow'
                or blocklist is not None and blocklist.blocks(host)
                or group is not None and route_policy.dry_run(
                    group, host, public_gateway=True)['action'] != 'allow'):
            skipped['excluded'] += 1
            continue
        counts[host] += 1
        if len(counts) > MAX_NAMES:
            raise UsageError('too_many_names')
    return counts, skipped


def action(app, payload):
    """Owner-only UI. One live snapshot per click or timer tick, without a background collector."""
    if type(payload) is not dict:
        raise UsageError('invalid_request')
    operation = payload.get('action')
    if operation == 'preview' and set(payload) == {'action', 'hosts'}:
        return {'policy': _selection(payload['hosts'])}
    if (operation != 'sample' or set(payload) != {'action', 'group_id', 'binding', 'confirm'}
            or payload['confirm'] is not True or type(payload['group_id']) is not str
            or not _GROUP.fullmatch(payload['group_id']) or type(payload['binding']) is not str
            or not _BINDING.fullmatch(payload['binding'])):
        raise UsageError('invalid_request')
    key, expected = payload['group_id'], payload['binding']
    try:
        manager = app.group_ports
        first = manager.get_listener_binding(key) if manager else None
        if first is None or first.route_binding != expected:
            raise UsageError('gateway_changed')
        # The existing private API reads relay metadata. Do not request app
        # discovery or retain connection handles, upstream fields or byte counts.
        snapshot = app.gateway_connections(dict(action='list', gateway='group', group_id=key))
        last = manager.get_listener_binding(key)
        if (manager is not app.group_ports or last is None or last.listener is not first.listener
                or last.route_binding != expected or snapshot.get('binding') != expected):
            raise UsageError('gateway_changed')
        counts, skipped = _observations(snapshot['connections'], base=first.listener.gateway.pool.route_policy)
    except UsageError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, OSError, RuntimeError):
        raise UsageError('gateway_unavailable') from None
    # One vote per name per sample. Long-lived connections can be seen again.
    return dict(hosts=sorted(counts), skipped=sum(skipped.values()))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError('invalid_arguments')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise UsageError('invalid_arguments')
        setattr(namespace, self.dest, values)


def _parser(command=None):
    prog = 'proxy-workbench allowlist-from-usage'
    parser = _Parser(prog=f'{prog} {command}' if command else prog, description=__doc__, allow_abbrev=False)
    if command:
        parser.add_argument('--data', required=True, action=_Once, metavar='DIR', help='private Workbench data folder')
        parser.add_argument('--group', required=True, action=_Once, metavar='ID', help='stopped group ID')
        if command == 'run':
            parser.description = ('Start one trusted HTTP proxy client with a temporary subset of the group policy. '
                                  'Append -- PROGRAM [ARG ...]. By default direct traffic is outside this policy.')
            parser.add_argument('--public-dns', action='store_true',
                                help='check DNS on the runner and pin public addresses for CONNECT and SOCKS5 only')
            parser.add_argument('--strict-linux', action='store_true',
                                help='isolate the command and descendants on private loopback or fail closed')
            parser.add_argument('--allow', action='append', required=True, metavar='NAME',
                                help='permit this exact name if the group allows it, repeatable')
            parser.add_argument('--max-bytes', required=True, type=int, action=_Once, help='relay budget in both directions')
            parser.add_argument('--timeout', required=True, type=int, action=_Once, help='child deadline in seconds (1–86400)')
            parser.add_argument('--max-connection-bytes', type=int, action=_Once, metavar='N',
                                help='combined relay bytes per connection (1 to --max-bytes)')
            parser.add_argument('--connection-timeout', type=int, action=_Once, metavar='SECONDS',
                                help='whole connection including handshake (1 to --timeout)')
            return parser
        if command in ('apply', 'rollback'):
            parser.add_argument('--confirm', action=_Once, metavar='PLAN_ID')
            parser.add_argument('--approve-policy', action=_Once, metavar='POLICY_ID')
        if command.startswith('rollback'):
            return parser
    parser.add_argument('--input', required=True, action=_Once, metavar='FILE', help='local JSON observations or - for stdin')
    parser.add_argument('--min-count', action=_Once, type=int, metavar='N', help='minimum observations per name, default 1')
    parser.add_argument('--exclude', action='append', default=[], metavar='NAME', help='exclude a name or *.suffix')
    parser.add_argument('--base', action=_Once, metavar='FILE', help='restrict candidates to an existing group policy')
    parser.add_argument('--blocklist', action=_Once, metavar='FILE', help='compiled local Workbench domain blocklist')
    parser.add_argument('--allow', action='append', default=[], metavar='NAME', help='select an observed exact name, repeatable')
    if command:
        return parser
    parser.add_argument('--output', action=_Once, metavar='FILE', help='create a new group policy after review')
    parser.add_argument('--confirm', action=_Once, metavar='PREVIEW_ID', help='approve the exact selection shown in preview')
    return parser


def _invalid_constant(_):
    raise ValueError


def _read(value):
    if value == '-':
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise UsageError('input_too_large')
        text = raw.decode('utf-8-sig')
    else:
        text = domain_blocklist._read_text(corporate_bundle.local_path(value), MAX_BYTES)
    payload = json.loads(text, object_pairs_hook=route_policy.unique_fields, parse_constant=_invalid_constant)
    if type(payload) is list:
        return payload
    if type(payload) is dict and 'connections' in payload:
        return payload['connections']
    raise UsageError('missing_destinations')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def _review(args, observations, *, group=None):
    minimum = args.min_count if args.min_count is not None else 1
    if not 1 <= minimum <= MAX_ROWS or len(args.exclude) > route_policy.MAX_RULES:
        raise UsageError('invalid_arguments')
    exclude = {('*.' + _name(name[2:])) if name.startswith('*.') else _name(name) for name in args.exclude}
    base = None
    if args.base is not None:
        text = domain_blocklist._read_text(corporate_bundle.local_path(args.base), route_policy.MAX_BYTES)
        base = route_policy.Policy(text)
    blocklist = None
    if args.blocklist is not None:
        raw = domain_blocklist.read_document(corporate_bundle.local_path(args.blocklist))
        blocklist = domain_blocklist.Blocklist.from_document(raw)
    counts, skipped = _observations(observations, base=base, exclude=exclude, blocklist=blocklist, group=group)
    skipped['below_minimum'] = sum(count for count in counts.values() if count < minimum)
    candidates = [dict(host=name, count=count) for name, count in sorted(counts.items(), key=lambda p: (-p[1], p[0]))
                  if count >= minimum]
    report = dict(state='preview', observed=len(observations), skipped=skipped, min_count=minimum,
                  default_action='block', candidates=candidates, selected=0)
    if group is not None:
        filters = dict(exclude=sorted(exclude), base=base.document() if base else None,
                       blocklist=blocklist.document() if blocklist is not None else None)
        report['filters_id'] = hashlib.sha256(_json(filters).encode('ascii')).hexdigest()
    if not args.allow:
        return report
    policy = _selection(args.allow)
    if any(counts[rule['match']] < minimum for rule in policy['rules']):
        raise UsageError('not_eligible')
    report.update(selected=len(policy['rules']), policy=policy)
    return report


def _run(args):
    if (args.output is None) != (args.confirm is None) or args.output == '-':
        raise UsageError('confirmation_required')
    report = _review(args, _read(args.input))
    if not args.allow:
        if args.output is not None:
            raise UsageError('selection_required')
        return report
    # Bind approval to the effective review only. Never hash raw headers,
    # destinations, file paths or private parts of ignored log records.
    preview_id = hashlib.sha256(b'pwb-usage-review-v1\0' + _json(report).encode('ascii')).hexdigest()
    if args.output is None:
        return dict(report, preview_id=preview_id)
    if not _PIN.fullmatch(args.confirm) or not hmac.compare_digest(preview_id, args.confirm):
        raise UsageError('stale_preview')
    corporate_bundle.publish_private_file(args.output, (_json(report['policy']) + '\n').encode('ascii'))
    return dict(state='saved', selected=report['selected'], default_action='block')


def _group_run(command, args):
    from . import group as allowlist_from_usage_group

    if not _GROUP.fullmatch(args.group):
        raise UsageError('invalid_group')
    # Never wait for a pipe while holding the GUI lock. Read local input and
    # filters along with the group when reconstructing the plan.
    stdin = _read('-') if getattr(args, 'input', None) == '-' else None

    def review_usage(policy):
        if command == 'run':
            return dict(selected=len(args.allow), policy=_selection(args.allow))
        return _review(args, stdin if args.input == '-' else _read(args.input), group=policy)

    try:
        return allowlist_from_usage_group.run(command, args, review_usage)
    except allowlist_from_usage_group.PlanError as exc:
        raise UsageError(exc.code) from None


def main(argv=None):
    try:
        argv = sys.argv[1:] if argv is None else argv
        if argv and argv[0] == 'run':
            boundary = argv.index('--') if '--' in argv else len(argv)
            args = _parser('run').parse_args(argv[1:boundary])
            args.program = argv[boundary + 1:]
            if (not args.program or not 1 <= args.max_bytes < 2**53 or not 1 <= args.timeout <= 86400
                    or args.max_connection_bytes is not None and not 1 <= args.max_connection_bytes <= args.max_bytes
                    or args.connection_timeout is not None and not 1 <= args.connection_timeout <= args.timeout):
                raise UsageError('invalid_arguments')
            return _group_run('run', args)
        if argv and argv[0] in ('plan', 'apply', 'rollback-plan', 'rollback'):
            report = _group_run(argv[0], _parser(argv[0]).parse_args(argv[1:]))
        else:
            report = _run(_parser().parse_args(argv))
    except UsageError as exc:
        code = exc.code
    except FileExistsError:
        code = 'output_exists'
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, NotImplementedError):
        code = 'invalid_input_or_output'
    else:
        print(_json(report))
        return 0
    print(_json(dict(error=code)), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
