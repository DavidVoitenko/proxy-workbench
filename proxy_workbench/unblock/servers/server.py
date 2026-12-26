"""A person's own server: keys, server files and client nodes, all from one `Plan`.

* VLESS with Reality on TCP. A visitor without the key talks to the cover site.
* Hysteria 2 on UDP. Salamander hides QUIC: a stranger's packet gets no reply, or
  for one large packet in twenty a short one that looks like random bytes.
* VLESS over WebSocket for a CDN, when the person has a domain. The firewall
  accepts that port only from the CDN.

Only `save_plan` and `load_plan` touch files, only `check_cover` and
`verify_outside` open connections. `server_install` copies the files to a server.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import random
import re
import secrets
import ssl
import tempfile
import time
from urllib.parse import urlsplit
import uuid

from proxy_workbench.base.held import patiently
from proxy_workbench.vpn import distribution as vpn_distribution
from ..nodes.model import Node, UnblockError, host as _host, port as _port


SERVICE = 'proxy-workbench-server'
ACCOUNT = 'pwb-server'
CONFIG = f'/etc/{SERVICE}/config.yaml'
FIREWALL = f'/etc/{SERVICE}/firewall.json'
PROGRAMS = f'/usr/local/lib/{SERVICE}'
STATE = f'/var/lib/{SERVICE}'
UNIT = f'/etc/systemd/system/{SERVICE}.service'
TABLE = SERVICE.replace('-', '_')
_TABLES = 'iptables', 'ip6tables'

MAX_USERS = 64
#: Ports where HTTPS is ordinary and which the Cloudflare proxy also accepts.
HTTPS_PORTS = (443, 8443, 2053, 2083, 2087, 2096)
#: Mihomo v1.19.35 multiplies this value by a microsecond, unlike Xray.
_CLOCK_SKEW = 120 * 1_000_000
_CERTIFICATE_DAYS = 3650

#: https://www.cloudflare.com/ips-v4 and /ips-v6, read 2026-12-22.
CLOUDFLARE = (
    '173.245.48.0/20', '103.21.244.0/22', '103.22.200.0/22', '103.31.4.0/22', '141.101.64.0/18',
    '108.162.192.0/18', '190.93.240.0/20', '188.114.96.0/20', '197.234.240.0/22', '198.41.128.0/17',
    '162.158.0.0/15', '104.16.0.0/13', '104.24.0.0/14', '172.64.0.0/13', '131.0.72.0/22',
    '2400:cb00::/32', '2606:4700::/32', '2803:f800::/32', '2405:b500::/32', '2405:8100::/32',
    '2a06:98c0::/29', '2c0f:f248::/32',
)

#: A client of the server must not reach its loopback, its provider's network or cloud metadata.
_PRIVATE = (
    '0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16', '172.16.0.0/12',
    '192.0.0.0/24', '192.168.0.0/16', '198.18.0.0/15', '224.0.0.0/4', '240.0.0.0/4',
    '168.63.129.16/32',                  # the host of an Azure machine
    '::/128', '::1/128', 'fc00::/7', 'fe80::/10', 'ff00::/8',
)
#: Covers for a person who names none: companies whose own servers do not notice a few greetings more.
COVERS = ('ubuntu.com', 'www.bing.com', 'www.lg.com', 'www.samsung.com', 'www.sony.com', 'www.yahoo.com')


# X25519, RFC 7748 section 5. One key pair per plan, on the person's own
# computer, so Python's variable-time integers are not reachable by an observer.
_P = 2**255 - 19
_BASE = (9).to_bytes(32, 'little')


def x25519(scalar, point=_BASE):
    """The shared secret, or the public key when `point` is the base point."""
    if len(scalar) != 32 or len(point) != 32:
        raise ValueError('32 bytes required')
    k = int.from_bytes(scalar, 'little') & ~7 & (2**254 - 1) | 2**254
    x1 = (int.from_bytes(point, 'little') & (2**255 - 1)) % _P
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for shift in range(254, -1, -1):
        bit = k >> shift & 1
        if swap ^ bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a % _P, b * b % _P, d * a % _P, c * b % _P
        e = aa - bb
        x3, z3 = (da + cb) ** 2 % _P, x1 * (da - cb) ** 2 % _P
        x2, z2 = aa * bb % _P, e * (aa + 121665 * e) % _P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, 'little')


def _encode(raw):
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def _decode(text):
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def _certificate(name, now):
    """A self-signed P-256 pair. The client pins its SHA-256, a CDN does not check it."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    start = datetime.fromtimestamp(now, timezone.utc).replace(microsecond=0) - timedelta(days=1)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name[:64])])
    certificate = (
        x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(start)
        .not_valid_after(start + timedelta(days=_CERTIFICATE_DAYS))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False).sign(key, hashes.SHA256()))
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    return certificate.public_bytes(serialization.Encoding.PEM).decode('ascii'), private.decode('ascii')


