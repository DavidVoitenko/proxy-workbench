"""What a node may hold, and the checks it passes before the core sees it.

Mihomo refuses a whole configuration when one outbound is wrong, so `make`
repeats the limits of the v1.19.35 outbounds: key lengths, ciphers, transports.
Keys the core does not know are ignored, as the core does. Keys it knows and
`model.Node` cannot hold are refused, so a node never loses a setting silently.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import re
import ssl
from urllib.parse import urlsplit

from . import modern, openvpn
from .model import IMPORT_FIELDS, LINES, MAX_ITEMS, MAX_TEXT, Node, UnblockError, host as check_host, port


#: What broken input raises inside the parsers. Callers replace it with a code.
BROKEN = (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError)


# --- Option types -----------------------------------------------------------

def _schema(text='', number='', flag='', switch='', texts='', **nested):
    """`switch` is a flag whose `false` differs from an absent value, `blank` such a text."""
    result = {key.replace('_', '-'): kind for key, kind in nested.items()}
    for kind, names in (('text', text), ('number', number), ('flag', flag), ('switch', switch), ('texts', texts)):
        result.update(dict.fromkeys(names.split(), kind))
    return result


def _kebab(name):
    """An Xray name in Mihomo's spelling: noGRPCHeader, sessionIDKey -> no-grpc-header, session-key."""
    words = re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '-', name)
    return words.lower().replace('session-id', 'session')


XHTTP = {name: _kebab(name) for name in (
    'headers noGRPCHeader xPaddingBytes xPaddingObfsMode xPaddingKey xPaddingHeader xPaddingPlacement xPaddingMethod '
    'uplinkHTTPMethod sessionIDPlacement sessionIDKey sessionIDTable sessionIDLength seqPlacement seqKey '
    'uplinkDataPlacement uplinkDataKey uplinkChunkSize scMaxEachPostBytes scMinPostsIntervalMs '
    'maxReceiveBufferPerStream').split()}
XMUX = {name: _kebab(name) for name in (
    'maxConcurrency maxConnections cMaxReuseTimes hMaxRequestTimes hMaxReusableSecs hKeepAlivePeriod').split()}
REALITY_NAMES = {'pbk': 'public-key', 'sid': 'short-id', 'spx': 'spider-x',
                  'support-x25519mlkem768': 'support-x25519mlkem768'}

_REALITY = _schema('public-key short-id spider-x', flag='support-x25519mlkem768')
_ECH = _schema('config query-server-name', flag='enable')
_REUSE = {**dict.fromkeys(XMUX.values(), 'text'), 'h-keep-alive-period': 'number'}
#: A download takes what is absent here from the upload side, so an empty text or a false flag has a meaning.
_DOWNLOAD = _schema('path host server servername client-fingerprint',
                    'port max-receive-buffer-per-stream', switch='tls skip-cert-verify', texts='alpn',
                    fingerprint='blank', name_cert_verify='blank', headers='map', reuse_settings=_REUSE,
                    ech_opts={**_ECH, 'enable': 'switch'}, reality_opts={**_REALITY, 'public-key': 'blank'})
_REALM = _schema('server-url token realm-id sni name-cert-verify fingerprint', flag='enable skip-cert-verify',
                 texts='stun-servers alpn')
#: What the official client asks when a link names no other STUN server.
_STUN = ('stun.nextcloud.com:3478', 'stun.sip.us:3478', 'global.stun.twilio.com:3478')
_PLUGINS = {
    'obfs': _schema('mode host'),
    'v2ray-plugin': _schema('mode host path fingerprint name-cert-verify', switch='mux', headers='map',
                            ech_opts=_ECH, flag='tls skip-cert-verify v2ray-http-upgrade v2ray-http-upgrade-fast-open'),
    'shadow-tls': _schema('host password fingerprint name-cert-verify', 'version', 'skip-cert-verify', texts='alpn'),
    'restls': _schema('host password version-hint restls-script fingerprint name-cert-verify',
                      flag='skip-cert-verify'),
}
_PLUGINS['gost-plugin'] = _PLUGINS['v2ray-plugin']
OPTIONS = _schema(
    'type server uuid password token username cipher flow encryption packet-encoding network servername sni '
    'client-fingerprint fingerprint name-cert-verify ip-version plugin ports hop-interval up down obfs '
    'obfs-password obfs-param protocol protocol-param auth auth-str psk userkey mode port-range transport '
    'multiplexing handshake-mode traffic-pattern ip ipv6 private-key public-key pre-shared-key '
    'private-key-passphrase udp-relay-mode congestion-controller '
    'proto dev data-ciphers-fallback comp-lzo ca cert key tls-auth key-direction tls-crypt tls-crypt-v2 '
    'bbr-profile aead-method padding-rate table-type custom-table multiplex server-key udp-mode',
    'alterId heartbeat-interval request-timeout max-udp-relay-packet-size max-open-streams mtu version '
    'persistent-keepalive idle-session-check-interval idle-session-timeout min-idle-session udp-over-tcp-version '
    'udp-over-stream-version obfs-min-packet-size obfs-max-packet-size insecure-concurrency idle-timeout tunnel-timeout '
    'ping ping-restart tran-window handshake-timeout cwnd max-connections min-streams max-streams keep-alive-interval '
    'max-datagram-frame-size recv-window-conn recv-window conns',
    'udp tfo mptcp tls skip-cert-verify global-padding authenticated-length udp-over-tcp disable-sni reduce-rtt '
    'fast-open remote-dns-resolve udp-over-stream reuse disable-reuse health-check quic zero-rtt disable-mtu-discovery',
    'enable-pure-downlink', texts='alpn dns allowed-ips host-key host-key-algorithms data-ciphers quic-versions custom-tables',
    peer_info='map', httpmask=_schema('mode host path-root multiplex', flag='disable tls'),
    port='raw', reserved='raw', plugin_opts='raw', obfs_opts='raw', headers='map', reality_opts=_REALITY,
    ech_opts=_ECH, realm_opts=_REALM, shadow_tls_opts=_schema('password', 'version'), mkcp_opts=_schema(
        'seed header', 'mtu tti uplink-capacity downlink-capacity write-buffer read-buffer', 'congestion'),
    ws_opts=_schema('path early-data-header-name', 'max-early-data',
                    'v2ray-http-upgrade v2ray-http-upgrade-fast-open', headers='map'),
    grpc_opts=_schema('grpc-service-name grpc-user-agent', 'ping-interval max-connections min-streams max-streams'),
    h2_opts=_schema('path', texts='host'),
    http_opts=_schema('method', texts='path', headers='lists'),
    xhttp_opts={**dict.fromkeys(XHTTP.values(), 'text'), **_schema(
        'path host mode', 'max-receive-buffer-per-stream', 'no-grpc-header x-padding-obfs-mode', headers='map',
        reuse_settings=_REUSE, download_settings=_DOWNLOAD)},
    ss_opts=_schema('method password', flag='enabled'),
    smux=_schema('protocol', 'max-connections min-streams max-streams', 'enabled padding statistic only-tcp',
                 brutal_opts=_schema('up down', flag='enabled')),
    amnezia_wg_option=_schema(
        'h1 h2 h3 h4 i1 i2 i3 i4 i5 j1 j2 j3 header-protection-key content-padding-addition rekey-after-time '
        'rekey-timeout reject-after-time keepalive-timeout max-handshake-attempts',
        'version jc jmin jmax s1 s2 s3 s4 itime', 'random-trailers disable-cookies'),
)
#: Settings of the v1.19.35 outbounds that change the connection and have no field in the model.
_CORE_ONLY = frozenset((
    'certificate private-key fingerprint name-cert-verify shadow-tls-opts restls-opts jls-opts tlsmirror-opts '
    'mekya-opts mkcp-opts realm-opts reality-opts ech-opts peers').split())
