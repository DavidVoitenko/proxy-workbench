"""Every reader of data that a stranger can write: a link, a list, a file, a QR code, an answer from the network.

A target does what the program does with the data afterwards too: a server that was read has to become a link and a
configuration of the core, a file that was opened has to be shown and saved.
"""
from __future__ import annotations

import asyncio
import atexit
import base64
from contextlib import closing, suppress
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import warnings
import zipfile

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.errors import VpnError
from proxy_workbench.delivery import offline_pack, spare_note
from proxy_workbench.gateway import server as gateway
from proxy_workbench.network.dns import lab as dns_lab, system as dns_system
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own import desk
from proxy_workbench.proxies.results import check_bundle
from proxy_workbench.proxies.sources import adapters, bundle as source_bundle, desk_imports, domain_blocklist, literals
from proxy_workbench.proxies.sources.desk_sources import SourceDeskError
from proxy_workbench.integrations.telegram import probe as telegram_probe, profile as telegram_profile
from proxy_workbench.unblock.nodes import formats, links, profile, signed_list
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.unblock.nodes.store import Store
from proxy_workbench.unblock.servers import portmap
from proxy_workbench.unblock.service import moving as service_moving, service
from proxy_workbench.unblock.sharing import door_invite, family_address, family_lan, family_links, friend, handoff, moving, trip_kit
from proxy_workbench.unblock.ways import desync, psiphon, stun, tls_hello, tor_bridges
from proxy_workbench.vpn.clients import nodes as client_nodes
from proxy_workbench.vpn.home import dns as home_dns
from proxy_workbench.vpn.wireguard import profile as wireguard_profile

from .engine import Target

KEY = base64.b64encode(bytes(range(32))).decode()
URLKEY = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
UUID = '11111111-2222-4333-8444-555555555555'


def told(value):
    """The page, the journal and the files get it as UTF-8 JSON without NaN."""
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')


def usable(nodes):
    """What happens to every server after it was read."""
    for node in nodes:
        told(node.public())
        told(node.outbound())
        repr(node)
        with suppress(UnblockError):
            again = links.parse_links(links.to_link(node))
            assert again, 'a link without a server'
    with suppress(UnblockError):
        told(profile.build(nodes[:20], Options(allow_public=True), mixed_port=20000))


# Links and subscriptions ------------------------------------------------------

VMESS = json.dumps(dict(v='2', ps='name', add='example.com', port='443', id=UUID, aid='0', scy='auto', net='ws', type='none',
                        host='example.com', path='/ws', tls='tls', sni='example.com', alpn='h2', fp='chrome'))
LINKS = (
    f'vless://{UUID}@example.com:443?encryption=none&security=reality&sni=example.org&fp=chrome&pbk={URLKEY}&sid=ab12&type=tcp'
    '&flow=xtls-rprx-vision#Name',
    f'vless://{UUID}@example.com:443?security=tls&sni=example.org&type=ws&path=%2Fws%3Fed%3D2048&host=example.org#Name',
    f'vless://{UUID}@example.com:443?security=tls&type=xhttp&path=%2Fx&mode=auto&extra=%7B%22xPaddingBytes%22%3A%22100-1000%22%7D#Name',
    f'vless://{UUID}@[2001:db8::1]:443?security=tls&type=grpc&serviceName=name&alpn=h2,http/1.1#Name',
    'vmess://' + base64.b64encode(VMESS.encode()).decode(),
    'trojan://password@example.com:443?security=tls&sni=example.org&type=ws&path=%2F#Name',
    'ss://' + base64.b64encode(b'chacha20-ietf-poly1305:password').decode() + '@example.com:8388#Name',
    'ss://' + base64.b64encode(b'aes-128-gcm:password@example.com:8388').decode() + '#Name',
    'ss://2022-blake3-aes-256-gcm:' + KEY.replace('=', '%3D') + '@example.com:8388?plugin=v2ray-plugin%3Btls%3Bhost%3Dexample.org#Name',
    'ssr://' + base64.urlsafe_b64encode(b'example.com:8388:origin:aes-256-cfb:plain:cGFzcw/?obfsparam=&protoparam=&remarks=TmFtZQ').decode(),
    'hysteria2://password@example.com:443/?sni=example.org&obfs=salamander&obfs-password=other&insecure=0&mport=20000-30000#Name',
    'hysteria://example.com:443?auth=password&upmbps=10&downmbps=50&peer=example.org&alpn=h3#Name',
    f'tuic://{UUID}:password@example.com:443?congestion_control=bbr&udp_relay_mode=native&alpn=h3&sni=example.org#Name',
    'anytls://password@example.com:443?sni=example.org#Name',
    f'wireguard://{KEY.replace("=", "%3D")}@example.com:51820?publickey={KEY.replace("=", "%3D")}&address=10.0.0.2%2F32&mtu=1280&reserved=1,2,3#Name',
    'socks5://user:password@example.com:1080#Name', 'http://user:password@example.com:8080#Name',
    'naive+https://user:password@example.com:443#Name', 'mierus://user:password@example.com?profile=default&port=2999&protocol=TCP#Name',
    'ssh://user:password@example.com:22#Name',
    links.to_link(links.Node.build(dict(
        type='trusttunnel', server='example.com', port=443, username='user', password='secret',
        sni='example.com', quic=False, **{'health-check': True, 'client-fingerprint': 'chrome'}))),
    'snell://password@example.com:443?version=4#Name')
