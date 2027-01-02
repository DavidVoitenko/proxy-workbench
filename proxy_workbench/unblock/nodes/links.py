"""Share links of proxy clients, in both directions.

A link is turned into the option names of Mihomo, and `options.make` checks the
result. The names of the Xray proposal are also used for files, see `formats`.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from urllib.parse import quote, unquote, urlencode

from . import modern
from .model import IMPORT_FIELDS, Node, UnblockError
from .options import BROKEN, EARLY, MIERU, OPTIONS, REALITY_NAMES, XHTTP, XMUX, decode, key32, literal, make, on, wire


MAX_LINK = 64 * 1024
MAX_PORTS = 64                              # Nodes of one Mieru link.
#: Schemes of one node. `http` and `https` may also be a web page or a subscription.
SCHEMES = ('vless', 'vmess', 'trojan', 'ss', 'ssr', 'hysteria2', 'hy2', 'hysteria2+realm', 'hy2+realm',
           'hysteria2+realm+http', 'hy2+realm+http', 'hysteria', 'tuic', 'wireguard', 'wg', 'anytls', 'mierus',
           'mieru', 'socks5h', 'socks5', 'socks', 'https', 'http', 'ssh', 'awg', 'amneziawg',
           'naive', 'naive+https', 'naive+quic', 'tt')
_KINDS = {'hy2': 'hysteria2', 'wg': 'wireguard', 'https': 'http', 'socks': 'socks5', 'socks5h': 'socks5',
          'awg': 'wireguard', 'amneziawg': 'wireguard', 'naive+https': 'naive', 'naive+quic': 'naive', 'tt': 'trusttunnel'}
_PORTS = {'ssh': 22, 'hysteria2': 443, 'tuic': 443, 'anytls': 443, 'wireguard': 51820, 'naive': 443}
_XRAY = ('vless', 'vmess', 'trojan')
_UTLS = (*_XRAY, 'anytls')
_UDP = (*_XRAY, 'ss', 'ssr', 'mieru', 'anytls', 'wireguard')
_QUIC = ('hysteria', 'hysteria2', 'tuic')
_DOWN = {'address': 'server', 'port': 'port'}
_DOWN_TLS = {'serverName': 'servername', 'fingerprint': 'client-fingerprint', 'alpn': 'alpn',
             'allowInsecure': 'skip-cert-verify', 'pinnedPeerCertSha256': 'fingerprint'}
#: XHTTP of Xray without TLS. The core would start with HTTP/2 there, and a CDN does not answer that.
_PLAIN_HTTP = ['http/1.1']
_KCP = {'mtu': 'mtu', 'tti': 'tti', 'uplinkCapacity': 'uplink-capacity', 'downlinkCapacity': 'downlink-capacity',
        'congestion': 'congestion', 'seed': 'seed', 'headerType': 'header'}


# --- Parameters shared by links and Xray files ------------------------------

def security(o, q):
    """TLS settings from the parameter names of the Xray share link proposal."""
    kind = o['type']
    mode = str(q.get('security') or '').lower()
    mode = {'xtls': 'tls', 'true': 'tls', '1': 'tls', 'false': 'none', '0': 'none',
            '': 'reality' if q.get('pbk') else ''}.get(mode, mode)
    hybrid = modern.reality_flag(q)
    if mode != 'reality' and on(hybrid):
        raise UnblockError('invalid_reality')
    if mode == 'shadowtls' and kind in _UTLS:
        if q.get('pbk'):
            raise UnblockError('unsupported_security')
        o['shadow-tls-opts'] = {'password': q.get('shadow-tls-password'), 'version': q.get('shadow-tls-version', 3)}
    elif mode not in ('', 'none', 'tls', 'reality') or mode == 'none' and kind == 'trojan':
        raise UnblockError('unsupported_security')
    elif q.get('shadow-tls-password') or q.get('shadow-tls-version'):
        raise UnblockError('unsupported_security')
    o['sni'] = q.get('sni') or q.get('peer')
    if kind in ('vless', 'vmess'):
        if mode in ('', 'none'):
            return
        o['tls'] = True
    if mode == 'reality':
        if not q.get('pbk'):
            raise UnblockError('invalid_reality')
        o['reality-opts'] = {**_renamed(q, REALITY_NAMES), modern.HYBRID: hybrid}
    if kind in _UTLS:
        o['client-fingerprint'] = q.get('fp') or (None if q.get('utls') == '0' else 'chrome')
    o['alpn'] = q.get('alpn') or None
    pin = q.get('pcs') or q.get('pinSHA256') or q.get('hpkp')
    if pin:
        o['fingerprint'] = pin
    o['name-cert-verify'] = _certificate_name(q.get('vcn'), o['sni'], pin)
    if any(on(q.get(key)) for key in ('allowInsecure', 'insecure', 'allow_insecure', 'skip-cert-verify')):
        o['skip-cert-verify'] = True
    o['ech-opts'] = _ech(q.get('ech'))


def _certificate_name(names, given, pin):
    """The name to look for in the certificate when it is not the one sent. The core takes one."""
    names = [name.strip() for name in str(names or '').split(',') if name.strip()]
    if len(names) > 1 and not pin:
        raise UnblockError('unsupported_field', 'name-cert-verify')
    return names[0] if len(names) == 1 and names[0] != given else None


def _ech(text):
    """A base64 list, or `[domain+]dns-server` to look it up."""
    if not text:
        return None
    text, remote, _ = str(text).partition('://')
    return {'enable': True, ('query-server-name' if remote else 'config'): text.rpartition('+')[0] if remote else text}


def transport(o, q):
    """Stream settings from the parameter names of the Xray share link proposal."""
    net = str(q.get('type') or 'tcp').lower()
    net = {'raw': 'tcp', 'splithttp': 'xhttp', 'http': 'h2', 'websocket': 'ws', 'kcp': 'mkcp'}.get(net, net)
    if net == 'tcp' and q.get('headerType') == 'http':
        net = 'http'
    host, path, opts = q.get('host'), q.get('path'), {}
    headers = dict(q['headers']) if type(q.get('headers')) is dict else {}
    headers = {'Host' if key.lower() == 'host' else key: value for key, value in headers.items()}
    if host:
        headers['Host'] = host
    elif (net in ('ws', 'httpupgrade') and o['type'] != 'trojan' and o.get('tls')
          and o.get('sni') not in (None, '', o['server']) and 'Host' not in headers):
        headers['Host'] = o['sni']      # Xray's default. VLESS and VMess of the core would send the address.
    if net in ('ws', 'httpupgrade'):
        opts.update({'path': path, 'headers': headers, 'v2ray-http-upgrade': net == 'httpupgrade'})
        opts['max-early-data'] = q['ed'] if str(q.get('ed') or '').isdigit() else None
        opts['early-data-header-name'] = q.get('eh', 'Sec-WebSocket-Protocol')
    elif net == 'grpc':
        name = str(q.get('serviceName') or path or '')      # Xray: no name is a name, and `/a/b|c` holds two paths.
        opts['grpc-service-name'] = (name.split('|')[0] if name.startswith('/') else name) or '//Tun'
    elif net == 'h2':
        opts['path'], opts['host'] = path or '/', host
    elif net == 'http':
        opts.update({'path': path or '/', 'headers': headers, 'method': q.get('method')})
    elif net == 'mkcp':
        if o['type'] != 'vmess':        # The core has it for no other protocol.
            raise UnblockError('unsupported_transport')
        opts = _renamed(q, _KCP)
    elif net == 'xhttp':
        extra = q.get('extra') or {}
        opts = _xhttp_options(_json(extra) or {} if type(extra) is str else extra)
        opts.update({key: q[key] for key in ('path', 'host', 'mode') if q.get(key)})
        if not o.get('tls'):
            o['alpn'] = _PLAIN_HTTP
        elif o.get('alpn') and opts.get('download-settings', {}).get('tls'):
            opts['download-settings'].setdefault('alpn', 'h2')      # Not HTTP/3 because the upload side has it.
    o['network'] = 'ws' if net == 'httpupgrade' else net
    o[o['network'] + '-opts'] = opts


def _json(text):
    try:
        return json.loads(text)
    except ValueError:                      # Form encoding, where a space became a plus.
        return json.loads(text.replace('+', ' '))


def masks(o, given):
    """Xray's `finalmask`. Cut packets and noise need nothing from the server, other masks need the same one there."""
    for mask in (*(given.get('tcp') or ()), *(given.get('udp') or ())):
        kind, settings = mask.get('type'), mask.get('settings') or {}
        if kind == 'salamander' and o['type'] == 'hysteria2':
            low, _, high = str(_renamed(settings, {'packetSize': 'size'}).get('size', '')).partition('-')
            o.update({'obfs': 'gecko' if low else kind, 'obfs-password': settings['password'],
                      'obfs-min-packet-size': low, 'obfs-max-packet-size': high or low})
        elif kind == 'mkcp-legacy' and o.get('network') == 'mkcp':      # Xray names the seed and the header here.
            o['mkcp-opts'].update({'header': settings['header']} if settings.get('header') else
                                  {'seed': settings.get('value')})
        elif kind == 'realm' and o['type'] == 'hysteria2' and not settings.get('tlsConfig'):
            o['sni'] = o.get('sni') or o['server']
            _realm(o, settings['url'], settings.get('stunServers'))
        elif kind == 'udphop' and o['type'] == 'hysteria2' and not settings.get('remoteIPs'):
            o.update(_renamed(settings, {'remotePorts': 'ports', 'interval': 'hop-interval'}))
        elif kind not in ('fragment', 'noise'):
            raise UnblockError('unsupported_transport')