_NETWORKS = {'vless': ('tcp', 'ws', 'grpc', 'http', 'h2', 'xhttp'),
             'vmess': ('tcp', 'ws', 'grpc', 'http', 'h2', 'mkcp'), 'trojan': ('tcp', 'ws', 'grpc')}
_REQUIRED = {'vless': ('uuid',), 'vmess': ('uuid',), 'trojan': ('password',), 'ss': ('cipher',),
             'wireguard': ('private-key', 'public-key'), 'anytls': ('password',), 'ssh': ('username',),
             'ssr': ('cipher', 'password'), 'snell': ('psk',), 'mieru': ('username', 'password'),
             'trusttunnel': ('username', 'password'), 'shadowquic': ('username', 'password'), 'sudoku': ('key',)}
_BROWSERS = frozenset((
    'chrome firefox safari ios android edge 360 qq random randomized chrome120 firefox120 safari16 chrome_psk '
    'chrome_psk_shuffle chrome_padding_psk_shuffle chrome_pq chrome_pq_psk').split())
_CIPHERS = re.compile(
    r'none|aes-(?:128|192|256)-(?:gcm|ccm|ctr|cfb)|aes-(?:128|256)-gcm-siv|x?chacha(?:8|20)-ietf-poly1305|'
    r'rabbit128-poly1305|aegis-(?:128l|256)|aez-384|deoxys-ii-256-128|lea-(?:128|192|256)-gcm|ascon128a?|rc4-md5|'
    r'chacha20-ietf|x?chacha20')
#: Texts the core parses itself. A wrong one stops the whole configuration, a huge one the core.
_RANGES = ('uplink-chunk-size sc-max-each-post-bytes sc-min-posts-interval-ms session-length x-padding-bytes '
           'max-concurrency max-connections c-max-reuse-times h-max-request-times h-max-reusable-secs').split()
_RECORD = r'\d{1,4}(?:[?~]\d{1,4})?(?:<\d{1,2})?'
_FORMS = {key: re.compile(form) for keys, form in (
    (' '.join(_RANGES), r'\d{1,9}(?:-\d{1,9})?'), ('session-length', r'\d{1,3}(?:-\d{1,3})?'),
    ('x-padding-bytes', r'\d{1,5}(?:-\d{1,5})?'), ('h1 h2 h3 h4', r'\d{1,10}(?:-\d{1,10})?'),
    ('version-hint', '(?i:tls1[23])'), ('name-cert-verify sni servername', r'(?a:[\w.:-]{1,253})'),
    ('method', r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,32}"),
    ('restls-script', rf'{_RECORD}(?: *, *{_RECORD}){{0,63}}')) for key in keys.split()}
#: Object names of P-256, P-384 and P-521. Go reads an EC key only by the name of its curve.
_CURVES = tuple(map(bytes.fromhex, ('2a8648ce3d030107', '2b81040022', '2b81040023')))
_HEADER = re.compile(r"[\w!#$%&'*+.^`|~-]{1,128}", re.A)
_DNS = re.compile(r'(?:udp|tcp|tls|https|quic)://(?:[\w.-]+|\[[\da-fA-F:.]+\])(?::\d{1,5})?(?:/[\w./-]*)?', re.A)
_LENGTH, _KEY = r'(?:3[5-9]|[4-9]\d|[1-9]\d{2,3})', r'(?:[\w-]{43}|[\w-]{1579})'
#: Client padding as `probability-min-max` rows, then X25519 or ML-KEM keys.
_ENCRYPTION = re.compile(
    rf'mlkem768x25519plus\.(?:native|xorpub|random)\.[01]rtt\.(?:100-{_LENGTH}-{_LENGTH}\.'
    rf'(?:\d{{1,3}}-\d{{1,4}}-\d{{1,4}}\.){{0,11}})?({_KEY}(?:\.{_KEY})*)', re.A)
