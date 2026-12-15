"""Offline admission for one trusted application and explicitly checked personal exits."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import time

from . import proxytool as engine, route_policy
from .vpn_exits import Exit, Source, Trust, VpnError


MAX_CHECK_AGE = 180
_MAX_ANSWERS = 32
_ID = re.compile('[0-9a-f]{64}')
_APP = re.compile('[a-z][a-z0-9_-]{0,62}')
# In addition to Python's version-dependent global-address classification.
_SPECIAL = tuple(map(ipaddress.ip_network, (
    '192.0.0.0/24', '192.88.99.0/24', '2001::/23', '2002::/16', '3fff::/20',
    *(name for name in engine.SOURCE_METADATA_HOSTS if name[0].isdigit()),
)))
_V6_UNICAST = ipaddress.ip_network('2000::/3')


def _public(ip):
    return (not engine._is_blocked_source_ip(ip)
            and (ip.version == 4 or (ip in _V6_UNICAST and ip.scope_id is None))
            and not any(ip in net for net in _SPECIAL))


def _domain(name):
    return ('.' in name and not engine._is_blocked_source_hostname(name)
            and not name.endswith(('.arpa', '.onion', '.svc', '.corp', '.home')))


def _network(pattern):
    return pattern if isinstance(pattern, str) else ipaddress.ip_network(pattern)


def _covers(left, right):
    if isinstance(left, str):
        return isinstance(right, str) and (left == right or left.startswith('*.') and right.endswith(left[1:]))
    return not isinstance(right, str) and left.version == right.version and right.subnet_of(left)


def _validate(rules):
    seen = []
    for pattern, action in rules:
        item = _network(pattern)
        if action == 'allow':
            if isinstance(item, str):
                name = item.removeprefix('*.')
                if not _domain(name):
                    raise VpnError('unsafe_rule')
            elif (item.prefixlen < (24 if item.version == 4 else 64)
                  or not _public(item.network_address) or not _public(item.broadcast_address)
                  or any(net.version == item.version and item.overlaps(net) for net in _SPECIAL)):
                raise VpnError('unsafe_rule')
        # The only useful overlap in this mode is a narrow denial before
        # a broader permission. Never let a permission hide a later denial.
        for previous, operation in seen:
            if _covers(previous, item) or (_covers(item, previous) and (operation, action) != ('block', 'allow')):
                raise VpnError('ambiguous_rules')
        seen.append((item, action))


@dataclass(frozen=True, slots=True, repr=False)
class ExitCheck:
    """Trusted, in-process evidence for the selected access, revision and policy."""
    exit: Exit
    revision: int
    policy_id: str
    status: str
    checked_at: float
    expires_at: float


@dataclass(frozen=True, slots=True, repr=False)
class Resolution:
    """Complete, fresh answer set supplied by the application's trusted resolver."""
    host: str
    addresses: tuple[str, ...]
    checked_at: float
    expires_at: float


@dataclass(frozen=True, slots=True)
class Decision:
    action: str
    reason: str
    rule: int | None = None
    exit_id: str | None = None
    addresses: tuple[str, ...] = field(default=(), repr=False)

    def __bool__(self):
        return self.action == 'allow'

    def public(self):
        return dict(action=self.action, reason=self.reason, rule=self.rule, exit_id=self.exit_id)


def _fresh(start, end, now):
    return (all(type(v) in (float, int) and 0 < v < 10**12 and math.isfinite(v) for v in (start, end, now))
            and start <= now < min(end, start + MAX_CHECK_AGE))


