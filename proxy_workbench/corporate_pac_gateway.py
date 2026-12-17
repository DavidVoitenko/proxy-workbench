"""A short-lived, fail-closed CONNECT grant for a single file-vault account."""
from __future__ import annotations

import hashlib
import time

from . import corporate_pac as pac, corporate_pac_policy, proxytool, route_policy


def check_owned_host(name):
    if (not pac._is_valid_dns_host(name) or name != name.lower()
            or not pac._public_service_name(name) or proxytool._is_blocked_source_hostname(name)):
        raise pac.CorporatePACError('unsupported_destination_name')


class PACGrant:
    """Use the personal gateway's admission checks, timer and active relay monitor."""

    timeout = 0.75

    def __init__(self, args, item, vault, stop):
        self.path = args.pac[0]
        self.proxy = corporate_pac_policy.approved_proxy(args.approved_proxy[0])
        if self.proxy != item['proxy']:
            raise pac.CorporatePACError('proxy_not_approved')
        raw = self._read()
        program, self.digest = pac._program_bytes(
            raw, args.confirm_sha256[0], require_pin=True, only_proxy=self.proxy, host_only=True)
        self.hosts = frozenset(args.confirm_owned_host)
        self.rows = []
        # Every admitted name has exactly one answer under these immutable
        # bytes. Never turn a wildcard in the PAC into a wildcard on the port.
        for index, name in enumerate(args.confirm_owned_host, 1):
            check_owned_host(name)
            match = pac._match(program, self.digest, f'https://{name}/', name)
            if match.upstream != self.proxy:
                raise pac.CorporatePACError('proxy_not_approved')
            self.rows.append(dict(position=index, rule_line=match.rule_line, action='allow'))
        self.account = item['id']
        self.revision = item['revision']
        self.unlock = vault.unlock_id
        self.stop = stop
        self.deadline = time.monotonic() + args.seconds
        self.wall = time.time() + args.seconds
        self.active = False
        self.revoked = False
        self.changed = False

    def _read(self):
        return pac._read_local_bytes(self.path, 'pac')

    @property
    def destination_policy(self):
        return self

    def allows(self, host, port):
        # The gateway uses this method for SOCKS5.
        return False

    def allows_http(self, authority, fields, host, port, default_port):
        if (not self.active or self.revoked or self.stop.is_set() or self.time_remaining() <= 0
                or default_port != 443 or port != 443 or host not in self.hosts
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
        try:
            current = self._read()
            if hashlib.sha256(current).hexdigest() == self.digest:
                return True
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
