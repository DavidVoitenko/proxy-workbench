"""Hand a set of nodes to a phone: the text or file its client reads, a one-tap link and a QR code.

Pure functions, no network. `export` returns account data: show it to the person
who asked, never log it. A node the chosen client cannot use is listed in
`skipped` with a code instead of being changed or dropped silently.

Import schemes and limits come from the documentation or source of each client,
named in `Client.source` and read on 2026-12-22. Streisand and Shadowrocket
publish no import scheme of their own. `Client.hearsay` names the public page
that shows theirs, and a copy to paste is always offered beside such a link.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field, replace
import io
import ipaddress
import json
import re
from typing import NamedTuple
from urllib.parse import quote, urlsplit
import zipfile
import zlib

from ..nodes import profile
from proxy_workbench.base import project_sign
from ..nodes.model import FIELDS, Node, UnblockError, unique


TITLE = 'Workbench'
MAX_DEEPLINK = 8192                     # An Android intent carries more, a chat or a browser often does not.
_V2RAY = ('vless', 'vmess', 'trojan')
_ALL = frozenset(FIELDS)                # Clash clients run the same core as this program.
_SING_BOX = _ALL - {'ssr', 'snell', 'mieru'}
#: Fields of this computer's core that say nothing about the server or the account.
_LOCAL = ('tfo', 'mptcp', 'ip-version', 'smux')
_PACKAGE = re.compile(r'[A-Za-z]\w*(?:\.[A-Za-z]\w*)+', re.ASCII)


@dataclass(frozen=True)
class Core:
    """What the engine behind the links accepts. JSON and YAML clients do not need it."""

    refused: frozenset = frozenset()    # transports
    plugins: frozenset = frozenset()    # Shadowsocks plugins
    insecure: bool = True               # still accepts a certificate nobody signed
    encryption: bool = False            # VLESS encryption
    amnezia: bool = False               # AmneziaWG options
    pins: frozenset = frozenset()       # kinds whose link may pin a certificate
    names: frozenset = frozenset()      # kinds whose link may name another owner of the certificate, `vcn`
    ech: frozenset = frozenset()        # kinds whose link may carry ECH
    ciphers: frozenset | None = None
    lost: frozenset = frozenset()       # (kind, setting) its link reader drops without a word, see `_settings`


_PLUGINS = frozenset({'obfs', 'v2ray-plugin'})
_XRAY_CIPHERS = frozenset({
    'aes-128-gcm', 'aes-256-gcm', 'chacha20-ietf-poly1305', 'xchacha20-ietf-poly1305', 'none',
    '2022-blake3-aes-128-gcm', '2022-blake3-aes-256-gcm', '2022-blake3-chacha20-poly1305'})
# Xray removed the HTTP/2 transport and, in 2026, `allowInsecure`: such a node stops the whole core there.
XRAY = Core(frozenset({'h2'}), insecure=False, encryption=True, pins=frozenset({'vless', 'trojan', 'hysteria2'}),
            names=frozenset({*_V2RAY, 'hysteria2'}), ech=frozenset({'vless', 'trojan'}), ciphers=_XRAY_CIPHERS,
            # The v2rayN form of VMess has no place for the REALITY keys. Only Hiddify reads ours.
            lost=frozenset({('vmess', 'reality')}))
# Its own readers (client/core/utils/serialization) know neither the HTTP header of raw TCP, nor a flow
# without REALITY, nor the server name of a VMess link, nor the seed of mKCP.
AMNEZIA = replace(XRAY, refused=frozenset({'h2', 'http', 'xhttp', 'httpupgrade', 'mkcp'}), amnezia=True,
                  pins=frozenset(), names=frozenset(), ech=frozenset(),
                  lost=frozenset({('vmess', 'reality'), ('vmess', 'name'), ('vless', 'flow')}))
# sing-box has no mKCP. NekoBox would connect over plain TCP instead, and Hiddify 5.9.15 refuses the link.
NEKOBOX = Core(frozenset({'xhttp', 'mkcp'}), _PLUGINS, lost=frozenset({
    ('vmess', 'reality'), ('vmess', 'insecure'), ('hysteria2', 'gecko'), ('hysteria', 'disguise')}))
HIDDIFY = Core(frozenset({'mkcp'}), _PLUGINS, encryption=True, amnezia=True, pins=frozenset(_V2RAY),
               ech=frozenset(_V2RAY), lost=frozenset({('hysteria', 'disguise')}))
SHADOWROCKET = Core(plugins=_PLUGINS, encryption=True, lost=XRAY.lost)


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    install: tuple                      # (system, address) pairs, the publisher's own pages
    format: str                         # 'links', 'sing-box', 'clash', 'conf' or 'amnezia'
    kinds: frozenset
    source: str                         # where the scheme and the limits are written down
    core: Core = Core()
    unlinked: frozenset = frozenset()   # protocols it knows, without a documented way to import them
    subscribe: str | None = None        # deep link for an address: {raw}, {once}, {twice}, {name}
    direct: str | None = None           # deep link that carries the configuration itself
    direct_systems: tuple | None = None
    many: bool = False                  # the direct link may hold several nodes
    qr: bool = True                     # its scanner reads the configuration itself
    hop: str = 'mport'                  # where it looks for the port ranges of Hysteria
    socks: str = 'socks5'
    account: str | None = None          # how it reads a Shadowsocks account: 'plain', 'packed' or the usual way
    taps: frozenset = frozenset()       # kinds that a client of whole profiles also takes as pasted links
    hearsay: str | None = None          # where its import scheme is written down when the publisher does not

    @property
    def systems(self):
        return tuple(system for system, _ in self.install)


def _apple(number):
    return f'https://apps.apple.com/app/id{number}'


def _play(package):
    return 'https://play.google.com/store/apps/details?id=' + package


_CLIENTS = (
    Client('happ', 'Happ', (('ios', _apple(6504287215)),
                            ('android', 'https://github.com/Happ-proxy/happ-android/releases/latest'),
                            ('desktop', 'https://github.com/Happ-proxy/happ-desktop/releases/latest')),
           'links', frozenset({*_V2RAY, 'ss', 'socks5', 'hysteria2'}),
           # The address must stay unescaped: the publisher's fork of 3x-ui, commit 7ed14b0ff6.
           'https://www.happ.su/main/faq/adding-configuration-subscription', XRAY,
           # The same page: a deep link carries a subscription and a link of a server alike.
           subscribe='happ://add/{raw}', direct='happ://add/{raw}', hop='port', socks='socks'),
    Client('streisand', 'Streisand', (('ios', _apple(6450534064)),), 'links',
           frozenset({*_V2RAY, 'ss', 'hysteria2'}), _apple(6450534064), XRAY,
           unlinked=frozenset({'socks5', 'ssh', 'wireguard'}), subscribe='streisand://import/{raw}',
           hearsay='https://github.com/remnawave/subscription-page/blob/main/frontend/public/assets/app-config.json'),
    Client('v2raytun', 'v2RayTun', (('android', _play('com.v2raytun.android')),), 'links',
           frozenset({*_V2RAY, 'ss'}), 'https://docs.v2raytun.com/deep-link', XRAY,
           unlinked=frozenset({'socks5', 'wireguard'}), subscribe='v2raytun://import/{raw}',
           direct='v2raytun://import/{raw}'),
    Client('shadowrocket', 'Shadowrocket', (('ios', _apple(932747118)),), 'links',
           frozenset({*_V2RAY, 'ss', 'ssr', 'hysteria2', 'tuic', 'anytls'}), _apple(932747118), SHADOWROCKET,
           unlinked=frozenset({'socks5', 'http', 'ssh', 'wireguard', 'hysteria', 'mieru', 'snell'}),
           subscribe='shadowrocket://add/{raw}', direct='shadowrocket://add/{raw}',
           hearsay='https://github.com/LOWERTOP/Shadowrocket#url-scheme'),
    Client('hiddify', 'Hiddify', (('ios', _apple(6596777532)), ('android', _play('app.hiddify.com')),
                                  ('desktop', 'https://github.com/hiddify/hiddify-app/releases/latest')),
           'links', _SING_BOX | {'mieru'}, 'https://github.com/hiddify/hiddify-app/wiki/URL-Scheme', HIDDIFY,
           unlinked=frozenset({'snell'}),   # its publisher defines no link
           # Its reader leaves an account in base64 undecoded when the password has a dot or a comma.
           # The wiki promises the same for a single key, but 6.5.0 takes every such link for a subscription and fails to
           # download it (lib/features/profile/notifier/profile_notifier.dart). So a key goes in from the clipboard or the code.
           subscribe='hiddify://import/{raw}#{name}', hop='port', account='plain'),
    Client('karing', 'Karing', (('ios', _apple(6472431552)),
                                ('android', 'https://github.com/KaringX/karing/releases/latest'),
                                ('desktop', 'https://github.com/KaringX/karing/releases/latest')),
           'sing-box', _SING_BOX, 'https://github.com/KaringX/karing/blob/main/lib/screens/scheme_handler.dart',
           # `AddProfileByLinkOrContentScreen` gets the parameter and the scanned text: an address or the keys.
           subscribe='karing://install-config?url={twice}&name={name}',
           direct='karing://install-config?url={twice}&name={name}', many=True,
           taps=frozenset({*_V2RAY, 'ss', 'hysteria2', 'tuic'})),
    Client('sing-box', 'sing-box', (('ios', _apple(6785326793)), ('android', _play('io.nekohasekai.sfa'))),
           'sing-box', _SING_BOX, 'https://sing-box.sagernet.org/clients/general/',
           subscribe='sing-box://import-remote-profile?url={once}#{name}', qr=False),
    Client('clash-mi', 'Clash Mi', (('ios', _apple(6744321968)),
                                    ('android', 'https://github.com/KaringX/clashmi/releases/latest'),
                                    ('desktop', 'https://github.com/KaringX/clashmi/releases/latest')),
           'clash', _ALL, 'https://github.com/KaringX/clashmi/blob/main/lib/screens/scheme_handler.dart',
           subscribe='clashmi://install-config?url={twice}&name={name}', qr=False),
    Client('flclash', 'FlClash', (('android', 'https://github.com/chen08209/FlClash/releases/latest'),
                                  ('desktop', 'https://github.com/chen08209/FlClash/releases/latest')),
           'clash', _ALL, 'https://github.com/chen08209/FlClash#usage',
           subscribe='flclash://install-config?url={once}', qr=False),
    Client('clash-meta', 'Clash Meta for Android',
           (('android', 'https://github.com/MetaCubeX/ClashMetaForAndroid/releases/latest'),),
           'clash', _ALL, 'https://github.com/MetaCubeX/ClashMetaForAndroid#automation',
           subscribe='clashmeta://install-config?url={once}&name={name}', qr=False),
    Client('nekobox', 'NekoBox', (('android', 'https://github.com/MatsuriDayo/NekoBoxForAndroid/releases/latest'),),
           'links', frozenset({*_V2RAY, 'ss', 'hysteria', 'hysteria2', 'tuic', 'anytls', 'socks5', 'http'}),
           'https://github.com/MatsuriDayo/NekoBoxForAndroid/blob/main/app/src/main/java/io/nekohasekai/sagernet'
           '/ui/MainActivity.kt', NEKOBOX, unlinked=frozenset({'wireguard', 'ssh'}),
           subscribe='sn://subscription?url={once}&name={name}'),
    Client('v2rayng', 'v2rayNG', (('android', 'https://github.com/2dust/v2rayNG/releases/latest'),), 'links',
           frozenset({*_V2RAY, 'ss', 'hysteria2', 'socks5', 'wireguard'}),
           'https://github.com/2dust/v2rayNG/blob/master/V2rayNG/app/src/main/java/com/v2ray/ang/vm'
           '/UrlSchemeViewModel.kt', XRAY, unlinked=frozenset({'http'}),
           subscribe='v2rayng://install-config?url={twice}#{name}', direct='v2rayng://install-config?url={twice}',
           many=True, socks='socks'),
    Client('amneziavpn', 'AmneziaVPN', (('ios', _apple(1600529900)), ('android', _play('org.amnezia.vpn')),
                                        ('desktop', 'https://github.com/amnezia-vpn/amnezia-client/releases/latest')),
           'amnezia', frozenset({'wireguard', *_V2RAY, 'ss'}),
           'https://github.com/amnezia-vpn/amnezia-client/blob/dev/client/core/controllers/selfhosted'
           '/importController.cpp', AMNEZIA, direct='{raw}', account='packed',
           direct_systems=('android',)),    # only Android registers `vpn://`, elsewhere the key is pasted
    Client('amneziawg', 'AmneziaWG',
           (('ios', _apple(6478942365)), ('android', _play('org.amnezia.awg')),
            ('desktop', 'https://github.com/amnezia-vpn/amneziawg-windows-client/releases/latest')),
           'conf', frozenset({'wireguard'}),
           'https://github.com/amnezia-vpn/amneziawg-android/blob/master/tunnel/src/main/java/org/amnezia/awg'
           '/config/Interface.java', Core(amnezia=True)),
    Client('wireguard', 'WireGuard',
           (('ios', _apple(1441195209)), ('android', _play('com.wireguard.android')),
            ('desktop', 'https://www.wireguard.com/install/')),
           'conf', frozenset({'wireguard'}),
           'https://git.zx2c4.com/wireguard-apple/tree/Sources/Shared/Model/TunnelConfiguration%2BWgQuickConfig.swift'),
    # For the whole home. OpenClash puts its own ports, DNS and way into the core over those of the file (its
    # `yml_change.sh`), and a router with nothing but WireGuard knows neither AmneziaWG nor the reserved bytes.
    Client('router-openclash', 'OpenClash', (('router', 'https://github.com/vernesong/OpenClash/releases/latest'),),
           'clash', _ALL, 'https://github.com/vernesong/OpenClash/blob/master/luci-app-openclash/root/usr/share'
           '/openclash/yml_change.sh', qr=False),
    Client('router-wireguard', 'WireGuard', (('router', 'https://www.wireguard.com/install/'),), 'conf',
           frozenset({'wireguard'}), 'https://openwrt.org/docs/guide-user/services/vpn/wireguard/client', qr=False),
)
ROUTERS = tuple(item.id for item in _CLIENTS if item.systems == ('router',))
CLIENTS = {client.id: client for client in _CLIENTS}


def client(identifier) -> Client:
    found = CLIENTS.get(identifier) if type(identifier) is str else None
    if found is None:
        raise UnblockError('unknown_client')
    return found


def clients(system=None) -> list:
    """One row per application and system, ready for the interface."""
    return [dict(id=item.id, name=item.name, platform=platform, install_url=address, format=item.format,
                 kinds=sorted(item.kinds), source=item.source,
                 one_tap=bool(item.subscribe or item.direct))
            for item in _CLIENTS for platform, address in item.install if system in (None, platform)]


class Skip(NamedTuple):
    id: str                             # the node's public id
    code: str


class File(NamedTuple):
    name: str
    mime: str
    content: bytes

    def __repr__(self):
        return f'File({self.name!r}, <private>)'


@dataclass(frozen=True)
class Export:
    """What one client needs. Everything but `client`, `count` and `skipped` holds account data."""

    client: Client
    count: int
    skipped: tuple = ()
    links: tuple = field(default=(), repr=False)
    file: File | None = field(default=None, repr=False)
    qr: str | None = field(default=None, repr=False)
    deeplink: str | None = field(default=None, repr=False)

    def subscription(self) -> File:
        """The body a client expects from an address: base64 for lists of links, the file for the rest."""
        if self.client.format == 'links':
            body = base64.b64encode('\n'.join(self.links).encode())
            return File('subscription.txt', 'text/plain; charset=utf-8', body)
        if self.file is None or self.client.subscribe is None:
            raise UnblockError('no_subscription')
        return self.file

    def as_dict(self) -> dict:
        """The answer for the interface. It holds account data on purpose: this is what the person asked for."""
        shown = None
        if self.file is not None:
            text = not self.file.mime.startswith('application/zip')
            content = self.file.content.decode() if text else base64.b64encode(self.file.content).decode()
            shown = dict(name=self.file.name, content=content, encoding='text' if text else 'base64')
        return dict(client=self.client.id, format=self.client.format, count=self.count,
                    links=list(self.links) or None, deeplink=self.deeplink,
                    qr_svg=qr_svg(self.qr) if self.qr else None, file=shown,
                    skipped=[dict(id=item.id, code=item.code) for item in self.skipped])


def deeplink(identifier, url, name=TITLE) -> str | None:
    """The link that makes the application fetch `url`. None when its publisher documents no scheme."""
    item = client(identifier)
    try:
        parts = urlsplit(url)
        valid = (parts.scheme in ('http', 'https') and parts.hostname and not parts.fragment
                 and len(url) <= MAX_DEEPLINK and url.isascii() and not re.search(r'[\s"<>\\]', url))
    except (TypeError, ValueError, AttributeError):
        valid = False
    if not valid:
        raise UnblockError('invalid_url')
    return _fill(item.subscribe, url, name) if item.subscribe else None


def _fill(template, value, name=TITLE):
    once = quote(value, safe='')
    # v2rayNG, Karing and Clash Mi decode the parameter a second time after the URL parser did.
    return template.format(raw=value, once=once, twice=quote(once, safe=''), name=quote(name, safe=''))


# --- What a client can take --------------------------------------------------


_LOST = {'reality': 'unsupported_security', 'insecure': 'unsupported_security', 'name': 'unsupported_security',
         'flow': 'unsupported_flow', 'gecko': 'unsupported_obfs', 'disguise': 'unsupported_transport'}


def _settings(node):
    """What the connection needs and some link readers ignore."""
    o = node.options
    if o.get('obfs') == 'gecko':
        yield 'gecko'                   # NekoBox takes its password for the older `salamander`
    if node.kind == 'hysteria' and 'protocol' in o:
        yield 'disguise'                # packets that look like a WeChat call
    if node.security == 'reality':
        yield 'reality'
    elif node.security == 'tls':
        if o.get('skip-cert-verify') and not o.get('fingerprint'):
            yield 'insecure'
        if o.get('flow'):
            yield 'flow'
        headers = (o.get('ws-opts') or {}).get('headers') or {}
        if node.sni and node.sni != (headers.get('Host') or node.server):
            yield 'name'


def refusal(item, node) -> str | None:
    """Why this client cannot use the node, or None."""
    o, kind = node.options, node.kind
    if profile.is_local(node.server):
        return 'local_only'             # a helper on this computer
    if kind in item.unlinked:
        return 'no_import_form'
    if kind not in item.kinds:
        return 'unsupported_protocol'
    if item.format in ('clash', 'sing-box'):
        return None                     # the renderer of that format decides
    core, network = item.core, o.get('network', 'tcp')
    if network == 'ws' and o.get('ws-opts', {}).get('v2ray-http-upgrade'):
        network = 'httpupgrade'
    if network in core.refused or 'realm-opts' in o:    # no link reader knows `hysteria2+realm://`
        return 'unsupported_transport'
    if o.get('encryption') not in (None, '', 'none') and not core.encryption:
        return 'unsupported_encryption'
    if o.get('plugin') and o['plugin'] not in core.plugins:
        return 'unsupported_plugin'
    if kind == 'ss' and core.ciphers is not None and o.get('cipher') not in core.ciphers:
        return 'unsupported_cipher'
    if kind == 'tuic' and 'token' in o:
        return 'unsupported_version'
    if kind == 'ssh' and 'private-key' in o:
        return 'no_import_form'
    if kind == 'socks5' and o.get('tls'):
        return 'unsupported_tls'
    if o.get('fingerprint') and kind not in core.pins:
        return 'unsupported_pin'
    if o.get('name-cert-verify') and kind not in core.names:
        return 'unsupported_tls'        # it would look for the wrong name in the certificate and refuse the server
    if o.get('ech-opts', {}).get('enable') and kind not in core.ech:
        return 'unsupported_ech'
    needed = tuple(_settings(node))
    if 'insecure' in needed and not core.insecure:
        return 'insecure_tls_removed'
    for setting in needed:
        if (kind, setting) in core.lost:
            return _LOST[setting]
    if o.get('amnezia-wg-option') and not core.amnezia:
        return 'unsupported_amnezia'
    if item.format in ('conf', 'amnezia') and any(o.get('reserved') or ()):
        return 'unsupported_reserved'
    return None


def _portable(node):
    """The node as another device needs it."""
    o = {key: value for key, value in node.options.items() if key not in _LOCAL}
    if o.get('fingerprint'):
        o.pop('skip-cert-verify', None)     # the pin is the check, and Xray refuses the pair
    if profile.udp_default(node):
        o.setdefault('udp', True)           # Mihomo's default is off, which other clients never expect
    if node.kind == 'hysteria':
        from ..nodes.profile_singbox import _mbps

        # Whole megabits are the only form these readers know, and the protocol does not work without a speed.
        o.update({key: str(_mbps(o[key])) for key in ('up', 'down') if _mbps(o.get(key))})
    return Node.build(o, node.name, node.source)


def _common(node, ready):
    """The usual link. Making one costs a few parses, so `ready` keeps those of one comparison of clients."""
    from ..nodes.links import to_link

    found = ready.get(node.key)
    if found is None:
        try:
            found = to_link(node), None
        except UnblockError as exc:
            found = None, exc.code
        ready[node.key] = found
    if found[1]:
        raise UnblockError(found[1])
    return found[0]


def _link(item, node, ready):
    node = _portable(node)
    if node.kind == 'socks5' and item.socks == 'socks':
        # The v2rayN form: the account in base64. `socks5://` is unknown to these clients.
        login = f"{node.options.get('username', '')}:{node.options.get('password', '')}"
        user = '' if login == ':' else _packed(login) + '@'
        return f"socks://{user}{_authority(node.server)}:{node.port}#{quote(node.name, safe='')}"
    link = _common(node, ready)
    if node.kind == 'ss' and item.account:
        pair = node.options['cipher'], node.options.get('password', '')
        user = _packed(':'.join(pair)) if item.account == 'packed' else ':'.join(quote(part, safe='') for part in pair)
        return f"ss://{user}@{link.partition('@')[2]}"
    if node.kind == 'vmess' and node.options.get('skip-cert-verify'):
        # v2rayN calls it `insecure`, and that is the only name Hiddify reads here.
        body = dict(json.loads(base64.b64decode(link.removeprefix('vmess://'))), insecure='1')
        return 'vmess://' + base64.b64encode(json.dumps(body, ensure_ascii=False).encode()).decode()
    ports = node.options.get('ports')
    if node.kind in ('hysteria', 'hysteria2') and ports and item.hop == 'port':
        head, _, name = link.partition('#')
        address, _, query = head.partition('?')
        query = '&'.join(part for part in query.split('&') if not part.startswith('mport='))
        account, _, _ = address.rpartition(':')
        link = f'{account}:{ports}?{query}#{name}'
    return link


def _packed(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')


def _authority(server):
    return f'[{server}]' if ':' in server else server


# --- WireGuard files ---------------------------------------------------------

# amneziawg-tools, src/config.c. The second line came with AmneziaWG 3.
_AWG = ('Jc', 'Jmin', 'Jmax', 'S1', 'S2', 'S3', 'S4', 'H1', 'H2', 'H3', 'H4', 'I1', 'I2', 'I3', 'I4', 'I5',
        'HeaderProtectionKey', 'ContentPaddingAddition', 'RekeyAfterTime', 'RekeyTimeout', 'RejectAfterTime',
        'KeepaliveTimeout', 'MaxHandshakeAttempts', 'RandomTrailers', 'DisableCookies')


def _resolvers(o):
    """The file takes addresses, the core also DNS over HTTPS. AmneziaVPN looks for two of them."""
    found = []
    for item in o.get('dns') or ():
        try:
            found.append(str(ipaddress.ip_address(item)))
        except ValueError:
            continue
    return found or ['1.1.1.1', '8.8.8.8']  # the home router's resolver is unreachable in the tunnel


def wireguard_conf(node) -> str:
    """A `.conf` for AmneziaWG. Without the AmneziaWG options it is a plain WireGuard file."""
    o = node.options
    if node.kind != 'wireguard':
        raise UnblockError('unsupported_protocol')
    masking = {key.lower().replace('-', ''): {True: 'on', False: 'off'}[value] if type(value) is bool else value
               for key, value in (o.get('amnezia-wg-option') or {}).items()}
    masking.pop('version', None)        # Mihomo's own switch, the file has no such line
    known = {name.lower(): name for name in _AWG}
    if masking.keys() - known.keys():
        raise UnblockError('unsupported_amnezia')
    addresses = [str(o[key]) if '/' in str(o[key]) else f'{o[key]}/{size}'
                 for key, size in (('ip', 32), ('ipv6', 128)) if o.get(key)]
    if not addresses or not o.get('private-key') or not o.get('public-key'):
        raise UnblockError('invalid_credentials')
    lines = ['[Interface]', f"PrivateKey = {o['private-key']}", 'Address = ' + ', '.join(addresses),
             'DNS = ' + ', '.join(_resolvers(o))]
    if o.get('mtu'):
        lines.append(f"MTU = {o['mtu']}")
    lines += [f'{name} = {masking[key]}' for key, name in known.items() if key in masking]
    lines += ['', '[Peer]', f"PublicKey = {o['public-key']}"]
    if o.get('pre-shared-key'):
        lines.append(f"PresharedKey = {o['pre-shared-key']}")
    # `::/0` even without IPv6 inside: otherwise that traffic would leave past the tunnel.
    lines += ['AllowedIPs = ' + ', '.join(o.get('allowed-ips') or ('0.0.0.0/0', '::/0')),
              f'Endpoint = {_authority(node.server)}:{node.port}',
              f"PersistentKeepalive = {o.get('persistent-keepalive') or 25}"]
    # A line break of any kind inside a value would add settings to the file.
    if not all(line.isprintable() for line in lines):
        raise UnblockError('invalid_field')
    return '\n'.join(lines) + '\n'


def amnezia_key(text) -> str:
    """`vpn://` with Qt's qCompress: the length in four bytes, then zlib."""
    data = text.encode()
    packed = len(data).to_bytes(4, 'big') + zlib.compress(data, 8)
    return 'vpn://' + base64.urlsafe_b64encode(packed).decode().rstrip('=')


