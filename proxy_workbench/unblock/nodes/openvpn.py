"""OpenVPN: a client file (`.ovpn`) becomes an outbound of the core.

`read` understands the file as OpenVPN does: quotes, comments, inline blocks and `<connection>` parts. Nothing of the
file is ever run or opened. What the core cannot do is refused with a code and never dropped in silence, because a
connection without a setting of the file is not the connection its author meant. `build` adds the name and the
password of the person, which `read` only asks for. `check` holds the limits of the v1.19.36 outbound and also serves
Clash files.

No error and no note carries text of the file: a detail is a word of this module.
"""
from __future__ import annotations

import binascii
import datetime
import ipaddress
import re
from typing import NamedTuple

from .model import UnblockError, host, port


MAX_FILE = 256 * 1024
MAX_REMOTES = 32
AEAD = ('AES-256-GCM', 'AES-128-GCM', 'CHACHA20-POLY1305')
CIPHERS = frozenset({*AEAD, 'AES-192-GCM', 'AES-128-CBC', 'AES-192-CBC', 'AES-256-CBC'})
DIGESTS = frozenset({'MD5', 'SHA1', 'SHA256', 'SHA384', 'SHA512'})
#: Ciphers of old files that the core does not have. A server since 2.4 agrees on one of `AEAD` all the same.
_OLD_CIPHERS = re.compile(r'(?:BF|DES|DES-EDE3|DES-EDE|DESX|CAST5|RC2|RC2-40|RC2-64|IDEA|SEED|CAMELLIA-(?:128|192|256)|'
                          r'AES-(?:128|192|256))-(?:CBC|CFB|CFB1|CFB8|OFB)')
#: The packets are at most this long. The core does not shorten what a program sends, and 1500 bytes with the
#: header of OpenVPN would leave the computer in two parts, which some networks throw away.
PACKET = 1400
BLOCKS = ('ca', 'cert', 'key', 'tls-auth', 'tls-crypt', 'tls-crypt-v2')
_INLINE = frozenset({*BLOCKS, 'auth-user-pass', 'secret', 'pkcs12', 'extra-certs', 'dh', 'crl-verify', 'connection',
                     'http-proxy-user-pass', 'peer-fingerprint', 'verify-hash'})

#: What would start a program of this computer. No such file is taken, also when the program is a harmless one.
SCRIPTS = frozenset(('up down ipchange route-up route-pre-down tls-verify auth-user-pass-verify client-connect '
                     'client-disconnect client-crresponse learn-address plugin tls-crypt-v2-verify iproute '
                     'tls-export-cert').split())
_REFUSED = {
    'secret': 'ovpn_static_key',
    **dict.fromkeys('server server-bridge server-ipv6 tls-server ifconfig-pool dh'.split(), 'ovpn_server_file'),
    **dict.fromkeys('pkcs12 pkcs11-id pkcs11-id-management pkcs11-providers cryptoapicert management-external-key '
                    'management-external-cert'.split(), 'ovpn_key_elsewhere'),
    **dict.fromkeys('http-proxy socks-proxy http-proxy-user-pass'.split(), 'ovpn_through_proxy'),
    'static-challenge': 'ovpn_code',
}
#: Settings that change what is sent, and that the core does not know.
_CHANGES = frozenset(('fragment scramble obfuscate xormethod no-replay no-iv prng peer-fingerprint verify-hash '
                      'extra-certs').split())