_CIPHER_NAMES = {'chacha20-poly1305': 'chacha20-ietf-poly1305', 'xchacha20-poly1305': 'xchacha20-ietf-poly1305',
                 'aead_aes_128_gcm': 'aes-128-gcm', 'aead_aes_256_gcm': 'aes-256-gcm',
                 'aead_chacha20_poly1305': 'chacha20-ietf-poly1305', 'plain': 'none'}
_BLAKE3 = {'2022-blake3-aes-128-gcm': 16, '2022-blake3-aes-256-gcm': 32, '2022-blake3-chacha20-poly1305': 32,
           '2022-blake3-chacha8-poly1305': 32, '2022-blake3-aes-128-ccm': 16, '2022-blake3-aes-256-ccm': 32}
_STREAM_CIPHERS = re.compile(r'none|dummy|rc4-md5|aes-(?:128|192|256)-c(?:tr|fb)|x?chacha20|chacha20-ietf')
_SSR = {'obfs': 'plain http_simple http_post random_head tls1.2_ticket_auth tls1.2_ticket_fastauth'.split(),
        'protocol': 'origin auth_sha1_v4 auth_aes128_md5 auth_aes128_sha1 auth_chain_a auth_chain_b'.split()}
_SNELL_LAYERS = {'http': 'obfs', 'tls': 'obfs', 'shadow-tls': 'shadow-tls', 'restls': 'restls'}
_KCP_HEADERS = {'none': '', 'noop': '', 'wechat': 'wechat-video', **{name: name for name in (
    '', 'srtp', 'utp', 'wechat-video', 'dtls', 'wireguard')}}
#: Limits of mKCP. The core divides by some of these and reserves memory for others.
_KCP = {'mtu': (576, 1460), 'tti': (10, 100), 'uplink-capacity': (1, 4095), 'downlink-capacity': (1, 4095),
        'write-buffer': (1, 1 << 28), 'read-buffer': (1, 1 << 28)}
#: Names of a Mieru client. The place of a name is its number in a standard link.
MIERU = {'multiplexing': [f'MULTIPLEXING_{name}' for name in ('DEFAULT', 'OFF', 'LOW', 'MIDDLE', 'HIGH')],
         'handshake-mode': [f'HANDSHAKE_{name}' for name in ('DEFAULT', 'STANDARD', 'NO_WAIT')]}
#: The largest numbers of a Mieru traffic pattern by message and field.
_PATTERN = {(3, 2): 100, (4, 3): 12, (4, 4): 12, (5, 1): 255, (5, 2): 255, (6, 1): 4, (6, 2): 240}
_VMESS = ('auto', 'none', 'zero', 'aes-128-cfb', 'aes-128-gcm', 'chacha20-poly1305')
#: The core reads its configuration as YAML, where one of these breaks the whole file.
_UNPRINTABLE = re.compile('[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff\ufeff\ufffe\uffff]')
#: Xray keeps the size of early data in the path, `/ws?ed=2048`.
EARLY = re.compile(r'(?<=[?&])ed=(\d{1,9})(?:&|$)')
_UUID = re.compile(r'[0-9a-f]{8}-?(?:[0-9a-f]{4}-?){3}[0-9a-f]{12}', re.I)
_WORDS = {**dict.fromkeys(('true', '1', 'yes', 'on'), True), **dict.fromkeys(('false', '0', 'no', 'off', ''), False)}


def on(value):
    return _WORDS.get(str(value).strip().lower(), False)


def _typed(value, kind, field):
    # What `Node.build` refuses anyway. An alias in a file can show one long value to every entry.
    if type(value) in (str, list, dict) and len(value) > (MAX_TEXT if type(value) is str else MAX_ITEMS):
        raise UnblockError('invalid_field', field)
    if isinstance(kind, dict):
        return _table(value, kind, field)
    if kind == 'raw':
        return value
    if kind in ('text', 'blank') and type(value) in (str, int):
        text = str(value)
        if _UNPRINTABLE.search(text):
            raise UnblockError('invalid_field', field)
        if field == 'uuid':                 # Any other text is a name that both cores hash as it is.
            return text.strip() if _UUID.fullmatch(text.strip()) else text
        if field in ('password', 'username', 'obfs-password', 'token', 'psk', 'userkey', 'auth-str', 'seed',
                     'protocol-param'):
            if '\n' in text:
                raise UnblockError('invalid_field', field)
            return text
        text, form = text.strip(' +' if field in _RANGES else None), _FORMS.get(field)
        if not text or (form.fullmatch(text) if form else '\n' not in text or field in LINES):
            return _ordered(text) if text and field in _RANGES else text
    if kind == 'number' and type(value) in (str, int, float):
        if type(value) is float and value.is_integer() or re.fullmatch(r'\s*-?\d{1,18}\s*', str(value)):
            value = int(value)
        if type(value) is int and (0 <= value < 1 << 31 or value == -1 and field == 'h-keep-alive-period'):
            return value
    if kind in ('flag', 'switch') and type(value) in (str, int, bool) and str(value).strip().lower() in _WORDS:
        return on(value)
    if kind == 'texts' and type(value) in (str, list):
        items = value.split(',') if type(value) is str else value
        return [text for text in (_typed(item, 'text', field) for item in items if item is not None) if text]
    if kind in ('map', 'lists') and type(value) is dict:
        inner = 'text' if kind == 'map' else 'texts'
        pairs = [(str(key).strip(), item[0] if kind == 'map' and type(item) is list and len(item) == 1 else item)
                 for key, item in value.items() if item is not None]
        if all(_HEADER.fullmatch(key) for key, _ in pairs):
            return {key: item for key, item in ((key, _typed(item, inner, field)) for key, item in pairs) if item}
    raise UnblockError('invalid_field', field)


def _ordered(text):
    """Xray reads `9-1` as `1-9`, the core refuses it. Zero is the default for both."""
    ends = [int(end) for end in text.split('-')]
    return '' if not max(ends) else text if ends == sorted(ends) else f'{ends[1]}-{ends[0]}'