def _tunnel_names(nodes):
    """File names double as tunnel names there: at most 15 plain characters, all different."""
    result = []
    for number, node in enumerate(nodes, 1):
        stem = re.sub(r'[^A-Za-z0-9]+', '-', node.name).strip('-')[:11].strip('-') or 'node'
        result.append(f'{stem}-{number}'[-15:].lstrip('-'))
    return result


# --- Export ------------------------------------------------------------------

_MIME = {'txt': 'text/plain; charset=utf-8', 'json': 'application/json', 'yaml': 'application/yaml',
         'conf': 'application/octet-stream', 'zip': 'application/zip'}


def _file(name, content):
    return File(name, _MIME[name.rpartition('.')[2]], content if type(content) is bytes else content.encode())


def _profile(item, nodes, options, version=None):
    """A complete profile. Returns the file, how many nodes it holds and those it could not take."""
    links = profile.plan(nodes, options).links
    if item.format == 'clash':
        config = profile.build(nodes, options, mixed_port=7890)
        config.pop('tun', None)         # the application manages its own VPN
        # A field and not a comment: the profile is JSON inside YAML, and many readers take it as JSON.
        return _file('profile.yaml', profile.encode({**project_sign.field(), **config})), len(links), ()
    from ..nodes import profile_singbox

    rendered = profile_singbox.build(nodes, options, version=version)
    keys = {link.name: link.node.key[:16] for link in links}
    skipped = tuple(Skip(keys[entry.name], entry.code) for entry in rendered.skipped)
    body = json.dumps(rendered.config, ensure_ascii=False, indent=1).encode()
    return _file('profile.json', body), len(links) - len(skipped), skipped