def _renamed(source, names):
    """Fields that are set, under other names. Xray writes a range as a number, `a-b` or an object."""
    values = {names[key]: source[key] for key in names if source.get(key) not in (None, '', False)}
    return {key: f"{value['from']}-{value['to']}" if type(value) is dict and 'from' in value else value
            for key, value in values.items()}


def _xhttp_options(extra):
    """Client fields of Xray's SplitHTTPConfig in Mihomo's spelling."""
    opts = _renamed({'sessionIDPlacement': extra.get('sessionPlacement'), 'sessionIDKey': extra.get('sessionKey'),
                     **extra}, XHTTP)
    opts['reuse-settings'] = _renamed(extra.get('xmux') or {}, XMUX)
    down = extra.get('downloadSettings')
    if down is None or down == {}:
        return opts
    mode = str(down.get('security') or 'none').lower()
    if mode not in ('none', 'tls', 'reality'):
        raise UnblockError('unsupported_security')
    if str(down.get('network') or 'xhttp').lower() not in ('xhttp', 'splithttp'):
        raise UnblockError('unsupported_transport')
    if 'port' in down:
        modern.check_download({'port': down['port']})
    inner, tls = down.get('xhttpSettings') or down.get('splithttpSettings') or {}, down.get(mode + 'Settings') or {}
    name = tls.get('serverName') or down.get('address')
    result = {**_xhttp_options({**(inner.get('extra') or inner), 'downloadSettings': None}), 'path': inner.get('path'),
              'host': inner.get('host') or name, **_renamed(down, _DOWN), 'tls': mode != 'none',
              # The core takes what is absent here from the upload side.
              'reality-opts': {'public-key': ''}, 'ech-opts': {'enable': False}, 'fingerprint': '',
              'name-cert-verify': ''}
    if mode == 'none':
        result['alpn'] = _PLAIN_HTTP
    else:
        result.update({'client-fingerprint': 'chrome', 'servername': name, 'skip-cert-verify': False,
                       **_renamed(tls, _DOWN_TLS)})
        names = tls.get('verifyPeerCertByName')
        result['name-cert-verify'] = _certificate_name(names, name, result['fingerprint']) or ''
        result['ech-opts'] = _ech(tls.get('echConfigList')) or result['ech-opts']
    if mode == 'reality':
        key = key32(tls.get('publicKey') or tls.get('password') or '', 'invalid_reality', urlsafe=True)
        result['reality-opts'] = {'public-key': key, 'short-id': tls.get('shortId'),
                                  modern.HYBRID: modern.reality_flag(tls)}
    opts['download-settings'] = result
    return opts