def _table(value, schema, field):
    """Known keys with their own types. Empty values equal the core's defaults and are dropped."""
    if type(value) is not dict:
        raise UnblockError('invalid_field', field)
    if field == 'reality-opts':
        hybrid = modern.reality_flag(value)
        if hybrid is not None:
            value = {**value, modern.HYBRID: hybrid}
    if field == 'download-settings':
        value = modern.check_download(value)
    result = {}
    for key, item in value.items():
        key = str(key).replace('_', '-')
        kind = schema.get(key)
        if kind is None or item is None:
            continue
        item = _typed(item, kind, key)
        if item or kind in ('switch', 'blank'):
            result[key] = item
    return result


# --- Checks of one outbound -------------------------------------------------

def decode(text, *sizes):
    """Bytes of base64 in either alphabet, padded or not. None when it is broken or has another length."""
    text = re.sub(r'\s+', '', text).rstrip('=').replace('-', '+').replace('_', '/')
    try:
        raw = base64.b64decode(text + '=' * (-len(text) % 4), validate=True)
    except ValueError:
        return None
    return raw if not sizes or len(raw) in sizes else None


def key32(text, code, urlsafe=False):
    """A 32-byte key in the alphabet the core reads."""
    raw = decode(text, 32)
    if raw is None:
        raise UnblockError(code)
    return base64.urlsafe_b64encode(raw).decode().rstrip('=') if urlsafe else base64.b64encode(raw).decode()


def certificate_pin(rows):
    """A PEM certificate, whole or in lines, as the fingerprint that the core compares."""
    text = rows if type(rows) is str else '\n'.join(rows)
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(text.strip())).hexdigest()


def seconds(value):
    """`1m30s` in seconds."""
    if type(value) is int or value in (None, ''):
        return value
    units = {'ms': 0.001, 's': 1, 'm': 60, 'h': 3600}
    return int(sum(float(number) * units[unit] for number, unit in re.findall(r'(?<![\d.])([\d.]+)(ms|s|m|h)', value)))


def literal(text):
    """True for an IP address, `[ipv6]` included. The core refuses other brackets and names of interfaces."""
    inner = text[1:-1] if text[:1] == '[' and text[-1:] == ']' and ':' in text else text
    try:
        return bool(ipaddress.ip_address(inner)) and '%' not in text
    except ValueError:
        return False


def _check_tls(o, fields, always=False):
    """TLS keys of an outbound or of XHTTP download settings."""
    reality, ech = o.pop('reality-opts', {}), o.pop('ech-opts', {})
    if reality.get(modern.HYBRID) and not reality.get('public-key'):
        raise UnblockError('invalid_reality')
    if reality.get('public-key'):
        if o.get('tls') is False:
            raise UnblockError('invalid_reality')
        reality['public-key'] = key32(reality['public-key'], 'invalid_reality', urlsafe=True)
        if not re.fullmatch(r'(?:[0-9a-fA-F]{2}){0,8}', reality.get('short-id', '')):
            raise UnblockError('invalid_reality')
        o['reality-opts'], o['tls'] = reality, True
        if o.get('client-fingerprint', 'none').lower() == 'none':   # REALITY does not work without a browser hello.
            o['client-fingerprint'] = 'chrome'
    if always:
        o.pop('tls', None)
    pin = o.get('fingerprint')
    if pin in _BROWSERS and 'client-fingerprint' in fields:
        o.setdefault('client-fingerprint', o.pop('fingerprint'))
    elif pin:
        o['fingerprint'] = re.sub(r'[:\s-]', '', pin).lower()
        if not re.fullmatch('[0-9a-f]{64}', o['fingerprint']):
            raise UnblockError('invalid_pin')
    browser = o.get('client-fingerprint', 'none').lower()
    if browser == 'none':
        o.pop('client-fingerprint', None)
    else:                               # An unknown name would become a plain Go hello, which filters recognize.
        o['client-fingerprint'] = browser if browser in _BROWSERS else 'chrome'
    if ech.get('enable'):
        if 'config' in ech:
            raw = decode(ech['config'])
            if not raw:
                raise UnblockError('invalid_ech')
            ech = {'enable': True, 'config': base64.b64encode(raw).decode()}
        elif 'query-server-name' in ech:
            ech['query-server-name'] = check_host(ech['query-server-name'])
        o['ech-opts'] = ech


_ABSENT = {'reality-opts': {'public-key': ''}, 'ech-opts': {'enable': False}, 'fingerprint': '', 'name-cert-verify': ''}


