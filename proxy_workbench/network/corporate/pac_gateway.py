"""A short-lived, fail-closed CONNECT grant for a single file-vault account."""
from __future__ import annotations

import asyncio
import hashlib
import socket
import time
from urllib.parse import urlsplit

from . import pac, pac_policy as corporate_pac_policy
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import route_policy


def check_owned_host(name):
    if (not pac._is_valid_dns_host(name) or name != name.lower()
            or not pac._public_service_name(name) or proxytool._is_blocked_source_hostname(name)):
        raise pac.CorporatePACError('unsupported_destination_name')


def direct_hosts(hosts, names):
    names = names or ()
    direct = frozenset(names)
    if len(direct) != len(names) or not direct.issubset(hosts):
        raise pac.CorporatePACError('invalid_direct_hosts')
    return direct


def connect_matches(snapshot, proxy, hosts, direct, *, allow_missing=False):
    """Prove every allowed CONNECT has one route, independent of paths and queries."""
    pac._validate_program(*snapshot, only_proxy=proxy, host_only=True, allow_direct=bool(direct))
    routes = {}
    for host in hosts:
        check_owned_host(host)
        try:
            match = pac._match(*snapshot, f'https://{host}/', host)
        except pac.CorporatePACError as exc:
            if not allow_missing or host in direct or exc.code != 'no_matching_rule':
                raise
            match = None
        if match and (match.decision == 'direct') != (host in direct):
            code = 'direct_not_allowed' if match.decision == 'direct' else 'direct_route_mismatch'
            raise pac.CorporatePACError(code, rule_line=match.rule_line, pac_sha256=snapshot[1])
        routes[host] = match
    return routes


def reference_proxy(args):
    # The independent hash pins the exact directive (including port).
    # Preview and serve both revalidate the pin and every return branch.
    snapshot = pac._load_program(args.pac, args.confirm_sha256, require_pin=True)
    host = args.confirm_owned_host[0]
    check_owned_host(host)
    match = pac._match(*snapshot, f'https://{host}/', host)
    if match.decision != 'proxy' or match.scheme != 'https':
        raise pac.CorporatePACError('kerberos_proxy_mismatch')
    return match.upstream


def gateway_match(snapshot, proxy, host):
    """Only a positive host-only PAC decision for the same HTTPS proxy can extend the grant."""
    try:
        check_owned_host(host)
        if (host == urlsplit(proxy).hostname or proxytool._source_ip_literal(host) is not None
                or not proxy.startswith('https://')):
            return None
        match = pac._match(*snapshot, f'https://{host}/', host)
    except pac.CorporatePACError:
        return None
    return match if match.decision == 'proxy' and match.upstream == proxy else None


def compare_urls(args):
    """Compare raw URL decisions with the all-or-nothing personal CONNECT policy."""
    targets = pac._read_targets(args.urls_file) if args.urls_file is not None else [(1, args.url)]
    snapshot = pac._load_program(args.pac, args.confirm_sha256, require_pin=True)
    try:
        proxy = corporate_pac_policy.approved_proxy(args.approved_proxy[0])
    except ValueError:
        raise pac.CorporatePACError('invalid_approved_proxy') from None
    hosts = args.confirm_owned_host
    direct = direct_hosts(hosts, args.confirm_direct_host)
    whole = getattr(args, 'confirm_pac_gateway', False)
    refusal = None
    try:
        routes = connect_matches(snapshot, proxy, hosts, direct)
        if whole and (not proxy.startswith('https://') or not set(hosts) - direct
                      or any(host == urlsplit(proxy).hostname for host in hosts)):
            raise pac.CorporatePACError('kerberos_proxy_mismatch')
    except pac.CorporatePACError as exc:
        # Keep the URL verdict visible even for programs the port cannot use.
        refusal = dict(route='blocked', code=exc.code, rule_line=exc.rule_line)
    rows = []
    summary = dict(total=len(targets), proxy=0, direct=0, blocked=0)
    for line, url in targets:
        match, current = pac._preview_match(snapshot, url)
        if refusal:
            connect = refusal
        elif match is None:
            connect = dict(route='blocked', code=current['code'])
        else:
            parts = urlsplit(url)
            if parts.scheme != 'https' or parts.port not in (443, None):
                connect = dict(route='blocked', code='https_443_required')
            elif parts.hostname not in routes:
                if whole and gateway_match(snapshot, proxy, parts.hostname) == match:
                    connect = dict(route='proxy', rule_line=match.rule_line, scope='pac')
                else:
                    connect = dict(route='blocked', code='host_not_confirmed')
            elif routes[parts.hostname] != match:
                connect = dict(route='blocked', code='pac_route_mismatch')
            else:
                connect = dict(route=match.decision, rule_line=match.rule_line,
                               position=hosts.index(parts.hostname) + 1)
        summary[connect['route']] += 1
        rows.append(dict(input_line=line, current=current, connect=connect))
    ok = not summary['blocked']
    return dict(ok=ok, applied=False, code='connect_preview' if ok else 'connect_blocked',
                pac_sha256=snapshot[1], proxy_redacted=True, target_redacted=True, fallback_disabled=True,
                rows=rows, summary=summary)