def _realm(o, link, stun):
    """`realm://token@host/name`: a server behind NAT, found through a meeting point."""
    scheme, _, rest = link.partition('://')
    token, _, rest = rest.rpartition('@')
    address, _, name = rest.partition('/')
    web = 'http' if scheme.endswith('+http') else 'https'
    o['server'], o['port'] = endpoint(address, '80' if web == 'http' else '443')
    o['realm-opts'] = {'enable': True, 'server-url': f'{web}://{address}', 'token': unquote(token),
                       'realm-id': unquote(name), 'stun-servers': stun}


def plugin(o, text):
    """A SIP003 plugin string: `name;key=value;flag` with backslash escapes."""
    name, *params = re.split(r'(?<!\\);', text)
    name = {'obfs-local': 'obfs', 'simple-obfs': 'obfs'}.get(name, name)
    opts = {}
    for param in filter(None, params):
        key, mark, value = param.partition('=')
        opts[key] = re.sub(r'\\(.)', r'\1', value) if mark else True
    if name == 'obfs':
        opts = {'mode': opts.get('obfs'), 'host': opts.get('obfs-host')}
    elif name == 'shadow-tls' and opts.get('version') == '3' and not opts.get('password'):
        raise UnblockError('invalid_plugin')
    elif name == 'v2ray-plugin':
        opts['mode'] = opts.get('mode') or opts.get('obfs')
        opts['host'] = opts.get('host') or opts.get('obfs-host')
        if type(opts.get('mux')) is str:    # A number of connections. Zero turns multiplexing off.
            opts['mux'] = opts['mux'] not in ('0', 'false')
        if opts.get('certRaw'):             # The one certificate to trust.
            opts['fingerprint'] = hashlib.sha256(decode(opts['certRaw']) or b'').hexdigest()
    o['plugin'], o['plugin-opts'] = name, opts


# --- Reading a link ---------------------------------------------------------

#: Link names of options that are copied as they are.
_NAMES = {'congestion-control': 'congestion-controller', 'zero-rtt-handshake': 'reduce-rtt', 'upmbps': 'up',
          'downmbps': 'down', 'mport': 'ports', 'obfspassword': 'obfs-password', 'publickey': 'public-key',
          'presharedkey': 'pre-shared-key', 'psk': 'pre-shared-key', 'privatekey': 'private-key',
          'allowedips': 'allowed-ips', 'keepalive': 'persistent-keepalive', 'fastopen': 'tfo',
          'persistentkeepalive': 'persistent-keepalive', 'uot': 'udp-over-tcp', 'packetencoding': 'packet-encoding'}
_COPIED = tuple(key for key, kind in OPTIONS.items() if type(kind) is str and kind != 'map' and key not in (
    'type server port uuid password token username cipher alterId flow encryption network tls servername sni alpn '
    'client-fingerprint fingerprint name-cert-verify skip-cert-verify plugin plugin-opts ip ipv6 auth auth-str '
    'port-range transport').split())


def shadowsocks_query(o, q):
    if q.get('plugin'):
        plugin(o, q['plugin'])
    elif q.get('shadow-tls'):           # Shadowrocket keeps the outer server here.
        outer = json.loads(decode(q['shadow-tls']))
        o['plugin'] = 'shadow-tls'
        o['plugin-opts'] = {key: outer.get(key) for key in ('host', 'password', 'version')}
        o['server'], o['port'] = outer.get('address') or o['server'], outer.get('port') or o['port']
    elif (q.get('type') not in (None, '', 'tcp', 'raw') or q.get('security') not in (None, '', 'none')
          or q.get('headerType') == 'http'):
        # Xray's WebSocket Shadowsocks is v2ray-plugin without multiplexing and early data.
        path = EARLY.sub('', q.get('path') or '').rstrip('?&')
        if (q.get('type') not in ('ws', 'httpupgrade') or q.get('security') not in (None, '', 'none', 'tls')
                or q.get('sni') and q['sni'] != (q.get('host') or q['sni'])):
            raise UnblockError('unsupported_transport')
        o['plugin'] = 'v2ray-plugin'
        o['plugin-opts'] = {'mode': 'websocket', 'host': q.get('host') or q.get('sni'), 'path': path, 'mux': False,
                            'tls': q.get('security') == 'tls', 'v2ray-http-upgrade': q['type'] == 'httpupgrade',
                            'skip-cert-verify': on(q.get('allowInsecure')) or on(q.get('insecure'))}
    if q.get('fp'):
        o['client-fingerprint'] = q['fp']


def _shadowrocket(q):
    """Names used by Shadowrocket and old Quantumult links."""
    host = q.get('obfsParam', '')
    if host.startswith('{'):
        host = json.loads(host).get('Host', '')
    names = {'websocket': 'ws', 'none': 'tcp', 'http': 'tcp'}
    result = {'host': host, 'headerType': 'http' if q.get('obfs') == 'http' else '',
              'type': names.get(q.get('obfs'), q.get('obfs')) or 'tcp',
              'security': ('reality' if q.get('pbk') else 'tls') if on(q.get('tls')) else 'none',
              'flow': 'xtls-rprx-vision' if q.get('xtls') == '2' else ''}
    return {**{key: value for key, value in result.items() if value}, **q}


def resolvers(text):
    """The addresses of a DNS line. Its other entries are search domains."""
    return [item for item in re.split(r'[\s,]+', text or '') if literal(item)]