CLASH = f'''proxies:
  - {{name: one, type: ss, server: example.com, port: 8388, cipher: aes-128-gcm, password: "secret"}}
  - name: two
    type: vless
    server: example.org
    port: 443
    uuid: {UUID}
    tls: true
    servername: example.net
    network: ws
    ws-opts:
      path: /ws
      headers: {{Host: example.net}}
    alpn: [h2, http/1.1]
  - name: &label three
    type: hysteria2
    server: 192.0.2.1
    ports: 20000-30000
    password: |-
      secret
  - {{name: tt, type: trusttunnel, server: example.com, port: 443, username: user, password: secret}}
  - {{name: sq, type: shadowquic, server: example.com, port: 443, username: user, password: secret, sni: example.com}}
  - {{name: su, type: sudoku, server: example.com, port: 443, key: secret}}
proxy-groups:
  - {{name: all, type: select, proxies: [one, two]}}
'''
SING_BOX = json.dumps(dict(outbounds=[
    dict(type='vless', tag='one', server='example.com', server_port=443, uuid=UUID, flow='xtls-rprx-vision',
         tls=dict(enabled=True, server_name='example.org', utls=dict(enabled=True, fingerprint='chrome'),
                  reality=dict(enabled=True, public_key=URLKEY, short_id='ab12'))),
    dict(type='shadowsocks', tag='two', server='example.com', server_port=8388, method='aes-128-gcm', password='secret'),
    dict(type='selector', tag='all', outbounds=['one', 'two'])],
    endpoints=[dict(type='wireguard', tag='three', address=['10.0.0.2/32'], private_key=KEY, mtu=1280,
                    peers=[dict(address='192.0.2.1', port=51820, public_key=KEY, allowed_ips=['0.0.0.0/0'], reserved=[1, 2, 3])])]))
XRAY = json.dumps([dict(remarks='name', outbounds=[dict(protocol='vless', tag='proxy', settings=dict(vnext=[dict(
    address='example.com', port=443, users=[dict(id=UUID, encryption='none', flow='xtls-rprx-vision')])]),
    streamSettings=dict(network='tcp', security='reality', realitySettings=dict(
        serverName='example.org', publicKey=URLKEY, shortId='ab12', fingerprint='chrome'))),
    dict(protocol='shadowsocks', settings=dict(servers=[dict(address='example.com', port=8388, method='aes-128-gcm', password='x')])),
    dict(protocol='freedom')])])
SIP008 = json.dumps(dict(version=1, servers=[dict(id=UUID, remarks='name', server='example.com', server_port=8388,
                                                  password='secret', method='aes-128-gcm', plugin='', plugin_opts='')]))
CONF = f'''[Interface]
PrivateKey = {KEY}
Address = 10.0.0.2/32, fd00::2/128
DNS = 1.1.1.1, example.com
MTU = 1280

[Peer]
PublicKey = {KEY}
PresharedKey = {base64.b64encode(bytes(32 * [7])).decode()}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = example.com:51820
PersistentKeepalive = 25
'''
AMNEZIA = CONF.replace('MTU = 1280', 'MTU = 1280\nJc = 4\nJmin = 40\nJmax = 70\nS1 = 10\nS2 = 20\nH1 = 1\nH2 = 2\nH3 = 3\nH4 = 4\nI1 = <b 0x01><r 8>')


def one_link(text):
    usable(links.parse_links(text))


def subscription(text):
    for source in ('personal', 'public'):
        with suppress(UnblockError):
            found = formats.parse(text, source)
            assert found.kind in formats.KINDS
            told([[row.line, row.code] for row in found.skipped])
            usable(found.nodes)


def client_list(raw):
    client_nodes.parse(raw)


def conf(raw):
    told(wireguard_profile.audit(raw))
    wireguard_profile.parse(raw)


def family_link(text):
    usable([family_links.decode(text)])