#: Settings that need nothing from us: the core does the same, does it its own way, or they belong to the adapter, the
#: routes and the log of another program.
_HARMLESS = frozenset((
    'client tls-client pull nobind bind lport local persist-key persist-tun persist-remote-ip persist-local-ip '
    'resolv-retry remote-random remote-random-hostname verb mute mute-replay-warnings status status-version log '
    'log-append syslog errors-to-stderr suppress-timestamps user group nice daemon float sndbuf rcvbuf socket-flags '
    'txqueuelen mssfix mtu-disc mtu-test link-mtu tun-mtu-extra tun-mtu-max connect-retry connect-retry-max '
    'connect-timeout server-poll-timeout hand-window tls-timeout tls-exit single-session reneg-sec reneg-bytes '
    'reneg-pkts replay-window replay-persist explicit-exit-notify ping-exit ping-timer-rem inactive session-timeout '
    'auth-nocache auth-retry auth-token auth-token-user allow-compression route route-ipv6 route-method route-delay '
    'route-metric route-gateway route-nopull route-noexec redirect-gateway redirect-private pull-filter topology '
    'ifconfig ifconfig-ipv6 ifconfig-noexec ifconfig-nowarn dhcp-renew dhcp-release dhcp-pre-release register-dns '
    'block-outside-dns block-ipv6 ip-win32 tap-sleep show-net-up windows-driver win-sys service disable-dco '
    'tls-version-min tls-version-max tls-cipher tls-ciphersuites tls-groups tls-cert-profile ecdh-curve ns-cert-type '
    'remote-cert-ku remote-cert-eku remote-cert-tls script-security up-delay up-restart down-pre setenv-safe '
    'push-peer-info engine fast-io multihome max-routes ignore-unknown-option management management-client '
    'management-hold management-query-passwords management-query-remote management-query-proxy management-signal '
    'management-forget-disconnect management-log-cache machine-readable-output echo parameter keysize dev-node lladdr '
    'compat-mode providers mark bind-dev chroot cd writepid passtos allow-pull-fqdn allow-recursive-routing vlan-tagging '
    'dns tls-cert-verify capath crl-verify x509-track test-crypto disable-occ opt-verify remap-usr1 '
    'http-proxy-retry http-proxy-timeout http-proxy-option socks-proxy-retry askpass mode '
    'tun-ipv6 ncp-disable comp-noadapt pause-exit mlock shaper tmp-dir').split())      # Of older files. New servers do without.
#: What stands in a certificate of a public authority. Everybody gets one there, so behind such a file only a check of
#: the name could prove the server, and the core does not make it.
_PUBLIC = tuple(name.encode() for name in (
    'Internet Security Research Group', "Let's Encrypt", 'Digital Signature Trust', 'DigiCert', 'GlobalSign', 'Sectigo',
    'COMODO', 'The USERTRUST Network', 'AddTrust', 'Google Trust Services', 'Amazon', 'GoDaddy', 'Starfield', 'Entrust',
    'Baltimore', 'Buypass', 'ZeroSSL', 'SSL Corporation', 'Actalis', 'Certum', 'QuoVadis', 'IdenTrust', 'VeriSign',
    'thawte', 'GeoTrust', 'Microsoft Corporation', 'T-Systems', 'SwissSign', 'WISeKey', 'TWCA', 'GEANT'))
#: More lines that a part `<connection>` may hold.
_PLACE = ('proto', 'port', 'rport', 'tun-mtu', 'setenv', 'verify-x509-name', 'tls-remote')
_HEX = re.compile(r'-----BEGIN OpenVPN Static key V1-----\r?\n(.*?)\r?\n-----END OpenVPN Static key V1-----', re.S)
_V2 = re.compile(r'-----BEGIN OpenVPN tls-crypt-v2 client key-----\r?\n(.*?)\r?\n-----END OpenVPN tls-crypt-v2 client key-----',
                 re.S)
#: What a home server writes where its owner should have put the address.
_BLANK = re.compile(r'<.*>|(?:your|my)[_-]?(?:server|vpn|public|external|wan)?[_-]?(?:ip|address|host|hostname|domain|server)(?:[_-]?\d+)?', re.I)
_KEY = re.compile(r'-----BEGIN ((?:RSA |EC |ENCRYPTED )?PRIVATE KEY)-----\r?\n.*?\r?\n-----END \1-----', re.S)
_DSA_OID = b'\x2a\x86\x48\xce\x38\x04\x01'
_FILE = re.compile(r'^[ \t]*(?:--)?remote[ \t]+[^\s#;]', re.M)
_CLIENT = re.compile(r'^[ \t]*(?:--)?(?:client|tls-client|dev|dev-type|proto|ca|cert|secret|auth-user-pass|nobind|'
                     r'<(?:ca|cert|connection|secret|tls-auth|tls-crypt|tls-crypt-v2)>)(?=[ \t]|$)', re.M)


class Remote(NamedTuple):
    host: str
    port: int
    proto: str


class File(NamedTuple):
    remotes: tuple
    options: dict               # everything the remotes have in common
    title: str                  # the name the author gave it, or ''
    login: bool                 # a name and a password have to be asked for
    key_password: bool          # the key in the file is locked
    notes: tuple                # codes of what the person should know before
    inside: bool                # leads only to addresses of a closed network


def looks(text):
    """Whether a text is a client file of OpenVPN, before anything of it is read."""
    return bool(_FILE.search(text) and _CLIENT.search(text))


# --- Keys and certificates --------------------------------------------------