def _check_transport(o):
    kind, net = o['type'], o.get('network', 'tcp').lower()
    net = {'raw': 'tcp', 'websocket': 'ws', 'splithttp': 'xhttp', 'kcp': 'mkcp'}.get(net, net)
    if net == 'httpupgrade':
        net = 'ws'
        o.setdefault('ws-opts', {})['v2ray-http-upgrade'] = True
    if net not in _NETWORKS[kind]:
        raise UnblockError('unsupported_transport')
    o['network'] = net
    if kind == 'trojan' and net == 'tcp':
        del o['network']
    if net in ('ws', 'mkcp') and 'public-key' in o.get('reality-opts', {}):
        raise UnblockError('unsupported_transport')     # The core would open plain TLS to the borrowed site.
    if net == 'ws' and kind == 'trojan':
        o.pop('alpn', None)             # The core offers this list as it is, and h2 cannot carry a WebSocket.
    if net == 'grpc':
        o.setdefault('grpc-opts', {}).setdefault('grpc-service-name', 'GunService')
    name, server = o.get('servername'), o.get('server')
    if net == 'ws' and kind != 'trojan' and o.get('tls') and name and name != server:
        headers = o.setdefault('ws-opts', {}).setdefault('headers', {})
        if not any(key.lower() == 'host' for key in headers):   # What the core sends. Other clients send the name.
            headers['Host'] = name if literal(server or '') else server
    ws = o.get('ws-opts', {})
    early = EARLY.search(ws.get('path', ''))
    if early:
        ws['path'] = EARLY.sub('', ws['path']).rstrip('?&') or '/'
        ws.setdefault('max-early-data', int(early[1]))
        ws.setdefault('early-data-header-name', 'Sec-WebSocket-Protocol')
    if ws.get('v2ray-http-upgrade') and ws.pop('max-early-data', None):
        ws['v2ray-http-upgrade-fast-open'] = True
    if not ws.get('max-early-data'):
        for name in ('max-early-data', 'early-data-header-name'):
            ws.pop(name, None)
    if ws.get('max-early-data') or ws.get('v2ray-http-upgrade-fast-open'):
        ws.setdefault('path', '/')
    if net == 'mkcp':
        _check_mkcp(o.get('mkcp-opts', {}))
    for other in ('ws', 'grpc', 'h2', 'http', 'xhttp', 'mkcp'):
        if other != net or not o.get(other + '-opts'):
            o.pop(other + '-opts', None)
    xhttp = o.get('xhttp-opts', {})
    down, mode, table = (xhttp.get(key) for key in ('download-settings', 'mode', 'session-table'))
    if mode not in (None, 'auto', 'packet-up', 'stream-up') and (mode != 'stream-one' or down):
        raise UnblockError('unsupported_transport')
    if table and table != 'uuid':           # Only the client needs these two. The core refuses a small choice of names.
        low, _, high = xhttp.get('session-length', '16-32').partition('-')
        if not table.isascii() or not int(low) or len(table) ** int(high or low) < 1 << 31:
            del xhttp['session-table']
    if down:
        # Said to be absent, or the core would use the key, the pin or the name of the other server.
        absent = {key: value for key, value in _ABSENT.items() if down.get(key) == value}
        _check_tls(down, _DOWNLOAD)
        if down.get('tls') is False:    # The core refuses to inherit REALITY without TLS, and the whole file with it.
            absent['reality-opts'] = _ABSENT['reality-opts']
        for key, value in absent.items():
            above = o.get(key) if o.get('tls') else None
            if above.get(next(iter(value))) if type(above) is dict else above:
                down[key] = value
            else:
                down.pop(key, None)
    if net == 'xhttp':
        modern.check_xhttp(o, down)
    if not down:                        # Nothing may be left of it, and then of the whole table.
        xhttp.pop('download-settings', None)
    if not xhttp:
        o.pop('xhttp-opts', None)


def _check_mkcp(kcp):
    header = _KCP_HEADERS.get(kcp.pop('header', '').lower())
    if header is None:                  # The core would send no header at all.
        raise UnblockError('unsupported_transport')
    if header:
        kcp['header'] = header
    for key, (low, high) in _KCP.items():
        if not low <= kcp.get(key, low) <= high:
            raise UnblockError('invalid_field', key)


def _check_vless(o):
    flow = o.pop('flow', '').lower()
    if flow.startswith('xtls-rprx-vision'):
        o['flow'] = 'xtls-rprx-vision'
    elif len(flow) >= 16:
        raise UnblockError('unsupported_flow')
    encryption = o.pop('encryption', 'none')
    if encryption != 'none':
        o['encryption'] = encryption
        form = _ENCRYPTION.fullmatch(encryption)
        if not form or not all(map(_reduced, map(decode, form[1].split('.')))):
            raise UnblockError('invalid_encryption')


def _reduced(key):
    """An ML-KEM key starts with 12-bit numbers below 3329. Go refuses any other."""
    return len(key) == 32 or all((key[i] | (key[i + 1] & 15) << 8) < 3329 and (key[i + 1] >> 4 | key[i + 2] << 4) < 3329
                                 for i in range(0, 1152, 3))


def _check_trojan(o):
    inner = o.pop('ss-opts', {})
    if inner.get('enabled'):
        if 'password' not in inner:
            raise UnblockError('invalid_credentials')
        if inner.get('method', 'aes-128-gcm').lower() not in ('aes-128-gcm', 'aes-256-gcm', 'chacha20-ietf-poly1305'):
            raise UnblockError('unsupported_cipher')
        o['ss-opts'] = inner


def _check_vmess(o):
    o.setdefault('alterId', 0)
    o['cipher'] = o.get('cipher', 'auto').lower()
    if o['cipher'] not in _VMESS:           # Xray reads an unknown name the same way.
        o['cipher'] = 'auto'


def _check_ss(o):
    cipher = o['cipher'].lower()
    cipher = o['cipher'] = _CIPHER_NAMES.get(cipher, cipher)
    if cipher in _BLAKE3:
        keys = [decode(key, _BLAKE3[cipher]) for key in o.get('password', '').split(':')]
        if None in keys or len(keys) > 1 and 'chacha' in cipher:
            raise UnblockError('invalid_credentials')
        o['password'] = ':'.join(base64.b64encode(key).decode() for key in keys)
    elif not _CIPHERS.fullmatch(cipher):
        raise UnblockError('unsupported_cipher')
    elif o.setdefault('password', '') == '' and cipher != 'none':
        raise UnblockError('invalid_credentials')
    if o.get('udp-over-tcp-version', 1) not in (1, 2):
        raise UnblockError('invalid_field', 'udp-over-tcp-version')
    name, opts = o.get('plugin'), o.pop('plugin-opts', None)
    if name is not None:
        o['plugin-opts'] = _layer(name, opts)


def _layer(name, opts):
    """Options of what wraps Shadowsocks or Snell."""
    if name not in _PLUGINS:
        raise UnblockError('unsupported_plugin')
    opts = _table(opts or {}, _PLUGINS[name], 'plugin-opts')
    _check_tls(opts, _PLUGINS[name])
    modes = {'obfs': 'http or tls', 'v2ray-plugin': 'websocket', 'gost-plugin': 'websocket'}.get(name)
    if modes and opts.setdefault('mode', modes) not in modes.split():
        raise UnblockError('unsupported_plugin')
    if (not modes and 'host' not in opts or opts.get('version', 1) not in (1, 2, 3)
            or name == 'restls' and not {'password', 'version-hint'} <= opts.keys()):
        raise UnblockError('invalid_plugin')
    return opts


