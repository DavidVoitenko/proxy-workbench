"""A personal Linux IKEv2 VPN server (strongSwan): plan, certificates, configs and firewall rules.

* Built-in VPN on iPhone, iPad, Mac and Apple TV with no extra app (`.mobileconfig`).
* Modern algorithms only: IKEv2 AES-256-GCM / SHA2-384 / ECP384 or X25519, PFS, MOBIKE, DPD.
* Per-device EAP-MSCHAPv2 credentials so one device can be revoked without touching others.
* Either a private CA created on this computer (its key never leaves this computer) or
  Let's Encrypt with a domain and a certbot deploy hook.

Only `save_plan` and `load_plan` touch files. `ikev2_install` copies the rendered files
over SSH and installs strongSwan from system packages.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import tempfile
import time

from proxy_workbench.base.held import patiently
from ..nodes.model import UnblockError, host as _host


SERVICE = 'proxy-workbench-ikev2'
CONFIG = f'/etc/swanctl/conf.d/{SERVICE}.conf'
CA_CERT = f'/etc/swanctl/x509ca/{SERVICE}-ca.pem'
SERVER_CERT = f'/etc/swanctl/x509/{SERVICE}-server.pem'
SERVER_KEY = f'/etc/swanctl/private/{SERVICE}-server.key'
SYSCTL = f'/etc/sysctl.d/99-{SERVICE}.conf'
LE_HOOK = f'/etc/letsencrypt/renewal-hooks/deploy/{SERVICE}'
SETTINGS = f'/etc/{SERVICE}'
FIREWALL = f'{SETTINGS}/firewall.json'
PROGRAMS = f'/usr/local/lib/{SERVICE}'
UNIT = f'/etc/systemd/system/{SERVICE}.service'
TABLE = SERVICE.replace('-', '_')
NAT_TABLE = f'{TABLE}_nat'

POOL_CIDR = '10.66.0.0/24'
DNS_SERVERS = ('1.1.1.1', '9.9.9.9')
PORTS = (('udp', 500), ('udp', 4500))
MAX_DEVICES = 64
PLATFORMS = ('iphone', 'ipad', 'mac', 'appletv')
CERT_MODES = ('ca', 'letsencrypt')
PACKAGES = (
    'strongswan-swanctl',
    'charon-systemd',
    'libcharon-extra-plugins',
    'libcharon-extauth-plugins',  # Debian ships strongSwan's eap-mschapv2 here.
    'libstrongswan-standard-plugins',
    'libstrongswan-extra-plugins',
)
LE_PACKAGES = ('certbot',)

_CA_DAYS = 3650
# Apple rejects leaf server certificates valid for more than 825 days (support.apple.com/103229).
_LEAF_DAYS = 820
#: In the last days of the server certificate the next installation makes a new one.
RENEW_DAYS = 90
_USERNAME = re.compile(r'^[a-z0-9][a-z0-9._-]{2,62}$')
_TOKEN = re.compile(r'^[A-Za-z0-9_-]{16,128}$')

#: A VPN client must not reach loopback, LAN or cloud metadata on the server.
_PRIVATE = (
    '0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16', '172.16.0.0/12',
    '192.0.0.0/24', '192.168.0.0/16', '198.18.0.0/15', '224.0.0.0/4', '240.0.0.0/4',
    '168.63.129.16/32',
)


def _domain(value, code='invalid_domain'):
    try:
        name = _host(value)
    except UnblockError:
        raise UnblockError(code) from None
    if '.' not in name.rstrip('.') or name.rpartition('.')[2].isdigit() or ':' in name:
        raise UnblockError(code)
    return name.rstrip('.')


def _name(value):
    if type(value) is not str or not value.isprintable() or not 1 <= len(' '.join(value.split())) <= 32:
        raise UnblockError('invalid_device')
    return ' '.join(value.split())


def _platform(value):
    if type(value) is not str or value.lower() not in PLATFORMS:
        raise UnblockError('invalid_platform')
    return value.lower()


_RFC1918 = (
    ipaddress.IPv4Network('10.0.0.0/8'),
    ipaddress.IPv4Network('172.16.0.0/12'),
    ipaddress.IPv4Network('192.168.0.0/16'),
)


def _pool(value):
    try:
        network = ipaddress.ip_network(value, strict=True)
    except (TypeError, ValueError):
        raise UnblockError('invalid_pool') from None
    if (network.version != 4 or not 16 <= network.prefixlen <= 24
            or not any(network.subnet_of(block) for block in _RFC1918)):
        raise UnblockError('invalid_pool')
    return str(network)


def _dns(values):
    if type(values) not in (list, tuple) or not 1 <= len(values) <= 4:
        raise UnblockError('invalid_dns')
    result = []
    for item in values:
        try:
            addr = ipaddress.ip_address(item)
        except (TypeError, ValueError):
            raise UnblockError('invalid_dns') from None
        if addr.version != 4 or addr.is_unspecified or addr.is_loopback:
            raise UnblockError('invalid_dns')
        result.append(str(addr))
    return tuple(dict.fromkeys(result))


def _slug(value):
    stem = re.sub(r'[^a-z0-9]+', '-', value.lower()).strip('-')[:24]
    return stem or 'device'


def _username(name):
    return f'{_slug(name)}-{secrets.token_hex(4)}'


def _device(name, platform='iphone', now=None):
    clean = _name(name)
    plat = _platform(platform)
    created = int(time.time() if now is None else now)
    return Device(name=clean, platform=plat, username=_username(clean),
                  password=secrets.token_urlsafe(24), created=created)


def _swan_quote(text):
    escaped = str(text).replace('\\', '\\\\').replace('"', '\\"')
    return f'"{escaped}"'


def _san_entries(address, domain):
    from cryptography import x509

    entries = []
    try:
        entries.append(x509.IPAddress(ipaddress.ip_address(address)))
    except ValueError:
        entries.append(x509.DNSName(address))
    if domain and domain != address:
        entries.append(x509.DNSName(domain))
    return entries


def _build_ca(now):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP384R1())
    start = datetime.fromtimestamp(now, timezone.utc).replace(microsecond=0) - timedelta(days=1)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'Proxy Workbench IKEv2 CA')])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(start + timedelta(days=_CA_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True,
                crl_sign=True, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA384())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode('ascii')
    key_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ).decode('ascii')
    return cert, key, cert_pem, key_pem


def _build_server_cert(address, domain, ca_cert, ca_key, now):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID

    key = ec.generate_private_key(ec.SECP384R1())
    start = datetime.fromtimestamp(now, timezone.utc).replace(microsecond=0) - timedelta(days=1)
    if not ca_cert.not_valid_before_utc <= start + timedelta(days=1) < ca_cert.not_valid_after_utc:
        raise UnblockError('invalid_plan')
    if ca_cert.public_key() != ca_key.public_key():
        raise UnblockError('invalid_plan')
    cn = (domain or address)[:64]
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, cn)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(min(start + timedelta(days=_LEAF_DAYS), ca_cert.not_valid_after_utc))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectAlternativeName(_san_entries(address, domain)), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA384())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode('ascii')
    key_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ).decode('ascii')
    return cert_pem, key_pem


def _generate_ca_and_server(address, domain, now):
    ca_cert, ca_key, ca_cert_pem, ca_key_pem = _build_ca(now)
    server_cert_pem, server_key_pem = _build_server_cert(address, domain, ca_cert, ca_key, now)
    return dict(
        ca_certificate=ca_cert_pem,
        ca_key=ca_key_pem,
        server_certificate=server_cert_pem,
        server_key=server_key_pem,
    )


def _regenerate_server_cert(address, domain, ca_cert_pem, ca_key_pem, now):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    ca_cert = x509.load_pem_x509_certificate(ca_cert_pem.encode('ascii'))
    ca_key = serialization.load_pem_private_key(ca_key_pem.encode('ascii'), password=None)
    return _build_server_cert(address, domain, ca_cert, ca_key, now)


@dataclass(frozen=True)
class Device:
    """One Apple device with its own EAP login and password so it can be revoked alone."""

    name: str
    platform: str = 'iphone'
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)
    created: int = 0

    def public(self):
        return dict(name=self.name, platform=self.platform, created=self.created)


@dataclass(frozen=True)
class Ikev2Plan:
    """Complete plan for an IKEv2 server. Contains secrets and CA key: keep it private."""

    address: str
    domain: str | None = None
    cert_mode: str = 'ca'
    devices: tuple = field(default=(), repr=False)
    pool: str = POOL_CIDR
    dns: tuple = DNS_SERVERS
    ca_certificate: str | None = field(default=None, repr=False)
    ca_key: str | None = field(default=None, repr=False)
    server_certificate: str | None = field(default=None, repr=False)
    server_key: str | None = field(default=None, repr=False)
    created: int = 0
    rotation: int = 0
    # Saved plans without this field have group 19 profiles already installed.
    modern: bool = False

    @property
    def remote_address(self):
        return self.domain or self.address

    @property
    def remote_id(self):
        return self.domain or self.address

    @property
    def ca_fingerprint(self):
        if not self.ca_certificate:
            return None
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(self.ca_certificate)).hexdigest()

    def device(self, name):
        wanted = _name(name)
        for item in self.devices:
            if item.name == wanted:
                return item
        raise UnblockError('device_not_found')

    def public(self):
        """Safe summary for the interface and CLI output without keys or credentials."""
        return dict(
            address=self.address,
            domain=self.domain,
            remote_address=self.remote_address,
            cert_mode=self.cert_mode,
            ca_fingerprint=self.ca_fingerprint,
            pool=self.pool,
            dns=list(self.dns),
            devices=[item.public() for item in self.devices],
            created=self.created,
            rotation=self.rotation,
        )

    def to_dict(self):
        value = asdict(self)
        value.update(schema=1, devices=[asdict(item) for item in self.devices], dns=list(self.dns))
        return value

    @classmethod
    def from_dict(cls, value):
        try:
            value = dict(value)
            if value.pop('schema') != 1:
                raise ValueError
            value['devices'] = tuple(Device(**row) for row in value['devices'])
            value['dns'] = tuple(value['dns'])
            return _validated(cls(**value))
        except (KeyError, TypeError, ValueError, AttributeError, UnblockError):
            raise UnblockError('invalid_plan') from None


def _validated(plan):
    if type(plan.modern) is not bool or _host(plan.address) != plan.address:
        raise ValueError
    if plan.cert_mode not in CERT_MODES:
        raise ValueError
    if plan.domain is not None and _domain(plan.domain) != plan.domain:
        raise ValueError
    if plan.cert_mode == 'letsencrypt' and plan.domain is None:
        raise ValueError
    if _pool(plan.pool) != plan.pool or _dns(plan.dns) != plan.dns:
        raise ValueError
    if type(plan.created) is not int or type(plan.rotation) is not int or plan.rotation < 0:
        raise ValueError
    if len(plan.devices) > MAX_DEVICES:
        raise ValueError
    names, usernames = set(), set()
    for item in plan.devices:
        if (_name(item.name) != item.name or item.name in names
                or _platform(item.platform) != item.platform
                or type(item.username) is not str or not _USERNAME.fullmatch(item.username)
                or item.username in usernames
                or type(item.password) is not str or not _TOKEN.fullmatch(item.password)
                or type(item.created) is not int):
            raise ValueError
        names.add(item.name)
        usernames.add(item.username)
    if plan.cert_mode == 'ca':
        for cert in (plan.ca_certificate, plan.server_certificate):
            if type(cert) is not str:
                raise ValueError
            ssl.PEM_cert_to_DER_cert(cert)
        for key in (plan.ca_key, plan.server_key):
            if type(key) is not str or not key.startswith('-----BEGIN PRIVATE KEY-----'):
                raise ValueError
    elif any(item is not None for item in (plan.ca_certificate, plan.ca_key, plan.server_certificate, plan.server_key)):
        raise ValueError
    return plan


def create_plan(address, *, domain=None, cert_mode='ca', devices=('iPhone',), pool=POOL_CIDR,
                dns=DNS_SERVERS, now=None):
    """Build a new IKEv2 server plan. `devices` may be names or `(name, platform)` pairs."""
    address = _host(address)
    if cert_mode not in CERT_MODES:
        raise UnblockError('invalid_cert_mode')
    if domain is not None:
        domain = _domain(domain)
    if cert_mode == 'letsencrypt' and domain is None:
        raise UnblockError('domain_required')
    pool = _pool(pool)
    dns = _dns(dns)
    now = int(time.time() if now is None else now)

    raw_devices = [devices] if type(devices) is str else list(devices)
    if len(raw_devices) > MAX_DEVICES:
        raise UnblockError('too_many_devices')
    built, seen = [], set()
    for entry in raw_devices:
        if type(entry) is tuple and len(entry) == 2:
            item = _device(entry[0], entry[1], now=now)
        elif type(entry) is str:
            item = _device(entry, 'iphone', now=now)
        else:
            raise UnblockError('invalid_device')
        if item.name in seen:
            raise UnblockError('device_exists')
        seen.add(item.name)
        built.append(item)

    certs = (_generate_ca_and_server(address, domain, now) if cert_mode == 'ca'
             else dict(ca_certificate=None, ca_key=None, server_certificate=None, server_key=None))
    return _validated(Ikev2Plan(address=address, domain=domain, cert_mode=cert_mode, devices=tuple(built),
                                pool=pool, dns=dns, created=now, rotation=0, modern=True, **certs))


def add_device(plan, name=None, *, platform='iphone', now=None):
    """Return a copy with one new device. Existing devices keep working untouched."""
    taken = {item.name for item in plan.devices}
    if len(taken) >= MAX_DEVICES:
        raise UnblockError('too_many_devices')
    if name is None:
        name = next(label for n in range(1, MAX_DEVICES + 2) if (label := f'device-{n}') not in taken)
    item = _device(name, platform, now=now)
    if item.name in taken:
        raise UnblockError('device_exists')
    return replace(plan, devices=(*plan.devices, item))


def revoke_device(plan, name):
    """Return `(updated_plan, removed_device)`. Allows revoking down to zero devices."""
    removed = plan.device(name)
    left = tuple(item for item in plan.devices if item.name != removed.name)
    return replace(plan, devices=left), removed


def days_left(plan, *, now=None):
    """Days until the server certificate made here ends. None with Let's Encrypt, which renews its own."""
    from cryptography import x509

    if plan.cert_mode != 'ca':
        return None
    end = x509.load_pem_x509_certificate(plan.server_certificate.encode('ascii')).not_valid_after_utc.timestamp()
    return int((end - (time.time() if now is None else now)) // 86400)


def renew_certificate(plan, *, now=None):
    """Issue a fresh server certificate under the same CA, keeping installed profiles valid."""
    if plan.cert_mode != 'ca':
        raise UnblockError('invalid_cert_mode')
    now = int(time.time() if now is None else now)
    cert, key = _regenerate_server_cert(plan.address, plan.domain, plan.ca_certificate, plan.ca_key, now)
    return _validated(replace(plan, server_certificate=cert, server_key=key))


def rotate(plan, *, now=None):
    """Replace every device password and regenerate the server leaf certificate in `ca` mode."""
    now = int(time.time() if now is None else now)
    devices = tuple(
        replace(item, username=_username(item.name), password=secrets.token_urlsafe(24))
        for item in plan.devices
    )
    if plan.cert_mode == 'ca':
        plan = renew_certificate(plan, now=now)
    return _validated(replace(plan, devices=devices, rotation=plan.rotation + 1, modern=True))


def save_plan(path, plan):
    """Store the plan privately (0600) using an atomic replace."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.ikev2-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json.dumps(plan.to_dict(), ensure_ascii=False, indent=1).encode('utf-8'))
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
        return Ikev2Plan.from_dict(json.loads(raw))
    except FileNotFoundError:
        raise UnblockError('plan_not_found') from None
    except (OSError, ValueError, RecursionError):
        raise UnblockError('invalid_plan') from None


def ports(plan):
    """Ports used by strongSwan, plus TCP 80 for Let's Encrypt standalone issuance."""
    rows = list(PORTS)
    if plan.cert_mode == 'letsencrypt':
        rows.append(('tcp', 80))
    return rows


def render_swanctl(plan):
    """Generate a modern strongSwan `swanctl.conf` for iOS/iPadOS/macOS/tvOS IKEv2 clients."""
    server_cert_name = os.path.basename(SERVER_CERT)
    pool_name = f'{SERVICE}-pool'
    groups = 'ecp384-curve25519' if plan.modern else 'ecp256'
    prf = 'prfsha384' if plan.modern else 'prfsha256'
    lines = [
        f'# Managed by {SERVICE}. Do not edit by hand.',
        'connections {',
        f'    {SERVICE} {{',
        '        version = 2',
        f'        proposals = aes256gcm16-{prf}-{groups}',
        '        fragmentation = yes',
        '        mobike = yes',
        '        dpd_delay = 30s',
        '        send_cert = always',
        f'        pools = {pool_name}',
        '        local {',
        '            auth = pubkey',
        f'            certs = {server_cert_name}',
        f'            id = {_swan_quote(plan.remote_id)}',
        '        }',
        '        remote {',
        '            auth = eap-mschapv2',
        '            eap_id = %any',
        '        }',
        '        children {',
        f'            {SERVICE} {{',
        '                local_ts = 0.0.0.0/0',
        f'                esp_proposals = aes256gcm16-{groups}',
        '                dpd_action = clear',
        '                rekey_time = 24h',
        '            }',
        '        }',
        '    }',
        '}',
        '',
        'pools {',
        f'    {pool_name} {{',
        f'        addrs = {plan.pool}',
        f'        dns = {", ".join(plan.dns)}',
        '    }',
        '}',
        '',
        'secrets {',
    ]
    for idx, item in enumerate(plan.devices):
        lines += [
            f'    eap-{idx} {{',
            f'        id = {_swan_quote(item.username)}',
            f'        secret = {_swan_quote(item.password)}',
            '    }',
        ]
    lines.append('}')
    return ('\n'.join(lines) + '\n').encode('utf-8')


def render_sysctl():
    """Enable IPv4 forwarding so VPN clients reach the internet."""
    return b'net.ipv4.ip_forward = 1\n'


def render_unit():
    """The service that puts the firewall and NAT rules back after a restart. They live in the kernel only."""
    return f'''[Unit]
Description=Proxy Workbench IKEv2 firewall and NAT
After=nftables.service ufw.service netfilter-persistent.service docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/python3 -I {PROGRAMS}/firewall.py up

[Install]
WantedBy=multi-user.target
'''.encode('ascii')


def render_le_hook(domain):
    """POSIX certbot deploy hook copying renewed ECDSA certs into strongSwan."""
    domain = _domain(domain)
    live = f'/etc/letsencrypt/live/{domain}'
    return '\n'.join([
        '#!/bin/sh',
        'set -eu',
        f'SRC="{live}"',
        'if [ -n "${RENEWED_LINEAGE:-}" ] && [ "$RENEWED_LINEAGE" != "$SRC" ]; then',
        '    exit 0',
        'fi',
        f'install -m 0644 "$SRC/fullchain.pem" "{SERVER_CERT}"',
        f'install -m 0600 "$SRC/privkey.pem" "{SERVER_KEY}"',
        f'if [ -f "$SRC/chain.pem" ]; then install -m 0644 "$SRC/chain.pem" "{CA_CERT}"; fi',
        'if command -v swanctl >/dev/null 2>&1; then',
        '    swanctl --load-creds >/dev/null',
        '    swanctl --load-conns >/dev/null',
        'fi',
        '',
    ]).encode('ascii')


def _nft_rules(plan):
    pool = plan.pool
    private = ', '.join(_PRIVATE)
    fwd_lines = [
        f'ip saddr {pool} tcp flags syn / syn,rst tcp option maxseg size set rt mtu',
        f'ip saddr {pool} udp dport 53 accept',
        f'ip saddr {pool} tcp dport 53 accept',
        f'ip saddr {pool} ip daddr {{ {private} }} drop',
        f'ip saddr {pool} accept',
        f'ip daddr {pool} ct state established,related accept',
    ]
    nat_lines = [
        f'ip saddr {pool} ip daddr != {pool} masquerade',
    ]
    # The chain of a closed FORWARD refuses whatever comes back from here without a decision.
    forward = [
        '-p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu',
        f'-s {pool} -p udp -m udp --dport 53 -j ACCEPT',
        f'-s {pool} -p tcp -m tcp --dport 53 -j ACCEPT',
        *(f'-s {pool} -d {net} -j DROP' for net in _PRIVATE),
        f'-s {pool} -j ACCEPT',
        f'-d {pool} -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT',
    ]
    digest = hashlib.sha256(json.dumps([fwd_lines, nat_lines, forward]).encode('ascii')).hexdigest()[:12]
    fwd_lines[-1] += f' comment "{SERVICE} {digest}"'
    nat_lines[-1] += f' comment "{SERVICE} {digest}"'
    table = (
        f'table inet {TABLE}\n'
        f'delete table inet {TABLE}\n'
        f'table inet {TABLE} {{\n'
        '\tchain forward {\n'
        '\t\ttype filter hook forward priority -10; policy accept;\n'
        + ''.join(f'\t\t{line}\n' for line in fwd_lines)
        + '\t}\n'
        '}\n'
        f'table ip {NAT_TABLE}\n'
        f'delete table ip {NAT_TABLE}\n'
        f'table ip {NAT_TABLE} {{\n'
        '\tchain postrouting {\n'
        '\t\ttype nat hook postrouting priority 100; policy accept;\n'
        + ''.join(f'\t\t{line}\n' for line in nat_lines)
        + '\t}\n'
        '}\n'
    )
    fwd_chain = f'pwb-ikev2-{digest}-fwd'
    nat_chain = f'pwb-ikev2-{digest}-nat'
    chains = {
        'iptables': [
            f'-N {fwd_chain}',
            *(f'-A {fwd_chain} {rule}' for rule in forward),
            f'-I FORWARD -s {pool} -j {fwd_chain}',
            f'-I FORWARD -d {pool} -j {fwd_chain}',
        ],
        'nat': [
            f'-N {nat_chain}',
            f'-A {nat_chain} -s {pool} ! -d {pool} -j MASQUERADE',
            f'-I POSTROUTING -s {pool} -j {nat_chain}',
        ],
    }
    return table, chains


def render_firewall(plan):
    """Open IKEv2 UDP 500/4500 (plus TCP 80 for Let's Encrypt), forward and masquerade pool traffic."""
    ufw, iptables, ip6tables = [], [], []
    nft = dict(ip=[], ip6=[], inet=[], forward=[
        f'ip saddr {plan.pool} accept', f'ip daddr {plan.pool} ct state established,related accept'])
    for protocol, number in ports(plan):
        ufw.append(f'allow {number}/{protocol}')
        iptables.append(f'-p {protocol} -m {protocol} --dport {number}')
        if protocol == 'udp':
            ip6tables.append(f'-p {protocol} -m {protocol} --dport {number}')
            for family in ('ip', 'ip6', 'inet'):
                nft[family].append(f'{protocol} dport {number} accept')
        else:
            for family in ('ip', 'inet'):
                nft[family].append(f'{protocol} dport {number} accept')
    table, chains = _nft_rules(plan)
    return dict(ufw=ufw, iptables=iptables, ip6tables=ip6tables, nft=nft, table=table, chains=chains)


# Runs on the server during install, update and removal. Only touches rules carrying MARK.
FIREWALL_PROGRAM = r'''
import contextlib
import hashlib
import json
import re
import subprocess
import sys

NOTHING = dict(ufw=[], iptables=[], ip6tables=[], nft={}, table='', chains={})


def tool(*args, data=None, extra_env=None, timeout=120):
    env = dict(PATH=PATH, LC_ALL='C')
    if extra_env:
        env.update(extra_env)
    try:
        return subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL if data is None else None, universal_newlines=True,
                              timeout=timeout, env=env)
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
        hook = chain.get('hook')
        if (hook not in ('input', 'forward') or chain.get('type') != 'filter' or name in (TABLE, NAT_TABLE)
                or family not in ('ip', 'ip6', 'inet') or (family, hook) == ('ip6', 'forward')
                or not all(re.fullmatch(r'[A-Za-z_][\w./-]*', text) for text in (name, label))
                or family != 'inet' and name == 'filter' and label in ('INPUT', 'FORWARD')):
            continue
        inside = [r for r in rules if (r['family'], r['table'], r['chain']) == (family, name, label)]
        own = {r['comment']: r['handle'] for r in inside if r.get('comment', '').startswith(MARK + ' ')}
        closed = chain.get('policy') == 'drop' or any(map(refuses, inside))
        need = {MARK + ' ' + hashlib.sha256(rule.encode()).hexdigest()[:12]: rule
                for rule in wanted.get('forward' if hook == 'forward' else family, [])}
        place = ' '.join((family, name, label))
        batch += ['insert rule %s %s comment "%s"' % (place, rule, comment)
                  for comment, rule in need.items() if closed and comment not in own]
        batch += ['delete rule %s handle %d' % (place, handle)
                  for comment, handle in own.items() if comment not in need]
    mark = re.search('comment "([^"]+)"', table)
    loaded = [r.get('comment') for r in rules if r['table'] == TABLE]
    loaded_nat = [r.get('comment') for r in rules if r['table'] == NAT_TABLE]
    if mark and (mark.group(1) not in loaded or mark.group(1) not in loaded_nat):
        batch.append(table.strip())
    elif not mark:
        for item in items:
            if 'table' in item and item['table'].get('name') == TABLE:
                batch.append('delete table inet ' + TABLE)
            if 'table' in item and item['table'].get('name') == NAT_TABLE:
                batch.append('delete table ip ' + NAT_TABLE)
    return [(['nft', '-f', '-'], '\n'.join(batch) + '\n')] if batch else []


def chain_commands(name, table_name, wanted):
    listing = tool(name, '-w', '-t', table_name, '-S')
    if listing is None or listing.returncode:
        return []
    rows = listing.stdout.splitlines()
    own = [row[3:] for row in rows if re.match(r'-N pwb-ikev2-[0-9a-f]{12}-', row)]
    jumps = [row for row in rows if re.match(r'-A (FORWARD|POSTROUTING) .*-j pwb-ikev2-[0-9a-f]{12}-', row)]
    need = [row[3:] for row in wanted if row.startswith('-N ')]
    if sorted(own) == sorted(need) and sorted(set(row.split()[-1] for row in jumps)) == sorted(need):
        return []
    if not own and not jumps and not wanted:
        return []
    batch = ['-D' + row[2:] for row in jumps] + [flag + chain for flag in ('-F ', '-X ') for chain in own] + wanted
    return [([name + '-restore', '-w', '--noflush'], '\n'.join(['*' + table_name] + batch + ['COMMIT']) + '\n')]


def firewall_commands(rules):
    chosen = ufw_commands(rules['ufw'])
    active = rules if chosen is None else NOTHING
    native = nft_commands(active['nft'], rules['table'])
    chains = rules['chains']
    if native is not None:
        # ufw and Docker refuse to forward, now or after their installation. Our own table of nftables cannot
        # take that back, a rule in their chain can.
        chains = {'iptables': chains.get('iptables', [])}
    found = (chosen or []) + (native or [])
    for name in ('iptables', 'ip6tables'):
        found += iptables_commands(name, active[name])
    found += chain_commands('iptables', 'filter', chains.get('iptables', []))
    found += chain_commands('iptables', 'nat', chains.get('nat', []))
    return found


def firewall_limits():
    return any(result is not None and result.returncode == 0
               for result in (tool('nft', 'list', 'tables'), tool('iptables', '-w', '-t', 'nat', '-S', 'POSTROUTING')))


def firewall_apply(rules):
    done = [tool(*args, data=data) for args, data in firewall_commands(rules)]
    return all(result is not None and result.returncode == 0 for result in done)


def firewall_text(rules):
    lines = []
    for args, data in firewall_commands(rules):
        rows = [line for line in (data or '').splitlines() if line.strip() and not line.startswith('*') and line != 'COMMIT']
        lines += [args[0].split('-')[0] + ' ' + line for line in rows] or [' '.join(args)]
    return lines
'''


def render_server(plan):
    """Rendered server files by basename. The CA private key is never included."""
    firewall = render_firewall(plan)
    files = {
        'swanctl.conf': render_swanctl(plan),
        'sysctl.conf': render_sysctl(),
        'firewall.service': render_unit(),
        'firewall.json': json.dumps(firewall, indent=1).encode('utf-8') + b'\n',
    }
    if plan.cert_mode == 'ca':
        files['ca.pem'] = plan.ca_certificate.encode('ascii')
        files['server.pem'] = plan.server_certificate.encode('ascii')
        files['server.key'] = plan.server_key.encode('ascii')
    else:
        files['le-hook'] = render_le_hook(plan.domain)
    return files