def _family():
    """A saved server of a family, and the good content of a message from its owner about a new address."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    private = bytes(range(32))
    public = X25519PrivateKey.from_private_bytes(private).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return private, (links.parse_link(LINKS[0].replace(URLKEY, base64.urlsafe_b64encode(public).decode().rstrip('='))),)


OWNER, FAMILY = _family()
MOVED = json.dumps(dict(server='8.8.8.8', port=443, hysteria=8443, pin='0' * 32))


def _sealed(body):
    """The same content as the owner would send it: closed for one account and signed."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce, key = bytes(12), bytes(range(16))
    head = (1_800_000_000).to_bytes(4, 'big') + nonce + b'\1' + family_address._mix(key, family_address._pad(UUID, nonce))
    raw = head + AESGCM(key).encrypt(nonce, body, family_address._CONTEXT + head)
    raw += family_address.sign(OWNER, family_address._CONTEXT + raw)
    return family_address.PREFIX + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def moved_family(text):
    """A pasted message: as a stranger can write it, or a damaged content with the right signature."""
    if not text.startswith(family_address.PREFIX):
        text = _sealed(text.encode('utf-8', 'surrogatepass'))
    change = family_address.read(text, FAMILY)
    told(change.place)
    usable([new for _, new in change.pairs])


def _seal_phone(body):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return bytes(12) + AESGCM(bytes(32)).encrypt(bytes(12), body, family_lan._SEAL)


def family_phone(raw):
    """A sealed list of public servers from a phone, or damaged JSON inside a valid seal."""
    if len(raw) < 28 or raw[:12] != bytes(12):
        raw = _seal_phone(raw)
    usable(family_lan._open_phone(bytes(32), raw))


def _spare_signer():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return private, public


SPARE_KEY, SPARE_PUB = _spare_signer()
SPARE_NOTE = spare_note.write(
    version='4.8.0', made=1_800_000_000, withdrawn=['4.7.0'],
    places=dict(github_raw='0' * 40),
    files={'proxy-workbench-4.8.0-windows-x64.exe': dict(size=4, sha256='0' * 64, pieces=[[4, '0' * 64]])},
    sign=SPARE_KEY.sign)


def spare_note_read(raw):
    """A signed note from a spare place, or damaged content with a valid signature."""
    if not spare_note.ours(raw):
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            spare_note.read(raw, keys=(SPARE_PUB,))
            return
        raw = json.dumps(dict(
            format=spare_note.FORMAT, text=text,
            signature=base64.b64encode(SPARE_KEY.sign(spare_note.PURPOSE + raw)).decode('ascii'))).encode('utf-8')
    note = spare_note.read(raw, keys=(SPARE_PUB,))
    told(note.places)


def door_invite_read(text):
    invitation = door_invite.read(text, now=1_800_000_000)
    told(invitation.public())
    usable(invitation.nodes)


# Files ------------------------------------------------------------------------

PASSWORD = 'ABCDE-FGHJK-MNPQR-STVWX'
NODES = json.dumps(dict(pwbpool=2, nodes=[links.parse_link(LINKS[0]).outbound(), links.parse_link(LINKS[6]).outbound()], public=[1]))
PART = json.dumps(dict(
    moving=1, store=dict(nodes=[dict(name='one', options=links.parse_link(LINKS[0]).options, enabled=False, groups=['manual'],
                                     subscriptions=[0])],
                         subscriptions=[dict(url='https://example.com/sub', name='list', interval=24)]),
    private=dict(options=dict(mode='all'), names={'0123456789abcdef': 'home'}, selected='0123456789abcdef', promised=dict(),
                 desync=dict(), mobile=True, bridges=[], server=dict(host='example.com')),
    files={'server.json': '{}'}, side={'gui-settings.json': '{}'},
    accounts=[dict(lines=['http://user:password@example.com:8080'], about=dict(provider='shop'))]))


def shared_keys(raw):
    found = handoff.unpack_nodes(raw)
    assert found.nodes and found.skipped >= 0
    usable(found.nodes)


def other_computer(text):
    """The settings of another computer. The password is right here, the content is not."""
    with patch.object(moving, '_unseal', lambda content, password, limit: content):
        part = moving.unpack(text.encode('utf-8', 'surrogatepass'), PASSWORD)
    if part is None:
        return
    told(moving.summary(part))
    part['accounts'] = []                       # They would ask for the password store of this system.
    with tempfile.TemporaryDirectory() as folder, closing(service.Service(Path(folder))) as owner:
        told(service_moving.take(owner, part))
        told([entry.node.public() for entry in owner.store.entries()])
        Store(owner.folder).entries()           # It has to be readable after the next start too.


