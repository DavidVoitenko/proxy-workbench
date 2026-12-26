"""One private set for the computer and another for the phone, with a bounded overlap on rotation."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import secrets
from types import SimpleNamespace

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import server
from ..nodes import links, options
from ..nodes.model import Node, UnblockError, port
from ..sharing import share


NAME = 'pwb-strong'
DEVICES = ('computer', 'phone')
HYBRID = 'mlkem768x25519plus.native.'


def _b64(raw):
    return base64.b64encode(raw).decode('ascii')


@dataclass(frozen=True)
class Set:
    plan: server.Plan
    awg_port: int
    seed: bytes = field(repr=False)

    def __post_init__(self):
        if (self.plan.domain or self.plan.hysteria_port != self.plan.port
                or tuple(user.name for user in self.plan.users) != DEVICES or len(self.seed) != 32
                or self.plan.address == self.plan.cover or '%' in self.plan.address):
            raise UnblockError('invalid_plan')
        if type(self.awg_port) is not int or port(self.awg_port) == self.plan.port:
            raise UnblockError('port_conflict')

    def to_dict(self):
        return dict(plan=self.plan.to_dict(), awg_port=self.awg_port, seed=_b64(self.seed))

    @classmethod
    def load(cls, row):
        try:
            return cls(server.Plan.from_dict(row['plan']), row['awg_port'], base64.b64decode(row['seed'], validate=True))
        except (KeyError, ValueError, TypeError, AttributeError):
            raise UnblockError('invalid_plan') from None

    def _derive(self, label):
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                    info=('pwb-strong-v1/' + label).encode('ascii')).derive(self.seed)

    def _key(self, name):
        return X25519PrivateKey.from_private_bytes(self._derive(name))

    def _mask(self):
        # As in the Android interop test, no padded handshake has a data packet's length.
        mask = dict(jc=3, jmin=10, jmax=50, s1=25, s2=30, s3=15, s4=8)
        entropy = self._derive('headers')
        for n in range(4):
            start = (n+1)*100000000 + int.from_bytes(entropy[n*3:n*3+3], 'big')
            mask[f'h{n+1}'] = f'{start}-{start+255}'
        return mask

    @property
    def ports(self):
        return [*server.ports(self.plan), ('udp', self.awg_port)]

    def nodes(self, device):
        reality, hysteria = server.client_nodes(self.plan, device)
        # 1-RTT VLESS Encryption always performs ephemeral ML-KEM-768 + X25519,
        # including with a cover that only offers classical TLS groups.
        public = self._key('vless').public_key().public_bytes_raw()
        reality = reality.replace(encryption=HYBRID + '1rtt.' + server._encode(public),
                                  reality_opts={**reality.options['reality-opts'], 'support-x25519mlkem768': True})
        index = 2 + DEVICES.index(device)
        awg = Node.build({
            'type': 'wireguard', 'server': self.plan.address, 'port': self.awg_port, 'udp': True,
            'private-key': _b64(self._key(device).private_bytes_raw()),
            'public-key': _b64(self._key('server').public_key().public_bytes_raw()),
            'ip': f'10.77.0.{index}', 'ipv6': f'fd77::{index}', 'mtu': 1280,
            'remote-dns-resolve': True, 'dns': ['1.1.1.1', '9.9.9.9'], 'amnezia-wg-option': self._mask(),
        }, f'{self.plan.address} AmneziaWG ({device})')
        return tuple(options.make(node.options, name) for node, name in zip(
            (reality, hysteria, awg), ('Reality', 'Hysteria 2', 'AmneziaWG')))

    def transfer(self, device):
        text = '\n'.join(links.to_link(node) for node in self.nodes(device))
        return _b64(text.encode('utf-8')), share.qr_svg(text)

    def listeners(self):
        reality, hysteria = server._listeners(self.plan)
        reality['decryption'] = HYBRID + '0s.' + server._encode(self._key('vless').private_bytes_raw())
        for item in (reality, hysteria):
            item['name'] += '-' + str(self.plan.port)
        return reality, hysteria

    def awg(self):
        lines = ['private_key=' + self._key('server').private_bytes_raw().hex(), f'listen_port={self.awg_port}']
        lines.extend(f'{name}={value}' for name, value in self._mask().items())
        for index, name in enumerate(DEVICES, 2):
            lines.extend(['public_key=' + self._key(name).public_key().public_bytes_raw().hex(),
                          f'allowed_ip=10.77.0.{index}/32', f'allowed_ip=fd77::{index}/128'])
        return '\n'.join(lines) + '\n'


def create(address, cover, number=443, awg_port=51820):
    return Set(server.create_plan(address, cover=cover, port=number, users=DEVICES), awg_port, secrets.token_bytes(32))


def render(sets):
    if not 1 <= len(sets) <= 2 or len({item.plan.address for item in sets}) != 1:
        raise UnblockError('invalid_plan')
    ports = [pair for item in sets for pair in item.ports]
    if len(set(ports)) != len(ports):
        raise UnblockError('port_conflict')
    config = json.loads(server._config(sets[0].plan))
    config['listeners'] = [listener for item in sets for listener in item.listeners()]
    config['log-level'] = 'silent'
    awg = dict(deny=server._PRIVATE, listeners=[item.awg() for item in sets])
    return config, awg, ports, firewall(ports)


def firewall(ports):
    plan = SimpleNamespace(domain=None, cdn_port=None, cdn_sources=())
    return server._firewall(plan, openings=ports, service=NAME, account=NAME, prefix=NAME)