def endpoint(text, default=None):
    """Host and port text of `host:port`, `[ipv6]:port` or a host alone."""
    match = re.fullmatch(r'(\[[^\]]*\]|[^:\[\]]*)(?::(.*))?', text.strip())
    if not match:
        raise UnblockError('invalid_server')
    return match[1], match[2] or default


def _pairs(text):
    """Percent-decoding only. Unescaped keys keep their `+`."""
    parts = text.replace('&amp;', '&').split('&', 256)
    if len(parts) > 256:
        raise UnblockError('invalid_link')
    return [(unquote(key), unquote(value)) for key, _, value in (part.partition('=') for part in parts if part)]


def _vmess_json(text, name):
    item = {key: str(int(value) if type(value) is float else value) for key, value in json.loads(text).items()
            if type(value) in (str, int, bool, float)}
    q = {**item, 'type': item.get('net'), 'headerType': item.get('type'), 'security': item.get('tls'),
         'sni': item.get('sni') or item.get('serverName')}
    if item.get('verify_cert') in ('0', 'false', 'False'):
        q['allowInsecure'] = '1'
    if item.get('net') in ('kcp', 'mkcp'):
        q.setdefault('seed', item.get('path'))
    o = {'type': 'vmess', 'server': item.get('add'), 'port': (item.get('port') or '').strip(),
         'uuid': item.get('id'), 'alterId': item.get('aid') or 0, 'cipher': item.get('scy') or 'auto'}
    return _finish(o, q, name or item.get('ps') or item.get('remarks'))


def _ssr_link(body, name):
    """`host:port:protocol:method:obfs:password/?params` in base64, the texts inside in base64 again."""
    head, _, tail = (decode(body) or decode(body.rstrip('/'))).decode().partition('?')
    server, number, protocol, cipher, obfs, password = head.strip().removesuffix('/').rsplit(':', 5)
    q = dict(_pairs(tail))
    obfs_param, protocol_param, title = (decode(q.pop(key, '').replace(' ', '+')).decode()
                                         for key in ('obfsparam', 'protoparam', 'remarks'))
    return _finish({'type': 'ssr', 'server': server, 'port': number, 'protocol': protocol, 'cipher': cipher,
                    'obfs': obfs, 'password': decode(password).decode(), 'obfs-param': obfs_param,
                    'protocol-param': protocol_param}, q, name or title)


def _mieru_link(body, query, name):
    """A simple link. It may list several ports, each with its protocol, and the core takes one."""
    user, _, address = body.rpartition('@')
    username, _, password = (unquote(part) for part in user.partition(':'))
    server, number = endpoint(address.partition('/')[0])
    pairs = _pairs(query)
    ports, protocols = ([value for key, value in pairs if key == wanted] for wanted in ('port', 'protocol'))
    ports = ports or [number]
    if len(ports) > MAX_PORTS:
        raise UnblockError('too_many_nodes')
    name = name or dict(pairs).get('profile', '').removeprefix('default')
    return [_finish({'type': 'mieru', 'server': server, 'username': username, 'password': password, 'port-range': port,
                     'transport': protocol}, dict(pairs), name)
            for port, protocol in zip(ports, protocols or ['TCP'] * len(ports), strict=True)]


def _mieru_config(raw, name):
    """A standard link: the whole configuration of a client, see `clientcfg.proto` of Mieru."""
    result = []
    for profile in map(wire, wire(raw).get(1, ())):
        user, title = wire(profile[2][0]), profile[1][0].decode().removeprefix('default')
        o = {'type': 'mieru', 'udp': True, 'username': user[1][0].decode(), 'password': user[2][0].decode()}
        if 5 in profile:
            o['multiplexing'] = MIERU['multiplexing'][wire(profile[5][0]).get(1, [0])[0]]
        if 6 in profile:
            o['handshake-mode'] = MIERU['handshake-mode'][profile[6][0]]
        if 7 in profile:
            o['traffic-pattern'] = base64.b64encode(profile[7][0]).decode()
        for server in map(wire, profile[3]):
            for binding in map(wire, server[3]):
                if len(result) == MAX_PORTS:
                    raise UnblockError('too_many_nodes')
                port = binding[3][0].decode() if 3 in binding else binding[1][0]
                result.append(make({**o, 'server': (server.get(2) or server[1])[0].decode(), 'port-range': port,
                                    'transport': {1: 'UDP', 2: 'TCP'}[binding[2][0]]}, name or title))
    return result


#: Numbers of a TrustTunnel link: https://github.com/TrustTunnel/TrustTunnel/blob/master/DEEP_LINK.md
_TRUST = {'version': 0, 'hostname': 1, 'address': 2, 'sni': 3, 'username': 5, 'password': 6, 'unchecked': 7,
          'certificate': 8, 'protocol': 9, 'prefix': 11, 'name': 12, 'subscription': 14, 'secret': 15, 'hello': 16}
#: How the hello of the client looks, by number. An empty name is a client that does not pose as a browser.
_HELLOS = ('chrome', 'chrome', 'safari', 'firefox', 'android', 'none', 'none')


def _trust_fields(raw):
    """Values by number. Sizes are written as in QUIC, and an unknown number is passed over."""
    result, at = {}, 0

    def number():
        nonlocal at
        size = 1 << (raw[at] >> 6)
        if at + size > len(raw):
            raise ValueError
        value, at = int.from_bytes(raw[at:at + size], 'big') & ((1 << 8 * size - 2) - 1), at + size
        return value
    while at < len(raw):
        tag, size = number(), number()
        if at + size > len(raw):
            raise ValueError
        result.setdefault(tag, []).append(raw[at:at + size])
        at += size
    return result


