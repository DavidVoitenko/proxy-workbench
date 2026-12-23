"""Offline admission for one trusted application and explicitly checked personal exits."""
from __future__ import annotations

import argparse
from collections.abc import Mapping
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
from urllib.parse import urlsplit

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.proxies.checks import engine
from proxy_workbench.base import route_policy
from . import core as vpn_core, sensitive as vpn_sensitive, trust as vpn_trust
from .exits import Exit, Source, Trust, VpnError


MAX_CHECK_AGE = 180
_MAX_ANSWERS = 32
_ID = re.compile('[0-9a-f]{64}')
_PROFILE = re.compile('[0-9a-f]{24}')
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
    profile_id: str | None = field(default=None, kw_only=True)
    transport: str = field(default='tcp', kw_only=True)


@dataclass(frozen=True, slots=True, repr=False)
class Resolution:
    """Complete, fresh answer set supplied by the application's trusted resolver."""
    host: str
    addresses: tuple[str, ...]
    checked_at: float
    expires_at: float
    check: ExitCheck | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class Decision:
    action: str
    reason: str
    rule: int | None = None
    exit_id: str | None = None
    addresses: tuple[str, ...] = field(default=(), repr=False)
    expires_at: float | None = field(default=None, repr=False, kw_only=True)

    def __bool__(self):
        return self.action == 'allow'

    def public(self):
        return dict(action=self.action, reason=self.reason, rule=self.rule, exit_id=self.exit_id)


def _expiry(evidence):
    return min(evidence.expires_at, evidence.checked_at + MAX_CHECK_AGE)


def _fresh(evidence, now):
    return (all(type(v) in (float, int) and 0 < v < 10**12 and math.isfinite(v)
                for v in (evidence.checked_at, evidence.expires_at, now))
            and evidence.checked_at <= now < _expiry(evidence))