def _bundles():
    file = Path(tempfile.mkdtemp()) / 'notes.txt'
    file.write_text('hello')
    try:
        with patch.object(handoff, '_derive', _derive):
            return (handoff.bundle((), [file]), handoff.bundle([links.parse_link(LINKS[0])], [file], password=PASSWORD))
    finally:
        file.unlink()
        file.parent.rmdir()


def _derive(password, salt):                    # The real one takes a third of a second on purpose.
    return hashlib.sha256(password.encode('utf-8') + salt).digest()


def pwopen(raw):
    with patch.object(handoff, '_derive', _derive):
        for password in (None, PASSWORD):
            with suppress(UnblockError):
                opened = handoff.open_bundle(raw, password)
                told(opened.public())
                with tempfile.TemporaryDirectory() as folder:
                    for item in opened.files:
                        saved = handoff.save(item, Path(folder), allow_unverified=True)
                        assert saved.resolve().parent == Path(folder).resolve(), 'a file outside of the chosen folder'


OVPN = 'client\ndev tun\nproto udp\nremote vpn.example.com 1194\nremote 192.0.2.1 443 tcp\nresolv-retry infinite\nnobind\n' \
       'remote-cert-tls server\ncipher AES-256-GCM\nauth SHA256\nauth-user-pass\nverb 3\n<ca>\n-----BEGIN CERTIFICATE-----\nMIIB\n' \
       '-----END CERTIFICATE-----\n</ca>\n<tls-crypt>\n-----BEGIN OpenVPN Static key V1-----\n' + '\n'.join(['0123456789abcdef' * 2] * 16) \
       + '\n-----END OpenVPN Static key V1-----\n</tls-crypt>\n'


def pack_file(raw):
    """The set for a trip. Its signature is right here, so a mistake of the signer is found too."""
    with tempfile.TemporaryDirectory() as folder, patch.object(offline_pack, '_signature', lambda *_: None), \
            patch.object(offline_pack, '_publisher', lambda *_: bytes(32)):
        path = Path(folder).resolve() / 'trip.pwpack'
        path.write_bytes(raw)
        for read in (lambda: trip_kit._read_pack_header(path, None), lambda: trip_kit._extract_pack_payload(path, None, set())):
            with suppress(UnblockError):
                read()


def _pack():
    files = {name: dict(size=4, sha256=hashlib.sha256(b'file').hexdigest())
             for name, kind in offline_pack.platforms(PRODUCT_VERSION).items() if 'arm64' in name or kind == '.exe'}
    files['fresh.txt'] = dict(size=5, sha256=hashlib.sha256(b'list\n').hexdigest())
    line, _ = offline_pack._inventory(dict(version=PRODUCT_VERSION, expires=2_000_000_000, files=files))
    return line + bytes(64) + b'list\n' + b'file' * (len(files) - 1)


def kit_file(raw):
    """A folder for a trip as one ZIP file: either its bytes, or its texts as JSON. Then the sums and the table fit them."""
    if raw[:1] == b'{':
        try:
            kit = json.loads(raw)
        except (ValueError, RecursionError):
            return
        if type(kit) is not dict or type(kit.get('files')) is not dict or not all(type(text) is str for text in kit['files'].values()):
            return
        files = {name: text.encode('utf-8', 'surrogatepass') for name, text in kit['files'].items()}
        files[trip_kit.SUMS] = ''.join(f'{hashlib.sha256(body).hexdigest()}  {name}\n' for name, body in files.items()).encode(
            'utf-8', 'surrogatepass')
        manifest = kit.get('manifest')
        if type(manifest) is dict and manifest.get('files') == 'right':
            manifest['files'] = [dict(path=name, size=len(body), sha256=hashlib.sha256(body).hexdigest()) for name, body in files.items()]
        # A text stands there as it is, so the table itself can be damaged as well.
        files[trip_kit.MANIFEST] = (manifest if type(manifest) is str else json.dumps(manifest)).encode('utf-8', 'surrogatepass')
        stream = io.BytesIO()
        with warnings.catch_warnings(), zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            warnings.simplefilter('ignore')
            for name, body in files.items():
                name = name.replace('\0', '').encode('utf-8', 'replace').decode() or 'a'     # As every archiver has to write it.
                archive.writestr(zipfile.ZipInfo(name), body, zipfile.ZIP_DEFLATED)
        raw = stream.getvalue()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder).resolve() / 'kit.zip'
        path.write_bytes(raw)
        told(trip_kit.verify_kit(path))