def _trust_pin(der):
    """Certificates one after another. A single one is pinned itself, of a chain the one that signs the others."""
    rows, at = [], 0
    while at < len(der):
        if at + 1 >= len(der) or der[at] != 48 or der[at + 1] == 0x80:
            raise ValueError
        extra = der[at + 1] & 127 if der[at + 1] > 127 else 0
        if extra > 3 or at + 2 + extra > len(der):
            raise ValueError
        size = 2 + extra + (int.from_bytes(der[at + 2:at + 2 + extra], 'big') if extra else der[at + 1])
        if at + size > len(der):
            raise ValueError
        rows.append(der[at:at + size])
        at += size
    return hashlib.sha256(rows[-1]).hexdigest()


def _trust_link(text, name):
    """`tt://?` and one packed row of fields. A server with several addresses gives a node for each."""
    given = _trust_fields(decode(text))

    def last(field, default=''):
        return given[_TRUST[field]][-1].decode() if _TRUST[field] in given else default
    if given.get(0) and int.from_bytes(given[0][-1], 'big') > 2:
        raise UnblockError('unsupported_version')
    if not all(_TRUST[field] in given for field in ('hostname', 'address', 'username', 'password')):
        raise UnblockError('subscription_link' if _TRUST['subscription'] in given else 'invalid_credentials')
    if _TRUST['prefix'] in given or _TRUST['secret'] in given:      # The server lets in only a hello marked with these.
        raise UnblockError('unsupported_field', 'client-random')
    protocol = given.get(_TRUST['protocol'], [b'\1'])[-1]
    if protocol not in (b'\1', b'\2'):
        raise UnblockError('unsupported_protocol')
    hello = given.get(_TRUST['hello'], [b'\0'])[-1]
    if len(hello) != 1 or hello[0] >= len(_HELLOS):
        raise UnblockError('invalid_link')
    host, sni = last('hostname'), last('sni')
    o = {'type': 'trusttunnel', 'username': last('username'), 'password': last('password'), 'sni': sni or host,
         'quic': protocol == b'\2', 'health-check': True,
         'client-fingerprint': _HELLOS[hello[0]]}
    if sni and sni != host:                 # The certificate still carries the real name.
        o['name-cert-verify'] = host
    if given.get(_TRUST['unchecked'], [b'\0'])[-1] == b'\1':
        o['skip-cert-verify'] = True
    elif given.get(_TRUST['certificate'], [b''])[-1]:
        o['fingerprint'] = _trust_pin(given[_TRUST['certificate']][-1])
    result = []
    for item in dict.fromkeys(given[_TRUST['address']]):
        server, number = endpoint(item.decode(), 443)
        result.append(make({**o, 'server': server, 'port': number}, name or last('name') or host))
        if len(result) == MAX_PORTS:
            break
    return result


def _export_trust(node):
    """The reverse of `_trust_link`. A pin has no place in the link, there the whole certificate stands."""
    o = node.options
    host = o.get('name-cert-verify') or o.get('sni') or node.server
    server = f'[{node.server}]' if ':' in node.server else node.server
    rows = [('version', b'\1'), ('hostname', host), ('address', f'{server}:{node.port}'),
            ('sni', o['sni'] if o.get('sni') not in (None, host) else ''), ('username', o['username']),
            ('password', o['password']), ('unchecked', b'\1' if o.get('skip-cert-verify') else b''),
            ('protocol', b'\2' if o.get('quic') else b'\1'), ('name', node.name)]
    if o.get('client-fingerprint', 'chrome') != 'chrome' or 'client-fingerprint' not in o and not o.get('quic'):
        rows.append(('hello', bytes([{'safari': 2, 'firefox': 3, 'android': 4}.get(o.get('client-fingerprint'), 6)])))
    result = b''
    for field, value in rows:
        value = value.encode() if type(value) is str else value
        if value:
            size = len(value).to_bytes(1, 'big') if len(value) < 64 else (len(value) | 1 << 14).to_bytes(2, 'big')
            result += bytes([_TRUST[field]]) + size + value
    return 'tt://?' + base64.urlsafe_b64encode(result).decode().rstrip('=')


def _account(o, q, user):
    """The part before `@`. Passwords may hold a colon, so only the first one splits."""
    kind, plain = o['type'], unquote(user, errors='strict')
    if ':' not in user and kind in ('ss', 'socks5', 'tuic'):
        packed = (decode(plain) or b'').decode('utf-8', 'replace') if ':' not in plain else ''
        if ':' in packed and packed.isprintable() and '\ufffd' not in packed:
            plain = packed
        user = quote(plain, safe=':')
    first, colon, second = (unquote(part) for part in user.partition(':'))
    if kind == 'ss':
        if not colon:
            raise UnblockError('invalid_credentials')
        o['cipher'], o['password'] = first, second
    elif kind == 'tuic':
        o.update({'uuid': first, 'password': second} if colon else {'token': first})
    elif kind in ('http', 'socks5', 'ssh', 'naive'):
        o['username'], o['password'] = first, second
    elif kind in ('vless', 'vmess'):    # Shadowrocket puts the cipher first.
        o['uuid'] = second or first
        if second:
            q.setdefault('scy', first)
    else:
        o['private-key' if kind == 'wireguard' else 'password'] = plain