def _packages(names):
    """Android package names. A program of this computer means nothing there, and its path may name the owner."""
    return tuple(name for name in names
                 if _PACKAGE.fullmatch(name.strip()) and not name.strip().lower().endswith(('.exe', '.app')))


def export(nodes, identifier, *, allow_public=False, options=None, ready=None, title=TITLE, version=None) -> Export:
    """Prepare the nodes for one client. `options` is a `profile.Options` for clients that take a full profile.

    Raises `nothing_supported` with the first reason when the client can use none of the nodes. `ready` is a
    dict to share between calls for the same nodes. It fills with links, so drop it with the last call.
    `title` is the name of the list in the application. Karing refuses a second list with the same name.
    `version` is the version of sing-box that asks, when it is known.
    """
    item, usable, skipped, ready = client(identifier), [], [], {} if ready is None else ready
    if options is not None and type(options) is not profile.Options:
        raise UnblockError('invalid_option')
    found = unique(nodes)
    if not found:
        raise UnblockError('no_nodes')
    for node in found:
        code = 'public_nodes_need_consent' if node.source == 'public' and not allow_public else refusal(item, node)
        if code:
            skipped.append(Skip(node.key[:16], code))
        else:
            usable.append(node)
    links, file, count, reason = [], None, 0, 'unsupported_by_client'
    if item.format in ('clash', 'sing-box') and usable:
        # Helpers and listeners of this computer do not exist on the phone.
        settings = options or profile.Options()
        settings = replace(settings, allow_public=allow_public, tun=False, lan=False, platform=None, fragment=None,
                           desync_port=None, local_apps=(), bypass_addresses=(), apps=_packages(settings.apps),
                           direct_apps=_packages(settings.direct_apps))
        try:
            file, count, refused = _profile(item, usable, settings, version)
            skipped += refused
            links = [] if refused else _taps(item, usable, ready)
        except UnblockError as exc:
            if exc.code != 'nothing_supported':
                raise
            reason = exc.detail or reason
    elif usable:
        files, taken = [], []
        for node in usable:
            try:
                if node.kind == 'wireguard' and item.format in ('conf', 'amnezia'):
                    text = wireguard_conf(node)
                    files.append(text)
                    if item.format == 'amnezia':
                        links.append(amnezia_key(text))
                else:
                    links.append(_link(item, node, ready))
                taken.append(node)
            except UnblockError as exc:
                skipped.append(Skip(node.key[:16], exc.code))
        usable, count = taken, len(taken)
        file = _bundle(item, usable, links, files)
    if not count:
        raise UnblockError('nothing_supported', skipped[0].code if skipped else reason)
    texts = files if item.format == 'conf' else links
    return Export(item, count, tuple(skipped), tuple(links), file, _scannable(item, usable, texts),
                  _direct(item, links, title))


