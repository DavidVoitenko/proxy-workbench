"""Keep command output and values out of the public job history and undo file."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import ipaddress
import json
import re

from proxy_workbench.unblock.nodes.model import UnblockError

_VENDORS = ('Proxy Workbench', 'WireGuard', 'OpenVPN', 'Tailscale', 'Cloudflare', 'WARP', 'Proton',
            'NordVPN', 'NordLynx', 'Surfshark', 'Mullvad', 'ExpressVPN', 'Amnezia', 'FortiClient', 'Cisco',
            'AnyConnect', 'Outline', 'Clash', 'Mihomo', 'v2ray', 'xray', 'sing-box', 'Hiddify', 'Psiphon',
            'Windscribe', 'AdGuard', 'ZeroTier', 'Tunnelblick', 'Viscosity', 'Shadowsocks', 'NekoRay')
VPN = re.compile('|'.join(map(re.escape, _VENDORS)) + r'|vpn|wintun|\b(?:utun|tun|tap|wg|ppp|ipsec)\d*\b', re.I)
ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, UnblockError)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def label(value):
    if type(value) is not str or not re.fullmatch(r'[\w .()@+:#{}-]{1,100}', value):
        return ''
    return value


def local_dns(value):
    try:
        addr = ipaddress.ip_address(value)
        return addr.is_loopback or addr.is_unspecified or addr.is_multicast or str(addr) == '255.255.255.255'
    except ValueError:
        return False


def endpoint(value):
    """Only show a loopback address, never a URL, username or query."""
    if type(value) is str and len(value) <= 4096:
        found = re.search(r'(?:^|[=;/\s@])(localhost|127(?:\.\d{1,3}){3}|\[::1\]):([0-9]{1,5})(?=$|[;/\s?#])',
                          value, re.I)
        if found and 0 < int(found[2]) <= 65535:
            return f'{found[1]}:{found[2]}'
    return ''


@dataclass
class Control:
    kind: str
    scope: str
    value: object
    target: object
    write: object
    allowed: bool
    detail: str
    patch: object = None

    def record(self):
        return dict(kind=self.kind, scope=self.scope, before=self.value, after=self.target, patch=self.patch)


class Report:
    def __init__(self, before_write):
        self.before_write = before_write
        self.rows = []
        self.controls = {}
        self.antivirus = []
        self.blocked = ''
        self.listeners = None
        self.dns_listener = None

    def add(self, kind, state, detail='', *, owner='', name='', scope=None, value=None, target=None,
            write=None, allowed=True, patch=None):
        if len(self.rows) >= 160:
            return
        vendor = next((v for v in _VENDORS if v.lower() in owner.lower()), '')
        row = dict(kind=kind, state=state, detail=detail[:150], owner=vendor or ('VPN' if VPN.search(owner) else ''))
        self.rows.append(row)
        if write is not None:
            key = digest([kind, name, scope])
            if key in self.controls:
                self.blocked = 'unknown'
                return
            self.controls[key] = Control(kind, key, value, target, write, allowed, row['detail'], patch)
            row['id'] = key

    def check(self, kind, action):
        try:
            action()
        except ERRORS as error:
            if isinstance(error, UnblockError) and error.code == 'cancelled':
                raise
            self.add(kind, 'unknown')

    def proxy(self, kind, raw, active=True, **fields):
        address = endpoint(raw)
        state = 'active' if active else 'off'
        if active and address:
            port = int(address.rsplit(':', 1)[1])
            state = 'missing' if self.listeners is not None and port not in self.listeners else 'local'
        self.add(kind, state, ' '.join(filter(None, (fields.pop('detail', ''), address))),
                 owner=raw[:4096], **fields)

    def dns(self, name, addresses, *, eligible=True, **fields):
        if len(addresses) > 16:
            raise ValueError
        ips = [ipaddress.ip_address(a) for a in addresses if type(a) is str]
        if len(ips) != len(addresses):
            raise ValueError
        local = [str(ip) for ip in ips if local_dns(str(ip))]
        state = 'active' if ips else 'auto'
        if local:
            invalid = any(ip.is_unspecified or ip.is_multicast or str(ip) == '255.255.255.255' for ip in ips)
            state = 'missing' if invalid or self.dns_listener is False else 'local'
        self.add('dns', state, ' '.join([label(name), *local]).strip(), owner=name, name=name,
                 allowed=bool(eligible and local and len(local) == len(ips) and state == 'missing'), **fields)

    def environment(self, env):
        found = False
        for key in ('http_proxy', 'https_proxy', 'all_proxy', 'ftp_proxy', 'no_proxy'):
            for spelling in (key, key.upper()):
                if env.get(spelling):
                    self.proxy('env', env[spelling] if key != 'no_proxy' else '', detail=spelling)
                    found = True
                    if env.get(key) == env.get(key.upper()):
                        break
        if not found:
            self.add('env', 'off')