def _der_tlv(data, pos, code):
    """Parse one canonical DER TLV element with minimal definite length."""
    if pos + 2 > len(data):
        raise UnblockError(code)
    tag, first = data[pos], data[pos + 1]
    if tag & 0x1F == 0x1F or first == 0x80:
        raise UnblockError(code)
    if first < 0x80:
        length, start = first, pos + 2
    else:
        count = first & 0x7F
        if count == 0 or pos + 2 + count > len(data):
            raise UnblockError(code)
        raw_len = data[pos + 2:pos + 2 + count]
        if raw_len[0] == 0:
            raise UnblockError(code)
        length = int.from_bytes(raw_len, 'big')
        if length < 0x80:
            raise UnblockError(code)
        start = pos + 2 + count
    end = start + length
    if end > len(data):
        raise UnblockError(code)
    return tag, data[start:end], end


def _der_children(content, code):
    """Parse all consecutive canonical DER TLV children covering `content`."""
    items, pos = [], 0
    while pos < len(content):
        tag, body, pos = _der_tlv(content, pos, code)
        items.append((tag, body))
    return items


def _der_uint(tag, body, code):
    """Validate a minimal DER non-negative INTEGER and return its value."""
    if tag != 0x02 or not body:
        raise UnblockError(code)
    if body[0] & 0x80:
        raise UnblockError(code)
    if len(body) > 1 and body[0] == 0x00 and not (body[1] & 0x80):
        raise UnblockError(code)
    return int.from_bytes(body, 'big')


def _der_validate(der, kind, header, code):
    """Validate strict DER structure for X.509 certificates and unencrypted private keys."""
    tag, body, end = _der_tlv(der, 0, code)
    if tag != 0x30 or end != len(der):
        raise UnblockError(code)
    items = _der_children(body, code)
    if kind == 'cert':
        if (len(items) != 3 or items[0][0] != 0x30 or items[1][0] != 0x30 or items[2][0] != 0x03
                or len(_der_children(items[0][1], code)) < 6
                or not _der_children(items[1][1], code)
                or len(items[2][1]) < 2 or not (0 <= items[2][1][0] <= 7)):
            raise UnblockError(code)
    elif kind == 'key':
        if header == 'PRIVATE KEY':
            if len(items) < 3 or _der_uint(*items[0], code) not in (0, 1) or items[1][0] != 0x30 or items[2][0] != 0x04 or not items[2][1]:
                raise UnblockError(code)
            alg = _der_children(items[1][1], code)
            if not alg or alg[0][0] != 0x06 or not alg[0][1] or alg[0][1] == _DSA_OID:
                raise UnblockError(code)
        elif header == 'RSA PRIVATE KEY':
            if len(items) < 9 or _der_uint(*items[0], code) not in (0, 1):
                raise UnblockError(code)
            for child in items[1:9]:
                _der_uint(*child, code)
        elif header == 'EC PRIVATE KEY':
            if len(items) < 2 or _der_uint(*items[0], code) != 1 or items[1][0] != 0x04 or not items[1][1]:
                raise UnblockError(code)
        else:
            raise UnblockError(code)


def _strip_ovpn_header(name, text):
    """Strip benign human-readable comments/OpenSSL text headers from imported .ovpn blocks only."""
    marker = '-----BEGIN '
    pos = text.find(marker)
    if pos <= 0:
        return text
    prefix = text[:pos]
    lines = prefix.splitlines()
    if name in ('key', 'tls-auth', 'tls-crypt', 'tls-crypt-v2'):
        if all(not line.strip() or line.lstrip().startswith('#') for line in lines):
            return text[pos:]
    elif name in ('ca', 'cert'):
        if any(line.strip() == 'Certificate:' for line in lines) and not any(
                line.lstrip().startswith(('/', '\\')) for line in lines):
            return text[pos:]
    return text


def _pem_blocks(text, header_re, code, *, kind=None, max_blocks=None):
    """Validate strict start-to-end PEM-armored DER blocks and return canonical PEM."""
    if type(text) is not str:
        raise UnblockError(code)
    pattern = re.compile(rf'-----BEGIN ({header_re})-----\r?\n([A-Za-z0-9+/=\s]+?)\r?\n-----END \1-----')
    blocks, pos = [], 0
    for match in pattern.finditer(text):
        if text[pos:match.start()].strip():
            raise UnblockError(code)
        if max_blocks is not None and len(blocks) >= max_blocks:
            raise UnblockError(code)
        try:
            der = binascii.a2b_base64(re.sub(r'\s+', '', match[2]), strict_mode=True)
        except ValueError:
            raise UnblockError(code) from None
        if not der:
            raise UnblockError(code)
        _der_validate(der, kind, match[1], code)
        body = binascii.b2a_base64(der, newline=False).decode('ascii')
        rows = [body[at:at + 64] for at in range(0, len(body), 64)]
        blocks.append(f'-----BEGIN {match[1]}-----\n' + '\n'.join(rows) + f'\n-----END {match[1]}-----\n')
        pos = match.end()
    if not blocks or text[pos:].strip():
        raise UnblockError(code)
    return ''.join(blocks).strip()