@dataclass(frozen=True)
class User:
    """One person or device. The short id lets a removal also close Reality for them."""

    name: str
    uuid: str = field(repr=False)
    short_id: str = field(repr=False)
    password: str = field(repr=False)


@dataclass(frozen=True)
class Plan:
    """Everything needed to build the server and its clients. Holds every secret: store it as one."""

    address: str
    port: int
    cover: str
    users: tuple = field(repr=False)
    private_key: str = field(repr=False)
    certificate: str = field(repr=False)
    certificate_key: str = field(repr=False)
    obfs_password: str = field(repr=False)
    hysteria_port: int | None = None
    domain: str | None = None
    cdn_port: int | None = None
    ws_path: str | None = field(default=None, repr=False)
    cdn_sources: tuple = field(default=CLOUDFLARE, repr=False)
    created: int = 0
    rotation: int = 0

    @property
    def public_key(self):
        return _encode(x25519(_decode(self.private_key)))

    @property
    def certificate_name(self):
        return self.domain or self.cover

    @property
    def fingerprint(self):
        """SHA-256 of the Hysteria 2 certificate, as Mihomo's `fingerprint` expects it."""
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(self.certificate)).hexdigest()

    def public(self):
        """Safe for the interface and reports. No keys, account data or the hidden path."""
        return dict(address=self.address, port=self.port, cover=self.cover, hysteria_port=self.hysteria_port,
                    domain=self.domain, cdn_port=self.cdn_port, users=[user.name for user in self.users],
                    created=self.created, rotation=self.rotation)

    def to_dict(self):
        """The full plan for private storage."""
        value = asdict(self)
        value.update(schema=1, users=[asdict(user) for user in self.users], cdn_sources=list(self.cdn_sources))
        return value

    @classmethod
    def from_dict(cls, value):
        try:
            value = dict(value)
            if value.pop('schema') != 1:
                raise ValueError
            value['users'] = tuple(User(**row) for row in value['users'])
            value['cdn_sources'] = tuple(value['cdn_sources'])
            return _validated(cls(**value))
        except (KeyError, TypeError, ValueError, AttributeError, UnblockError):
            raise UnblockError('invalid_plan') from None


def _validated(plan):
    """Refuse a damaged or edited plan before its values reach a server file."""
    names = [user.name for user in plan.users]
    if not 1 <= len(names) <= MAX_USERS or len(set(names)) != len(names):
        raise ValueError
    for user in plan.users:
        if (_name(user.name) != user.name or str(uuid.UUID(user.uuid)) != user.uuid
                or not re.fullmatch('[0-9a-f]{16}', user.short_id) or not _token(user.password)):
            raise ValueError
    if (_host(plan.address) != plan.address or _cover(plan.cover) != plan.cover
            or _port(plan.port) != plan.port
            or any(_port(p) != p for p in (plan.hysteria_port, plan.cdn_port) if p is not None)
            or len(_decode(plan.private_key)) != 32 or not _token(plan.obfs_password)
            or type(plan.created) is not int or type(plan.rotation) is not int):
        raise ValueError
    if (plan.domain is None) != (plan.cdn_port is None) or (plan.domain is None) != (plan.ws_path is None):
        raise ValueError
    if plan.domain is not None:
        if (_domain(plan.domain) != plan.domain or plan.cdn_port == plan.port
                or not re.fullmatch('/[A-Za-z0-9_-]{16,64}', plan.ws_path)):
            raise ValueError
    if _sources(plan.cdn_sources) != plan.cdn_sources:
        raise ValueError
    ssl.PEM_cert_to_DER_cert(plan.certificate)
    if not plan.certificate_key.startswith('-----BEGIN PRIVATE KEY-----'):
        raise ValueError
    return plan