def _check_ssr(o):
    o['cipher'] = o['cipher'].lower()
    if not _STREAM_CIPHERS.fullmatch(o['cipher']):
        raise UnblockError('unsupported_cipher')
    for key, code in (('obfs', 'unsupported_obfs'), ('protocol', 'unsupported_protocol')):
        # A server that also accepts plain Shadowsocks adds `_compatible` to the name.
        o[key] = o.get(key, _SSR[key][0]).lower().removesuffix('_compatible')
        if o[key] not in _SSR[key]:
            raise UnblockError(code)


def _check_snell(o):
    version = o.setdefault('version', 1)
    if not 1 <= version <= 6:
        raise UnblockError('unsupported_version')
    if version < 3:                     # The core stops when an old version is asked for UDP.
        o.pop('udp', None)
    if version < 4:
        o.pop('reuse', None)
    if o.get('mode') == 'default':
        del o['mode']
    if version < 6 and ('mode' in o or 'userkey' in o):
        raise UnblockError('unsupported_field', 'mode' if 'mode' in o else 'userkey')
    if version == 6 and not (12 <= len(o['psk'].encode()) <= 255 and len(o.get('userkey', '').encode()) <= 255):
        raise UnblockError('invalid_credentials')
    if o.get('mode', 'unshaped') not in ('unshaped', 'unsafe-raw'):
        raise UnblockError('invalid_field', 'mode')
    given = o.pop('obfs-opts', {})
    if type(given) is not dict:
        raise UnblockError('invalid_field', 'obfs-opts')
    layer = str(given.get('mode') or 'none')
    if layer in ('none', 'off'):
        return
    if layer not in _SNELL_LAYERS or version == 6 and _SNELL_LAYERS[layer] == 'obfs':
        raise UnblockError('unsupported_obfs')
    o['obfs-opts'] = {**_layer(_SNELL_LAYERS[layer], given), 'mode': layer}


def _check_mieru(o):
    o['transport'] = o.get('transport', 'TCP').upper()
    if o['transport'] not in ('TCP', 'UDP'):
        raise UnblockError('unsupported_transport')
    if max(len(o[key].encode()) for key in ('username', 'password')) > 64:
        raise UnblockError('invalid_credentials')
    for key, names in MIERU.items():
        if o.get(key, names[0]) not in names:
            raise UnblockError('invalid_field', key)
    if 'port-range' in o:               # The core takes one range or one port. `Node.outbound` leaves out the port.
        o['port-range'] = _ranges(o['port-range'])
        if ',' in o['port-range']:
            raise UnblockError('invalid_port')
        low, _, high = o['port-range'].partition('-')
        o['port'] = int(low)
        if high in ('', low):
            del o['port-range']
    if 'traffic-pattern' in o:
        raw = decode(o['traffic-pattern'])
        try:
            known = raw and _pattern(raw)
        except BROKEN:
            known = False
        if not known:
            raise UnblockError('invalid_field', 'traffic-pattern')
        o['traffic-pattern'] = base64.b64encode(raw).decode()


def wire(raw):
    """Values of a Protocol Buffers message by field number: integers and byte strings."""
    result, at = {}, 0

    def number():
        nonlocal at
        value = 0
        for shift in range(0, 70, 7):
            at += 1
            value |= (raw[at - 1] & 127) << shift
            if raw[at - 1] < 128:
                return value
        raise ValueError
    while at < len(raw):
        key = number()
        value = number()
        if key & 7 == 2:
            value, at = raw[at:at + value], at + value
        if key & 7 not in (0, 2) or at > len(raw) or not key >> 3:
            raise ValueError
        result.setdefault(key >> 3, []).append(value)
    return result


def _pattern(raw):
    """Whether the core reads this Mieru traffic pattern."""
    parts = wire(raw)
    for number in range(3, 7):
        if len(parts.get(number, ())) > 1:
            return False
        inner = wire(parts[number][0]) if number in parts else {}
        if any(type(value) is not int or value > _PATTERN.get((number, field), 1 << 31)
               for field, values in inner.items() for value in values if (number, field) != (4, 5)):
            return False
        if number == 4 and (max(inner.get(3, [0])) > min(inner.get(4, [12]))
                            or not all(re.fullmatch(rb'(?:[\da-fA-F]{2}){0,12}', text) for text in inner.get(5, ()))):
            return False
        if number == 6 and any(turn > 15 and turn % 16 for turn in inner.get(2, ())):
            return False
    return True


def _check_hysteria(o):
    """The first version. Its server needs both speeds, and the core stops without them."""
    if o.setdefault('protocol', 'udp') not in ('udp', 'wechat-video'):
        raise UnblockError('unsupported_transport')     # `faketcp` needs raw sockets.
    if o['protocol'] == 'udp':
        del o['protocol']
    for key in ('up', 'down'):
        speed = re.fullmatch(r'0*([1-9]\d{0,8})(?:\s*([KMGTkmgt]?)([Bb])ps)?', o.get(key, ''))
        if not speed or speed[2] == '' and speed[3] == 'b' and int(speed[1]) < 8:       # Less than a byte is nothing.
            raise UnblockError('invalid_field', key)
        unit = (speed[2] or '').upper() + (speed[3] or '')
        o[key] = speed[1] if unit in ('', 'Mb') else f'{speed[1]} {unit}ps'
    if 'auth' in o:                     # Base64 of the same secret. It wins over the text.
        raw = decode(o['auth'])
        if raw is None:
            raise UnblockError('invalid_credentials')
        o['auth'] = base64.b64encode(raw).decode()
        try:
            o['auth-str'] = _typed(raw.decode(), 'text', 'auth-str')
            del o['auth']
        except (UnblockError, ValueError):
            o.pop('auth-str', None)
    _check_hops(o)
    if not o.get('hop-interval', '1').isdigit():
        raise UnblockError('invalid_field', 'hop-interval')