KIT = dict(manifest=dict(format=trip_kit.FORMAT, product='Proxy Workbench', version=PRODUCT_VERSION, country='DE', language='en', created=1,
                         expires=2, servers_count=1, country_servers_count=1, has_iphone=False, installers=[], verification='', files='right'),
           files={'servers/trip-de.pwopen': 'PK', 'servers/fresh.txt': '# pwb1', 'README-en.txt': 'hello'})


def _kit_bytes():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in (trip_kit.MANIFEST, trip_kit.SUMS):
            archive.writestr(zipfile.ZipInfo(name), b'{"format": "' + b'x' * 50 + b'"}', zipfile.ZIP_DEFLATED)
    return stream.getvalue()


def signed(raw):
    path = '/DavidVoitenko/proxy-workbench/servers/fresh.txt'
    sure = signed_list.proved(path, raw)
    assert sure is None, 'a list without our signature'


def country_file(raw):
    """A country database from the network. Its text is inside of gzip."""
    for body in (raw, gzip.compress(raw, 1, mtime=0)):
        with suppress(ValueError):
            geoip.inspect_country_asset(body)
        with suppress(ValueError):
            geoip.validate_download(body)
        with suppress(ValueError):
            geoip.validate_asn_download(body)


# Answers from the network ------------------------------------------------------

def _dns(name='example.com', records=1, flags=0x8180):
    body = struct.pack('!6H', 0, flags, 1, records, 0, 0) + dns_lab.encode_name(name) + struct.pack('!HH', 1, 1)
    return body + (b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + bytes((192, 0, 2, 1))) * records


def dns_answer(raw):
    dns_lab.parse_message(raw)
    told(list(dns_system.answer(raw, 'example.com').addresses))


def dns_question(raw):
    ident, _, name, kind, question = home_dns._question(raw)
    assert home_dns.site(name) == name and 0 <= ident < 65536 and kind and question in raw


BINDING = stun.encode(stun.BINDING, stun.SUCCESS, [(stun.ATTR_MAPPED_ADDRESS, stun.encode_address('192.0.2.1', 5000, bytes(12)))],
                      transaction=bytes(12), fingerprint=True)
REFUSED = stun.encode(3, stun.ERROR, [(stun.ATTR_ERROR_CODE, stun.encode_error(401, 'Unauthorized')), (0x0014, b'example.org'),
                                      (0x0015, b'obMatJos2AAACnonce')], transaction=bytes(12))


def stun_answer(raw):
    message = stun.decode(raw)
    stun.verify(message, b'key')
    for name, value in message.attributes:
        for read in (lambda: stun.decode_address(value, message.transaction), lambda: stun.decode_plain_address(value),
                     lambda: stun.password_algorithms(value), lambda: stun.number(message, name)):
            with suppress(stun.StunError):
                read()
    with suppress(stun.StunError):
        assert len(stun.encode(3, stun.REQUEST, stun.LongTerm.answer(message, 'user', 'password').attributes())) < 4096
    stun.error_code(message)
    stun.alternates(message)


def router_answer(raw):
    for read in (lambda: portmap._pcp_answer(raw, 'udp', 5000, raw[24:36]), lambda: portmap._pmp_answer(raw, 0),
                 lambda: portmap._pmp_answer(raw, 1, 5000)):
        with suppress(portmap._Refused):
            told(read())


ROUTER = b'''<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><URLBase>http://192.0.2.1:5000/</URLBase>
<device><serviceList><service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType>
<controlURL>/ctl/IPConn</controlURL></service></serviceList></device></root>'''


def router_page(raw):
    with patch.object(portmap, '_http', lambda *args, **kwargs: (200, raw)):
        for address in portmap._services('http://192.0.2.1:5000/root.xml', '192.0.2.1').values():
            assert portmap._same_host(address, '192.0.2.1')
        portmap._soap('http://192.0.2.1:5000/', 'urn:x', 'GetExternalIPAddress')
    with patch.object(portmap, '_http', lambda *args, **kwargs: (500, raw)), suppress(portmap._Refused):
        portmap._soap('http://192.0.2.1:5000/', 'urn:x', 'AddPortMapping')


def _hello(name=b'example.com'):
    names = struct.pack('!HBH', len(name) + 3, 0, len(name)) + name
    extensions = (struct.pack('!HH', 0, len(names)) + names + struct.pack('!HHHB', 16, 5, 3, 2) + b'h2'
                  + struct.pack('!HHB', 43, 3, 2) + b'\x03\x04')
    body = b'\x03\x03' + bytes(32) + b'\0' + struct.pack('!HH', 2, 0x1301) + b'\x01\0' + struct.pack('!H', len(extensions)) + extensions
    return b'\x16\x03\x01' + struct.pack('!H', len(body) + 4) + b'\x01' + len(body).to_bytes(3) + body