def _finish(o, q, name):
    kind = o['type']
    if kind == 'vless':
        o['flow'], o['encryption'] = q.get('flow'), q.get('encryption')
    elif kind == 'vmess':
        o.setdefault('cipher', q.get('scy') or q.get('encryption') or 'auto')
        o.setdefault('alterId', q.get('aid') or q.get('alterId') or 0)
    elif kind == 'wireguard':
        lower = {key.lower(): value for key, value in q.items()}
        for address in filter(None, ','.join(lower.get(key, '') for key in ('address', 'ip', 'ipv6')).split(',')):
            o.setdefault('ipv6' if ':' in address else 'ip', address.strip())
        awg = {key: value for key, value in lower.items() if key in OPTIONS['amnezia-wg-option']}
        o['amnezia-wg-option'] = awg or None
        o['dns'] = [item for item in (lower.get('dns') or '').split(',') if literal(item) or '://' in item]
        o['remote-dns-resolve'] = bool(o['dns'])
    elif kind == 'ss':
        shadowsocks_query(o, q)
    elif kind == 'naive':
        modern.naive_fields(q, {'sni', 'ech', 'insecure-concurrency', 'idle-timeout', 'tunnel-timeout',
                                'udp', 'uot', 'udp-over-tcp', 'udp-over-tcp-version', 'ip-version', 'tfo', 'mptcp',
                                'remark', 'remarks'})
        o.update({'sni': q.get('sni'), 'ech-opts': _ech(q.get('ech'))})
    elif kind == 'hysteria':
        o['auth-str'] = q.get('auth') or q.get('auth_str') or o.get('password')
        o['obfs'] = q.get('obfsParam') or (q.get('obfs') if q.get('obfs') not in ('xplus', 'none', 'plain') else None)
    if kind in _UTLS or kind in _QUIC or o.get('tls'):
        security(o, q)
    if kind in _XRAY:
        transport(o, q)
    if (q.get('fm') or '').lstrip().startswith('{'):
        masks(o, _json(q['fm']))
    for key, value in q.items():
        key = key.lower().replace('_', '-')
        key = _NAMES.get(key, key)
        if key in _COPIED and key in IMPORT_FIELDS[kind] and value != '':
            o.setdefault(key, value)
    if kind in _UDP:
        o.setdefault('udp', True)
    if kind == 'vmess':
        o.setdefault('packet-encoding', 'xudp')
    return make(o, name or q.get('remarks') or q.get('remark'))


def _parse(text):
    if type(text) is not str or len(text) > MAX_LINK:
        raise UnblockError('invalid_link')
    scheme, mark, body = text.strip().partition('://')
    scheme = scheme.lower()
    kind = _KINDS.get(scheme, scheme)
    if not mark or re.search(r'[\x00-\x1f\x7f]', body):
        raise UnblockError('invalid_link')
    if scheme not in SCHEMES:
        raise UnblockError('unsupported_type')
    body, _, fragment = body.partition('#')
    body, _, query = body.partition('?')
    pairs = _pairs(query)
    name, q = unquote(fragment), dict(pairs)
    if kind in _UTLS and len(q) != len(pairs):
        modern.reality_flag(pairs)     # A duplicate parameter must not hide a required signature.
    if kind == 'ssr':
        return _ssr_link(body, name)
    if kind == 'trusttunnel':
        return _trust_link(query or body, name)
    if kind == 'mieru':
        return _mieru_config(decode(body), name)
    if kind == 'mierus':
        return _mieru_link(body, query, name)
    if '+' in kind:
        o = {'type': 'hysteria2', 'password': q.pop('auth', None)}
        _realm(o, f'{scheme}://{body}', [value for key, value in pairs if key == 'stun'])
        return _finish(o, q, name)
    if '@' not in body and (kind in ('vless', 'vmess', 'ss') or kind == 'socks5' and ':' not in body):
        plain = (decode(unquote(body)) or decode(unquote(body).rstrip('/'))).decode()
        if plain.lstrip().startswith('{'):
            return _vmess_json(plain, name)
        user, at, address = plain.rpartition('@')
        user = quote(user, safe=':')
        q = _shadowrocket(q) if kind != 'ss' else q
    else:
        user, at, address = body.rpartition('@')
        address, _, path = address.partition('/')
        if kind == 'naive' and (not at or path):
            raise UnblockError('unsupported_type' if not at else 'invalid_link')
        if kind == 'http' and (path or not re.search(r':\d+$', address)):
            raise UnblockError('subscription_link')
    if not at and kind not in ('http', 'socks5', 'hysteria', 'hysteria2', 'wireguard'):
        raise UnblockError('invalid_credentials')
    server, number = endpoint(address, _PORTS.get(kind))
    o = {'type': kind, 'server': server, 'port': number}
    if kind == 'naive':
        o['protocol'] = 'quic' if scheme == 'naive+quic' else 'https'
    if kind in ('hysteria', 'hysteria2') and not str(number or 0).isdigit():
        o['ports'], o['port'] = number, re.split('[,;:-]', number)[0]
    if kind in ('http', 'socks5'):
        o['tls'] = scheme == 'https' or on(q.get('tls'))
    if at:
        _account(o, q, user)
    return _finish(o, q, name)


def parse_links(text: str) -> list:
    """Every node of one share link. Only a Mieru link holds several.

    A failure carries a code and a field name, never the text.
    """
    try:
        nodes = _parse(text)
        if nodes:
            return nodes if type(nodes) is list else [nodes]
        code, detail = 'invalid_link', None
    except UnblockError as exc:
        code, detail = exc.code, exc.detail
    except BROKEN:
        code, detail = 'invalid_link', None
    raise UnblockError(code, detail)


def parse_link(text: str) -> Node:
    """One share link, or the first node of it."""
    return parse_links(text)[0]


# --- Writing a link ---------------------------------------------------------

def _xhttp_extra(opts):
    """The reverse of `_xhttp_options`."""
    extra = _renamed(opts, {field: key for key, field in XHTTP.items()})
    if 'reuse-settings' in opts:
        extra['xmux'] = _renamed(opts['reuse-settings'], {field: key for key, field in XMUX.items()})
    down = opts.get('download-settings')
    if down:
        reality = down.get('reality-opts', {}).get('public-key') and down['reality-opts']
        mode = 'reality' if reality else 'tls' if down.get('tls') else 'none'
        tls = _renamed({**down, 'ech': _ech_text(down.get('ech-opts', {}))}, {
            **{field: key for key, field in _DOWN_TLS.items()}, 'name-cert-verify': 'verifyPeerCertByName',
            'ech': 'echConfigList'})
        if reality:
            tls.update(publicKey=reality['public-key'], shortId=reality.get('short-id', ''))
            if reality.get(modern.HYBRID):
                tls['supportX25519MLKEM768'] = True
        extra['downloadSettings'] = {
            **_renamed(down, {field: key for key, field in _DOWN.items()}), 'network': 'xhttp', 'security': mode,
            **({mode + 'Settings': tls} if mode != 'none' else {}), 'xhttpSettings': {
                **{key: down[key] for key in ('path', 'host') if key in down}, **_xhttp_extra(
                    {key: value for key, value in down.items() if key != 'download-settings'})}}
    return extra