def reads_any_list(item) -> bool:
    """Whether the client takes the address of any provider. sing-box and Clash clients want their own format there."""
    return item.subscribe is not None and (item.format == 'links' or bool(item.taps))


def export_address(url, identifier, *, title=TITLE, count=1) -> Export:
    """The address of a subscription for one client, which then renews the keys by itself. It opens the access too."""
    item = client(identifier)
    if not reads_any_list(item):
        raise UnblockError('no_subscription')
    link = deeplink(identifier, url, title)
    return Export(item, count, (), (url,), None, url if qr_fits(url) else None, link)


def _taps(item, nodes, ready):
    """The same nodes as links for a client that reads whole profiles and pasted links, or nothing.

    A link says less than a profile, so one node that would lose something keeps all of them in the file.
    """
    if not all(tappable(item, node) for node in nodes):
        return []
    try:
        return [_link(item, node, ready) for node in nodes]
    except UnblockError:
        return []


def tappable(item, node) -> bool:
    """Whether a client of whole profiles gets the same server from a link."""
    return refusal(replace(item, format='links', kinds=item.taps, core=NEKOBOX), node) is None


def _bundle(item, nodes, links, files):
    if item.format == 'links':
        return _file('links.txt', '\n'.join(links) + '\n') if links else None
    names = _tunnel_names([node for node in nodes if node.kind == 'wireguard'])
    if len(files) == 1:
        return _file(names[0] + '.conf', files[0])
    if not files or item.format == 'amnezia':
        return None                     # AmneziaVPN takes one configuration at a time
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, text in zip(names, files):
            archive.writestr(name + '.conf', text)
    return _file('tunnels.zip', packed.getvalue())