def save_plan(path, plan):
    """Keep the plan on this computer: owner-only, replaced in one step."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.server-', dir=path.parent)    # created with mode 0600
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json.dumps(plan.to_dict(), ensure_ascii=False, indent=1).encode())
            stream.flush()
            os.fsync(stream.fileno())
        patiently(lambda: os.replace(temp, path))
    except BaseException:
        with suppress(OSError):
            patiently(lambda: os.unlink(temp))
        raise


def load_plan(path):
    try:
        with patiently(lambda: open(path, 'rb')) as stream:
            raw = stream.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        return Plan.from_dict(json.loads(raw))
    except FileNotFoundError:
        raise UnblockError('plan_not_found') from None
    except (OSError, ValueError, RecursionError):
        raise UnblockError('invalid_plan') from None


def _token(value):
    return type(value) is str and re.fullmatch('[A-Za-z0-9_-]{16,128}', value)


def _name(value):
    if type(value) is not str or not value.isprintable() or not 1 <= len(' '.join(value.split())) <= 32:
        raise UnblockError('invalid_user')
    return ' '.join(value.split())


def _domain(value, code='invalid_domain'):
    try:
        name = _host(value)
    except UnblockError:
        raise UnblockError(code) from None
    if '.' not in name.rstrip('.') or name.rpartition('.')[2].isdigit() or ':' in name:
        raise UnblockError(code)
    return name.rstrip('.')


def _cover(value):
    return _domain(value, 'invalid_cover')


def _sources(values):
    try:
        networks = tuple(str(ipaddress.ip_network(value)) for value in values)
    except ValueError:
        raise UnblockError('invalid_cdn_sources') from None
    if not 1 <= len(networks) <= 64:
        raise UnblockError('invalid_cdn_sources')
    return networks


def _user(name):
    return User(_name(name), str(uuid.uuid4()), secrets.token_hex(8), secrets.token_urlsafe(24))


def create_plan(address, *, port=443, cover, users=1, hysteria=True, domain=None, now=None,
                hysteria_port=None, cdn_port=None, cdn_sources=CLOUDFLARE):
    """New keys for a new server. `users` is a number or a list of names."""
    address, cover, port = _host(address), _cover(cover), _port(port)
    if type(users) is int:
        users = [f'user-{n}' for n in range(1, min(users, MAX_USERS + 1) + 1)]
    names = [_name(name) for name in ([users] if type(users) is str else users)]
    if not 1 <= len(names) <= MAX_USERS or len(set(names)) != len(names):
        raise UnblockError('invalid_user')
    if hysteria_port is not None or hysteria:
        hysteria_port = _port(port if hysteria_port is None else hysteria_port)
    if domain is not None:
        domain = _domain(domain)
        cdn_port = _port(cdn_port or next(p for p in HTTPS_PORTS[1:] if p != port))
        if cdn_port == port:
            raise UnblockError('port_conflict')
    elif cdn_port is not None:
        raise UnblockError('invalid_domain')
    if cover in (address, domain):
        raise UnblockError('invalid_cover')
    now = int(time.time() if now is None else now)
    return Plan(address=address, port=port, cover=cover, users=tuple(_user(name) for name in names),
                hysteria_port=hysteria_port, domain=domain, cdn_port=cdn_port if domain else None,
                cdn_sources=_sources(cdn_sources), created=now, **_keys(domain or cover, domain, now))


def _keys(name, domain, now):
    raw = bytearray(secrets.token_bytes(32))
    raw[0] &= 248
    raw[31] = raw[31] & 127 | 64
    certificate, key = _certificate(name, now)
    return dict(private_key=_encode(bytes(raw)), certificate=certificate, certificate_key=key,
                obfs_password=secrets.token_urlsafe(24),
                ws_path='/' + secrets.token_urlsafe(18) if domain else None)


def add_user(plan, name=None):
    """A copy with one more account. Existing links keep working."""
    taken = {user.name for user in plan.users}
    if name is None:
        name = next(label for n in range(1, MAX_USERS + 2) if (label := f'user-{n}') not in taken)
    user = _user(name)
    if user.name in taken:
        raise UnblockError('user_exists')
    if len(taken) >= MAX_USERS:
        raise UnblockError('too_many_users')
    return replace(plan, users=(*plan.users, user))


def remove_user(plan, name):
    """A copy without this account. The other links keep working.

    The removed person still knows the shared Salamander password, so they can
    recognise the UDP port but not use it. `rotate` closes that too.
    """
    left = tuple(user for user in plan.users if user.name != name)
    if len(left) == len(plan.users):
        raise UnblockError('user_not_found')
    if not left:
        raise UnblockError('last_user')
    return replace(plan, users=left)


def rotate(plan, *, port=None, now=None):
    """New keys, short ids, passwords and port for everyone, keeping names and the cover."""
    used = {plan.port, plan.cdn_port}
    if port is None:
        port = secrets.choice([p for p in HTTPS_PORTS if p not in used])
    elif _port(port) in used - {plan.port}:
        raise UnblockError('port_conflict')
    port, now = _port(port), int(time.time() if now is None else now)
    hysteria = plan.hysteria_port
    if hysteria is not None:                # a blocked UDP port needs a new number as well
        hysteria = port if hysteria == plan.port else 20000 + secrets.randbelow(40000)
    return replace(plan, port=port, hysteria_port=hysteria, rotation=plan.rotation + 1,
                   users=tuple(_user(user.name) for user in plan.users),
                   **_keys(plan.certificate_name, plan.domain, now))


def client_nodes(plan, user=None):
    """Nodes for one account by name, or for every account."""
    chosen = [item for item in plan.users if user in (None, item.name)]
    if not chosen:
        raise UnblockError('user_not_found')
    result = []
    for item in chosen:
        suffix = f' ({item.name})' if len(plan.users) > 1 else ''
        base = dict(type='vless', uuid=item.uuid, udp=True, tls=True)
        result.append(Node.build({
            **base, 'server': plan.address, 'port': plan.port, 'network': 'tcp', 'servername': plan.cover,
            'flow': 'xtls-rprx-vision', 'packet-encoding': 'xudp', 'client-fingerprint': 'chrome',
            'reality-opts': {'public-key': plan.public_key, 'short-id': item.short_id},
        }, f'{plan.address} Reality{suffix}'))
        if plan.hysteria_port:
            result.append(Node.build({
                'type': 'hysteria2', 'server': plan.address, 'port': plan.hysteria_port, 'udp': True,
                'password': item.password, 'obfs': 'salamander', 'obfs-password': plan.obfs_password,
                'sni': plan.certificate_name, 'alpn': ['h3'], 'fingerprint': plan.fingerprint,
            }, f'{plan.address} Hysteria 2{suffix}'))
        if plan.domain:
            result.append(Node.build({
                **base, 'server': plan.domain, 'port': plan.cdn_port, 'network': 'ws',
                'servername': plan.domain, 'packet-encoding': 'xudp', 'client-fingerprint': 'chrome',
                'ws-opts': {'path': plan.ws_path, 'headers': {'Host': plan.domain}},
            }, f'{plan.domain} CDN{suffix}'))
    return result


def core_version():
    """The Mihomo release pinned by this application."""
    return next(iter(vpn_distribution._pins('linux-amd64')))


def _listeners(plan):
    # Linux serves IPv4 through either socket, but `::` needs IPv6 in the kernel.
    listen = '::' if ':' in plan.address else '0.0.0.0'
    result = [{
        'name': 'reality', 'type': 'vless', 'listen': listen, 'port': plan.port,
        'users': [{'username': u.name, 'uuid': u.uuid, 'flow': 'xtls-rprx-vision'} for u in plan.users],
        'reality-config': {
            # DIRECT here bypasses `rules`, which are for the clients' traffic.
            'dest': f'{plan.cover}:443', 'proxy': 'DIRECT', 'private-key': plan.private_key,
            'short-id': [u.short_id for u in plan.users], 'server-names': [plan.cover],
            'max-time-difference': _CLOCK_SKEW,
        },
    }]
    if plan.hysteria_port:
        result.append({
            'name': 'hysteria', 'type': 'hysteria2', 'listen': listen, 'port': plan.hysteria_port,
            'users': {u.name: u.password for u in plan.users}, 'alpn': ['h3'],
            'obfs': 'salamander', 'obfs-password': plan.obfs_password,
            # For someone who learned the obfuscation password but has no account.
            'masquerade': f'https://{plan.cover}',
            'certificate': plan.certificate, 'private-key': plan.certificate_key,
        })
    if plan.domain:
        result.append({
            'name': 'cdn', 'type': 'vless', 'listen': listen, 'port': plan.cdn_port, 'ws-path': plan.ws_path,
            'users': [{'username': u.name, 'uuid': u.uuid} for u in plan.users],
            'certificate': plan.certificate, 'private-key': plan.certificate_key,
        })
    return result


def _config(plan):
    rules = [f'{"IP-CIDR6" if ":" in network else "IP-CIDR"},{network},REJECT' for network in _PRIVATE]
    value = {
        'mode': 'rule', 'allow-lan': False, 'ipv6': True, 'log-level': 'error', 'find-process-mode': 'off',
        'geo-auto-update': False, 'profile': {'store-selected': False, 'store-fake-ip': False},
        # `rules` see one address of a name, but the core then asks DNS again and
        # tries every address. An answer that has a private one becomes empty.
        'dns': {'enable': True, 'ipv6': True, 'enhanced-mode': 'normal', 'nameserver': ['system'],
                'default-nameserver': ['system'], 'fallback': ['rcode://success'], 'fallback-lazy-query': True,
                'fallback-filter': {'geoip': False, 'ipcidr': list(_PRIVATE)}},
        'listeners': _listeners(plan), 'rules': [*rules, 'MATCH,DIRECT'],
    }
    # JSON is a subset of YAML and needs no quoting rules of its own.
    return json.dumps(value, ensure_ascii=False, indent=1).encode() + b'\n'


def _unit(*, account=ACCOUNT, state=SERVICE, command=None, before=None):
    command = command or f'{PROGRAMS}/mihomo-{core_version()} -d {STATE} -f {CONFIG}'
    before = before or f'-+/usr/bin/python3 -I {PROGRAMS}/firewall.py up'
    return f'''[Unit]
Description=Proxy Workbench personal server
After=network-online.target nss-lookup.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User={account}
Group={account}
StateDirectory={state}
StateDirectoryMode=0700
UMask=0077
ExecStartPre={before}
ExecStart={command}
Restart=always
RestartSec=3
LimitNOFILE=1048576
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
ProtectClock=yes
ProtectHostname=yes
ProtectControlGroups=yes
ProtectKernelLogs=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
ProtectProc=invisible
PrivateDevices=yes
PrivateTmp=yes
RemoveIPC=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK AF_UNIX
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallErrorNumber=EPERM

[Install]
WantedBy=multi-user.target
'''.encode()


def ports(plan):
    """Every port the server opens, as (protocol, port) pairs."""
    found = [('tcp', plan.port), ('udp', plan.hysteria_port), ('tcp', plan.cdn_port)]
    return [row for row in found if row[1]]


def _firewall(plan, *, openings=None, service=SERVICE, account=ACCOUNT, prefix='pwb'):
    """The same openings in the syntax of each tool a Debian or Ubuntu server may use.

    The spellings are the canonical ones printed by `ufw show added` and
    `iptables -S`, so the installer can compare them with the existing rules.
    """
    value = dict(ufw=[], iptables=[], ip6tables=[], nft=dict(ip=[], ip6=[], inet=[]),
                 **_limits(plan, service, account, prefix))
    for protocol, number in (ports(plan) if openings is None else openings):
        if (protocol, number) == ('tcp', plan.cdn_port):
            continue
        value['ufw'].append(f'allow {number}/{protocol}')
        for tool in _TABLES:
            value[tool].append(f'-p {protocol} -m {protocol} --dport {number}')
        for rules in value['nft'].values():
            rules.append(f'{protocol} dport {number} accept')
    for tool, (family, networks) in zip(_TABLES, _families(plan.cdn_sources if plan.domain else ())):
        for network in networks:
            # ufw stores the network of one address without its prefix length.
            source = network.removesuffix('/128' if ':' in network else '/32')
            value['ufw'].append(f'allow from {source} to any port {plan.cdn_port} proto tcp')
            value[tool].append(f'-s {network} -p tcp -m tcp --dport {plan.cdn_port}')
        if networks:
            rule = f'{family} saddr {{ {", ".join(networks)} }} tcp dport {plan.cdn_port} accept'
            value['nft'][family].append(rule)
            value['nft']['inet'].append(rule)
    return value


def _families(networks):
    """Networks by address family, in the order of `_TABLES`."""
    return ('ip', [n for n in networks if ':' not in n]), ('ip6', [n for n in networks if ':' in n])


def _limits(plan, service=SERVICE, account=ACCOUNT, prefix='pwb'):
    """What the kernel must refuse even on a server without a firewall.

    Strangers do not reach the CDN's port. The service opens nothing in private
    networks but DNS: the core applies `rules` only to the first packet of a UDP session.

    It is a separate nftables table, or chains if the server has only iptables, and
    leaves the owner's rules alone. A digest in the comment and in the chain names
    tells the installer whether the loaded limits are these.
    """
    table_name = service.replace('-', '_')
    allowed, private, chains = _families(plan.cdn_sources), _families(_PRIVATE), []
    if plan.domain:
        chains.append(('input', ['iifname "lo" accept', *(
            f'{family} saddr {{ {", ".join(networks)} }} tcp dport {plan.cdn_port} accept'
            for family, networks in allowed if networks), f'tcp dport {plan.cdn_port} drop']))
    chains.append(('output', [f'{protocol} dport 53 accept' for protocol in ('udp', 'tcp')] + [
        f'meta skuid "{account}" ct direction original {family} daddr {{ {", ".join(networks)} }} drop'
        for family, networks in private]))
    digest = hashlib.sha256(json.dumps(chains).encode()).hexdigest()[:12]
    chains[-1][1][-1] += f' comment "{service} {digest}"'
    table = ''.join(f'\tchain {name} {{\n\t\ttype filter hook {name} priority -10; policy accept;\n'
                    + ''.join(f'\t\t{line}\n' for line in lines) + '\t}\n' for name, lines in chains)
    result, out, into = {}, f'{prefix}-{digest}-out', f'{prefix}-{digest}-in'
    for tool, (_, denied), (_, sources) in zip(_TABLES, private, allowed):
        result[tool] = [f'-N {out}', *(f'-A {out} -p {p} -m {p} --dport 53 -j RETURN' for p in ('udp', 'tcp')),
                        *(f'-A {out} -d {network} -j DROP' for network in denied),
                        f'-I OUTPUT -m owner --uid-owner {account} -m conntrack --ctdir ORIGINAL -j {out}']
        if plan.domain:
            result[tool] += [f'-N {into}', *(f'-A {into} -s {network} -j RETURN' for network in sources),
                             f'-A {into} -j DROP',
                             f'-I INPUT ! -i lo -p tcp -m tcp --dport {plan.cdn_port} -j {into}']
    return dict(chains=result, table=f'table inet {table_name}\ndelete table inet {table_name}\n'
                                     f'table inet {table_name} {{\n{table}}}\n')


# Runs on the server at every start of the service and during installation.
# Stateless: its own rules carry a comment, so nobody else's are touched.
_FIREWALL_TEMPLATE = r'''
import contextlib
import hashlib
import json
import re
import subprocess
import sys

NOTHING = dict(ufw=[], iptables=[], ip6tables=[], nft={}, table='', chains={})


def tool(*args, data=None):
    try:
        return subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL if data is None else None, universal_newlines=True,
                              timeout=60, env=dict(PATH=PATH, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired):
        return None


def ufw_commands(wanted):
    state = tool('ufw', 'status')
    if state is None or 'Status: active' not in state.stdout:
        return None
    end = " comment '" + MARK + "'"
    added = tool('ufw', 'show', 'added')
    rows = [row[4:] for row in (added.stdout if added else '').splitlines() if row.startswith('ufw ')]
    own = [row[:-len(end)] for row in rows if row.endswith(end)]
    present = [row.split(' comment ')[0] for row in rows]
    # With IPv6 switched off ufw refuses such rules, and the packets as well.
    with contextlib.suppress(OSError), open(ROOT + '/etc/default/ufw') as stream:
        if re.search('^ipv6="?no', stream.read().lower(), re.M):
            own, wanted = ([rule for rule in rules if ':' not in rule] for rules in (own, wanted))
    return ([(['ufw', *rule.split(), 'comment', MARK], None) for rule in wanted if rule not in present]
            + [(['ufw', '--force', 'delete', *rule.split()], None) for rule in own if rule not in wanted])


def iptables_commands(name, wanted):
    listing = tool(name, '-w', '-S', 'INPUT')
    if listing is None or listing.returncode:
        return []
    rows = listing.stdout.splitlines()
    start, end = '-A INPUT ', ' -m comment --comment ' + MARK + ' -j ACCEPT'
    own = [row[len(start):-len(end)] for row in rows if row.startswith(start) and row.endswith(end)]
    # An open chain needs no exception.
    closed = '-P INPUT DROP' in rows or any(re.match('-A INPUT -j (DROP|REJECT)', row) for row in rows)
    return ([([name, '-w', '-I', 'INPUT', *rule.split(), *end.split()], None)
             for rule in wanted if closed and rule not in own]
            + [([name, '-w', '-D', 'INPUT', *rule.split(), *end.split()], None)
               for rule in own if rule not in wanted])


def refuses(rule):
    steps = [step for step in rule.get('expr', []) if not ('counter' in step or 'log' in step)]
    return len(steps) == 1 and ('drop' in steps[0] or 'reject' in steps[0])


def nft_commands(wanted, table):
    listing = tool('nft', '-j', 'list', 'ruleset')
    if listing is None or listing.returncode:
        return None
    items = json.loads(listing.stdout or '{}').get('nftables', [])
    rules = [item['rule'] for item in items if 'rule' in item]
    batch = []
    for chain in [item['chain'] for item in items if 'chain' in item]:
        family, name, label = chain['family'], chain['table'], chain['name']
        if (chain.get('hook') != 'input' or chain.get('type') != 'filter' or name == TABLE
                or family not in ('ip', 'ip6', 'inet')
                or not all(re.fullmatch(r'[A-Za-z_][\w./-]*', text) for text in (name, label))
                # Kept by iptables-nft, which cannot read every native rule.
                or family != 'inet' and (name, label) == ('filter', 'INPUT')):
            continue
        inside = [r for r in rules if (r['family'], r['table'], r['chain']) == (family, name, label)]
        own = {r['comment']: r['handle'] for r in inside if r.get('comment', '').startswith(MARK + ' ')}
        closed = chain.get('policy') == 'drop' or any(map(refuses, inside))
        need = {MARK + ' ' + hashlib.sha256(rule.encode()).hexdigest()[:12]: rule for rule in wanted.get(family, [])}
        place = ' '.join((family, name, label))
        batch += ['insert rule %s %s comment "%s"' % (place, rule, comment)
                  for comment, rule in need.items() if closed and comment not in own]
        batch += ['delete rule %s handle %d' % (place, handle)
                  for comment, handle in own.items() if comment not in need]
    mark = re.search('comment "([^"]+)"', table)
    loaded = [r.get('comment') for r in rules if r['table'] == TABLE]
    if mark and mark.group(1) not in loaded:
        batch.append(table.strip())
    elif not mark and any(item['table'].get('name') == TABLE for item in items if 'table' in item):
        batch.append('delete table inet ' + TABLE)
    return [(['nft', '-f', '-'], '\n'.join(batch) + '\n')] if batch else []


def chain_commands(name, wanted):
    listing = tool(name, '-w', '-S')
    if listing is None or listing.returncode:
        return []
    rows = listing.stdout.splitlines()
    own = [row[3:] for row in rows if re.match('-N @prefix@-[0-9a-f]{12}-', row)]
    jumps = [row for row in rows if re.match('-A (INPUT|OUTPUT) .*-j @prefix@-[0-9a-f]{12}-', row)]
    need = [row[3:] for row in wanted if row.startswith('-N ')]
    if sorted(own) == sorted(need) == sorted(row.split()[-1] for row in jumps):
        return []
    batch = ['-D' + row[2:] for row in jumps] + [flag + chain for flag in ('-F ', '-X ') for chain in own] + wanted
    return [([name + '-restore', '-w', '--noflush'], '\n'.join(['*filter'] + batch + ['COMMIT']) + '\n')]


def firewall_commands(rules):
    chosen = ufw_commands(rules['ufw'])
    active = rules if chosen is None else NOTHING
    native = nft_commands(active['nft'], rules['table'])
    chains, found = rules['chains'] if native is None else {}, (chosen or []) + (native or [])
    for name in ('iptables', 'ip6tables'):
        found += iptables_commands(name, active[name]) + chain_commands(name, chains.get(name, []))
    return found


def firewall_limits():
    """Whether some tool here can hold the limits of the service."""
    return any(result is not None and result.returncode == 0
               for result in (tool('nft', 'list', 'tables'), tool('iptables', '-w', '-S', 'OUTPUT')))


def firewall_apply(rules):
    done = [tool(*args, data=data) for args, data in firewall_commands(rules)]
    return all(result is not None and result.returncode == 0 for result in done)


def firewall_text(rules):
    lines = []
    for args, data in firewall_commands(rules):
        rows = [line for line in (data or '').splitlines() if line.strip() and line not in ('*filter', 'COMMIT')]
        lines += [args[0].split('-')[0] + ' ' + line for line in rows] or [' '.join(args)]
    return lines
'''


def firewall_program(prefix):
    # The original script must remain byte-identical on already installed servers.
    if not re.fullmatch('[a-z][a-z0-9-]{0,10}', prefix):
        raise ValueError('invalid prefix')
    return _FIREWALL_TEMPLATE.replace('@prefix@', prefix)


FIREWALL_PROGRAM = firewall_program('pwb')


def render_server(plan):
    """File contents by name. `config.yaml` and `firewall.json` belong in private storage."""
    firewall = _firewall(plan)
    return {'config.yaml': _config(plan), f'{SERVICE}.service': _unit(),
            'firewall.json': json.dumps(firewall, indent=1).encode() + b'\n',
            'nftables.conf': firewall['table'].encode()}


@dataclass(frozen=True)
class Cover:
    """What a cover site answered. `ok` means no problem was found."""

    host: str
    tls13: bool = False
    x25519: bool | None = None           # None when this Python cannot offer one group
    http2: bool = False
    certificate: bool = False
    redirect: str | None = None          # the other name, often a better cover
    problems: tuple = ()
    warnings: tuple = ()

    @property
    def ok(self):
        return not self.problems


def _context(protocols, *, verify=True, cafile=None, tls13=False, x25519_only=False):
    from proxy_workbench.reports.doctor_connectivity import _context as trusted

    context = trusted()
    if cafile:
        context.load_verify_locations(cafile=cafile)
    if not verify:
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    if tls13:
        context.minimum_version = ssl.TLSVersion.TLSv1_3
    if x25519_only:
        context.set_ecdh_curve('X25519')
    context.set_alpn_protocols(protocols)
    return context


async def _open(address, port, name, context, timeout):
    async with asyncio.timeout(timeout):
        return await asyncio.open_connection(address, port, ssl=context, server_hostname=name, limit=65536)


async def _close(writer):
    """Drop a finished connection. The other side may never answer a TLS goodbye."""
    writer.transport.abort()
    with suppress(OSError):
        await writer.wait_closed()


async def tls_answer(address, port, name, *, timeout=8.0, cafile=None, verify=False):
    """How an endpoint answers a TLS greeting for `name`.

    ('certificate', sha256), or ('refused', reason) for a TLS alert or a reset.
    Raises UnblockError('port_closed'), or 'no_answer' when packets disappear.
    """
    context = _context(['h2', 'http/1.1'], verify=verify, cafile=cafile)
    try:
        _, writer = await _open(address, port, name, context, timeout)
    except ssl.SSLError as exc:
        return 'refused', (exc.reason or 'tls').lower()
    except ConnectionRefusedError:
        raise UnblockError('port_closed') from None
    except ConnectionError:
        return 'refused', 'reset'
    except (OSError, TimeoutError):
        raise UnblockError('no_answer') from None
    try:
        certificate = writer.get_extra_info('ssl_object').getpeercert(True)
        return 'certificate', hashlib.sha256(certificate).hexdigest()
    finally:
        await _close(writer)


async def _head(address, port, name, context, timeout):
    """Status and lower-case headers of `GET /`."""
    reader, writer = await _open(address, port, name, context, timeout)
    try:
        writer.write(f'GET / HTTP/1.1\r\nHost: {name}\r\nUser-Agent: Mozilla/5.0\r\nAccept: */*\r\n'
                     'Connection: close\r\n\r\n'.encode('ascii'))
        async with asyncio.timeout(timeout):
            await writer.drain()
            raw = await reader.readuntil(b'\r\n\r\n')
        first, *lines = raw.decode('latin-1').split('\r\n')
        status = first.split(' ')[1] if first.startswith('HTTP/1.') else ''
        if not re.fullmatch('[1-5][0-9][0-9]', status):
            raise ValueError
        pairs = (line.partition(':') for line in lines if ':' in line)
        return int(status), {key.strip().lower(): value.strip() for key, _, value in pairs}
    finally:
        await _close(writer)


def _shared(headers):
    server = headers.get('server', '').lower()
    return ('cf-ray' in headers or 'x-amz-cf-id' in headers or server in ('cloudflare', 'akamaighost', 'gws')
            or headers.get('x-served-by', '').startswith('cache-'))


async def check_cover(host, *, address=None, port=443, timeout=8.0, cafile=None):
    """Whether a site can stand in front of Reality.

    Problems: `unreachable`, `certificate`, `tls13`, `x25519`, `http2`, `redirect`,
    `no_answer`. Warning `shared_cdn`: strangers could use the server to reach
    any other site of that CDN. Warning `x25519_unchecked`: old OpenSSL.
    """
    name = _cover(host)
    target = address or name
    problems, warnings = [], []
    # Relax one requirement at a time, so a failure names its own cause.
    modes = dict(verify=True, tls13=True, x25519_only=True)
    writer = None
    while writer is None:
        try:
            context = _context(['h2', 'http/1.1'], cafile=cafile, **modes)
        except (ValueError, ssl.SSLError):
            warnings.append('x25519_unchecked')
            modes['x25519_only'] = False
            continue
        try:
            _, writer = await _open(target, port, name, context, timeout)
        except ssl.SSLCertVerificationError:
            problems.append('certificate')
            modes['verify'] = False
        except (ssl.SSLError, ConnectionResetError, ConnectionAbortedError):
            if modes['x25519_only']:
                modes['x25519_only'] = False
            elif modes['tls13']:
                modes['tls13'] = False
            else:
                return Cover(name, problems=('unreachable',), warnings=tuple(warnings))
        except (OSError, TimeoutError):
            return Cover(name, problems=('unreachable',), warnings=tuple(warnings))
    secure = writer.get_extra_info('ssl_object')
    http2, tls13 = secure.selected_alpn_protocol() == 'h2', secure.version() == 'TLSv1.3'
    await _close(writer)
    group = modes['x25519_only'] if 'x25519_unchecked' not in warnings and tls13 else None
    if not tls13:
        problems.append('tls13')
    elif group is False:
        problems.append('x25519')
    if not http2:
        problems.append('http2')
    redirect = None
    try:
        context = _context(['http/1.1'], cafile=cafile, verify=modes['verify'])
        status, headers = await _head(target, port, name, context, timeout)
        location = urlsplit(headers.get('location', '')).hostname if 300 <= status < 400 else None
        if location and location.rstrip('.') != name:
            redirect = location
            problems.append('redirect')
        if _shared(headers):
            warnings.append('shared_cdn')
    except (OSError, ValueError, EOFError, TimeoutError, asyncio.LimitOverrunError):
        problems.append('no_answer')
    return Cover(name, tls13=tls13, x25519=group, http2=http2, certificate=modes['verify'], redirect=redirect,
                 problems=tuple(problems), warnings=tuple(warnings))


async def suggest_cover(names=None):
    """A cover for someone who has none in mind: a large site that opens from this network."""
    names = COVERS if names is None else names
    checked = await asyncio.gather(*(check_cover(name) for name in random.sample(names, len(names))))
    good = [item for item in checked if item.ok]
    if not good:
        raise UnblockError('cover_unsuitable')
    return min(good, key=lambda item: 'shared_cdn' in item.warnings).host


async def verify_outside(plan, *, address=None, port=None, cover_address=None, cover_port=443, cafile=None,
                         foreign='example.com', timeout=8.0):
    """Look at the server as a stranger would.

    `cover`: its name gets its genuine certificate. `foreign_name`: another name gets the
    same answer as from the cover itself, or None if the cover is not reachable from here.
    """
    address, port, cover = address or plan.address, port or plan.port, cover_address or plan.cover
    result = dict(ok=False, cover=False, foreign_name=None, code=None)
    try:
        kind, detail = await tls_answer(address, port, plan.cover, timeout=timeout, cafile=cafile, verify=True)
        if kind != 'certificate':
            return dict(result, code='connection_reset' if detail == 'reset' else 'cover_mismatch')
        result['cover'] = True
        # A large site can rotate between certificates, so give it three tries.
        for _ in range(3):
            theirs, ours = await asyncio.gather(
                tls_answer(cover, cover_port, foreign, timeout=timeout),
                tls_answer(address, port, foreign, timeout=timeout), return_exceptions=True)
            if isinstance(ours, BaseException):
                return dict(result, foreign_name=False, code='foreign_name_mismatch')
            if isinstance(theirs, BaseException):
                return dict(result, ok=True)
            if theirs == ours:
                return dict(result, ok=True, foreign_name=True)
        return dict(result, foreign_name=False, code='foreign_name_mismatch')
    except UnblockError as exc:
        return dict(result, code=exc.code)