@dataclass(frozen=True, slots=True, init=False, repr=False, eq=False)
class Policy:
    """No implicit application, exit, DNS query or fallback route."""
    id: str
    _app: str
    _ids: frozenset[str]
    _policy: route_policy.Policy
    _rules: tuple
    _blocklist: domain_blocklist.Blocklist | None
    _local_sensitive: Mapping[str, str]
    _name_required: bool

    def __init__(self, value, *, blocklist=None):
        try:
            if type(value) is str:
                if len(value) > route_policy.MAX_BYTES or len(value.encode('utf-8')) > route_policy.MAX_BYTES:
                    raise ValueError
                value = json.loads(value, object_pairs_hook=route_policy.unique_fields)
            if (type(value) is not dict or set(value) - {'sensitive_domains'} != {'schema', 'app', 'exit_ids', 'rules'}
                    or type(value['app']) is not str or not _APP.fullmatch(value['app'])):
                raise ValueError
            ids = value['exit_ids']
            if (type(ids) is not list or not 1 <= len(ids) <= 1000
                    or any(type(i) is not str or not _ID.fullmatch(i) for i in ids)
                    or len(ids) != len(set(ids))):
                raise ValueError
            policy = route_policy.Policy(dict(schema=value['schema'], rules=value['rules']))
            document = dict(policy.document(), app=value['app'], exit_ids=sorted(ids))
            local = {}
            if 'sensitive_domains' in value:
                local, sensitive = vpn_sensitive.parse(value['sensitive_domains'])
                if not all(_domain(name) for name in sensitive):
                    raise ValueError
                document['sensitive_domains'] = local
            canonical = json.dumps(document, sort_keys=True, separators=(',', ':')).encode()
            if len(canonical) > route_policy.MAX_BYTES:
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            raise VpnError('invalid_policy') from None
        _validate(policy.rules)
        digest = hashlib.sha256(b'pwb-vpn-policy-v1\0' + canonical)
        # A check from before a catalog update must never authorize the new scope.
        digest.update(b'\0sensitive-v1\0')
        digest.update(json.dumps(dict(vpn_sensitive.BUILTIN), sort_keys=True, separators=(',', ':')).encode('ascii'))
        if blocklist is not None:
            try:
                blocklist = domain_blocklist.Blocklist.from_document(blocklist)
            except domain_blocklist.BlocklistError as exc:
                raise VpnError(exc.code) from None
            # Bind both the denials and the owner's exceptions to ExitCheck.
            digest.update(b'\0blocklist-v1\0')
            digest.update(json.dumps(blocklist.document(), separators=(',', ':')).encode('ascii'))
        # Do not let a parallel CIDR permission sidestep a protected allow rule.
        name_required = bool(local) or any(
            action == 'allow' and vpn_sensitive.covers_builtin(pattern) for pattern, action in policy.rules)
        object.__setattr__(self, '_local_sensitive', vpn_sensitive.index(local))
        object.__setattr__(self, '_name_required', name_required)
        object.__setattr__(self, '_blocklist', blocklist)
        object.__setattr__(self, '_app', value['app'])
        object.__setattr__(self, '_ids', frozenset(ids))
        object.__setattr__(self, '_policy', policy)
        object.__setattr__(self, '_rules', policy.rules)
        object.__setattr__(self, 'id', digest.hexdigest())

    def summary(self):
        result = dict(valid=True, rule_count=len(self._policy.rules), exit_count=len(self._ids))
        if self._blocklist is not None:
            result['blocklist_count'] = len(self._blocklist)
        if self._local_sensitive:
            result['sensitive_count'] = len(self._local_sensitive)
        return result

    def _context(self, app, exit_id):
        if type(app) is not str or app != self._app:
            return 'wrong_application'
        if type(exit_id) is not str or exit_id not in self._ids:
            return 'exit_not_listed'
        return None

    def _verified(self, app, exit, revision, check, now, profile_id, transport='tcp'):
        trust = exit.trust if type(exit) is Exit else None
        udp = (type(exit) is Exit and exit.udp is True and exit.entry.endpoint.scheme in ('socks5', 'socks5h')
               and type(check) is ExitCheck and check.profile_id is not None)
        reasons = vpn_trust.restrictions(trust, transport, udp=udp)
        if reasons:
            return reasons[0]
        if type(exit) is not Exit or exit.source is not Source.OWNER_APPROVED:
            return 'unapproved_exit'
        error = self._context(app, exit.id)
        if error:
            return error
        if (type(check) is not ExitCheck or check.exit is not exit or type(check.policy_id) is not str
                or check.policy_id != self.id or type(check.status) is not str or check.status != 'passed'
                or type(revision) is not int or revision < 1 or type(check.revision) is not int
                or check.revision != revision or type(check.transport) is not str or check.transport != transport):
            return 'unverified_exit'
        # The nested group-port policy has a mutable rules attribute. A check
        # for the original document must never authorize a replacement.
        if self._policy.rules is not self._rules:
            return 'policy_changed'
        if profile_id is not None or check.profile_id is not None:
            if (type(profile_id) is not str or not _PROFILE.fullmatch(profile_id)
                    or type(check.profile_id) is not str or check.profile_id != profile_id):
                return 'profile_mismatch'
        if not _fresh(check, now):
            return 'stale_check'
        # No independent resolution of a proxy hostname is available here.
        try:
            server = ipaddress.IPv4Address(exit.entry.endpoint.host)
        except ValueError:
            return 'unsupported_exit'
        if not _public(server):
            return 'unsupported_exit'
        return None

    def _destination(self, target, resolution, now, check=None):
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
            # The base parser accepts ASCII DNS labels. Apply the same IDNA
            # round-trip check to every target label as to the protected list,
            # including prefixes admitted by a broad wildcard.
            try:
                vpn_sensitive._name(host)
            except ValueError:
                return Decision('block', 'invalid_target', rule)
            if self._blocklist is not None:
                # A list can only narrow the base policy. Exceptions continue
                # through all ordinary name, address and exit checks.
                try:
                    if self._blocklist.match(host)['blocked']:
                        return Decision('block', 'domain_blocked', rule)
                except domain_blocklist.BlocklistError:
                    return Decision('block', 'invalid_target', rule)
            # _verified already requires an owner-approved exit. Protected
            # destinations additionally disallow profile-free local checks.
            if ((vpn_sensitive.matches(host) or vpn_sensitive.matches(host, self._local_sensitive))
                    and (check is None or check.profile_id is None)):
                return Decision('block', 'sensitive_profile_required', rule)
            if (type(resolution) is not Resolution or type(resolution.host) is not str or resolution.host != host
                    or not _fresh(resolution, now)
                    or type(resolution.addresses) is not tuple or not 1 <= len(resolution.addresses) <= _MAX_ANSWERS):
                return Decision('block', 'resolution_required', rule)
            if resolution.check is not None or (check is not None and check.profile_id is not None):
                if check is None or resolution.check is not check or resolution.checked_at < check.checked_at:
                    return Decision('block', 'resolution_mismatch', rule)
            answers = resolution.addresses
        else:
            if self._name_required:
                return Decision('block', 'sensitive_name_required', rule)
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

    def decide(self, target, *, app, exit, revision, check=None, resolution=None, transport='tcp', now=None,
               profile_id=None):
        """For a trusted caller. Pin one of the returned addresses for this connection only."""
        now = time.time() if now is None else now
        error = self._verified(app, exit, revision, check, now, profile_id, transport)
        if error:
            return Decision('block', error)
        decision = self._destination(target, resolution, now, check)
        if decision.action == 'block':
            return decision
        if exit.entry.endpoint.host in decision.addresses:
            return Decision('block', 'exit_loop', decision.rule)
        if exit.ipv6 is not True and any(':' in pin for pin in decision.addresses):
            return Decision('block', 'ipv6_unconfirmed', decision.rule)
        expires_at = _expiry(check)
        if resolution is not None:
            expires_at = min(expires_at, _expiry(resolution))
        return Decision('allow', 'matched', decision.rule, exit.id, decision.addresses, expires_at=expires_at)

    def preview(self, target, *, app, exit_id, resolution=None, now=None):
        """An ID and synthetic answers can explain a match but cannot authorize a request."""
        error = self._context(app, exit_id)
        if error:
            return Decision('block', error)
        result = self._destination(target, resolution, time.time() if now is None else now)
        return result if result.action == 'block' else Decision('block', 'verification_required', result.rule)

    def explain(self, target, *, transport='tcp', app=None):
        """Local, destination-only explanation. Never include these categories in events."""
        if type(transport) is not str or transport not in ('tcp', 'udp', 'quic'):
            raise VpnError('invalid_arguments')
        decision = self._destination(target, None, time.time())
        if decision:
            decision = Decision('block', 'verification_required', decision.rule)
        report = dict(decision.public(), simulation=True, required_exit='owner_approved',
                      transport=transport, sensitive=None, builtin_categories=[], local_categories=[])
        host = None if decision.reason == 'invalid_target' else route_policy._target(target)
        if isinstance(host, str):
            builtin = vpn_sensitive.categories(host, vpn_sensitive.BUILTIN)
            local = vpn_sensitive.categories(host, self._local_sensitive)
            report.update(sensitive=bool(builtin or local), builtin_categories=builtin,
                          local_categories=local)
        reason = decision.reason
        if reason != 'invalid_target' and app is not None and (type(app) is not str or app != self._app):
            reason = 'wrong_application'
        report['classes'] = vpn_trust.explain_classes(
            target, transport=transport, sensitive=report['sensitive'], reason=reason)
        report['reason'] = report['classes'][Trust.OWN.value]['reasons'][0]
        report['when_unavailable'] = vpn_trust.when_unavailable()
        # A static profile cannot enforce an address denial on a remote DNS
        # answer, bind a sensitive name to a live check, or test a URL path.
        problem = report['reason']
        if problem == 'resolution_required':
            url = urlsplit(target)
            if (url.scheme != 'https' or url.port not in (443, None) or len(target) > 2048
                    or any(action == 'block' and not isinstance(pattern, str) for pattern, action in self._rules)):
                problem = 'profile_scope'
            else:
                problem = None
        elif problem in ('sensitive_profile_required', 'verification_required'):
            problem = 'profile_scope'
        report['profile_restriction'] = problem
        return report

    def mihomo_rules(self, *, app, exit, revision, check=None, now=None, profile_id=None):
        """Offline fixture only. IPv4 literals on both sides, no remote rule sets or groups."""
        error = self._verified(app, exit, revision, check, time.time() if now is None else now, profile_id)
        if error:
            raise VpnError(error)
        if self._blocklist is not None or self._name_required:
            raise VpnError('unsupported_rules')
        server = ipaddress.IPv4Address(exit.entry.endpoint.host)
        lines = ['NETWORK,UDP,REJECT']
        for pattern, action in self._rules:
            net = _network(pattern)
            if isinstance(net, str) or net.version != 4:
                raise VpnError('unsupported_rules')
            if action == 'allow' and server in net:
                raise VpnError('exit_loop')
            destination = 'exit-' + exit.id if action == 'allow' else 'REJECT'
            lines.append(f'IP-CIDR,{net},{destination},no-resolve')
        return (*lines, 'MATCH,REJECT')


