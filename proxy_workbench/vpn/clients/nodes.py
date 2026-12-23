"""Explicitly approved encrypted nodes for a private TCP service. No general core-config parser."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import re
from urllib.parse import parse_qsl, unquote, urlsplit
from uuid import UUID

from proxy_workbench.proxies.checks import engine as proxytool
from .. import core as vpn_core
from ..wireguard import profile as wireguard_profile
from proxy_workbench.base.browser_origin import public_ipv4
from proxy_workbench.base.route_policy import unique_fields
from ..exits import VpnError


MAX_NODES = 8
_MAX_LINE = 4096


def hostname(value):
    if (type(value) is not str or '.' not in value or not wireguard_profile._hostname(value)
            or value != value.lower() or value.endswith(('.', '.onion')) or proxytool._is_blocked_source_hostname(value)):
        raise ValueError
    return value


MAX_SERVICES = 8


def hostnames(value):
    """The input order is also the route and check order. No wildcard expansion."""
    if type(value) is not str or len(value) > MAX_SERVICES * 254 - 1:
        raise ValueError
    names = tuple(hostname(name) for name in value.split(','))
    if len(names) > MAX_SERVICES or len(set(names)) != len(names):
        raise ValueError
    return names


def route_addresses(value, names):
    if type(value) is not str or len(value) > MAX_SERVICES * 16 - 1:
        raise ValueError
    addresses = tuple(public_ipv4(address) for address in value.split(','))
    if len(addresses) != len(names) or len(set(addresses)) != len(names):
        raise ValueError
    return addresses


def _decode(value):
    if not re.fullmatch(r'[A-Za-z0-9+/_-]+={0,2}', value):
        raise ValueError
    encoded = value.rstrip('=')
    data = base64.b64decode(encoded + '=' * (-len(encoded) % 4), altchars=b'-_', validate=True)
    if base64.urlsafe_b64encode(data).decode().rstrip('=') != encoded.replace('+', '-').replace('/', '_'):
        raise ValueError
    return data.decode('utf-8')


@dataclass(frozen=True, repr=False)
class Node:
    kind: str
    server: str
    port: int
    sni: str | None
    credential: str = field(repr=False)
    method: str | None = None
    user_id: str | None = field(default=None, repr=False)

    def outbound(self):
        if self.kind == 'ss':
            return dict(type='ss', name='Personal', server=self.server, port=self.port, udp=False,
                        cipher=self.method, password=self.credential)
        if self.kind in ('hysteria2', 'tuic'):
            values = {'type': self.kind, 'name': 'Personal', 'server': self.server, 'port': self.port,
                      'sni': self.sni, 'password': self.credential, 'skip-cert-verify': False,
                      'alpn': ['h3'], 'udp': False}
            if self.kind == 'tuic':
                values['uuid'] = self.user_id
            return values
        values = {'type': self.kind, 'name': 'Personal', 'server': self.server, 'port': self.port,
                  'network': 'tcp', 'udp': False, 'skip-cert-verify': False}
        if self.kind == 'trojan':
            values.update(password=self.credential, sni=self.sni)
        else:
            values.update(uuid=self.credential, servername=self.sni, tls=True)
            if self.kind == 'vmess':
                values.update(alterId=0, cipher='auto')
        return values


def _vmess(payload):
    item = json.loads(_decode(payload), object_pairs_hook=unique_fields)
    allowed = {'v', 'ps', 'add', 'port', 'id', 'aid', 'scy', 'net', 'type', 'host', 'path', 'tls', 'sni', 'alpn', 'fp'}
    if (type(item) is not dict or set(item) - allowed or any(type(v) not in (str, int) for v in item.values())
            or str(item.get('v', 2)) != '2' or str(item.get('aid', 0)) != '0'
            or item.get('net', 'tcp') != 'tcp' or item.get('tls') != 'tls'
            or item.get('scy', 'auto') not in ('', 'auto') or item.get('type', 'none') not in ('', 'none')
            or any(item.get(k, '') != '' for k in ('host', 'path', 'alpn', 'fp'))):
        raise ValueError
    return item['add'], str(item['port']), item['sni'], item['id']


def _uri(value, kind):
    url = urlsplit(value)
    if (url.path not in ('', '/') or url.netloc.count('@') != 1
            or not url.username or url.password is not None or re.search(r'%(?![\da-fA-F]{2})', value)):
        raise ValueError
    params = unique_fields(parse_qsl(url.query, keep_blank_values=True, strict_parsing=True,
                                     max_num_fields=6, errors='strict'))
    if (set(params) - {'type', 'security', 'sni', 'encryption', 'headerType'}
            or params.get('security', 'tls' if kind == 'trojan' else None) != 'tls'
            or params.get('type', 'tcp') != 'tcp' or params.get('headerType', 'none') != 'none'
            or params.get('encryption', 'none') != 'none' or kind == 'trojan' and 'encryption' in params):
        raise ValueError
    host, _, port = url.netloc.split('@')[1].rpartition(':')
    return host, port, params['sni'], unquote(url.username, errors='strict')


_SS_METHODS = {'aes-128-gcm', 'aes-256-gcm', 'chacha20-ietf-poly1305'}
_SS_2022_KEYS = {'2022-blake3-aes-128-gcm': 16, '2022-blake3-aes-256-gcm': 32}


def _shadowsocks(value):
    """SIP002 only. SS-2022 carries a single escaped PSK without a userinfo wrapper."""
    link = re.fullmatch(r'([^@/?#]+)@([^@/?#:]+):([0-9]+)/?(?:#.*)?', value)
    if not link:
        raise ValueError
    userinfo, host, port = link.groups()
    if ':' in userinfo:
        method, key = userinfo.split(':', 1)
        if method not in _SS_2022_KEYS:
            raise ValueError
        password = unquote(key, errors='strict')
    else:
        if not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}', userinfo) or '=' in userinfo and len(userinfo) % 4:
            raise ValueError
        method, _, password = _decode(userinfo).partition(':')
        if method not in _SS_METHODS:
            raise ValueError
    return host, port, method, password


def _private_quic(line, kind):
    """Single TLS-authenticated QUIC server, carrying only the approved TCP service."""
    url = urlsplit(line)
    if (url.netloc.count('@') != 1 or url.path not in ('', '/') or not url.username
            or re.search(r'%(?![a-fA-F0-9]{2})', line)):
        raise ValueError
    fields = unique_fields(parse_qsl(url.query, strict_parsing=True, keep_blank_values=True,
                                     max_num_fields=3, errors='strict'))
    if (fields.keys() - {'sni', 'alpn', 'insecure'} or fields.get('alpn', 'h3') != 'h3'
            or fields.get('insecure', '0') != '0'):
        raise ValueError
    host, _, port = url.netloc.split('@')[1].rpartition(':')
    user_id = None
    if kind == 'tuic':
        if not url.password or ':' in url.password:
            raise ValueError
        user_id, value = url.username, url.password
    else:
        if url.password is not None:
            raise ValueError
        value = url.username
    return host, port, fields['sni'], unquote(value, errors='strict'), user_id


def _node(line):
    if not 1 <= len(line) <= _MAX_LINE or not line.isascii() or not line.isprintable() or ' ' in line or '\\' in line:
        raise ValueError
    kind, _, value = line.partition('://')
    method = user_id = None
    if kind in ('hysteria2', 'hy2', 'tuic'):
        kind = 'hysteria2' if kind == 'hy2' else kind
        host, port, sni, credential, user_id = _private_quic(line, kind)
    elif kind == 'ss':
        host, port, method, credential = _shadowsocks(value)
        sni = None
    elif kind == 'vmess':
        host, port, sni, credential = _vmess(value)
    elif kind in ('vless', 'trojan'):
        host, port, sni, credential = _uri(line, kind)
    else:
        raise ValueError
    return _validated_node(kind, host, port, sni, credential, method, user_id)


def _identity(value):
    if type(value) is not str:
        raise ValueError
    identity = UUID(value)
    if not identity.int or str(identity) != value.lower():
        raise ValueError
    return str(identity)


def _validated_node(kind, host, port, sni, credential, method, user_id):
    """Apply the same endpoint, identity and secret checks to every input format."""
    public_ipv4(host)
    if kind != 'ss':
        hostname(sni)
    if not re.fullmatch('[1-9][0-9]{0,4}', port) or int(port) > 65535 or type(credential) is not str:
        raise ValueError
    if kind == 'tuic':
        user_id = _identity(user_id)
    if kind in ('vmess', 'vless'):
        credential = _identity(credential)
    elif kind == 'ss' and method in _SS_2022_KEYS:
        raw = base64.b64decode(credential, validate=True)
        if len(raw) != _SS_2022_KEYS[method] or base64.b64encode(raw).decode() != credential:
            raise ValueError
    elif ((kind == 'ss' and method not in _SS_METHODS)
          or not re.fullmatch(r'[!-~]{12,128}', credential)):
        raise ValueError
    return Node(kind, host, int(port), sni, credential, method, user_id)


def _check_label(row, key, names):
    if type(row) is not dict:
        raise ValueError
    if key in row:
        name = row.pop(key)
        if (type(name) is not str or not 1 <= len(name) <= 128 or not name.isprintable()
                or name.strip() != name or name in names):
            raise ValueError
        names.add(name)


def _clash_node(row, names):
    """Consume only the supported fields. Never forward input dictionaries to a core."""
    _check_label(row, 'name', names)
    kind, host, port = row.pop('type'), row.pop('server'), row.pop('port')
    if type(port) is not int or row.pop('udp', False) is not False:
        raise ValueError
    if kind != 'ss' and row.pop('skip-cert-verify', False) is not False:
        raise ValueError
    if kind in ('vless', 'vmess', 'trojan') and row.pop('network', 'tcp') != 'tcp':
        raise ValueError

    method = user_id = None
    if kind in ('vless', 'vmess'):
        if row.pop('tls') is not True:
            raise ValueError
        sni, credential = row.pop('servername'), row.pop('uuid')
        if kind == 'vmess':
            alter_id = row.pop('alterId')
            if type(alter_id) is not int or alter_id != 0 or row.pop('cipher') != 'auto':
                raise ValueError
    elif kind in ('trojan', 'hysteria2', 'tuic'):
        sni, credential = row.pop('sni'), row.pop('password')
        if kind != 'trojan' and row.pop('alpn', ['h3']) != ['h3']:
            raise ValueError
        if kind == 'tuic':
            user_id = row.pop('uuid')
    elif kind == 'ss':
        sni = None
        method, credential = row.pop('cipher'), row.pop('password')
    else:
        raise ValueError
    if row:
        raise ValueError
    return _validated_node(kind, host, str(port), sni, credential, method, user_id)


def _sing_box_node(row, names):
    """Read only personal outbounds, checking unused fields at both levels."""
    _check_label(row, 'tag', names)
    kind, host, port = row.pop('type'), row.pop('server'), row.pop('server_port')
    if type(port) is not int or row.pop('network', 'tcp') != 'tcp':
        raise ValueError

    method = user_id = sni = None
    if kind == 'shadowsocks':
        kind = 'ss'
        method, credential = row.pop('method'), row.pop('password')
    elif kind in ('vless', 'vmess', 'trojan', 'hysteria2', 'tuic'):
        tls = row.pop('tls')
        if type(tls) is not dict or tls.pop('enabled') is not True or tls.pop('insecure', False) is not False:
            raise ValueError
        sni = tls.pop('server_name')
        if kind in ('hysteria2', 'tuic') and tls.pop('alpn', ['h3']) != ['h3']:
            raise ValueError
        if tls:
            raise ValueError
        credential = row.pop('uuid' if kind in ('vless', 'vmess') else 'password')
        if kind == 'tuic':
            user_id = row.pop('uuid')
        if kind == 'vmess':
            alter_id = row.pop('alter_id')
            if type(alter_id) is not int or alter_id != 0 or row.pop('security') != 'auto':
                raise ValueError
    else:
        raise ValueError
    if row:
        raise ValueError
    return _validated_node(kind, host, str(port), sni, credential, method, user_id)


def _single_record(values):
    if type(values) is not list or len(values) != 1 or type(values[0]) is not dict:
        raise ValueError
    return values[0]


def _xray_shadowsocks(settings):
    """Xray inline server or the single-server V2Ray wrapper, never both."""
    server = _single_record(settings['servers']) if settings.keys() == {'servers'} else settings
    level, email = server.pop('level', 0), server.pop('email', '')
    if (server.keys() != {'address', 'port', 'method', 'password'} or type(server['port']) is not int
            or type(level) is not int or level != 0
            or type(email) is not str or len(email) > 128 or not email.isprintable()):
        raise ValueError
    return _validated_node('ss', server['address'], str(server['port']), None,
                           server['password'], server['method'], None)


def _xray_node(row, names):
    """One explicit endpoint and credential, with no core defaults or overrides."""
    _check_label(row, 'tag', names)
    kind, settings = row['protocol'], row['settings']
    if type(settings) is not dict:
        raise ValueError
    if kind == 'shadowsocks':
        if row.keys() != {'protocol', 'settings'}:
            raise ValueError
        return _xray_shadowsocks(settings)
    if row.keys() != {'protocol', 'settings', 'streamSettings'}:
        raise ValueError
    stream = row['streamSettings']
    if (kind not in ('vless', 'vmess', 'trojan')
            or type(stream) is not dict or stream.keys() != {'network', 'security', 'tlsSettings'}
            or stream['network'] != 'tcp' or stream['security'] != 'tls'):
        raise ValueError
    tls = stream['tlsSettings']
    if (type(tls) is not dict or tls.keys() - {'serverName', 'allowInsecure'}
            or tls.get('allowInsecure', False) is not False):
        raise ValueError

    key = 'servers' if kind == 'trojan' else 'vnext'
    if settings.keys() != {key}:
        raise ValueError
    server = _single_record(settings[key])
    host, port = server.pop('address'), server.pop('port')
    if type(port) is not int:
        raise ValueError
    if kind == 'trojan':
        credential = server.pop('password')
    else:
        user = _single_record(server.pop('users'))
        credential = user.pop('id')
        if kind == 'vmess':
            alter_id = user.pop('alterId')
            if type(alter_id) is not int or alter_id != 0 or user.pop('security') != 'auto':
                raise ValueError
        elif user.pop('encryption') != 'none':
            raise ValueError
        if user:
            raise ValueError
    if server:
        raise ValueError
    return _validated_node(kind, host, str(port), tls['serverName'], credential, None, None)


def _sip008_nodes(document):
    """SIP008 v1 metadata identifies entries within this document only."""
    if (document.keys() - {'version', 'servers', 'bytes_used', 'bytes_remaining'}
            or type(document['version']) is not int or document['version'] != 1
            or 'bytes_remaining' in document and 'bytes_used' not in document):
        raise ValueError
    for field in ('bytes_used', 'bytes_remaining'):
        if field in document and (type(document[field]) is not int or document[field] < 0):
            raise ValueError
    rows = document['servers']
    if type(rows) is not list or not 1 <= len(rows) <= MAX_NODES:
        raise ValueError
    identities = set()
    nodes = []
    required = {'id', 'remarks', 'server', 'server_port', 'method', 'password'}
    for row in rows:
        if (type(row) is not dict or row.pop('plugin', '') != '' or row.pop('plugin_opts', '') != ''
                or row.keys() != required or type(row['server_port']) is not int):
            raise ValueError
        identity = _identity(row['id'])
        remarks = row['remarks']
        if (identity in identities or type(remarks) is not str or len(remarks) > 128
                or not remarks.isprintable()):
            raise ValueError
        identities.add(identity)
        nodes.append(_validated_node('ss', row['server'], str(row['server_port']), None,
                                     row['password'], row['method'], None))
    return tuple(nodes)


def _structured_nodes(text):
    if text.lstrip().startswith('{'):
        document = json.loads(text, object_pairs_hook=unique_fields)
        if 'servers' in document:
            return _sip008_nodes(document)
    else:
        from . import node_yaml as _node_yaml
        document = _node_yaml.loads(text, max_bytes=wireguard_profile.MAX_CONF_BYTES, max_nodes=MAX_NODES)
    if type(document) is not dict or len(document) != 1:
        raise ValueError
    (key, rows), = document.items()
    if type(rows) is not list or not 1 <= len(rows) <= MAX_NODES or type(rows[0]) is not dict:
        raise ValueError
    if key == 'proxies':
        decode = _clash_node
    elif key == 'outbounds':
        # Select one schema for the entire file. No per-row fallback or mixed dialects.
        decode = _xray_node if 'protocol' in rows[0] else _sing_box_node
    else:
        raise ValueError
    names = set()
    return tuple(decode(row, names) for row in rows)


def parse(raw):
    """Reject the entire file on unsupported or ambiguous input. Never echo source text."""
    try:
        if len(raw) > wireguard_profile.MAX_CONF_BYTES:
            raise ValueError
        text = raw.decode('utf-8-sig')
        if text.lstrip().startswith(('{', 'proxies:', '#')):
            nodes = _structured_nodes(text)
        else:
            text = text.strip()
            if '://' not in text:
                text = _decode(''.join(text.splitlines()))
            lines = text.splitlines()
            if not 1 <= len(lines) <= MAX_NODES:
                raise ValueError
            nodes = tuple(_node(line) for line in lines)
        if len(set(nodes)) != len(nodes):
            raise ValueError
        return nodes
    except (UnicodeError, RecursionError, TypeError, ValueError, KeyError, OverflowError):
        raise VpnError('invalid_node_list') from None


def combine(files):
    """Validate each list independently and number the first occurrence of each normalized node."""
    # Consume one file at a time so a rejected subscription stops later GETs.
    origins = {}
    count = size = source = 0
    for source, raw in enumerate(files, 1):
        size += len(raw)
        if source > MAX_NODES or size > wireguard_profile.MAX_CONF_BYTES:
            raise VpnError('invalid_node_list')
        nodes = parse(raw)
        count += len(nodes)
        if count > MAX_NODES:
            raise VpnError('invalid_node_list')
        for row, node in enumerate(nodes, 1):
            location = dict(source=source, source_row=row)
            if node in origins:
                origins[node].setdefault('duplicates', []).append(location)
            else:
                origins[node] = location
    if source < 2:
        raise VpnError('invalid_node_list')
    return tuple(origins), tuple(origins.values())


def render(node, target, port, password, *, address=None, platform=None):
    """Use the same node and destination restriction in a live port and a split profile."""
    names = hostnames(target)
    matches = ['DOMAIN,' + name for name in names]
    if address is not None:
        addresses = route_addresses(address, names)
        if node.server in addresses:
            raise VpnError('route_conflict')
        matches = ['IP-CIDR,' + ip + '/32,no-resolve' for ip in addresses]
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'log-level': 'silent', 'find-process-mode': 'off',
        'ipv6': False, 'tun': {'enable': False}, 'dns': {'enable': False},
        'geo-auto-update': False, 'profile': {'store-selected': False},
        'proxies': [node.outbound()],
        'rules': ['NETWORK,UDP,REJECT',
                  *(f'AND,(({match}),(DST-PORT,443)),Personal' for match in matches), 'MATCH,REJECT'],
    }
    if platform is None:
        if type(port) is not int or not 1024 <= port <= 65535 or not password:
            raise VpnError('invalid_ports')
        config.update({'mixed-port':port, 'authentication':['workbench:' + password]})
        return vpn_core._encode(config)
    if not address:
        raise VpnError('invalid_destination')
    config['tun'] = {
        'enable': True, 'device': 'pwbtun0', 'stack': 'gvisor', 'auto-route': True,
        'auto-redirect': False, 'auto-detect-interface': False, 'route-address': [ip + '/32' for ip in addresses],
    }
    return vpn_core._device_document(config, platform, whole_device=False)


def client_profile(node, target, port, client, password):
    """External mixed listener, restricted to the TLS hosts covered by the approval probes."""
    if client == 'mihomo':
        return render(node, target, port, password)
    if client != 'sing-box' or type(port) is not int or not 1024 <= port <= 65535 or not password:
        raise VpnError('invalid_client_selection')
    outbound = dict(type=node.kind, tag='Personal', server=node.server, server_port=node.port,
                    network='tcp')
    if node.kind == 'ss':
        outbound.update(type='shadowsocks', method=node.method, password=node.credential)
    else:
        outbound['tls'] = dict(enabled=True, server_name=node.sni, insecure=False)
    if node.kind in ('hysteria2', 'tuic'):
        outbound.update(password=node.credential)
        outbound['tls']['alpn'] = ['h3']
        if node.kind == 'tuic':
            outbound['uuid'] = node.user_id
    elif node.kind == 'trojan':
        outbound.update(password=node.credential)
    elif node.kind != 'ss':
        outbound.update(uuid=node.credential)
        if node.kind == 'vmess':
            outbound.update(security='auto', alter_id=0)
    return vpn_core._encode({
        'log': {'disabled': True},
        'inbounds': [dict(type='mixed', listen='127.0.0.1', listen_port=port,
                          users=[dict(username='workbench', password=password)])],
        'outbounds': [outbound],
        'route': {'rules': [
            dict(domain=list(hostnames(target)), network='tcp', port=443, action='route', outbound='Personal'),
            dict(action='reject'),
        ]},
    })
