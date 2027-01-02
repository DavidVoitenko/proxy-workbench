# SPDX-License-Identifier: GPL-3.0-only
"""What the desktop makes out of OpenVPN files and links of TrustTunnel, for the test of the phone.

    python3 native/android-vpn/tests/desktop/ovpn.py        # only the answers, the texts stay
    python3 native/android-vpn/tests/desktop/ovpn.py new    # new texts with new keys as well

The keys in the file are made for this test and open nothing.
"""
import base64
import datetime
import json
from pathlib import Path
import sys

FILE = Path(__file__).with_name('ovpn.json')
sys.path.insert(0, str(FILE.parents[4]))

from proxy_workbench.unblock.nodes import links, openvpn  # noqa: E402
from proxy_workbench.unblock.nodes.model import UnblockError  # noqa: E402

#: The phone has fewer sentences than the computer.
CODES = {**dict.fromkeys(('ovpn_certificate', 'ovpn_key', 'ovpn_tls_key', 'ovpn_no_remote'), 'ovpn_damaged'),
         'ovpn_certificate_expired': 'ovpn_expired', 'ovpn_key_password': 'ovpn_locked',
         **dict.fromkeys(('ovpn_tap', 'ovpn_static_key', 'ovpn_server_file', 'ovpn_key_elsewhere', 'ovpn_through_proxy', 'ovpn_code',
                          'unsupported_cipher'), 'ovpn_setting')}


#: Lines that were added to the examples after their keys had been made.
LATER = ('tun-ipv6\nncp-disable\ncomp-noadapt', 'data-ciphers DEFAULT:AES-256-CBC',
         '<connection>\nremote b.example 443 tcp\nconnect-timeout 5\nsetenv opt unheard-of 1\n</connection>',
         '<connection>\nremote b.example 443 tcp\n<tls-crypt>\nx\n</tls-crypt>\n</connection>')


def answer(text):
    try:
        if text.startswith('tt://'):
            nodes, login, inside = links.parse_links(text), False, False
        else:
            file = openvpn.read(text)
            if file.key_password:
                return dict(code='ovpn_locked')
            login, inside = file.login, file.inside
            nodes = openvpn.build(file, username='some one', password='pass: "word"') if login else openvpn.build(file)
    except UnblockError as exc:
        return dict(code=CODES.get(exc.code, exc.code))
    return dict(login=login, inside=inside, public=any(openvpn.public_authority(node.options) for node in nodes),
                nodes=[node.outbound() for node in nodes])


