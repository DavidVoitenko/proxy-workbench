"""The one node representation shared by every module of the package.

A node is a validated Mihomo outbound. Parsers build it from links and files,
`profile` places it into a configuration, `cdn` and `dns_tunnel` derive a
changed copy. Only the listed fields are accepted, so an input file can never
smuggle an unrelated option into the core.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from functools import cached_property
import hashlib
import ipaddress
import json
import re


MAX_NODES = 5000
MAX_NAME = 128
#: The longest text and the most items of a list or a table in the options of a node.
MAX_TEXT, MAX_ITEMS = 8192, 64


class UnblockError(Exception):
    """A closed code for the interface. Never carries keys, links or file text."""

    def __init__(self, code, detail=None):
        super().__init__(code)
        self.code = code
        self.detail = detail


_COMMON = frozenset({'type', 'server', 'port', 'udp', 'ip-version', 'tfo', 'mptcp', 'smux'})
#: How the certificate of the server is checked.
_CHECKED = frozenset({'sni', 'skip-cert-verify', 'fingerprint', 'name-cert-verify'})
_TLS = _CHECKED | {'tls', 'servername', 'alpn', 'client-fingerprint', 'reality-opts', 'ech-opts', 'shadow-tls-opts'}
_TRANSPORT = frozenset({'network', 'ws-opts', 'grpc-opts', 'h2-opts', 'http-opts', 'xhttp-opts'})

#: Accepted fields of each outbound type, in Mihomo's own spelling.
FIELDS = {
    'vless': _COMMON | _TLS | _TRANSPORT | {'uuid', 'flow', 'packet-encoding', 'encryption'},
    'vmess': _COMMON | _TLS | _TRANSPORT | {'uuid', 'alterId', 'cipher', 'packet-encoding', 'mkcp-opts',
                                            'global-padding', 'authenticated-length'},
    'trojan': _COMMON | _TLS | _TRANSPORT | {'password', 'ss-opts'},
    'ss': _COMMON | {'cipher', 'password', 'plugin', 'plugin-opts', 'client-fingerprint',
                     'udp-over-tcp', 'udp-over-tcp-version'},
    'ssr': _COMMON | {'cipher', 'password', 'obfs', 'obfs-param', 'protocol', 'protocol-param'},
    'snell': _COMMON | {'psk', 'userkey', 'version', 'reuse', 'mode', 'obfs-opts', 'client-fingerprint'},
    'mieru': _COMMON | {'username', 'password', 'port-range', 'transport', 'multiplexing', 'handshake-mode',
                        'traffic-pattern'},
    'hysteria': _COMMON | _CHECKED | {'auth', 'auth-str', 'ports', 'hop-interval', 'up', 'down', 'obfs', 'protocol',
                                      'alpn', 'ech-opts', 'fast-open'},
    'hysteria2': _COMMON | _CHECKED | {'password', 'ports', 'hop-interval', 'up', 'down', 'obfs', 'obfs-password',
                                       'obfs-min-packet-size', 'obfs-max-packet-size', 'alpn', 'ech-opts',
                                       'realm-opts'},
    'tuic': _COMMON | _CHECKED | {'uuid', 'password', 'token', 'ip', 'heartbeat-interval', 'alpn', 'disable-sni',
                                  'reduce-rtt', 'request-timeout', 'udp-relay-mode', 'congestion-controller',
                                  'max-udp-relay-packet-size', 'fast-open', 'max-open-streams', 'ech-opts',
                                  'udp-over-stream', 'udp-over-stream-version'},
    'wireguard': _COMMON | {'ip', 'ipv6', 'private-key', 'public-key', 'pre-shared-key', 'reserved', 'mtu',
                            'persistent-keepalive', 'allowed-ips', 'remote-dns-resolve', 'dns',
                            'amnezia-wg-option'},
    'anytls': _COMMON | _CHECKED | {'shadow-tls-opts', 'password', 'client-fingerprint', 'alpn', 'ech-opts',
                                    'idle-session-check-interval', 'idle-session-timeout', 'min-idle-session',
                                    'disable-reuse'},
    'ssh': _COMMON | {'username', 'password', 'private-key', 'private-key-passphrase', 'host-key',
                      'host-key-algorithms'},
    'socks5': _COMMON | {'username', 'password', 'tls', 'skip-cert-verify', 'fingerprint', 'name-cert-verify'},
    'http': _COMMON | _CHECKED | {'username', 'password', 'tls', 'headers'},
}

_DIALED = _COMMON - {'smux'}
# Keep FIELDS as the set available to clients using the pinned 1.19.35.
IMPORT_FIELDS = {**FIELDS, 'naive': _DIALED | {
    'username', 'password', 'protocol', 'sni', 'ech-opts', 'insecure-concurrency',
    'idle-timeout', 'tunnel-timeout', 'udp-over-tcp', 'udp-over-tcp-version'},
    'openvpn': _DIALED | {
        'proto', 'dev', 'cipher', 'data-ciphers', 'data-ciphers-fallback', 'auth', 'comp-lzo', 'ca', 'cert', 'key',
        'tls-auth', 'key-direction', 'tls-crypt', 'tls-crypt-v2', 'username', 'password', 'peer-info', 'ping',
        'ping-restart', 'tran-window', 'handshake-timeout', 'mtu', 'remote-dns-resolve', 'dns'},
    'trusttunnel': _DIALED | _CHECKED | {
        'username', 'password', 'alpn', 'ech-opts', 'client-fingerprint', 'health-check', 'quic',
        'congestion-controller', 'cwnd', 'bbr-profile', 'max-connections', 'min-streams', 'max-streams'},
    'shadowquic': _DIALED | {
        'username', 'password', 'sni', 'alpn', 'quic-versions', 'udp-over-stream', 'zero-rtt', 'keep-alive-interval',
        'congestion-controller', 'up', 'down', 'cwnd', 'bbr-profile', 'max-datagram-frame-size', 'max-open-streams',
        'recv-window-conn', 'recv-window', 'disable-mtu-discovery'},
    'sudoku': _DIALED | {
        'key', 'aead-method', 'padding-rate', 'table-type', 'enable-pure-downlink', 'custom-table', 'custom-tables',
        'multiplex', 'httpmask', 'server-key', 'udp-mode', 'conns'}}

#: Fields that identify an account. They never reach `public()`, logs or errors.
SECRETS = frozenset({'uuid', 'password', 'token', 'private-key', 'pre-shared-key', 'private-key-passphrase',
                     'obfs-password', 'username', 'encryption', 'auth', 'auth-str', 'psk', 'userkey',
                     'protocol-param', 'key', 'cert', 'tls-auth', 'tls-crypt', 'tls-crypt-v2'})
#: Texts of several lines: keys and certificates as files hold them.
LINES = frozenset({'private-key', 'ca', 'cert', 'key', 'tls-auth', 'tls-crypt', 'tls-crypt-v2'})

#: Control characters, and halves of surrogate pairs: those have no bytes, so neither the core nor `key` takes them.
_UNSAFE = re.compile('[\x00-\x08\x0b-\x1f\ud800-\udfff]')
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
    if len(text) > 253:
        raise UnblockError('invalid_server')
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


def _plain(value, depth=0, key=None):
    """JSON data only, bounded, so a parsed YAML or JSON object cannot carry anything else."""
    if depth > 4:
        raise UnblockError('invalid_field')
    if value is None or type(value) in (bool, int):
        return
    if type(value) is str:
        if len(value) > MAX_TEXT or _UNSAFE.search(value) or ('\n' in value and key not in LINES):
            raise UnblockError('invalid_field')
        return
    if type(value) is list and len(value) <= MAX_ITEMS:
        for item in value:
            _plain(item, depth + 1)
        return
    if type(value) is dict and len(value) <= MAX_ITEMS and all(type(k) is str for k in value):
        for k, item in value.items():
            _plain(k, depth + 1)
            _plain(item, depth + 1, k)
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
        if type(options) is not dict or type(options.get('type')) is not str or options['type'] not in IMPORT_FIELDS:
            raise UnblockError('unsupported_type')
        clean = {key: value for key, value in options.items() if value is not None}
        if clean.keys() - IMPORT_FIELDS[clean['type']]:
            raise UnblockError('unsupported_field', sorted(clean.keys() - IMPORT_FIELDS[clean['type']])[0])
        _plain(clean)
        # Saved lists enter here without the link parser. One damaged entry must not break public().
        for key in ('xhttp-opts', 'shadow-tls-opts', 'reality-opts', 'ech-opts', 'amnezia-wg-option', 'plugin-opts',
                    'httpmask', 'peer-info'):
            if key in clean and type(clean[key]) is not dict:
                raise UnblockError('invalid_field', key)
        if type(clean.get('xhttp-opts', {}).get('download-settings', {})) is not dict:
            raise UnblockError('invalid_field', 'download-settings')
        clean['server'], clean['port'] = host(clean.get('server')), port(clean.get('port'))
        if source not in ('personal', 'public'):
            raise UnblockError('invalid_field')
        label = ' '.join(''.join(c if c.isprintable() else ' ' for c in str(name)[:8 * MAX_NAME]).split())[:MAX_NAME]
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
        if self.options.get('tls') or self.kind in ('trojan', 'hysteria', 'hysteria2', 'tuic', 'anytls', 'naive',
                                                          'trusttunnel'):
            return 'tls'
        return 'none'

    @property
    def transport(self):
        if self.kind in ('hysteria', 'hysteria2', 'tuic', 'shadowquic') or self.kind == 'trusttunnel' and self.options.get('quic'):
            return 'quic'
        if self.kind == 'openvpn':
            return self.options.get('proto', 'udp')
        if self.kind == 'sudoku' and self.options.get('udp-mode') == 'force':
            return 'udp'
        if self.kind == 'naive' and self.options.get('protocol') == 'quic':
            return 'quic'
        if self.kind == 'wireguard':
            return 'udp'
        if self.kind == 'mieru':
            return self.options.get('transport', 'TCP').lower()
        return self.options.get('network', 'tcp')

    @property
    def over_udp(self):
        """Whether the connection to the server itself uses UDP."""
        return self.transport in ('quic', 'udp', 'mkcp') or (
            self.transport == 'xhttp' and self.options.get('alpn') == ['h3'])

    @cached_property
    def key(self):
        """Stable identity of the endpoint and account, independent of the label. A list asks for it many times."""
        body = json.dumps(self.options, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
        return hashlib.sha256(b'pwb-unblock-node-v1\0' + body.encode()).hexdigest()

    def __eq__(self, other):
        return isinstance(other, Node) and self.key == other.key

    def __hash__(self):
        return hash(self.key)

    def outbound(self, name=None, via=None):
        """A fresh Mihomo proxy object. `via` names another proxy or group to dial through."""
        result = dict(copy.deepcopy(self.options), name=name or self.name)
        if 'port-range' in result:      # The core takes only one of the two.
            del result['port']
        if via is not None:
            result['dialer-proxy'] = via
        return result

    def replace(self, name=None, **options):
        """A validated copy. Python names use underscores: `client_fingerprint='chrome'`."""
        merged = dict(copy.deepcopy(self.options), **{k.replace('_', '-'): v for k, v in options.items()})
        if 'port' in options and 'port_range' not in options:
            merged.pop('port-range', None)
        return Node.build(merged, name or self.name, self.source)

    def public(self):
        """Safe for the interface and reports. No account data."""
        from .hosting import shown
        from .modern import method, warning
        return dict(id=self.key[:16], name=shown(self.name).strip() or self.name, method=method(self), warning=warning(self),
                    kind=self.kind, server=self.server, port=self.port,
                    transport=self.transport, security=self.security, sni=self.sni, source=self.source)


def unique(nodes):
    """Keep the first copy of each endpoint and make labels distinct for a core config."""
    result, seen, names, numbers = [], set(), set(), {}
    for node in nodes:
        if node.key in seen:
            continue
        seen.add(node.key)
        name, number = node.name, numbers.get(node.name, 2)
        while name in names:
            suffix = f' ({number})'
            name, number = node.name[:MAX_NAME - len(suffix)] + suffix, number + 1
        names.add(name)
        numbers[node.name] = number
        result.append(node if name == node.name else Node(name, node.options, node.source))
        if len(result) > MAX_NODES:
            raise UnblockError('too_many_nodes')
    return result


#: A server that nobody has. A session with it alone lets nothing through.
CLOSED = Node.build(dict(type='trojan', server='127.0.0.1', port=1, password='-'), '-')