def _transport_params(o, q):
    net = o.get('network', 'tcp')
    opts = o.get(net + '-opts', {})
    host = opts.get('headers', {}).get('Host') if net in ('ws', 'http') else opts.get('host')
    path = opts.get('path', '')
    if net == 'ws':
        size = opts.get('max-early-data')
        if opts.get('v2ray-http-upgrade'):
            net, size = 'httpupgrade', 2560 if opts.get('v2ray-http-upgrade-fast-open') else None
        elif size and opts.get('early-data-header-name') != 'Sec-WebSocket-Protocol':
            q['ed'], q['eh'], size = size, opts.get('early-data-header-name', ''), None
        if size:
            path += ('&' if '?' in path else '?') + f'ed={size}'
    elif net == 'grpc':
        q['serviceName'] = opts['grpc-service-name'].replace('//Tun', '')
    elif net == 'mkcp':
        net, q['headerType'] = 'kcp', opts.get('header', 'none')
        q.update({key: opts[key] for key in ('seed', 'mtu') if key in opts})
    elif net == 'http':
        net, q['headerType'] = 'tcp', 'http'
    elif net == 'xhttp' and _xhttp_extra(opts):
        q['extra'] = json.dumps(_xhttp_extra(opts), separators=(',', ':'), ensure_ascii=False)
    given = {'type': net, 'host': host, 'path': path, 'mode': opts.get('mode'), 'method': opts.get('method')}
    q.update({key: value for key, value in given.items() if value})


def _security_params(node, q):
    o, kind = node.options, node.kind
    if kind in _XRAY:
        q['security'] = node.security
    if shadow := o.get('shadow-tls-opts'):
        q.update({'security': 'shadowtls', 'shadow-tls-password': shadow['password']})
        if 'version' in shadow:
            q['shadow-tls-version'] = shadow['version']
    if node.security == 'none':
        if node.sni:
            q['sni'] = node.sni
        return
    pin = {'hysteria2': 'pinSHA256', 'anytls': 'hpkp'}.get(kind, 'pcs')
    insecure = {'tuic': 'allow_insecure'}.get(kind, 'allowInsecure' if kind in _XRAY else 'insecure')
    for key, field in (('sni', 'servername'), ('peer' if kind == 'hysteria' else 'sni', 'sni'), ('alpn', 'alpn'),
                       ('fp', 'client-fingerprint'), (pin, 'fingerprint'), ('vcn', 'name-cert-verify'),
                       (insecure, 'skip-cert-verify')):
        if field in o:
            q[key] = o[field]
    if kind in _UTLS and 'client-fingerprint' not in o:
        q['utls'] = '0'                 # Ours: other clients ignore it, and `parse_link` adds no browser hello.
    q.update(_renamed(o.get('reality-opts', {}), {field: key for key, field in REALITY_NAMES.items()}))
    if 'ech-opts' in o:
        q['ech'] = _ech_text(o['ech-opts'])


def _ech_text(ech):
    """The reverse of `_ech`."""
    if not ech.get('enable'):
        return None
    domain = ech.get('query-server-name')
    return ech.get('config') or (domain + '+' if domain else '') + 'https://1.1.1.1/dns-query'


def _plugin_text(o):
    simple = o['plugin'] == 'obfs'
    parts = ['obfs-local' if simple else o['plugin']]
    for key, value in o.get('plugin-opts', {}).items():
        key = {'mode': 'obfs', 'host': 'obfs-host'}[key] if simple else key
        flag = value is True and key != 'mux'
        parts.append(key if flag else key + '=' + re.sub(r'([\\;=])', r'\\\1', _plain(value)))
    return ';'.join(parts)


def _plain(value):
    if type(value) is bool:
        return '1' if value else '0'
    return ','.join(map(str, value)) if type(value) is list else str(value)


def _user(o, q):
    """The account in front of the server, percent-encoded."""
    kind = o['type']
    if kind == 'ss':
        pair = o['cipher'], o.get('password', '')
        if o['cipher'].startswith('2022-'):
            return ':'.join(quote(part, safe='') for part in pair)
        return base64.urlsafe_b64encode(':'.join(pair).encode()).decode().rstrip('=')
    if kind == 'wireguard':
        q['address'] = [o[key] for key in ('ip', 'ipv6') if key in o]
        q.update(o.get('amnezia-wg-option', {}))
        return quote(o['private-key'], safe='')
    if kind == 'hysteria':
        q['auth'] = o.get('auth-str', '')
        for key, param in (('up', 'upmbps'), ('down', 'downmbps')):
            q[param if o[key].isdigit() else key] = o[key]
        if 'obfs' in o:
            q['obfs'], q['obfsParam'] = 'xplus', o['obfs']
        return ''
    login = o.get('username') or o.get('uuid') or o.get('token')
    if kind in ('http', 'socks5', 'ssh', 'tuic', 'mieru', 'naive') and 'password' in o:
        return quote(login or '', safe='') + ':' + quote(o['password'], safe='')
    return quote(login or o.get('password', ''), safe='') + (':' if kind == 'socks5' and login else '')