@dataclass(frozen=True, slots=True, repr=False)
class LabConfig:
    """Private, expiring bytes for an isolated configuration test only."""
    _config: vpn_core.PrivateConfig
    _created: float
    _started: float
    expires_at: float

    def _ensure_current(self):
        elapsed = time.monotonic() - self._started
        if not (self._created <= time.time() < self.expires_at and 0 <= elapsed < self.expires_at - self._created):
            raise VpnError('stale_check')

    def to_bytes(self):
        """Contains plaintext credentials. Never serve, persist or log these bytes."""
        self._ensure_current()
        return self._config.to_bytes()


def render_lab_config(policy: Policy, bindings: vpn_core.Bindings, *, app, exit, revision,
                      check: ExitCheck, profile_id: str) -> LabConfig:
    """Compile exactly one checked exit. No file paths, supplied rules, clock or user config."""
    if type(policy) is not Policy:
        raise VpnError('invalid_policy')
    if type(bindings) is not vpn_core.Bindings:
        raise VpnError('invalid_ports')
    if type(profile_id) is not str or not _PROFILE.fullmatch(profile_id):
        raise VpnError('profile_mismatch')
    started = time.monotonic()
    created = time.time()
    rules = policy.mihomo_rules(app=app, exit=exit, revision=revision, check=check,
                                profile_id=profile_id, now=created)
    # Take only the reviewed fields from a freshly rendered singleton. In
    # particular never forward the controller, selectors or default MATCH.
    base = vpn_core.render_config([exit], bindings)
    try:
        data = json.loads(base.to_bytes(), object_pairs_hook=route_policy.unique_fields)
        proxy, = data['proxies']
        if (data['proxies'] != vpn_core._proxies([exit]) or proxy['name'] != 'exit-' + exit.id
                or proxy['type'] not in ('http', 'socks5') or proxy.get('udp', False) is not False
                or proxy.get('skip-cert-verify', False) is not False or 'dialer-proxy' in proxy
                or data['mode'] != 'rule' or data['allow-lan'] is not False or data['bind-address'] != '127.0.0.1'
                or data['mixed-port'] != bindings.mixed_port or data['ipv6'] is not False
                or data['authentication'] != ['workbench:' + bindings.password]
                or data['tun'] != {'enable': False} or data['dns'] != {'enable': False}
                or data['geo-auto-update'] is not False or data['log-level'] != 'silent'
                or data['profile'] != {'store-selected': False}):
            raise ValueError
        safe_fields = ('mode', 'allow-lan', 'bind-address', 'mixed-port', 'authentication', 'log-level',
                       'ipv6', 'tun', 'dns', 'geo-auto-update', 'profile', 'proxies')
        document = {key: data[key] for key in safe_fields}
        document['rules'] = rules
        config = LabConfig(vpn_core._encode(document), created, started, _expiry(check))
    except (ValueError, KeyError, TypeError):
        raise VpnError('incompatible_config') from None
    config._ensure_current()
    return config