@dataclass(frozen=True, slots=True, init=False, repr=False, eq=False)
class Policy:
    """No implicit application, exit, DNS query or fallback route."""
    id: str
    _app: str
    _ids: frozenset[str]
    _policy: route_policy.Policy

    def __init__(self, value):
        try:
            if type(value) is str:
                if len(value) > route_policy.MAX_BYTES or len(value.encode('utf-8')) > route_policy.MAX_BYTES:
                    raise ValueError
                value = json.loads(value, object_pairs_hook=route_policy.unique_fields)
            if (type(value) is not dict or set(value) != {'schema', 'app', 'exit_ids', 'rules'}
                    or type(value['app']) is not str or not _APP.fullmatch(value['app'])):
                raise ValueError
            ids = value['exit_ids']
            if (type(ids) is not list or not 1 <= len(ids) <= 1000
                    or any(type(i) is not str or not _ID.fullmatch(i) for i in ids)
                    or len(ids) != len(set(ids))):
                raise ValueError
            policy = route_policy.Policy(dict(schema=value['schema'], rules=value['rules']))
            canonical = json.dumps(dict(policy.document(), app=value['app'], exit_ids=sorted(ids)),
                                   sort_keys=True, separators=(',', ':')).encode()
            if len(canonical) > route_policy.MAX_BYTES:
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            raise VpnError('invalid_policy') from None
        _validate(policy.rules)
        object.__setattr__(self, '_app', value['app'])
        object.__setattr__(self, '_ids', frozenset(ids))
        object.__setattr__(self, '_policy', policy)
        object.__setattr__(self, 'id', hashlib.sha256(b'pwb-vpn-policy-v1\0' + canonical).hexdigest())

    def summary(self):
        return dict(valid=True, rule_count=len(self._policy.rules), exit_count=len(self._ids))

    def _context(self, app, exit_id):
        if type(app) is not str or app != self._app:
            return 'wrong_application'
        if type(exit_id) is not str or exit_id not in self._ids:
            return 'exit_not_listed'
        return None

    def _verified(self, app, exit, revision, check, now):
        if type(exit) is not Exit or exit.source is not Source.OWNER_APPROVED or exit.trust is not Trust.OWN:
            return 'unapproved_exit'
        error = self._context(app, exit.id)
        if error:
            return error
        if (type(check) is not ExitCheck or check.exit is not exit or type(check.policy_id) is not str
                or check.policy_id != self.id or type(check.status) is not str or check.status != 'passed'
                or type(revision) is not int or revision < 1 or type(check.revision) is not int
                or check.revision != revision):
            return 'unverified_exit'
        if not _fresh(check.checked_at, check.expires_at, now):
            return 'stale_check'
        # No independent resolution of a proxy hostname is available here.
        try:
            server = ipaddress.IPv4Address(exit.entry.endpoint.host)
        except ValueError:
            return 'unsupported_exit'
        if not _public(server):
            return 'unsupported_exit'
        return None

    def _destination(self, target, resolution, now):
        if type(target) is not str or len(target) > 4096 or not target.isascii() or not target.isprintable():
            return Decision('block', 'invalid_target')
        try:
            result = route_policy.dry_run(self._policy, target)
        except ValueError:
            return Decision('block', 'invalid_target')
        rule, host = result['rule'], result['host']
        if result['action'] != 'allow':
            return Decision('block', 'blocked_rule' if rule else 'default_block', rule)
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            if not _domain(host):
                return Decision('block', 'unsafe_target', rule)
            if (type(resolution) is not Resolution or type(resolution.host) is not str or resolution.host != host
                    or not _fresh(resolution.checked_at, resolution.expires_at, now)
                    or type(resolution.addresses) is not tuple or not 1 <= len(resolution.addresses) <= _MAX_ANSWERS):
                return Decision('block', 'resolution_required', rule)
            answers = resolution.addresses
        else:
            if resolution is not None:
                return Decision('block', 'unexpected_resolution', rule)
            answers = (str(ip),)
        pins = set()
        for address in answers:
            try:
                if type(address) is not str or len(address) > 45 or '%' in address:
                    raise ValueError
                ip = ipaddress.ip_address(address)
            except ValueError:
                return Decision('block', 'invalid_answer', rule)
            if not _public(ip):
                return Decision('block', 'unsafe_address', rule)
            denied = route_policy.dry_run(self._policy, str(ip))
            if denied['rule'] and denied['action'] == 'block':
                return Decision('block', 'blocked_address', denied['rule'])
            pins.add(str(ip))
        return Decision('allow', 'matched', rule, addresses=tuple(sorted(pins)))

    def decide(self, target, *, app, exit, revision, check=None, resolution=None, transport='tcp', now=None):
        """For a trusted caller. Pin one of the returned addresses for this connection only."""
        now = time.time() if now is None else now
        if type(transport) is not str or transport != 'tcp':
            return Decision('block', 'unsupported_transport')
        error = self._verified(app, exit, revision, check, now)
        if error:
            return Decision('block', error)
        decision = self._destination(target, resolution, now)
        if decision.action == 'block':
            return decision
        if exit.entry.endpoint.host in decision.addresses:
            return Decision('block', 'exit_loop', decision.rule)
        if exit.ipv6 is not True and any(':' in pin for pin in decision.addresses):
            return Decision('block', 'ipv6_unconfirmed', decision.rule)
        return Decision('allow', 'matched', decision.rule, exit.id, decision.addresses)

    def preview(self, target, *, app, exit_id, resolution=None, now=None):
        """An ID and synthetic answers can explain a match but cannot authorize a request."""
        error = self._context(app, exit_id)
        if error:
            return Decision('block', error)
        result = self._destination(target, resolution, time.time() if now is None else now)
        return result if result.action == 'block' else Decision('block', 'verification_required', result.rule)

    def mihomo_rules(self, *, app, exit, revision, check=None, now=None):
        """Offline fixture only. IPv4 literals on both sides, no remote rule sets or groups."""
        error = self._verified(app, exit, revision, check, time.time() if now is None else now)
        if error:
            raise VpnError(error)
        server = ipaddress.IPv4Address(exit.entry.endpoint.host)
        lines = ['NETWORK,UDP,REJECT']
        for pattern, action in self._policy.rules:
            net = _network(pattern)
            if isinstance(net, str) or net.version != 4:
                raise VpnError('unsupported_rules')
            if action == 'allow' and server in net:
                raise VpnError('exit_loop')
            destination = 'exit-' + exit.id if action == 'allow' else 'REJECT'
            lines.append(f'IP-CIDR,{net},{destination},no-resolve')
        return (*lines, 'MATCH,REJECT')


