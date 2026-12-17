"""Private, explicitly approved TLS/TCP nodes. No general subscription or core-config parser."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import re
from urllib.parse import parse_qsl, unquote, urlsplit
from uuid import UUID

from . import proxytool, vpn_core, wireguard_profile
from .browser_origin import public_ipv4
from .route_policy import unique_fields
from .vpn_exits import VpnError


MAX_NODES = 8
_MAX_LINE = 4096


def hostname(value):
    if (type(value) is not str or '.' not in value or not wireguard_profile._hostname(value)
            or value != value.lower() or value.endswith(('.', '.onion')) or proxytool._is_blocked_source_hostname(value)):
        raise ValueError
    return value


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
    sni: str
    credential: str = field(repr=False)

    def outbound(self):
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


def _node(line):
    if not 1 <= len(line) <= _MAX_LINE or not line.isascii() or not line.isprintable() or ' ' in line or '\\' in line:
        raise ValueError
    kind, _, value = line.partition('://')
    if kind == 'vmess':
        host, port, sni, credential = _vmess(value)
    elif kind in ('vless', 'trojan'):
        host, port, sni, credential = _uri(line, kind)
    else:
        raise ValueError
    public_ipv4(host)
    hostname(sni)
    if not re.fullmatch('[1-9][0-9]{0,4}', port) or int(port) > 65535 or type(credential) is not str:
        raise ValueError
    if kind == 'trojan':
        if not re.fullmatch(r'[!-~]{12,128}', credential):
            raise ValueError
    else:
        identity = UUID(credential)
        if not identity.int or str(identity) != credential.lower():
            raise ValueError
        credential = str(identity)
    return Node(kind, host, int(port), sni, credential)


def parse(raw):
    """Reject the entire file on unsupported or ambiguous input. Never echo URI text."""
    try:
        text = raw.decode('utf-8-sig').strip()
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


def render(node, target, port, password, *, address=None, platform=None):
    """Use the same node and destination restriction in a live port and a split profile."""
    match = 'DOMAIN,' + hostname(target)
    if address is not None:
        match = 'IP-CIDR,' + public_ipv4(address) + '/32,no-resolve'
        if address == node.server:
            raise VpnError('route_conflict')
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'log-level': 'silent', 'find-process-mode': 'off',
        'ipv6': False, 'tun': {'enable': False}, 'dns': {'enable': False},
        'geo-auto-update': False, 'profile': {'store-selected': False},
        'proxies': [node.outbound()],
        'rules': ['NETWORK,UDP,REJECT', f'AND,(({match}),(DST-PORT,443)),Personal', 'MATCH,REJECT'],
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
        'auto-redirect': False, 'auto-detect-interface': False, 'route-address': [address + '/32'],
    }
    return vpn_core._device_document(config, platform, whole_device=False)


def client_profile(node, target, port, client, password):
    """External mixed listener, restricted to the same TLS host as the approval probe."""
    if client == 'mihomo':
        return render(node, target, port, password)
    if client != 'sing-box' or type(port) is not int or not 1024 <= port <= 65535 or not password:
        raise VpnError('invalid_client_selection')
    outbound = dict(type=node.kind, tag='Personal', server=node.server, server_port=node.port,
                    network='tcp', tls=dict(enabled=True, server_name=node.sni, insecure=False))
    if node.kind == 'trojan':
        outbound.update(password=node.credential)
    else:
        outbound.update(uuid=node.credential)
        if node.kind == 'vmess':
            outbound.update(security='auto', alter_id=0)
    return vpn_core._encode({
        'log': {'disabled': True},
        'inbounds': [dict(type='mixed', listen='127.0.0.1', listen_port=port,
                          users=[dict(username='workbench', password=password)])],
        'outbounds': [outbound],
        'route': {'rules': [
            dict(domain=[hostname(target)], network='tcp', port=443, action='route', outbound='Personal'),
            dict(action='reject'),
        ]},
    })