async def direct_address(host, rules):
    """Use a fully qualified query and pin just one IP from a wholly public answer set."""
    from proxy_workbench.gateway.allowlist_from_usage_limits import _public_address
    from proxy_workbench.integrations.workload_proxy import FORBIDDEN_HOSTS

    if rules.error or rules.invalid or rules.match(f'https://{host}:443'):
        raise ValueError('blocked')
    answers = await asyncio.get_running_loop().getaddrinfo(
        host + '.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    address = _public_address(answers)
    for row in answers:
        ip = row[4][0]
        literal = f'[{ip}]' if ':' in ip else ip
        if ip in FORBIDDEN_HOSTS or rules.match(f'https://{literal}:443'):
            raise ValueError('blocked')
    return address


class PACGrant:
    """Use the personal gateway's admission checks, timer and active relay monitor."""

    timeout = 0.75

    def __init__(self, args, item, vault, stop):
        proxy = corporate_pac_policy.approved_proxy(args.approved_proxy[0])
        if proxy != item['proxy']:
            raise pac.CorporatePACError('proxy_not_approved')
        self._configure(args, stop, proxy, args.pac[0], args.confirm_sha256[0])
        self.account = item['id']
        self.revision = item['revision']
        self.unlock = vault.unlock_id

    def _configure(self, args, stop, proxy, path, pin):
        self.path, self.proxy = path, proxy
        snapshot = pac._program_bytes(self._read(), pin, require_pin=True, only_proxy=None)
        self.digest = snapshot[1]
        self._gateway_snapshot = snapshot if getattr(args, 'confirm_pac_gateway', False) else None
        self.hosts = frozenset(args.confirm_owned_host)
        self.direct = direct_hosts(self.hosts, getattr(args, 'confirm_direct_host', None))
        routes = connect_matches(snapshot, self.proxy, args.confirm_owned_host, self.direct)
        self.rows = []
        for index, match in enumerate(routes.values(), 1):
            row = dict(position=index, rule_line=match.rule_line, action='allow')
            if self.direct:
                row['route'] = match.decision
            self.rows.append(row)
        self._rules = None
        self.stop = stop
        self.deadline = time.monotonic() + args.seconds
        self.wall = time.time() + args.seconds
        self.active = False
        self.revoked = False
        self.changed = False

    def bind_rules(self, data, rules):
        self._rules = (data, rules.digest)

    def _read(self):
        return pac._read_local_bytes(self.path, 'pac')

    @property
    def destination_policy(self):
        return self

    def allows(self, host, port):
        # The gateway uses this method for SOCKS5.
        return False

    def allows_name(self, host):
        return host in self.hosts or (self._gateway_snapshot is not None
                                      and gateway_match(self._gateway_snapshot, self.proxy, host) is not None)

    def allows_http(self, authority, fields, host, port, default_port):
        if (not self.active or self.revoked or self.stop.is_set() or self.time_remaining() <= 0
                or default_port != 443 or port != 443 or not self.allows_name(host)
                or authority != f'{host}:443'):
            return False
        try:
            target, header = route_policy.http_endpoints(authority, fields, host, port, default_port)
        except ValueError:
            return False
        return target == header == (host, 443)

    def verify_sync(self, access, vault):
        if self.revoked or self.stop.is_set() or self.time_remaining() <= 0:
            return False
        vault.require_current(self.unlock)
        if access.id != self.account or access.access_revision != self.revision:
            return False
        return self._verify_policy()

    def _verify_policy(self):
        try:
            current = self._read()
            if hashlib.sha256(current).hexdigest() == self.digest:
                if self._rules is None:
                    return not self.direct
                data, digest = self._rules
                rules = proxytool.load_local_denylist(data)
                return not rules.error and not rules.invalid and rules.digest == digest
        except pac.CorporatePACError:
            pass
        self.changed = True
        return False

    def time_remaining(self):
        return max(0.0, min(self.deadline - time.monotonic(), self.wall - time.time()))

    def next_delay(self):
        return min(0.25, self.time_remaining())

    def revoke(self):
        self.revoked = True