def _read(path):
    if str(path) == '-':
        raw = sys.stdin.buffer.read(route_policy.MAX_BYTES + 1)
    else:
        if str(path).startswith(('//', '\\\\')) or not stat.S_ISREG(path.lstat().st_mode):
            raise VpnError('invalid_file')
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise VpnError('invalid_file')
            raw = stream.read(route_policy.MAX_BYTES + 1)
    if len(raw) > route_policy.MAX_BYTES:
        raise VpnError('invalid_policy')
    return Policy(raw.decode('utf-8'))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.vpn_policy', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    validate = commands.add_parser('validate', allow_abbrev=False)
    validate.add_argument('file', type=Path, help='Local JSON file or - for stdin')
    preview = commands.add_parser('dry-run', allow_abbrev=False)
    preview.add_argument('target', help='Host or IP, never include credentials')
    preview.add_argument('--file', type=Path, required=True, help='Local JSON file or - for stdin')
    preview.add_argument('--app', required=True)
    preview.add_argument('--exit-id', required=True)
    preview.add_argument('--answer', action='append', help='Synthetic DNS answer, repeat for every address')
    try:
        args = parser.parse_args(argv)
        policy = _read(args.file)
        if args.command == 'validate':
            result = policy.summary()
        else:
            answer = None
            if args.answer:
                host = route_policy.dry_run(policy._policy, args.target)['host']
                answer = Resolution(host, tuple(args.answer), 1, 2)
            result = policy.preview(args.target, app=args.app, exit_id=args.exit_id,
                                    resolution=answer, now=1).public()
            result['destination'] = 'allow' if result['reason'] == 'verification_required' else 'block'
            result['simulation'] = True
    except (OSError, ValueError) as exc:
        error = 'file_error' if isinstance(exc, OSError) else 'invalid_input'
        if isinstance(exc, VpnError):
            error = exc.code
        print(json.dumps(dict(error=error)), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