def texts():
    sys.path.insert(0, str(FILE.parents[4]))
    from tests.unblock.nodes import test_openvpn as make
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import NameOID
    long = 26000
    ca, ca_key, ca_made = make.certificate('Example CA', days=long)
    cert, key, _ = make.certificate('person', ca_made, ca_key, days=long)
    other, _, _ = make.certificate('somebody', ca_made, ca_key, days=long)
    old, old_key, _ = make.certificate('old', ca_made, ca_key, days=-3)
    public, _, _ = make.certificate('Root X1', organization="Let's Encrypt", days=long)
    strong = rsa.generate_private_key(65537, 2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'RSA')])
    signed = (x509.CertificateBuilder().subject_name(name).issuer_name(ca_made.subject).public_key(strong.public_key())
              .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=2))
              .not_valid_after(now + datetime.timedelta(days=long)).sign(ca_key, hashes.SHA256()))
    signed = signed.public_bytes(serialization.Encoding.PEM).decode()
    older = strong.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                 serialization.NoEncryption()).decode()
    block, head = make.block, make.HEAD
    private = make.private(key)
    full = head + 'remote-cert-tls server\ncipher AES-256-GCM\n' + block('ca', ca) + block('cert', cert) + block('key', private)
    login = head + 'auth-user-pass\n' + block('ca', ca)
    yield from (
        full, full.replace('\n', '\r\n'), login, '# OVPN_ACCESS_SERVER_FRIENDLY_NAME=My work\n' + login + 'route 10.0.0.0 255.0.0.0\n',
        head + block('ca', ca) + block('cert', 'Certificate:\n    Data: x\n' + signed) + block('key', older),
        full + block('tls-auth', '#\n# 2048 bit key\n#\n' + make.STATIC.upper().replace('BEGIN OPENVPN STATIC KEY', 'BEGIN OpenVPN Static key')
                     .replace('END OPENVPN STATIC KEY', 'END OpenVPN Static key')) + 'key-direction 1\nauth RSA-SHA512\n',
        full + 'tls-auth [inline] 0\n' + block('tls-auth', make.STATIC), full + block('tls-auth', make.STATIC),
        full + block('tls-crypt', make.STATIC), full + block('tls-crypt-v2', make.V2), full + block('tls-crypt', 'bad'),
        full.replace('remote vpn.example.com 1194\n', 'port 1195\nremote one.example\nremote two.example 443 tcp-client\n'
                     '<connection>\nremote 192.0.2.7 80\nproto tcp\n</connection>\nremote one.example 1195\nsetenv FRIENDLY_NAME "Two words"\n'),
        full.replace('cipher AES-256-GCM', 'cipher BF-CBC\nkeepalive 15 45\ntun-mtu 1300\ncomp-lzo no\ndhcp-option DNS 10.0.0.53'),
        full.replace('cipher AES-256-GCM', 'data-ciphers AES-128-GCM:?X:CHACHA20-POLY1305\ndata-ciphers-fallback AES-128-CBC\ntran-window 0'),
        login.replace(ca, public), head + block('ca', ca) + block('auth-user-pass', 'me\n  secret word '), head + block('ca', ca),
        full.replace(cert, other), full.replace(cert, old).replace(private, make.private(old_key)),
        full.replace(private, make.private(key, b'word')), full.replace(block('key', private), ''), full.replace('<ca>', '<ca'),
        head + 'ca ca.crt\n', login + 'data-ciphers AES-128-GCM\ndata-ciphers-fallback AES-256-CBC\n', login.replace('vpn.example.com', 'YOUR_SERVER_IP'), *(full + line + '\n' for line in (
            'up /bin/x', 'setenv opt up x', 'plugin x.so', 'dev tap', 'secret x', block('secret', make.STATIC), 'mode server', 'pkcs12 a.p12',
            'http-proxy 192.0.2.1 80', 'static-challenge "Code" 1', 'fragment 1300', 'compress lz4', 'auth none', 'cipher none', 'unheard-of 1',
            'setenv opt unheard-of 1', 'setenv opt fragment 1', 'verb "3', 'keepalive x y', 'verify-x509-name a name', "verb '3' # a word", *LATER)))
    der = ca_made.public_bytes(serialization.Encoding.DER)
    for more in ([], [(2, '[2001:db8::1]:8443'), (3, 'example.org'), (12, 'Мій сервер')], [(9, b'\2')], [(16, b'\3'), (40, b'later')],
                 [(8, der)], [(8, der), (7, b'\1')], [(11, 'aabb')], [(0, b'\3')]):
        yield make.trust(*make.TRUST, *more)
    yield make.trust(*make.TRUST) + '#' + 'Own%20name'
    yield make.trust(*make.TRUST[:3])
    yield 'tt://?' + base64.urlsafe_b64encode(b'\1\77a').decode().rstrip('=')


def answers():
    """The saved texts with what the desktop says now."""
    return [dict(text=row['text'], **answer(row['text'])) for row in json.loads(FILE.read_text(encoding='utf-8'))]


if __name__ == '__main__':
    rows = [dict(text=text, **answer(text)) for text in texts()] if sys.argv[1:] == ['new'] else answers()
    FILE.write_text('[\n' + ',\n'.join(json.dumps(row, ensure_ascii=True, sort_keys=True) for row in rows) + '\n]\n', encoding='utf-8')
    print(len(rows), 'rows,', sum('code' in row for row in rows), 'refused')