def _authorities(text, now):
    """Certificates in one plain form. At least one of them has to be valid now."""
    canonical = _pem_blocks(text, r'CERTIFICATE', 'ovpn_certificate', kind='cert')
    try:
        from cryptography import x509
    except ModuleNotFoundError:
        return canonical
    try:
        found = x509.load_pem_x509_certificates(canonical.encode())
    except ValueError:
        raise UnblockError('ovpn_certificate') from None
    if all(item.not_valid_after_utc <= now for item in found):
        raise UnblockError('ovpn_certificate_expired', max(item.not_valid_after_utc for item in found).date().isoformat())
    return found


def _pem(certificates):
    if type(certificates) is str:
        return certificates
    from cryptography.hazmat.primitives.serialization import Encoding
    return ''.join(item.public_bytes(Encoding.PEM).decode() for item in certificates).strip()


def _private(text, password):
    """The key as the core reads it: without a password, and of a kind that Go knows."""
    if type(text) is not str:
        raise UnblockError('ovpn_key')
    stripped = text.strip()
    found = _KEY.fullmatch(stripped)
    if not found:
        raise UnblockError('ovpn_key')
    if not locked(stripped):
        stripped = _pem_blocks(stripped, r'(?:RSA |EC )?PRIVATE KEY', 'ovpn_key', kind='key', max_blocks=1)
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    try:
        key = serialization.load_pem_private_key(stripped.encode(), password.encode() if password else None)
    except TypeError:                       # A password is missing, or nothing needs it.
        if password:
            return _private(stripped, '')
        raise UnblockError('ovpn_key_password') from None
    except (ValueError, UnsupportedAlgorithm):
        raise UnblockError('ovpn_key_password' if password else 'ovpn_key') from None
    if not (isinstance(key, (rsa.RSAPrivateKey, ed25519.Ed25519PrivateKey))
            or isinstance(key, ec.EllipticCurvePrivateKey) and key.curve.name in ('secp256r1', 'secp384r1', 'secp521r1')):
        raise UnblockError('ovpn_key')
    return key


def locked(text):
    if type(text) is not str:
        return False
    found = _KEY.fullmatch(text.strip())
    return bool(found and (found[1] == 'ENCRYPTED PRIVATE KEY'
                           or re.search(r'(?m)^Proc-Type:[ \t]*4,[ \t]*ENCRYPTED\b', found[0])))


