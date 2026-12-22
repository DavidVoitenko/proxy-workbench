"""The one node representation shared by every module of the package.

A node is a validated Mihomo outbound. Parsers build it from links and files,
`profile` places it into a configuration, `cdn` and `dns_tunnel` derive a
changed copy. Only the listed fields are accepted, so an input file can never
smuggle an unrelated option into the core.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import re


MAX_NODES = 5000
MAX_NAME = 128


class UnblockError(Exception):
    """A closed code for the interface. Never carries keys, links or file text."""

    def __init__(self, code, detail=None):
        super().__init__(code)
        self.code = code
        self.detail = detail


_COMMON = frozenset({'type', 'server', 'port', 'udp', 'ip-version', 'tfo', 'mptcp', 'smux'})
_TLS = frozenset({'tls', 'sni', 'servername', 'alpn', 'skip-cert-verify', 'fingerprint',
                  'client-fingerprint', 'reality-opts', 'ech-opts'})
_TRANSPORT = frozenset({'network', 'ws-opts', 'grpc-opts', 'h2-opts', 'http-opts', 'xhttp-opts'})

#: Accepted fields of each outbound type, in Mihomo's own spelling.
FIELDS = {
    'vless': _COMMON | _TLS | _TRANSPORT | {'uuid', 'flow', 'packet-encoding', 'encryption'},
    'vmess': _COMMON | _TLS | _TRANSPORT | {'uuid', 'alterId', 'cipher', 'packet-encoding',
                                            'global-padding', 'authenticated-length'},
    'trojan': _COMMON | _TLS | _TRANSPORT | {'password', 'ss-opts'},
    'ss': _COMMON | {'cipher', 'password', 'plugin', 'plugin-opts', 'client-fingerprint',
                     'udp-over-tcp', 'udp-over-tcp-version'},
    'hysteria2': _COMMON | {'password', 'ports', 'hop-interval', 'up', 'down', 'obfs', 'obfs-password',
                            'sni', 'skip-cert-verify', 'fingerprint', 'alpn', 'ech-opts'},
    'tuic': _COMMON | {'uuid', 'password', 'token', 'ip', 'heartbeat-interval', 'alpn', 'disable-sni',
                       'reduce-rtt', 'request-timeout', 'udp-relay-mode', 'congestion-controller',
                       'max-udp-relay-packet-size', 'fast-open', 'skip-cert-verify', 'max-open-streams',
                       'sni', 'ech-opts'},
    'wireguard': _COMMON | {'ip', 'ipv6', 'private-key', 'public-key', 'pre-shared-key', 'reserved', 'mtu',
                            'persistent-keepalive', 'allowed-ips', 'remote-dns-resolve', 'dns',
                            'amnezia-wg-option'},
    'anytls': _COMMON | {'password', 'client-fingerprint', 'sni', 'alpn', 'skip-cert-verify', 'ech-opts',
                         'idle-session-check-interval', 'idle-session-timeout', 'min-idle-session'},
    'ssh': _COMMON | {'username', 'password', 'private-key', 'private-key-passphrase', 'host-key',
                      'host-key-algorithms'},
    'socks5': _COMMON | {'username', 'password', 'tls', 'skip-cert-verify', 'fingerprint'},
    'http': _COMMON | {'username', 'password', 'tls', 'sni', 'skip-cert-verify', 'fingerprint', 'headers'},
}

#: Fields that identify an account. They never reach `public()`, logs or errors.
SECRETS = frozenset({'uuid', 'password', 'token', 'private-key', 'pre-shared-key', 'private-key-passphrase',
                     'obfs-password', 'username', 'encryption'})

_HOST = re.compile(r'(?=.{1,253}$)(?!-)[A-Za-z0-9_-]{1,63}(?<!-)(?:\.(?!-)[A-Za-z0-9_-]{1,63}(?<!-))*\.?$')


def host(value):
    """A literal address or a DNS name. Local addresses are valid for local relays."""
    if type(value) is not str:
        raise UnblockError('invalid_server')
    text = value.strip().removeprefix('[').removesuffix(']')
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        pass
    try:
        text = text.encode('idna').decode('ascii') if not text.isascii() else text
    except UnicodeError:
        raise UnblockError('invalid_server') from None
    if not _HOST.match(text):
        raise UnblockError('invalid_server')
    return text.lower()


def port(value):
    if type(value) is str and value.isascii() and value.isdigit():
        value = int(value)
    if type(value) is not int or not 1 <= value <= 65535:
        raise UnblockError('invalid_port')
    return value


def _plain(value, depth=0):
    """JSON data only, bounded, so a parsed YAML or JSON object cannot carry anything else."""
    if depth > 4:
        raise UnblockError('invalid_field')
    if value is None or type(value) in (bool, int):
        return
    if type(value) is str:
        if len(value) > 8192 or any(ord(c) < 32 and c not in '\n\r\t' for c in value):
            raise UnblockError('invalid_field')
        return
    if type(value) is list and len(value) <= 64:
        for item in value:
            _plain(item, depth + 1)
        return
    if type(value) is dict and len(value) <= 64 and all(type(k) is str for k in value):
        for item in value.values():
            _plain(item, depth + 1)
        return
    raise UnblockError('invalid_field')


@dataclass(frozen=True, eq=False)
class Node:
    """One outbound. `options` holds Mihomo fields without `name` and `dialer-proxy`."""

    name: str
    options: dict = field(repr=False)
    source: str = 'personal'            # 'personal' or 'public'

    @classmethod
    def build(cls, options, name='', source='personal'):
        if type(options) is not dict or options.get('type') not in FIELDS:
            raise UnblockError('unsupported_type')
        clean = {key: value for key, value in options.items() if value is not None}
        if clean.keys() - FIELDS[clean['type']]:
            raise UnblockError('unsupported_field', sorted(clean.keys() - FIELDS[clean['type']])[0])
        _plain(clean)
        clean['server'], clean['port'] = host(clean.get('server')), port(clean.get('port'))
        if source not in ('personal', 'public'):
            raise UnblockError('invalid_field')
        label = ' '.join(''.join(c if c.isprintable() else ' ' for c in str(name)).split())[:MAX_NAME]
        return cls(label or f"{clean['type']} {clean['server']}", copy.deepcopy(clean), source)

    @property
    def kind(self):
        return self.options['type']

    @property
    def server(self):
        return self.options['server']

    @property
    def port(self):
        return self.options['port']

    @property
    def sni(self):
        return self.options.get('servername') or self.options.get('sni')

    @property
    def security(self):
        if self.options.get('reality-opts'):
            return 'reality'
        if self.options.get('tls') or self.kind in ('trojan', 'hysteria2', 'tuic', 'anytls'):
            return 'tls'
        return 'none'

    @property
    def transport(self):
        if self.kind in ('hysteria2', 'tuic'):
            return 'quic'
        if self.kind == 'wireguard':
            return 'udp'
        return self.options.get('network', 'tcp')

    @property
    def key(self):
        """Stable identity of the endpoint and account, independent of the label."""
        body = json.dumps(self.options, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
        return hashlib.sha256(b'pwb-unblock-node-v1\0' + body.encode()).hexdigest()

    def __eq__(self, other):
        return isinstance(other, Node) and self.key == other.key

    def __hash__(self):
        return hash(self.key)

    def outbound(self, name=None, via=None):
        """A fresh Mihomo proxy object. `via` names another proxy or group to dial through."""
        result = dict(copy.deepcopy(self.options), name=name or self.name)
        if via is not None:
            result['dialer-proxy'] = via
        return result

    def replace(self, name=None, **options):
        """A validated copy. Python names use underscores: `client_fingerprint='chrome'`."""
        merged = dict(copy.deepcopy(self.options), **{k.replace('_', '-'): v for k, v in options.items()})
        return Node.build(merged, name or self.name, self.source)

    def public(self):
        """Safe for the interface and reports. No account data."""
        return dict(id=self.key[:16], name=self.name, kind=self.kind, server=self.server, port=self.port,
                    transport=self.transport, security=self.security, sni=self.sni, source=self.source)


def unique(nodes):
    """Keep the first copy of each endpoint and make labels distinct for a core config."""
    result, seen, names = [], set(), set()
    for node in nodes:
        if node.key in seen:
            continue
        seen.add(node.key)
        name, number = node.name, 2
        while name in names:
            suffix = f' ({number})'
            name, number = node.name[:MAX_NAME - len(suffix)] + suffix, number + 1
        names.add(name)
        result.append(node if name == node.name else Node(name, node.options, node.source))
        if len(result) > MAX_NODES:
            raise UnblockError('too_many_nodes')
    return result