def _vmess_link(node, q):
    """The v2rayN form, which every client reads. Options without a place there are extra keys."""
    o = node.options
    item = {'v': '2', 'ps': node.name, 'add': node.server, 'port': str(node.port), 'id': o['uuid'],
            'aid': str(o.get('alterId', 0)), 'scy': o.get('cipher', 'auto'), 'net': q.pop('type'),
            'type': q.pop('headerType', 'none'), 'host': q.pop('host', ''),
            'path': q.pop('path', '') or q.pop('serviceName', '') or q.pop('seed', ''),
            'tls': q.pop('security').replace('none', ''), 'sni': '', 'alpn': '', 'fp': '', **q}
    item = {key: _plain(value) for key, value in item.items()}
    return 'vmess://' + base64.b64encode(json.dumps(item, ensure_ascii=False).encode()).decode()


def _packed(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')


def _export_ssr(node, q):
    o = node.options
    server = f'[{node.server}]' if ':' in node.server else node.server
    texts = {'obfsparam': o.get('obfs-param'), 'protoparam': o.get('protocol-param'), 'remarks': node.name}
    query = {**{key: _packed(value) for key, value in texts.items() if value}, **q}
    return 'ssr://' + _packed(':'.join((server, str(node.port), o['protocol'], o['cipher'], o['obfs'],
                                        _packed(o['password']))) + '/?' + urlencode(query))


def _export(node):
    o, kind, q = node.options, node.kind, {}
    if kind == 'trusttunnel':
        return _export_trust(node)
    if kind == 'vless':
        q['encryption'] = o.get('encryption', 'none')
        if 'flow' in o:
            q['flow'] = o['flow']
    if kind in _XRAY:
        _transport_params(o, q)
    _security_params(node, q)
    if kind == 'ss' and 'client-fingerprint' in o:
        q['fp'] = o['client-fingerprint']
    if kind == 'ss' and 'plugin' in o:
        q['plugin'] = _plugin_text(o)
    user = _user(o, q)
    names = {'packet-encoding': 'packetEncoding', 'congestion-controller': 'congestion_control',
             'public-key': 'publickey', 'pre-shared-key': 'presharedkey', 'allowed-ips': 'allowedips',
             'persistent-keepalive': 'keepalive', 'ports': 'mport', 'udp-over-tcp': 'uot'}
    for key in _COPIED:
        if key in o and not (key == 'private-key' and kind == 'wireguard' or key == 'udp' and kind in _UDP
                             or kind == 'hysteria' and key in ('up', 'down', 'obfs', 'udp')
                             or kind == 'ssr' and key.partition('-')[0] in ('obfs', 'protocol')):
            q[names.get(key, key.replace('-', '_') if kind == 'tuic' else key)] = o[key]
    if kind in _UDP and not o.get('udp'):
        q['udp'] = '0'
    if kind == 'vmess':
        q.setdefault('packetEncoding', 'none')
        return _vmess_link(node, q)
    scheme = 'https' if kind == 'http' and o.get('tls') else kind
    if kind == 'naive':
        scheme = 'naive+' + q.pop('protocol')
    if kind == 'socks5' and o.get('tls'):
        q['tls'] = '1'
    server = f'[{node.server}]' if ':' in node.server else node.server
    place = f'{server}:{node.port}'
    if kind == 'mieru':                 # The number of its ports is not limited, so they are parameters.
        scheme, place = 'mierus', server
        q.update({'profile': 'default', 'port': o.get('port-range', node.port), 'protocol': o['transport']})
    items = [(key, _plain(value)) for key, value in q.items()]
    if kind == 'ssr':
        return _export_ssr(node, dict(items))
    if 'realm-opts' in o:
        realm = o['realm-opts']
        web, _, address = realm['server-url'].partition('://')
        scheme, user = 'hysteria2+realm' + ('+http' if web == 'http' else ''), quote(realm.get('token', ''), safe='')
        place = f"{address}/{quote(realm['realm-id'], safe='')}"
        items += [('auth', o.get('password', '')), *(('stun', server) for server in realm['stun-servers'])]
    query = urlencode(items, quote_via=quote, safe='')
    return f"{scheme}://{user + '@' if user else ''}{place}{'?' + query if query else ''}#{quote(node.name, safe='')}"


def _shared(options):
    """Options a link can state. Client-side tuning is not a part of the account."""
    o = {key: value for key, value in options.items() if key != 'smux'}
    if o['type'] == 'trusttunnel':
        o = {key: value for key, value in o.items() if key not in (
            'max-connections', 'min-streams', 'max-streams', 'congestion-controller', 'cwnd', 'bbr-profile')}
        o.update({'health-check': True, 'sni': o.get('sni') or o['server']})
    if 'grpc-opts' in o:
        o['grpc-opts'] = {'grpc-service-name': o['grpc-opts'].get('grpc-service-name')}
    if 'mkcp-opts' in o:
        o['mkcp-opts'] = {key: value for key, value in o['mkcp-opts'].items() if key in ('seed', 'header', 'mtu')}
    if o.get('network') == 'xhttp':
        down = o.get('xhttp-opts', {}).get('download-settings', {})
        if not o.get('tls'):
            o['alpn'] = _PLAIN_HTTP
        if down.get('tls') is False:
            o['xhttp-opts'] = {**o['xhttp-opts'], 'download-settings': {**down, 'alpn': _PLAIN_HTTP}}
    for key in ('ws-opts', 'http-opts'):
        if key in o:
            headers = o[key].get('headers') or {}
            o[key] = {**o[key], 'headers': {name: headers[name] for name in headers if name != 'User-Agent'}}
    return o


def to_link(node: Node) -> str:
    """The common link of a node. `parse_link` returns an equal node.

    `smux`, gRPC pool sizes, mKCP speeds, a User-Agent header and HTTP/2 without TLS stay on this side. Any other
    setting without a link form raises `unsupported_link` instead of vanishing, and so does
    Snell: its publisher defines no link.
    """
    try:
        wanted = make(_shared(node.options), node.name, node.source)
        link = _export(wanted)
        if parse_link(link) == wanted:
            return link
    except (UnblockError, *BROKEN):
        pass
    raise UnblockError('unsupported_link')