def _check_realm_url(value):
    if (type(value) is not str or not value or '\\' in value
            or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value)):
        raise UnblockError('invalid_field', 'realm-opts')
    try:
        parsed = urlsplit(value)
        parsed_port = parsed.port
    except ValueError:
        raise UnblockError('invalid_field', 'realm-opts') from None
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment):
        raise UnblockError('invalid_field', 'realm-opts')
    try:
        check_host(parsed.hostname)
        if parsed_port is not None:
            port(parsed_port)
    except UnblockError:
        raise UnblockError('invalid_field', 'realm-opts') from None


def _check_stun_server(value):
    if (type(value) is not str or not value
            or any(ch in value for ch in '/?#@\\')
            or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value)):
        raise UnblockError('invalid_field', 'realm-opts')
    try:
        parsed = urlsplit(f'//{value}')
        parsed_port = parsed.port
    except ValueError:
        raise UnblockError('invalid_field', 'realm-opts') from None
    if not parsed.hostname:
        raise UnblockError('invalid_field', 'realm-opts')
    try:
        check_host(parsed.hostname)
        if parsed_port is not None:
            port(parsed_port)
    except UnblockError:
        raise UnblockError('invalid_field', 'realm-opts') from None


def _check_hysteria2(o):
    if o.get('obfs') == 'none':
        del o['obfs']
    if 'obfs' not in o:
        o.pop('obfs-password', None)
    elif o['obfs'] not in ('salamander', 'gecko'):
        raise UnblockError('unsupported_obfs')
    elif 'obfs-password' not in o:
        raise UnblockError('invalid_credentials')
    if o.get('obfs') != 'gecko':
        o.pop('obfs-min-packet-size', None)
        o.pop('obfs-max-packet-size', None)
    elif not 0 < o.get('obfs-min-packet-size', 512) <= o.get('obfs-max-packet-size', 1200) <= 2048:
        raise UnblockError('invalid_field', 'obfs-max-packet-size')
    realm = o.pop('realm-opts', {})
    if realm.get('enable'):             # The server is found through another one, so no port of its own is known.
        o.pop('ports', None)
        if 'realm-id' not in realm:
            raise UnblockError('invalid_field', 'realm-opts')
        _check_realm_url(realm.get('server-url', ''))
        realm.setdefault('stun-servers', list(_STUN))
        if type(realm['stun-servers']) is not list:
            raise UnblockError('invalid_field', 'realm-opts')
        for server in realm['stun-servers']:
            _check_stun_server(server)
        _check_tls(realm, _REALM)
        o['realm-opts'] = realm
    _check_hops(o)


def _check_hops(o):
    if 'ports' in o:
        o['ports'] = _ranges(o['ports'])
        o.setdefault('port', int(re.match(r'\d+', o['ports'])[0]))
    if 'hop-interval' in o:
        o['hop-interval'] = modern.hop_interval(o['hop-interval'])


def _check_tuic(o):
    if 'ip' in o:                       # The core dials this address and keeps the server as the name.
        o['sni'], o['server'] = o.get('sni', o['server']), o.pop('ip')
    if 'token' not in o and not (_UUID.fullmatch(o.get('uuid', '')) and 'password' in o):
        raise UnblockError('invalid_credentials')
    if not o.get('udp-over-stream'):
        o.pop('udp-over-stream-version', None)
    elif o.setdefault('udp-over-stream-version', 1) not in (1, 2):
        raise UnblockError('invalid_field', 'udp-over-stream-version')


def _check_wireguard(o):
    for key in ('private-key', 'public-key', 'pre-shared-key'):
        if key in o:
            o[key] = key32(o[key], 'invalid_credentials')
    try:
        if '%' in ''.join((o.get('ip', ''), o.get('ipv6', ''), *o.get('allowed-ips', ()))):
            raise ValueError            # The name of an interface.
        for key, version in (('ip', 4), ('ipv6', 6)):
            if key in o:
                local = ipaddress.ip_interface(o[key])
                if local.version != version:
                    raise ValueError
                o[key] = str(local.ip if local.network.prefixlen == local.max_prefixlen else local)
        if 'ip' not in o and 'ipv6' not in o:
            raise ValueError
        if 'allowed-ips' in o:
            o['allowed-ips'] = [str(ipaddress.ip_network(network, strict=False)) for network in o['allowed-ips']]
    except ValueError:
        raise UnblockError('invalid_address') from None
    reserved = o.pop('reserved', None) or []
    if type(reserved) is str:               # `1,2,3`, or base64 of three bytes.
        reserved = re.findall(r'\d+', reserved) if ',' in reserved else list(decode(reserved) or 'x')
    reserved = [_typed(item, 'number', 'reserved') for item in (reserved if type(reserved) is list else [None])]
    if len(reserved) not in (0, 3) or not all(0 <= item <= 255 for item in reserved):
        raise UnblockError('invalid_field', 'reserved')
    if any(reserved):
        o['reserved'] = reserved
    if not o.get('remote-dns-resolve'):     # Without it the core does not read the list.
        o.pop('dns', None)
    if not all(literal(item) or _DNS.fullmatch(item) for item in o.get('dns', ())):
        raise UnblockError('invalid_field', 'dns')
    awg = o.get('amnezia-wg-option', {})
    modern.check_awg(awg)
    if 'header-protection-key' in awg:
        awg['header-protection-key'] = key32(awg['header-protection-key'], 'invalid_credentials')