def _pair(o, password=''):
    """The certificate of the person and its key. One without the other, or of another certificate, opens nothing."""
    try:
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
    except ModuleNotFoundError:
        if password or locked(o['key']):
            raise UnblockError('ovpn_key_password') from None
        o['cert'] = _pem_blocks(o['cert'], r'CERTIFICATE', 'ovpn_certificate', kind='cert')
        o['key'] = _pem_blocks(o['key'], r'(?:RSA |EC )?PRIVATE KEY', 'ovpn_key', kind='key', max_blocks=1)
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    certificates, key = _authorities(o['cert'], now), _private(o['key'], password)
    public = (Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    if certificates[0].not_valid_after_utc <= now:
        raise UnblockError('ovpn_certificate_expired', certificates[0].not_valid_after_utc.date().isoformat())
    if certificates[0].public_key().public_bytes(*public) != key.public_key().public_bytes(*public):
        raise UnblockError('ovpn_key')
    o['cert'] = _pem(certificates)
    o['key'] = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode().strip()


def _static(text, name):
    """A shared key of 256 bytes, or the key of one client for `tls-crypt-v2`, in the spelling of OpenVPN."""
    if type(text) is not str:
        raise UnblockError('ovpn_tls_key')
    stripped = text.strip()
    if name == 'tls-crypt-v2':
        found = _V2.fullmatch(stripped)
        try:
            raw = binascii.a2b_base64(re.sub(r'\s', '', found[1]), strict_mode=True) if found else b''
        except ValueError:
            raw = b''
        if not 256 < len(raw) <= 2048:
            raise UnblockError('ovpn_tls_key')
        body = binascii.b2a_base64(raw, newline=False).decode()
        rows = [body[at:at + 64] for at in range(0, len(body), 64)]
        return '\n'.join(('-----BEGIN OpenVPN tls-crypt-v2 client key-----', *rows,
                          '-----END OpenVPN tls-crypt-v2 client key-----'))
    found = _HEX.fullmatch(stripped)
    body = re.sub(r'\s', '', re.sub(r'(?m)^[ \t]*#.*$', '', found[1])).lower() if found else ''
    if not re.fullmatch('[0-9a-f]{512}', body):
        raise UnblockError('ovpn_tls_key')
    return '\n'.join(('-----BEGIN OpenVPN Static key V1-----', *re.findall('.{32}', body),
                      '-----END OpenVPN Static key V1-----'))


# --- The outbound -----------------------------------------------------------

def _proto(text):
    """`udp4`, `tcp-client`, `tcp6-client` and the like. A server is not a client."""
    found = re.fullmatch(r'(udp|tcp)[46]?(?:-client)?', str(text).strip().lower())
    if not found:
        raise UnblockError('ovpn_setting', 'proto')
    return found[1]


def _digest(text):
    name = re.sub(r'^RSA-', '', str(text).strip().upper()).replace('SHA-', 'SHA')
    if name not in DIGESTS:
        raise UnblockError('ovpn_setting', 'auth')
    return name


def check(o):
    """The limits of the core for one outbound. Everything it reads at the start has to be right, or no server works."""
    if str(o.pop('dev', 'tun')).strip().lower() != 'tun':
        raise UnblockError('ovpn_tap')
    o['proto'] = _proto(o.get('proto', 'udp'))
    for name in ('cipher', 'data-ciphers-fallback'):
        if name in o:
            o[name] = o[name].upper()
            if o[name] not in CIPHERS:
                raise UnblockError('unsupported_cipher')
    if 'data-ciphers' in o:
        o['data-ciphers'] = [item for item in dict.fromkeys(map(str.upper, o['data-ciphers'])) if item in CIPHERS]
        if not o['data-ciphers']:
            raise UnblockError('unsupported_cipher')
    if 'auth' in o:
        o['auth'] = _digest(o['auth'])
    if 'comp-lzo' in o and o['comp-lzo'].lower() not in ('yes', 'no', 'adaptive'):
        raise UnblockError('ovpn_setting', 'comp-lzo')
    if str(o.get('key-direction', '')) not in ('', '0', '1'):
        raise UnblockError('ovpn_setting', 'key-direction')
    if len({'tls-auth', 'tls-crypt', 'tls-crypt-v2'} & o.keys()) > 1:
        raise UnblockError('ovpn_setting', 'tls-crypt')
    for name in ('tls-auth', 'tls-crypt', 'tls-crypt-v2'):
        if name in o:
            o[name] = _static(o[name], name)
    if 'ca' not in o:
        raise UnblockError('ovpn_files', 'ca')
    o['ca'] = _pem(_authorities(o['ca'], datetime.datetime.now(datetime.timezone.utc)))
    if 'cert' in o or 'key' in o:
        if 'cert' not in o or 'key' not in o:
            raise UnblockError('ovpn_files', 'cert' if 'cert' not in o else 'key')
        _pair(o)
    elif not o.get('username', '').strip():
        raise UnblockError('ovpn_login')
    if not 576 <= o.get('mtu', PACKET) <= 9000:
        raise UnblockError('invalid_field', 'mtu')
    if o.get('remote-dns-resolve') and not o.get('dns') or o.get('dns') and not o.get('remote-dns-resolve'):
        o.pop('dns', None), o.pop('remote-dns-resolve', None)
    if o.get('dns'):
        from . import options
        dns = o['dns']
        if type(dns) not in (list, tuple) or not all(
                type(item) is str and (options.literal(item) or options._DNS.fullmatch(item)) for item in dns):
            raise UnblockError('invalid_field', 'dns')
    # A dead tunnel of the core is noticed by nothing else, and its first greeting takes longer than one check.
    o.setdefault('ping', 10)
    o.setdefault('ping-restart', 120)
    o.setdefault('handshake-timeout', 30)
    if not 1 <= o['ping'] <= 3600 or not 1 <= o['ping-restart'] <= 86400 or not 1 <= o['handshake-timeout'] <= 300:
        raise UnblockError('invalid_field', 'ping')
    o['udp'] = True


def account(o):
    """What only one connection at a time may use: a server throws out the first one when a second one comes with it."""
    return o.get('cert') or '\n'.join((o.get('username', ''), o.get('password', '')))


def public_authority(o):
    """Whether anybody could get a certificate that this file accepts."""
    der = b''.join(binascii.a2b_base64(body) for body in re.findall(
        r'-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----', str(o.get('ca', '')), re.S))
    return any(name in der for name in _PUBLIC)


# --- Reading a file ---------------------------------------------------------

def _words(line):
    """One line in the words of OpenVPN: quotes, backslashes and comments."""
    result, at = [], 0
    while at < len(line):
        if line[at].isspace():
            at += 1
            continue
        if line[at] in '#;':
            break
        word, mark = '', line[at] if line[at] in '"\'' else ''
        at += bool(mark)
        while at < len(line) and (line[at] != mark if mark else not line[at].isspace()):
            if line[at] == '\\' and mark != "'" and at + 1 < len(line):
                at += 1
            word += line[at]
            at += 1
        if mark and at >= len(line):
            raise UnblockError('ovpn_damaged')
        at += bool(mark)
        result.append(word)
    return result


def _rows(text):
    """(line, name, values, block) of every setting. A block is the text between `<name>` and `</name>`."""
    lines, at = text.split('\n'), 0
    while at < len(lines):
        number, line = at + 1, lines[at].strip()
        at += 1
        opened = re.fullmatch(r'<([a-z0-9-]{1,40})>', line)
        if opened:
            name, start = opened[1], at
            while at < len(lines) and lines[at].strip() != f'</{name}>':
                at += 1
            if at == len(lines):
                raise UnblockError('ovpn_damaged')
            yield number, name, [], '\n'.join(row.strip() if name != 'auth-user-pass' else row for row in lines[start:at])
            at += 1
            continue
        words = _words(line)
        if words:
            name = words[0].removeprefix('--').lower()
            if name == 'setenv' and len(words) > 2 and words[1] == 'opt':       # "Only if you know it."
                words, name = words[2:], words[2].lower()
                yield number, name, words[1:], False
                continue
            yield number, name, words[1:], None


def _number(values, low, high, name):
    if not values or not re.fullmatch('[0-9]{1,9}', values[0]) or not low <= int(values[0]) <= high:
        raise UnblockError('ovpn_setting', name)
    return int(values[0])


def _login(text):
    """The first two lines, as OpenVPN reads a file with a name and a password."""
    rows = text.split('\n')
    name, password = rows[0].strip(), rows[1].rstrip('\r') if len(rows) > 1 else ''
    return (name, password) if name and password else None


def named(text):
    """Names of other files that the settings point to, without their folders."""
    try:
        rows = [*_rows(re.sub(r'\r\n?', '\n', text.lstrip('\ufeff')))]
    except UnblockError:
        return ()
    return tuple(dict.fromkeys(re.split(r'[\\/]', values[0])[-1] for _, name, values, block in rows
                               if name in (*BLOCKS, 'auth-user-pass') and values and values[0] != '[inline]' and type(block) is not str))


def _base(name):
    return re.split(r'[\\/]', name)[-1].strip().lower()


def read(text, files=None) -> File:
    """Read one client file. `files` holds the texts of files chosen together with it, by name.

    Raises a code: what the file wants and the program does not do, or what is missing in it.
    """
    if type(text) is not str or len(text) > MAX_FILE:
        raise UnblockError('file_too_large' if type(text) is str else 'ovpn_not_file')
    text = re.sub(r'\r\n?', '\n', text.lstrip('\ufeff'))
    if not text.strip():
        raise UnblockError('empty_file')
    if '\x00' in text:
        raise UnblockError('ovpn_not_file')
    given = {_base(name): body for name, body in (files or {}).items()}
    o, remotes, notes, seen = {}, [], [], {}
    title = re.search(r'^#[ \t]*OVPN_ACCESS_SERVER_(?:FRIENDLY_NAME|PROFILE)=(.*)$', text, re.M)
    title = title[1].strip() if title else ''
    login, parts, resolvers = None, [], []

    def outside(name, values):
        """The text of a file named in the settings. Only what the person chose is used, never a path."""
        if values and values[0] == '[inline]':      # The block stands somewhere else in the text.
            return
        body = given.get(_base(values[0])) if values else None
        if body is None:
            raise UnblockError('ovpn_files', name)
        o[name] = re.sub(r'\r\n?', '\n', body)

    rows = [*_rows(text)]
    if not any(name == 'remote' or name == 'connection' for _, name, *_ in rows):
        if any(_REFUSED.get(name) == 'ovpn_server_file' for _, name, *_ in rows):
            raise UnblockError('ovpn_server_file')
        raise UnblockError('ovpn_no_remote' if any(name in ('client', 'ca', 'dev', 'proto') for _, name, *_ in rows)
                           else 'ovpn_not_file')
    for number, name, values, block in rows:
        if name in SCRIPTS:
            raise UnblockError('ovpn_script')
        if name in _REFUSED or name == 'mode' and values[:1] == ['server']:
            raise UnblockError(_REFUSED.get(name, 'ovpn_server_file'))
        if name in _CHANGES or block and name not in _INLINE:
            if block is False:                      # `setenv opt`: the author does not mind.
                continue
            raise UnblockError('ovpn_setting', name if name in _CHANGES else None)
        if name == 'connection':
            parts.append([*_rows(block)])
        elif name in BLOCKS:
            if type(block) is str:
                o[name] = _strip_ovpn_header(name, block)
            else:
                outside(name, values)
                if name in o:
                    o[name] = _strip_ovpn_header(name, o[name])
                if name == 'tls-auth' and len(values) > 1:
                    seen['key-direction'] = values[1]
        elif name == 'auth-user-pass':
            body = block if type(block) is str else given.get(_base(values[0])) if values else None
            if body is not None:
                login = _login(body)
            seen[name] = True
        elif name == 'remote':
            parts.append([(number, name, values, block)])
        elif name in ('dev', 'dev-type'):
            if values and values[0].lower().startswith('tap'):
                raise UnblockError('ovpn_tap')
            seen.setdefault('dev', values)
        elif name in ('proto', 'port', 'rport', 'cipher', 'auth', 'data-ciphers-fallback', 'key-direction'):
            if not values:
                raise UnblockError('ovpn_setting', name)
            seen[name] = values[0]
        elif name in ('data-ciphers', 'ncp-ciphers'):
            wanted = [item.lstrip('?').upper() for item in ''.join(values[:1]).split(':') if item]
            seen['data-ciphers'] = [one for item in wanted for one in (AEAD if item == 'DEFAULT' else (item,))]    # A word of 2.7.
        elif name == 'comp-lzo':
            # Also with `no` every packet carries one more byte, and the core writes it only with `yes`. It compresses
            # nothing itself, it only reads what comes compressed.
            seen[name] = 'yes'
        elif name == 'compress':
            kind = values[0].lower() if values else ''
            if kind not in ('stub-v2', 'lzo', 'migrate'):       # Another header, or a compression of its own.
                raise UnblockError('ovpn_setting', 'compress')
            if kind == 'lzo':
                seen['comp-lzo'] = 'yes'
        elif name == 'keepalive':
            seen['ping'] = _number(values, 1, 3600, name)
            seen['ping-restart'] = _number(values[1:], 1, 86400, name)
        elif name in ('ping', 'ping-restart'):
            seen[name] = _number(values, 0, 86400, name)
        elif name == 'tran-window':
            seen[name] = _number(values, 0, 10**8, name) or 1
        elif name == 'tun-mtu':
            seen['mtu'] = _number(values, 68, 65535, name)
        elif name == 'dhcp-option':
            if len(values) > 1 and values[0].upper() in ('DNS', 'DNS6'):
                resolvers.append(values[1])
        elif name == 'verify-x509-name' or name == 'tls-remote':
            notes.append('name_not_checked')
        elif name == 'setenv':
            if len(values) > 1 and values[0] == 'FRIENDLY_NAME':
                title = title or values[1]
        elif name not in _HARMLESS and block is not False:
            raise UnblockError('ovpn_setting')
    remotes, more = _remotes(parts, seen, notes)
    o.update({key: seen[key] for key in ('data-ciphers-fallback', 'comp-lzo', 'tran-window') if key in seen})
    o['auth'] = _digest(seen.get('auth', 'SHA1'))           # What OpenVPN takes when the file says nothing.
    if 'tls-auth' in o and seen.get('key-direction') not in (None, 'bidirectional'):
        o['key-direction'] = seen['key-direction']
    _ciphers(o, seen, notes)
    o['mtu'] = max(576, min(seen.get('mtu', PACKET), PACKET))
    for key, most in (('ping', 3600), ('ping-restart', 86400)):
        if 0 < seen.get(key, 0) <= most:
            o[key] = seen[key]
    resolvers = [item for item in dict.fromkeys(resolvers) if _address(item)][:4]
    if resolvers:
        o.update({'dns': resolvers, 'remote-dns-resolve': True})
    if more:
        notes.append('many_servers')
    if login:
        o['username'], o['password'] = login
    ask = 'auth-user-pass' in seen and not login
    sealed = 'key' in o and locked(o['key'])
    # Every fault has to be told before a password is asked for.
    trial = {**o, 'proto': 'udp'}
    if ask:
        trial.update(username='-', password='-')
    if sealed:
        if not _KEY.fullmatch(trial.pop('key').strip()):
            raise UnblockError('ovpn_key')
        if 'cert' not in trial:
            raise UnblockError('ovpn_files', 'cert')
        now = datetime.datetime.now(datetime.timezone.utc)
        certs = _authorities(trial.pop('cert'), now)
        if type(certs) is not str and certs[0].not_valid_after_utc <= now:
            raise UnblockError('ovpn_certificate_expired', certs[0].not_valid_after_utc.date().isoformat())
        trial.setdefault('username', '-')
    check(trial)
    o.update({name: trial[name] for name in ('ca', 'tls-auth', 'tls-crypt', 'tls-crypt-v2') if name in trial})
    if public_authority(o) and 'name_not_checked' not in notes:
        notes.append('name_not_checked')
    names = {name for _, name, *_ in rows}
    inside = 'route-nopull' in names or bool({'route', 'route-ipv6'} & names) and 'redirect-gateway' not in names
    return File(tuple(remotes), o, ' '.join(title.split())[:128], ask, sealed, tuple(dict.fromkeys(notes)), inside)


def _address(text):
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return '%' not in text


def _remotes(parts, seen, notes=None):
    """Every place of the server, once, in the order of the file."""
    result = {}
    for part in parts:
        common = {}
        for _, name, values, _ in part:
            if name in ('proto', 'port', 'rport'):
                if not values:
                    raise UnblockError('ovpn_setting', name)
                common[name] = values[0]
        for _, name, values, block in part:
            if name in SCRIPTS or name in _REFUSED or name == 'mode' and values[:1] == ['server'] or name in _CHANGES:
                if block is False and name in _CHANGES:
                    continue
                raise UnblockError('ovpn_script' if name in SCRIPTS else _REFUSED.get(
                    name, 'ovpn_server_file' if name == 'mode' else 'ovpn_setting'))
            if name != 'remote':
                if name in ('verify-x509-name', 'tls-remote') and notes is not None:
                    notes.append('name_not_checked')
                # A key of its own for one place. Without it that place would only stay silent.
                if name not in _HARMLESS and name not in _PLACE and block is not False:
                    raise UnblockError('ovpn_setting', name if name in (*BLOCKS, 'key-direction') else None)
                continue
            if not values or _BLANK.fullmatch(values[0]):
                raise UnblockError('ovpn_no_remote')
            number = (values[1] if len(values) > 1 else common.get('port') or common.get('rport')
                      or seen.get('port') or seen.get('rport') or 1194)
            proto = _proto(values[2] if len(values) > 2 else common.get('proto') or seen.get('proto', 'udp'))
            result.setdefault(Remote(host(values[0]), port(number), proto))
    if not result:
        raise UnblockError('ovpn_no_remote')
    return [*result][:MAX_REMOTES], len(result) > MAX_REMOTES


def _ciphers(o, seen, notes):
    """What is offered to the server. OpenVPN since 2.5 offers the cipher of the file next to the modern ones.

    The core announces the first one of the list and works with `cipher` while the server names none. SoftEther and old servers
    name none and take what was announced, so both have to be the same. Newer ones choose by their own order.
    """
    single = seen.get('cipher', '').upper()
    if single and single not in CIPHERS:
        if not _OLD_CIPHERS.fullmatch(single):
            raise UnblockError('unsupported_cipher')
        notes.append('old_cipher')
        single = ''
    offered = [item for item in seen.get('data-ciphers', AEAD) if item in CIPHERS]
    if not offered and not single:
        raise UnblockError('unsupported_cipher')
    fallback = o.pop('data-ciphers-fallback', '').upper()
    if fallback:
        if fallback in CIPHERS:
            o['data-ciphers-fallback'] = single = fallback
        elif _OLD_CIPHERS.fullmatch(fallback):
            notes.append('old_cipher')
        else:
            raise UnblockError('unsupported_cipher')
    o['data-ciphers'] = [*dict.fromkeys((*([single] if single else ()), *offered))]
    o['cipher'] = o['data-ciphers'][0]


def build(file, name='', *, username='', password='', key_password='', source='personal'):
    """The nodes of a file, one for every place of the server, with the answers of the person."""
    from .options import make
    o = dict(file.options)
    if file.login:
        if not username.strip() or not password:
            raise UnblockError('ovpn_login')
        o['username'], o['password'] = username.strip(), password
    if file.key_password:
        if not key_password:
            raise UnblockError('ovpn_key_password')
        _pair(o, key_password)
    label = name or file.title
    result = []
    for remote in file.remotes:
        place = f'{remote.host}:{remote.port} {remote.proto.upper()}'
        title = f'{label} ({place})' if label and len(file.remotes) > 1 else label
        result.append(make({**o, 'type': 'openvpn', 'server': remote.host, 'port': remote.port, 'proto': remote.proto},
                           title, source))
    return result