def hello(raw):
    tls_hello.missing(raw)
    tls_hello.parse(raw)


# Connections that come in --------------------------------------------------------

LOOP = asyncio.new_event_loop()
atexit.register(LOOP.close)


class Wire:
    """The other side has sent all of it at once and hung up. Nothing is waited for."""

    def __init__(self):
        self.sent, self.transport = [], self

    def write(self, data):
        self.sent.append(bytes(data))

    async def drain(self):
        pass

    wait_closed = drain

    def is_closing(self):
        return False

    def can_write_eof(self):
        return True

    def close(self):
        pass

    write_eof = abort = close

    def get_extra_info(self, name, default=None):
        return {'peername': ('192.0.2.9', 50000), 'sockname': ('127.0.0.1', 20000)}.get(name, default)


def incoming(serve, raw, limit=65536):
    async def one():
        reader, writer = asyncio.StreamReader(limit), Wire()
        reader.feed_data(raw)
        reader.feed_eof()
        return await serve(reader, writer), b''.join(writer.sent)
    return LOOP.run_until_complete(one())


RELAY = friend.Relay()
RELAY.accounts['guest'] = SimpleNamespace(password='secret')
SOCKS = b'\5\1\2\1\5guest\6secret\5\1\0'


def guest(raw):
    async def serve(reader, writer):
        account = await RELAY._login(reader, writer)
        assert account.password.encode() in raw, 'let in without the password'
        command, name, number = await RELAY._request(reader)
        assert 0 <= command < 256 and type(name) is str and 0 <= number < 65536
    incoming(serve, raw)


BYPASS = desync.Proxy(resolver=object())


def bypass_client(raw):
    async def serve(reader, writer):
        first = await reader.readexactly(1)
        found = await (BYPASS._accept_socks if first == b'\5' else BYPASS._accept_http)(first, reader, writer)
        assert found.host and 0 < found.port < 65536
    incoming(serve, raw)


async def _no_way(*args, **kwargs):
    raise gateway.UpstreamError('no network here')


def _gateway():
    port = gateway.Gateway(gateway.Pool(tempfile.gettempdir() + '/pwb-fuzz-empty'), 'secret-of-the-port')
    port._connect_request = _no_way
    return port


GATEWAY = _gateway()


def gateway_client(raw):
    GATEWAY.auth_backoff = type(GATEWAY.auth_backoff)('Gateway')         # Otherwise only the first ones are read.
    GATEWAY.token = None if raw[:1] != b'\5' else 'secret-of-the-port'
    _, sent = incoming(GATEWAY.handle, raw)
    assert not sent.startswith(b'HTTP/') or sent.count(b'\r\n\r\n') >= 1, 'half an answer'


# Proxy lists ------------------------------------------------------------------

PROXIES = ('192.0.2.1:8080\nsocks5://192.0.2.2:1080\n# note\n192.0.2.3:3128 # HTTP\nhttp://user:pass@192.0.2.4:80\n[2001:db8::1]:8080\n'
           '192.0.2.5\t8080\tDE\n<td>192.0.2.6</td><td>8080</td>\n')
PAGE = ('<table><tr><th>IP</th><th>Port</th><th>Code</th><th>Https</th></tr><tr><td>192.0.2.1</td><td>8080</td><td>DE</td><td>yes</td></tr>'
        '<tr><td colspan="2">192.0.2.2:1080</td><td>US</td></tr></table>')
RECORDS = json.dumps(dict(data=[dict(ip='192.0.2.1', port='8080', protocols=['http', 'socks5'], country='DE'),
                                dict(proxy='http://192.0.2.2:80', ip='192.0.2.2', port=80, protocol='http')]))
SHAPES = (('line', dict(legacy_kind='auto')), ('line', dict(legacy_kind='text')), ('line', dict(legacy_kind='http-fields')),
          ('line', dict(default_protocol='socks5', line_address='first-token')),
          ('json-records', dict(path='data', fields=dict(ip='ip', port='port', protocol='protocols', country='country'))),
          ('html-table', dict(columns=dict(ip='IP', port='Port', country='Code'))),
          ('html-table', dict(columns=dict(ip=0, port=1))))


def proxy_page(raw):
    for kind, config in SHAPES:
        with suppress(adapters.AdapterError):
            page = adapters.parse_page(raw, dict(kind=kind, profile='generic-v1', config=config), limits=dict(max_records=1000))
            told(page['rejects'])
            assert len(page['records']) <= 1000
            for record in page['records']:      # What else a list claims is only kept when it has the right form.
                assert record['values'] and all(type(value) is str for value in record['values'])
    literals.decode_html_literals(raw.decode('utf-8', 'replace'))