def _scannable(item, nodes, texts):
    """The text for a QR code. One node only: scanners differ in how they split a list."""
    if not item.qr or len(nodes) != 1 or not texts:
        return None
    text = texts[0]
    if item.format == 'amnezia':
        if nodes[0].kind != 'wireguard':
            return None                 # its scanner reads configuration files, not links
        text = wireguard_conf(nodes[0])
    return text if qr_fits(text) else None


def _direct(item, links, title=TITLE):
    if not item.direct or not links or (len(links) > 1 and not item.many):
        return None
    if item.format == 'amnezia' and not links[0].startswith('vpn://'):
        return None
    if '{raw}' in item.direct and '[' in links[0]:
        return None                     # a bracket is no part of a path: Hiddify gets `%5B` instead of IPv6
    result = _fill(item.direct, '\n'.join(links), title)
    return result if len(result) <= MAX_DEEPLINK else None


# --- QR ----------------------------------------------------------------------
# The encoder in the interface (`makeQR`) stops at 213 bytes. A REALITY link is
# about 300 bytes and an AmneziaWG file more, so this one reaches version 25.
# Level M while it fits, then L. ISO/IEC 18004, byte mode only.

_MAX_VERSION = 25
_LEVELS = (     # format bits, error codewords per block, blocks; one entry per version
    (0, (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28),
     (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21)),
    (1, (7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26),
     (1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12)),
)
_MASKS = (
    lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3,
    lambda r, c: (r // 2 + c // 3) % 2, lambda r, c: r * c % 2 + r * c % 3,
    lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2,
)


def _total_codewords(version):
    modules = (16 * version + 128) * version + 64
    if version > 1:
        aligned = version // 7 + 2
        modules -= (25 * aligned - 10) * aligned - 55
    return (modules - (36 if version > 6 else 0)) // 8


def _choose(length):
    for bits, errors, blocks in _LEVELS:
        for version in range(1, _MAX_VERSION + 1):
            data = _total_codewords(version) - errors[version - 1] * blocks[version - 1]
            if 4 + (8 if version < 10 else 16) + 8 * length <= 8 * data:
                return version, bits, errors[version - 1], blocks[version - 1], data
    return None


def qr_fits(text) -> bool:
    return bool(text) and _choose(len(text.encode())) is not None


def _powers():
    exp, value = [], 1
    for _ in range(255):
        exp.append(value)
        value = value << 1 ^ (0x11d if value & 128 else 0)
    return exp


_EXP = _powers()
_LOG = {value: power for power, value in enumerate(_EXP)}


def _multiply(a, b):
    return _EXP[(_LOG[a] + _LOG[b]) % 255] if a and b else 0


def _remainder(data, size):
    """Reed-Solomon error codewords."""
    divisor = [0] * (size - 1) + [1]
    root = 1
    for _ in range(size):
        for index in range(size):
            divisor[index] = _multiply(divisor[index], root) ^ (divisor[index + 1] if index + 1 < size else 0)
        root = _multiply(root, 2)
    result = [0] * size
    for byte in data:
        factor = byte ^ result[0]
        result = [old ^ _multiply(value, factor) for old, value in zip([*result[1:], 0], divisor)]
    return result


def _codewords(payload, version, error_size, blocks, capacity):
    width = 8 if version < 10 else 16
    bits = f'0100{len(payload):0{width}b}' + ''.join(f'{byte:08b}' for byte in payload)
    bits += '0' * min(4, capacity * 8 - len(bits))
    bits += '0' * (-len(bits) % 8)
    data = [int(bits[index:index + 8], 2) for index in range(0, len(bits), 8)]
    data += [0xec if index % 2 == 0 else 0x11 for index in range(capacity - len(data))]
    short, longer = divmod(capacity, blocks)
    parts, offset = [], 0
    for number in range(blocks):
        size = short + (number >= blocks - longer)
        parts.append(data[offset:offset + size])
        offset += size
    errors = [_remainder(part, error_size) for part in parts]
    return ([part[index] for index in range(short + 1) for part in parts if index < len(part)]
            + [part[index] for index in range(error_size) for part in errors])


def _check_bits(value, polynomial, size):
    rest = value
    for _ in range(size):
        rest = rest << 1 ^ (rest >> size - 1) * polynomial
    return value << size | rest


def _frame(version, level):
    """The fixed patterns. None marks a module that belongs to data."""
    size = version * 4 + 17
    grid = [[None] * size for _ in range(size)]

    def square(row, column, reach, rings):
        for r in range(max(0, row - reach), min(size, row + reach + 1)):
            for c in range(max(0, column - reach), min(size, column + reach + 1)):
                grid[r][c] = max(abs(r - row), abs(c - column)) in rings

    for index in range(size):
        grid[6][index] = grid[index][6] = index % 2 == 0
    centers = []
    if version > 1:
        count = version // 7 + 2
        step = (version * 8 + count * 3 + 5) // (count * 4 - 4) * 2
        centers = [6, *sorted(size - 7 - step * index for index in range(count - 1))]
    for row in centers:
        for column in centers:
            if (row, column) not in ((6, 6), (6, size - 7), (size - 7, 6)):
                square(row, column, 2, (0, 2))
    for row, column in ((3, 3), (3, size - 4), (size - 4, 3)):
        square(row, column, 4, (0, 1, 3))
    if version > 6:
        bits = _check_bits(version, 0x1f25, 12)
        for index in range(18):
            a, b = size - 11 + index % 3, index // 3
            grid[a][b] = grid[b][a] = bool(bits >> index & 1)
    _format(grid, level, 0)
    return grid


def _format(grid, level, mask):
    size = len(grid)
    bits = _check_bits(level << 3 | mask, 0x537, 10) ^ 0x5412
    first = [(row, 8) for row in (0, 1, 2, 3, 4, 5, 7, 8)] + [(8, column) for column in (7, 5, 4, 3, 2, 1, 0)]
    second = [(8, size - 1 - index) for index in range(8)] + [(size - 7 + index, 8) for index in range(7)]
    for index in range(15):
        for row, column in (first[index], second[index]):
            grid[row][column] = bool(bits >> index & 1)
    grid[size - 8][8] = True


def _penalty(grid):
    size, score = len(grid), 0
    lines = [''.join('1' if cell else '0' for cell in row) for row in grid]
    for line in (*lines, *map(''.join, zip(*lines))):
        score += sum(len(run) - 2 for run in re.findall('0{5,}|1{5,}', line))
        score += 40 * (len(re.findall('(?=10111010000)', line)) + len(re.findall('(?=00001011101)', line)))
    for above, below in zip(lines, lines[1:]):
        score += 3 * sum(above[c] == above[c + 1] == below[c] == below[c + 1] for c in range(size - 1))
    dark = sum(line.count('1') for line in lines)
    return score + 10 * (abs(dark * 20 - size * size * 10) // (size * size))


def qr_matrix(text) -> list:
    """Rows of booleans without the quiet zone. True is a dark module."""
    payload = text.encode()
    chosen = _choose(len(payload)) if payload else None
    if chosen is None:
        raise UnblockError('qr_too_long')
    version, level, error_size, blocks, capacity = chosen
    codewords = _codewords(payload, version, error_size, blocks, capacity)
    frame = _frame(version, level)
    size = len(frame)
    places, upward = [], True
    for right in (*range(size - 1, 6, -2), 5, 3, 1):
        for row in (range(size - 1, -1, -1) if upward else range(size)):
            places += [(row, column) for column in (right, right - 1) if frame[row][column] is None]
        upward = not upward
    best = None
    for number, mask in enumerate(_MASKS):
        grid = [list(row) for row in frame]
        for index, (row, column) in enumerate(places):
            dark = index < 8 * len(codewords) and codewords[index >> 3] >> 7 - (index & 7) & 1
            grid[row][column] = bool(dark) != (not mask(row, column))
        _format(grid, level, number)
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = score, grid
    return best[1]


def qr_svg(text) -> str:
    """A standalone SVG, black on white in every theme, with the quiet zone scanners need."""
    rows = qr_matrix(text)
    full, path = len(rows) + 8, []
    for y, row in enumerate(rows, 4):
        line = ''.join('1' if cell else '0' for cell in row)
        path += [f'M{found.start() + 4},{y}h{len(found[0])}v1h-{len(found[0])}z' for found in re.finditer('1+', line)]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {full} {full}" class="qr-svg" '
            f'shape-rendering="crispEdges"><path fill="#fff" d="M0,0h{full}v{full}h-{full}z"/>'
            f'<path fill="#000" d="{"".join(path)}"/></svg>')
