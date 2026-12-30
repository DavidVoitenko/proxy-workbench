"""Own servers of every kind that the public lists hold, and the same servers as entries of a list.

One Mihomo of the pinned version listens as VLESS, VMess, Trojan, Shadowsocks, AnyTLS, Hysteria2, TUIC, HTTP and SOCKS5.
amneziawg-go serves WireGuard, plain and masked.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import random
import subprocess
import uuid

from places import CLASSES, REFUSING, SILENT


COVER = 'www.microsoft.com'             # The site that a REALITY server shows to strangers.
APPROVED_COVER = 'ya.ru'
_ID = str(uuid.UUID(int=0x5c1d7f0a4e2b4c6d8e9fa1b2c3d4e5f6))
_WORD = 'closed-networks-lab-password'
_KEY = base64.b64encode(bytes(range(32))).decode()
#: The numbers of a common AmneziaWG set: other headers, padding and packets of noise before the first message.
MASK = dict(jc=4, jmin=40, jmax=70, s1=57, s2=93, h1=1407123651, h2=902346187, h3=2030918745, h4=511870923)


@dataclass
class Server:
    kind: str
    place: str                          # a class of `CLASSES`
    options: dict                       # the entry of a list, in the spelling of Mihomo
    listener: dict = None
    limited: bool = False               # made for networks with an approved list
    names: tuple = field(default=())    # its own name, for the DNS
    listed: bool = True                 # in the lists. The others only answer what a filter does with their kind

    @property
    def label(self):
        return f'{self.kind} · {self.place}'


def _keys(core, what):
    text = subprocess.run([core, 'generate', what], capture_output=True, text=True, check=True).stdout
    return [line.partition(':')[2].strip() for line in text.splitlines() if ':' in line]


def make(core):
    """All living servers. `core` is the path of Mihomo, which makes the keys."""
    secret, public = _keys(core, 'reality-keypair')[:2]
    found, used = [], {}

    def address(place):
        used[place] = used.get(place, 9) + 1
        return CLASSES[place] + str(used[place])

    def add(kind, place, options, listener, port=443, limited=False, name=None, listed=True):
        at = address(place)
        host = name.format(used[place]) if name else at
        row = dict(options, server=host, port=port, **({} if options['type'] in ('hysteria2', 'tuic') else {'udp': True}))
        if name:
            for key in ('servername', 'sni'):
                if key in row:
                    row[key] = host
            if 'ws-opts' in row:
                row['ws-opts'] = dict(row['ws-opts'], headers={'Host': host})
        listener = listener and dict(listener, name=f'in-{len(found)}', listen=at, port=port)
        found.append(Server(kind, place, row, listener, limited, ((host, [at]),) if name else (), listed))

    pem = dict(certificate='./server.crt', **{'private-key': './server.key'})
    person = [dict(username='lab', uuid=_ID)]

    def reality(kind, place, transport, listen, cover=COVER, flow=None, **more):
        user = [dict(person[0], **({'flow': flow} if flow else {}))]
        add(kind, place, {'type': 'vless', 'uuid': _ID, 'tls': True, 'servername': cover, 'client-fingerprint': 'chrome',
                          'reality-opts': {'public-key': public, 'short-id': '0123456789abcdef'},
                          **({'flow': flow} if flow else {}), **transport},
            {'type': 'vless', 'users': user, **listen, 'reality-config': {
                'dest': f'{cover}:443', 'private-key': secret, 'short-id': ['0123456789abcdef'], 'server-names': [cover]}},
            **more)

    forms = {
        'vless-reality': (dict(network='tcp'), {}, 'xtls-rprx-vision'),
        'vless-reality-xhttp': ({'network': 'xhttp', 'xhttp-opts': dict(path='/up', mode='stream-one')},
                                {'xhttp-config': dict(path='/up', mode='auto')}, None),
        'vless-reality-grpc': ({'network': 'grpc', 'grpc-opts': {'grpc-service-name': 'lab'}},
                               {'grpc-service-name': 'lab'}, None),
    }
    for kind, (transport, listen, flow) in forms.items():
        for place in ('rare', 'hosting'):
            reality(kind, place, transport, listen, flow=flow)
        reality(kind, 'approved', transport, listen, cover=APPROVED_COVER, flow=flow, limited=True)
    ws = {'network': 'ws', 'tls': True, 'servername': '-', 'client-fingerprint': 'chrome', 'alpn': ['http/1.1'],
          'ws-opts': dict(path='/ws')}
    for place in ('cdn', 'rare'):
        front = place[0] + '{}.lab-front.net'
        add('vless-ws', place, {'type': 'vless', 'uuid': _ID, **ws},
            {'type': 'vless', 'users': person, 'ws-path': '/ws', **pem}, name=front)
        add('vmess-ws', place, {'type': 'vmess', 'uuid': _ID, 'alterId': 0, 'cipher': 'auto', **ws},
            {'type': 'vmess', 'users': [dict(person[0], alterId=0)], 'ws-path': '/ws', **pem}, name=front)
    for place in ('hosting', 'rare'):
        front = place[0] + '{}.lab-host.net'
        add('trojan', place, {'type': 'trojan', 'password': _WORD, 'sni': '-', 'client-fingerprint': 'chrome'},
            {'type': 'trojan', 'users': [dict(username='lab', password=_WORD)], **pem}, name=front)
        add('ss-2022', place, dict(type='ss', cipher='2022-blake3-aes-256-gcm', password=_KEY),
            dict(type='shadowsocks', cipher='2022-blake3-aes-256-gcm', password=_KEY, udp=True), port=8388)
        add('ss-aead', place, dict(type='ss', cipher='chacha20-ietf-poly1305', password=_WORD),
            dict(type='shadowsocks', cipher='chacha20-ietf-poly1305', password=_WORD, udp=True), port=8388)
        add('anytls', place, {'type': 'anytls', 'password': _WORD, 'sni': '-', 'client-fingerprint': 'chrome'},
            {'type': 'anytls', 'users': {'lab': _WORD}, **pem}, name=front)
        add('hysteria2', place, dict(type='hysteria2', password=_WORD, sni='-'),
            {'type': 'hysteria2', 'users': {'lab': _WORD}, **pem}, name=front)
        add('hysteria2-obfs', place, {'type': 'hysteria2', 'password': _WORD, 'sni': '-', 'obfs': 'salamander',
                                      'obfs-password': _WORD},
            {'type': 'hysteria2', 'users': {'lab': _WORD}, 'obfs': 'salamander', 'obfs-password': _WORD, **pem}, name=front)
        add('tuic', place, {'type': 'tuic', 'uuid': _ID, 'password': _WORD, 'sni': '-', 'alpn': ['h3']},
            {'type': 'tuic', 'users': {_ID: _WORD}, 'alpn': ['h3'], **pem}, name=front)
        add('http', place, dict(type='http'), dict(type='http'), port=3128)
        add('socks5', place, dict(type='socks5'), dict(type='socks'), port=1080)
    # Kinds that the applications learned later. No list of the laboratory has them, so its older results stay comparable.
    add('ss-shadowtls', 'rare', {'type': 'ss', 'cipher': '2022-blake3-aes-256-gcm', 'password': _KEY, 'client-fingerprint': 'chrome',
                                 'plugin': 'shadow-tls', 'plugin-opts': dict(host=COVER, password=_WORD, version=3)},
        {'type': 'shadowsocks', 'cipher': '2022-blake3-aes-256-gcm', 'password': _KEY, 'udp': True, 'shadow-tls': {
            'enable': True, 'version': 3, 'users': [dict(name='lab', password=_WORD)], 'handshake': {'dest': f'{COVER}:443'}}}, listed=False)
    add('snell', 'rare', dict(type='snell', psk=_WORD, version=4), dict(type='snell', psk=_WORD, version=4), port=6160, listed=False)
    add('mieru', 'rare', dict(type='mieru', transport='TCP', username='lab', password=_WORD),
        dict(type='mieru', transport='TCP', users={'lab': _WORD}), port=2999, listed=False)
    for place in ('cdn', 'rare'):
        add('vless-xhttp', place, {'type': 'vless', 'uuid': _ID, 'network': 'xhttp', 'tls': True, 'servername': '-', 'client-fingerprint': 'chrome',
                                   'alpn': ['h2'], 'xhttp-opts': dict(path='/up', mode='packet-up')},
            {'type': 'vless', 'users': person, 'xhttp-config': dict(path='/up', mode='auto'), **pem}, name=place[0] + '{}.lab-xhttp.net', listed=False)
    for number, (kind, mask) in enumerate({'wireguard': None, 'amneziawg': MASK}.items()):
        theirs, ours = _keys(core, 'wg-keypair')[:2], _keys(core, 'wg-keypair')[:2]
        add(kind, 'rare', {'type': 'wireguard', 'private-key': ours[0], 'public-key': theirs[1], 'mtu': 1280,
                           'ip': f'10.66.{number}.2', **({'amnezia-wg-option': mask} if mask else {})}, None, port=51820 + number)
        found[-1].tunnel = dict(number=number, private=theirs[0], peer=ours[1], mask=mask, listen=found[-1].options['server'])
    return found


PLAIN = ('http', 'socks5')              # These are in lists of proxies, never in lists of servers.

#: For the question whether the memory of hosting companies helps: one server that answers under every address of these
#: networks. The filter closes the first, cuts the second after ten packets and leaves the third alone.
CLOSED_NET, CUT_NET, GOOD_NET = '88.198.10.', '159.69.10.', '193.233.200.'
CROWD_PORT = 8443


def crowd(core):
    """(the listener, the entry of a list without its address) of the server that stands for hundreds."""
    secret, public = _keys(core, 'reality-keypair')[:2]
    flow = 'xtls-rprx-vision'
    return ({'type': 'vless', 'name': 'crowd', 'listen': '0.0.0.0', 'port': CROWD_PORT, 'users': [dict(username='lab', uuid=_ID, flow=flow)],
             'reality-config': {'dest': f'{COVER}:443', 'private-key': secret, 'short-id': ['0123456789abcdef'], 'server-names': [COVER]}},
            {'type': 'vless', 'uuid': _ID, 'tls': True, 'servername': COVER, 'client-fingerprint': 'chrome', 'network': 'tcp', 'udp': True, 'flow': flow,
             'reality-opts': {'public-key': public, 'short-id': '0123456789abcdef'}, 'port': CROWD_PORT})


def many(entry, part):
    """The list of the first or of the second day: the same hosting companies, other servers. One in thirty lives."""
    first = 10 if part == 1 else 130
    rows = [CLOSED_NET + str(first + index) for index in range(110)] + [CUT_NET + str(first + index) for index in range(110)]
    random.Random(part).shuffle(rows)
    for index in range(8):              # Nobody finds them at the beginning of the list.
        rows.insert(60 + 20 * index, GOOD_NET + str(first + index))
    return [dict(entry, server=address) for address in rows]


def dead(number, seed):
    """Entries that answer nobody, as most of a public list do. Half of them are silent, the others refuse."""
    choose = random.Random(seed)
    for index in range(number):
        at = (SILENT if index % 2 else REFUSING) + str(choose.randrange(2, 250))
        port = choose.choice((443, 443, 8443, 2053, 20000 + index))
        yield choose.choice((
            dict(type='trojan', server=at, port=port, password=f'dead-{seed}-{index}', sni='www.apple.com', udp=True),
            {'type': 'vless', 'server': at, 'port': port, 'uuid': str(uuid.UUID(int=choose.getrandbits(128))), 'network': 'ws',
             'tls': True, 'servername': 'www.apple.com', 'udp': True, 'ws-opts': {'path': '/', 'headers': {'Host': 'www.apple.com'}}},
            dict(type='ss', server=at, port=port, cipher='aes-256-gcm', password=f'dead-{seed}-{index}', udp=True),
            dict(type='hysteria2', server=at, port=port, password=f'dead-{seed}-{index}', sni='www.apple.com')))


def configuration(servers, *more):
    return json.dumps({'mode': 'direct', 'log-level': 'warning', 'ipv6': False, 'listeners': [
        *(server.listener for server in servers if server.listener), *more]}, indent=1)