def own_proxies(text):
    desk.parse_list(text)


def import_document(text):
    desk_imports.parse_document(text)


def bridges(text):
    tor_bridges.parse_many(text)


def psiphon_file(raw):
    psiphon.prepare(psiphon.read_config(raw))


def telegram_secret(text):
    telegram_probe.decode_secret(text)


def telegram_link(text):
    telegram_profile._socks_link(text)


def telegram_proxy(text):
    told(telegram_profile._mtproto_link(text))


def domain_list(text):
    told(domain_blocklist.parse_text(text)[0])


BUNDLE = json.dumps(dict(
    version=1, name='Example', sites=dict(one=dict(origin='https://example.com')),
    templates=dict(ok=dict(method='GET', rules=[dict(type='status', codes=[200])])),
    checks=[dict(id='home', template='ok', site='one', path='/')]))
DOOR_INVITE = door_invite.write('minecraft', [('tcp', 25565)], 2_000_000_000, [LINKS[0].replace('example.com', '8.8.8.8')])
SOURCES = json.dumps(dict(schema_version=1, sources=[dict(url='https://example.com/list.txt', kind='http')]))
WORDS = ('type=ws', 'type=grpc', 'type=xhttp', 'type=httpupgrade', 'type=kcp', 'security=tls', 'security=reality', 'pbk=' + URLKEY,
         'insecure=1', 'allowInsecure=1', '[Interface]', '[Peer]', 'proxies:', 'outbounds', 'servers', '://', 'vless://', 'ss://',
         'Endpoint = ', 'AllowedIPs = ', KEY, UUID, '192.0.2.1', '2001:db8::1', 'socks5', '\r\n', '---', '? ', '- - - ')