def _read(path, *, blocklist=None):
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
    return Policy(raw.decode('utf-8'), blocklist=blocklist)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


def _parser():
    from .linux.guard import SYSTEMD_ARCHES
    parser = _Parser(prog='python -m proxy_workbench.vpn_policy', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    linux = commands.add_parser('linux-status', allow_abbrev=False,
                                help='Read Linux units, interface and route status without sending network traffic')
    linux.add_argument('--arch', choices=SYSTEMD_ARCHES,
                       help='Require the installed Linux service binary to match this build and host')
    linux.add_argument('--home', action='store_true',
                       help='Require the active dedicated home forwarding service')
    linux.add_argument('--verify-firewall', action='store_true',
                       help='Require the matching fresh administrator snapshot')
    linux.add_argument('--wait-recovered', metavar='SECONDS',
                       help='Wait 3 to 120 seconds for a new supervised recovery and firewall verification')
    windows = commands.add_parser('windows-status', allow_abbrev=False,
                                  help='Read the Windows adapter and selected routes without sending test traffic')
    windows.add_argument('--split-stdin', action='store_true',
                         help='Read up to 256 approved IPv4 service addresses from stdin')
    windows.add_argument('--profile', type=Path, help='Compare the private default-route export with local routes')
    windows.add_argument('--confirm-owner', action='store_true', help='Confirm the profile is your own')
    windows.add_argument('--confirm-ipv6', action='store_true', help='Require the reviewed IPv6 TCP profile')
    status = commands.add_parser('macos-status', allow_abbrev=False,
                                 help='Read the local tunnel or prepare an administrator command')
    installed = status.add_subparsers(dest='scope').add_parser('installed', allow_abbrev=False)
    controls = installed.add_subparsers(dest='operation', required=True)
    for operation in ('approve-install', 'status', 'start', 'stop', 'pf-arm', 'pf-status', 'pf-release'):
        action = controls.add_parser(operation, allow_abbrev=False)
        if operation not in ('pf-status', 'pf-release'):
            action.add_argument('--profile', required=True)
            action.add_argument('--confirm-ipv6', action='store_true')
        action.add_argument('--team-id', required=True)
        if operation == 'pf-arm':
            action.add_argument('--accept-disconnect', action='store_true', required=True)
        elif operation == 'pf-release':
            action.add_argument('--accept-direct', action='store_true', required=True)
    service = commands.add_parser('windows-service', allow_abbrev=False,
                                  help='Prepare the approval digest for the administrator-installed Windows tunnel')
    service.add_argument('--profile', type=Path, required=True, help='Exact private Windows default-route export')
    service.add_argument('--output', type=Path, required=True, help='New approval directory')
    service.add_argument('--arch', choices=('amd64', 'arm64', 'amd64-compatible'), required=True,
                         help='Choose amd64-compatible for baseline x64, arm64 for Windows on ARM')
    service.add_argument('--confirm-owner', action='store_true', required=True)
    service.add_argument('--confirm-ipv6', action='store_true', help='Require the reviewed IPv6 TCP profile')
    service.add_argument('--confirm', help='Write the approved profile and core receipt without credentials')
    mac = commands.add_parser('macos-service', allow_abbrev=False,
                              help='Check a macOS profile and prepare launchd files. Never installs or starts')
    mac.add_argument('--profile', type=Path, required=True, help='Exact macos-personal-default-tun.yaml')
    mac.add_argument('--data', type=Path, required=True, help='Workbench folder containing the verified Mac core')
    mac.add_argument('--output', type=Path, required=True, help='New folder under a private directory')
    mac.add_argument('--confirm-owner', action='store_true', required=True, help='I control this profile and exit')
    mac.add_argument('--confirm-ipv6', action='store_true',
                     help='Require the macOS TCP/IPv6 export via the approved HTTPS proxy. No direct IPv6')
    mac.add_argument('--confirm', help='Write only the reviewed plist and checksum without credentials')
    guard = commands.add_parser('linux-guard', allow_abbrev=False,
                                help='Review or save a Linux firewall pair for a personal default TUN profile')
    guard.add_argument('--profile', type=Path, required=True, help='Exact private personal-default-tun.yaml')
    guard.add_argument('--output', type=Path, required=True, help='New folder under a private directory')
    guard.add_argument('--core-uid', type=int, required=True, help='Dedicated non-root Linux service UID')
    guard.add_argument('--confirm-owner', action='store_true', required=True,
                       help='I control this profile and exit. Installing these rules affects every local user')
    guard.add_argument('--confirm-ipv6', action='store_true',
                       help='Require the Linux IPv6 TCP profile reviewed with this HTTPS exit. No direct IPv6')
    guard.add_argument('--systemd', '--arch', choices=SYSTEMD_ARCHES, action='append',
                       help='Also prepare systemd units for a dedicated Linux UID and GID with the same number')
    guard.add_argument('--always-on', action='store_true',
                       help='Prepare the guard for startup before network setup. Requires --systemd and '
                            '--confirm-network-loss. The tunnel still starts manually')
    guard.add_argument('--confirm-network-loss', action='store_true',
                       help='I have local console access and accept losing network access for all users on every boot')
    guard.add_argument('--resume-on-network-change', action='store_true',
                       help='Prepare recovery of the running Linux TUN after an uplink change. '
                            'Requires --systemd and --confirm-resume. Home sharing also requires --confirm-home-resume')
    guard.add_argument('--pause-on-portal', action='store_true',
                       help='Require full cached NetworkManager connectivity for host recovery. '
                            'Requires --resume-on-network-change. Keeps the firewall closed')
    guard.add_argument('--confirm-resume', action='store_true',
                       help='I allow this running tunnel to reconnect on another uplink with the same active guard')
    guard.add_argument('--confirm-home-resume', action='store_true',
                       help='Authorize recovery for active home sharing on the same uplink only')
    guard.add_argument('--home-link', help='Dedicated LAN interface (Ethernet only)')
    guard.add_argument('--home-address', help='Static LAN gateway IPv4/prefix, /24 to /30')
    guard.add_argument('--home-client', action='append', metavar='IP@MAC',
                       help='One authorized device by private IPv4 and lower-case MAC, repeat up to 16 times')
    guard.add_argument('--confirm-home', action='store_true',
                       help='I control this dedicated LAN. Block all other forwarding. Requires --always-on')
    guard.add_argument('--confirm', help='Write only the reviewed files. Does not change network settings')
    validate = commands.add_parser('validate', allow_abbrev=False)
    validate.add_argument('file', type=Path, help='Local JSON file or - for stdin')
    explain = commands.add_parser('explain', allow_abbrev=False,
                                  help='Show the destination rule, sensitive categories and trust restrictions')
    explain.add_argument('target', help='Host, IP or HTTP(S) URL without credentials or query')
    explain.add_argument('--transport', choices=('tcp', 'udp', 'quic'), action='append',
                         help='Traffic to explain (default TCP). Never opens a connection.')
    explain.add_argument('--file', type=Path, required=True, help='Local JSON file or - for stdin')
    explain.add_argument('--app', action='append', help='Compare the application ID with the policy')
    explain.add_argument('--profile', action='append', type=Path,
                         help='Test one restricted personal profile, including loss of its exit. Requires --app')
    admission = commands.add_parser('admission', allow_abbrev=False,
                                    help='Compare offline canary captures for a batch of exits. Never grants a route')
    admission.add_argument('target', help='Host, IP or HTTP(S) URL without credentials or query')
    admission.add_argument('--transport', choices=('tcp', 'udp', 'quic'), action='append')
    admission.add_argument('--file', type=Path, required=True, action='append', help='Local policy or - for stdin')
    admission.add_argument('--app', required=True, action='append')
    admission.add_argument('--reference', type=Path, required=True, action='append',
                           help='Independent canary captures and local screening snapshot')
    admission.add_argument('--reference-sha256', action='append',
                           help='Require the independently approved SHA-256 of the exact reference file')
    admission.add_argument('--measurements', type=Path, required=True, action='append',
                           help='Saved observations on one network')
    admission.add_argument('--history', type=Path, action='append',
                           help='Earlier, disjoint observations for the same exits and network (up to 8 files)')
    reviews = admission.add_mutually_exclusive_group()
    reviews.add_argument('--save-review', type=Path, action='append', metavar='FILE',
                         help='Save the whole batch decision in a new private file. Requires --reference-sha256')
    reviews.add_argument('--check-review', type=Path, action='append', metavar='FILE',
                         help='Reproduce a decision from the original files and check it again now. Requires --reference-sha256')
    preview = commands.add_parser('dry-run', allow_abbrev=False)
    preview.add_argument('target', help='Host or IP, never include credentials')
    preview.add_argument('--file', type=Path, required=True, help='Local JSON file or - for stdin')
    preview.add_argument('--app', required=True)
    preview.add_argument('--exit-id', required=True)
    preview.add_argument('--answer', action='append', help='Synthetic DNS answer, repeat for every address')
    for command in (validate, explain, admission, preview):
        command.add_argument('--blocklist', type=Path, action='append', help='One compiled local domain list')
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['windows-status']:
        from .windows import status as vpn_windows_status
        return vpn_windows_status.main(argv[1:])
    if argv[:1] == ['macos-status']:
        from .macos import status as vpn_macos_status
        return vpn_macos_status.main(argv[1:])
    if argv[:1] == ['linux-status']:
        from .linux import status as vpn_linux_status
        return vpn_linux_status.main(argv[1:])
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        if args.command == 'windows-service':
            from .windows import service as vpn_windows_service
            print(json.dumps(vpn_windows_service.prepare(args.profile, args.output, args.arch,
                             confirm_owner=args.confirm_owner, confirm=args.confirm, confirm_ipv6=args.confirm_ipv6)))
            return 0
        if args.command == 'macos-service':
            from .macos import service as vpn_macos_service
            plan = vpn_macos_service.plan(args.profile, args.output, args.data,
                                           confirm_owner=args.confirm_owner, confirm=args.confirm,
                                           confirm_ipv6=args.confirm_ipv6)
            print(json.dumps(plan))
            return 0
        if args.command == 'linux-guard':
            from .linux import guard as vpn_linux_guard
            if args.systemd and len(args.systemd) != 1:
                raise VpnError('invalid_arguments')
            plan = vpn_linux_guard.plan(args.profile, args.output, args.core_uid,
                                        confirm_owner=args.confirm_owner, confirm=args.confirm,
                                        systemd=args.systemd[0] if args.systemd else None,
                                        always_on=args.always_on, confirm_network_loss=args.confirm_network_loss,
                                        home_link=args.home_link, home_address=args.home_address,
                                        home_clients=args.home_client, confirm_home=args.confirm_home,
                                        confirm_ipv6=args.confirm_ipv6,
                                        resume_on_network_change=args.resume_on_network_change,
                                        pause_on_portal=args.pause_on_portal,
                                        confirm_resume=args.confirm_resume, confirm_home_resume=args.confirm_home_resume)
            print(json.dumps(plan))
            return 0
        if args.blocklist and len(args.blocklist) != 1:
            raise VpnError('invalid_arguments')
        if args.command == 'admission':
            if any(len(values) != 1 for values in (args.file, args.app, args.reference, args.measurements,
                                                    args.transport or ['tcp'], args.reference_sha256 or [None])):
                raise VpnError('invalid_arguments')
            args.file = args.file[0]
            if args.save_review or args.check_review:
                from . import policy_review as vpn_policy_review
                print(json.dumps(vpn_policy_review.run_cli(args)))
                return 0
        blocklist = domain_blocklist.read_document(args.blocklist[0]) if args.blocklist else None
        policy = _read(args.file, blocklist=blocklist)
        if args.command == 'validate':
            result = policy.summary()
        elif args.command == 'admission':
            from . import admission as vpn_admission
            result = vpn_admission.report(policy, args.target, app=args.app[0],
                                          transport=args.transport[0] if args.transport else 'tcp',
                                          reference=args.reference[0], measurements=args.measurements[0],
                                          history=args.history or (),
                                          reference_sha256=args.reference_sha256[0] if args.reference_sha256 else None)
        elif args.command == 'explain':
            if ((args.transport and len(args.transport) != 1)
                    or (args.app and (len(args.app) != 1 or not _APP.fullmatch(args.app[0])))
                    or (args.profile and (not args.app or len(args.profile) != 1))):
                raise VpnError('invalid_arguments')
            result = policy.explain(args.target, transport=args.transport[0] if args.transport else 'tcp',
                                    app=args.app[0] if args.app else None)
            if args.profile:
                from . import policy_profile as vpn_policy_profile
                result['profile'] = vpn_policy_profile.simulate(
                    policy, args.profile[0], args.app[0], args.target, result['transport'])
        else:
            answer = None
            if args.answer:
                host = route_policy.dry_run(policy._policy, args.target)['host']
                answer = Resolution(host, tuple(args.answer), 1, 2)
            result = policy.preview(args.target, app=args.app, exit_id=args.exit_id,
                                    resolution=answer, now=1).public()
            result['destination'] = 'allow' if result['reason'] == 'verification_required' else 'block'
            result['simulation'] = True
            if args.blocklist:
                result['blocklist_count'] = policy.summary()['blocklist_count']
    except (OSError, ValueError) as exc:
        error = 'file_error' if isinstance(exc, OSError) else 'invalid_input'
        if isinstance(exc, (VpnError, domain_blocklist.BlocklistError)):
            error = exc.code
        print(json.dumps(dict(error=error)), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