def _check_ssh(o):
    key = o.get('private-key')
    if key is not None:
        key = key.replace('\r', '')
        body = re.fullmatch(
            r'-----BEGIN ((?:OPENSSH |RSA |EC |DSA )?)PRIVATE KEY-----\n(.+)\n-----END \1PRIVATE KEY-----', key, re.S)
        sealed = _sealed(*body.groups()) if body else None
        if sealed is None:              # The core takes it for a file name, or stops.
            raise UnblockError('unsupported_key_file')
        if sealed and 'private-key-passphrase' not in o:
            raise UnblockError('key_passphrase_required')
        if not sealed:                  # The core refuses a passphrase that nothing needs.
            o.pop('private-key-passphrase', None)
        o['private-key'] = key + '\n'
    for kind, _, blob in (item.partition(' ') for item in o.get('host-key', ())):
        blob = decode(blob.split(' ')[0]) or b''
        if (not re.fullmatch(r'ssh-rsa|ssh-ed25519|ecdsa-sha2-nistp(?:256|384|521)', kind)
                or not blob.startswith(len(kind).to_bytes(4, 'big') + kind.encode())
                or len(blob) != 51 and kind == 'ssh-ed25519'):
            raise UnblockError('invalid_field', 'host-key')


def _sealed(kind, text):
    """Whether a private key needs a passphrase. None when it is cut or the core cannot read its kind."""
    raw, at, parts = decode(text) or b'', 15, []
    if 'ENCRYPTED' in text:
        return True
    if kind == 'OPENSSH ':
        for count in (0, 0, 0, 4, 0):   # Cipher, KDF, its options, then after a number the public and the private part.
            at += count + 4
            size = int.from_bytes(raw[at - 4:at], 'big')
            parts.append(raw[at:at + size])
            at += size
        if parts[0] != b'none':
            return True if raw.startswith(b'openssh-key-v1\0') and at <= len(raw) else None
        return False if at == len(raw) and parts[4][:4] == parts[4][4:8] else None
    extra = raw[1] & 127 if len(raw) > 40 and raw[1] > 127 else 0
    size = int.from_bytes(raw[2:2 + extra], 'big') if extra else raw[1] if len(raw) > 40 else 0
    curve = kind == 'EC ' or bytes.fromhex('2a8648ce3d0201') in raw
    if raw[:1] != b'0' or len(raw) != 2 + extra + size or curve and not any(name in raw for name in _CURVES):
        return None
    return False


_CHECKS = {'naive': modern.check_naive, 'openvpn': openvpn.check, 'trusttunnel': modern.check_trusttunnel,
           'shadowquic': modern.check_shadowquic, 'sudoku': modern.check_sudoku, 'vless': _check_vless, 'vmess': _check_vmess, 'trojan': _check_trojan, 'ss': _check_ss,
           'hysteria2': _check_hysteria2, 'tuic': _check_tuic, 'wireguard': _check_wireguard, 'ssh': _check_ssh,
           'hysteria': _check_hysteria, 'ssr': _check_ssr, 'snell': _check_snell, 'mieru': _check_mieru}


def _ranges(value):
    """`443,5000-6000` from the spellings used by links, sing-box and Clash files."""
    parts = []
    for item in re.split(r'[,;/\s]+', value.strip(',; ')):
        bounds = re.split('[-:]', item)
        if len(bounds) > 2 or port(bounds[0]) > port(bounds[-1]):
            raise UnblockError('invalid_port')
        parts.append('-'.join(bounds))
    return ','.join(parts[:28])             # The core takes no more. Any part of the ports is enough for hopping.


def make(options, name='', source='personal') -> Node:
    """A node with canonical options that the core accepts."""
    kind = options.get('type')
    if type(kind) is not str or kind not in IMPORT_FIELDS:
        raise UnblockError('unsupported_type')
    fields = IMPORT_FIELDS[kind]
    given = {str(key).replace('_', '-'): value for key, value in options.items()
             if value not in (None, '', False) or value is False and OPTIONS.get(str(key).replace('_', '-')) == 'switch'}
    if kind == 'naive':
        modern.naive_fields(given, fields | {'name', 'servername', 'dialer-proxy'})
    if 'shadow-tls-opts' in given and type(given['shadow-tls-opts']) is not dict:
        raise UnblockError('unsupported_field', 'shadow-tls-opts')
    own, other = ('servername', 'sni') if kind in ('vless', 'vmess') else ('sni', 'servername')
    if other in given:
        given.setdefault(own, given[other])
        del given[other]
    lost = sorted(_CORE_ONLY.intersection(given) - fields)
    if lost:
        raise UnblockError('unsupported_field', lost[0])
    o = _table({key: value for key, value in given.items() if key in fields}, OPTIONS, 'options')
    if any(not o.get(key) for key in _REQUIRED.get(kind, ())):
        raise UnblockError('invalid_credentials')
    if o.get('ip-version') not in (None, 'dual', 'ipv4', 'ipv6', 'ipv4-prefer', 'ipv6-prefer'):
        del o['ip-version']
    if o.get('packet-encoding') in ('packet', 'none'):
        o['packet-encoding'] = 'packetaddr' if o['packet-encoding'] == 'packet' else None
    if kind in ('hysteria2', 'tuic'):
        o['udp'] = None                 # QUIC always carries it. `Node.build` drops None.
    elif kind == 'hysteria':
        o['udp'] = True                 # The same, but `profile` knows this kind only by its option.
    if o.get('smux', {}).get('protocol', 'h2mux') not in ('h2mux', 'smux', 'yamux'):
        raise UnblockError('invalid_field', 'protocol')
    if kind in _CHECKS:
        _CHECKS[kind](o)
    _check_tls(o, fields, always=kind == 'trojan')
    if kind in _NETWORKS:
        _check_transport(o)
    if 'shadow-tls-opts' in given:
        modern.check_shadow(o)
    if kind in ('vless', 'vmess', 'http', 'socks5') and not o.get('tls'):
        if o.get('network') != 'xhttp' or o.get('alpn') != ['http/1.1']:    # XHTTP takes its version from here.
            o.pop('alpn', None)
        for key in ('skip-cert-verify', 'fingerprint', 'client-fingerprint', 'name-cert-verify', 'ech-opts', 'sni'):
            o.pop(key, None)
        if o.get('network') not in ('grpc', 'xhttp'):   # There it is also the HTTP authority.
            o.pop('servername', None)
    return Node.build(o, name or '', source)