TARGETS = (
    Target('link', one_link, LINKS[:-1], (UnblockError,), WORDS),
    Target('subscription', subscription, (*('\n'.join(LINKS[at:at + 4]) for at in range(0, 16, 4)), CLASH, SING_BOX, XRAY, SIP008, CONF, AMNEZIA,
                                          *((OVPN,) if 'openvpn' in formats.KINDS else ()),
                                          base64.b64encode('\n'.join(LINKS[:4]).encode()).decode()), words=WORDS, seconds=3),
    Target('subscription-bytes', subscription, tuple(text.encode() for text in (CLASH, SING_BOX, CONF)) + (LINKS[0].encode('utf-16'),),
           words=WORDS, seconds=3),
    Target('client-list', client_list, (
        b'proxies:\n  - {name: "one", type: ss, server: 8.8.8.8, port: 8388, cipher: aes-128-gcm, password: "' + b'secret' * 5 + b'"}\n',
        json.dumps(dict(outbounds=[dict(type='trojan', tag='one', server='8.8.8.8', server_port=443, password='secret' * 5,
                                        tls=dict(enabled=True, server_name='exit.example.com'))])).encode(),
        b'trojan://' + b'secret' * 5 + b'@8.8.8.8:443?sni=exit.example.com'), (VpnError,), WORDS),
    Target('wireguard-conf', conf, (CONF.encode(),), (wireguard_profile.WireGuardProfileError,), WORDS),
    Target('family-link', family_link, (family_links.encode(links.parse_link(LINKS[5].replace('example.com', '8.8.8.8'))),), (UnblockError,), WORDS),
    Target('family-address', moved_family, (MOVED, _sealed(MOVED.encode())), (UnblockError,)),
    Target('family-phone', family_phone, (NODES.encode(), _seal_phone(NODES.encode())), (UnblockError,)),
    Target('door-invite', door_invite_read, (DOOR_INVITE,), (UnblockError,)),
    Target('spare-note', spare_note_read, (SPARE_NOTE, json.loads(SPARE_NOTE)['text'].encode()), (spare_note.Refused,)),
    Target('check-bundle', lambda raw: told(check_bundle.parse_bundle(raw).config), (BUNDLE.encode(),), (check_bundle.CheckBundleError,)),
    Target('shared-keys', shared_keys, (NODES.encode(),), (UnblockError,), WORDS),
    Target('other-computer', other_computer, (PART,), (UnblockError,), WORDS),
    Target('pwopen', pwopen, _bundles()),
    Target('pwpack', pack_file, (_pack(),)),
    Target('trip-kit', kit_file, (json.dumps(KIT).encode(), _kit_bytes()), (UnblockError,), ('PK\5\6', 'servers/DE.txt', 'iphone/a.json')),
    Target('signed-list', signed, (b'# pwb1 /DavidVoitenko/proxy-workbench/servers/fresh.txt 2026-12-23T00:00:00Z 1 ' + b'0' * 64 + b' '
                                   + base64.b64encode(bytes(64)) + b'\nss://x\n',)),
    Target('country-file', country_file, (b'1.0.0.0,1.0.0.255,AU\n2001:200::,2001:200:ffff:ffff:ffff:ffff:ffff:ffff,JP\n',
                                          gzip.compress(b'1.0.0.0,1.0.0.255,AU\n', mtime=0),
                                          b'1.0.0.0,1.0.0.255,13335,"Example, Inc."\n')),
    Target('dns-answer', dns_answer, (_dns(), _dns(records=3)), (dns_lab.Malformed,)),
    Target('dns-question', dns_question, (_dns(records=0, flags=0x100),), (ValueError,)),
    Target('stun-answer', stun_answer, (BINDING, REFUSED), (stun.StunError,)),
    Target('router-answer', router_answer, (b'\2\x81\0\0' + (3600).to_bytes(4) + bytes(16) + b'n' * 12 + b'\x11\0\0\0' + struct.pack('!HH', 5000, 5000)
                                            + b'\0' * 10 + b'\xff\xff\xc0\0\2\1', b'\0\x80\0\0\0\0\0\1\xc0\0\2\1')),
    Target('router-page', router_page, (ROUTER,), (ValueError, portmap.ElementTree.ParseError)),
    Target('tls-hello', hello, (_hello(),), (tls_hello.NotHello,)),
    Target('guest', guest, (SOCKS + b'\1\xc0\0\2\1\0\x50', SOCKS + b'\3\x0bexample.com\1\xbb'),
           (OSError, EOFError, ValueError, friend._Denied)),
    Target('bypass-client', bypass_client, (b'\5\1\0\5\1\0\3\x0bexample.com\1\xbb', b'CONNECT example.com:443 HTTP/1.1\r\nHost: x\r\n\r\n',
                                            b'POST http://example.com/a?b HTTP/1.1\r\nHost: x\r\nContent-Length: 3\r\nUpgrade: websocket\r\n\r\nabc'),
           (OSError, EOFError, asyncio.LimitOverrunError, desync._Refused)),
    Target('gateway-client', gateway_client, (
        b'\5\1\2\1\1u\x12secret-of-the-port\5\1\0\3\x0bexample.com\1\xbb', b'CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n',
        b'GET http://example.com/a?b HTTP/1.1\r\nHost: example.com\r\nTrailer: x\r\nProxy-Authorization: Basic dTpw\r\n\r\n',
        b'GET /status HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nAccept: */*\r\n\r\n')),
    Target('proxy-page', proxy_page, (PROXIES.encode(), PAGE.encode(), RECORDS.encode()), seconds=3),
    Target('own-proxies', own_proxies, (PROXIES, 'host,port,login,password\n192.0.2.1,80,user,pass\n', '192.0.2.1:80:user:pass\n'),
           (desk.PersonalError,), seconds=3),
    Target('import-document', import_document, ('proxies:\n  - name: one\n    type: ss\n    server: example.com\n    port: 8388\n', SIP008), (SourceDeskError,), seconds=3),
    Target('tor-bridges', bridges, ('obfs4 192.0.2.1:443 ' + 'A' * 40 + ' cert=' + base64.b64encode(bytes(52)).decode().rstrip('=') + ' iat-mode=0',
                                    '192.0.2.1:443 ' + 'A' * 40), (UnblockError,)),
    Target('psiphon-file', psiphon_file, (json.dumps(dict.fromkeys(psiphon._REQUIRED, 'x')).encode(),), (UnblockError,)),
    Target('telegram-secret', telegram_secret, ('ee' + '00' * 16 + b'example.com'.hex(), 'dd' + '00' * 16, base64.urlsafe_b64encode(bytes(range(200, 216))).decode().rstrip('=')), (ValueError,)),
    Target('telegram-link', telegram_link, ('tg://socks?server=example.com&port=1080&user=me&pass=se%2Bcret',
                                            'https://t.me/socks?server=192.0.2.1&port=1080'),
           (ValueError, desk.PersonalError, telegram_profile.ProfileError)),
    Target('telegram-proxy', telegram_proxy, ('tg://proxy?server=example.com&port=443&secret=' + 'dd' + '01' * 16,), (ValueError,)),
    Target('domain-list', domain_list, ('0.0.0.0 example.com\n||example.org^\naddress=/example.net/\n*.example.com # note\n',),
           (domain_blocklist.BlocklistError,), seconds=3),
    Target('source-bundle', lambda raw: source_bundle.parse_bundle(raw), (SOURCES.encode(),), (source_bundle.BundleError,)),
)
