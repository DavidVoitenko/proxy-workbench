"""Opt-in TLS material for private subscription delivery. No listener or host changes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import ipaddress
import os
from pathlib import Path
import re
import ssl
import stat
import sys

from cryptography import x509

from proxy_workbench.network.corporate import ca as corporate_ca
from .. import distribution as vpn_distribution
from ..exits import VpnError


_PREFIX = 'PROXY_WORKBENCH_SHARE_'
_NAMES = ('HOST', 'CLIENTS', 'PORT', 'CERT', 'KEY')
_PRIVATE = tuple(ipaddress.IPv4Network(cidr) for cidr in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
_KEY = re.compile(rb'-----BEGIN ((?:EC |RSA )?PRIVATE KEY)-----\r?\n[A-Za-z0-9+/=\r\n]+-----END \1-----')
_INVALID = 'invalid_share_settings'


def _address(value):
    if type(value) is not str:
        raise ValueError
    address = ipaddress.IPv4Address(value)
    if str(address) != value or not any(address in network for network in _PRIVATE):
        raise ValueError
    return address


def _file(value, *, private):
    path = Path(value)
    if not path.is_absolute() or not str(path).isprintable():
        raise ValueError
    path = vpn_distribution._local(path)
    info = path.lstat()
    vpn_distribution._safe(info, private=private)
    if (not 0 < info.st_size <= corporate_ca.MAX_PEM_BYTES
            or info.st_mode & 0o022 or (private and stat.S_IMODE(info.st_mode) != 0o600)):
        raise ValueError
    return path, _stamp(info)


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _load(address, cert, key):
    if sys.platform == 'win32':
        from ..windows.share_tls import read

        # OpenSSL reopens both names. Keep the files and every parent pinned
        # through parsing, loading and the final identity and DACL checks.
        with read(Path(cert)) as (cert, chain), read(Path(key)) as (key, secret):
            return cert, key, *_server_context(address, chain, secret, str(cert[0]), str(key[0]))

    cert, key = _file(cert, private=False), _file(key, private=True)
    # OpenSSL requires filenames. Keep the validated descriptors open and
    # pass those exact files, without reopening mutable paths or copying PEMs.
    with vpn_distribution._read(cert[0], private=False) as (chain, cstat), \
            vpn_distribution._read(key[0]) as (secret, kstat):
        if _stamp(cstat) != cert[1] or _stamp(kstat) != key[1]:
            raise ValueError
        chain_bytes, secret_bytes = chain.read(cstat.st_size + 1), secret.read(kstat.st_size + 1)
        chain.seek(0)
        secret.seek(0)
        # Minimal Linux images may mount procfs without the /dev/fd link.
        fd_dir = '/dev/fd'
        if sys.platform == 'linux' and not os.path.isdir(fd_dir):
            fd_dir = '/proc/self/fd'
        return cert, key, *_server_context(address, chain_bytes, secret_bytes,
                                            f'{fd_dir}/{chain.fileno()}', f'{fd_dir}/{secret.fileno()}')


def _current(cert, key):
    if sys.platform == 'win32':
        from ..windows.share_tls import read

        with read(cert[0]) as (chain, _), read(key[0]) as (secret, _):
            return chain == cert and secret == key
    return _file(cert[0], private=False) == cert and _file(key[0], private=True) == key


def _server_context(address, chain, secret, cert_name, key_name):
    certificates = corporate_ca._certificates(chain)
    if not _KEY.fullmatch(secret.strip()):
        raise ValueError
    leaf = certificates[0]
    names = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if address not in names.get_values_for_type(x509.IPAddress):
        raise ValueError
    for extension in leaf.extensions:
        value = extension.value
        if isinstance(value, x509.BasicConstraints) and value.ca:
            raise ValueError
        if isinstance(value, x509.ExtendedKeyUsage) and x509.ExtendedKeyUsageOID.SERVER_AUTH not in value:
            raise ValueError
    start = max(c.not_valid_before_utc for c in certificates)
    end = min(c.not_valid_after_utc for c in certificates)
    if not start <= datetime.now(timezone.utc) < end:
        raise ValueError
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    # The TLS loader verifies the leaf/key pair. Never prompt for a passphrase.
    context.load_cert_chain(cert_name, key_name, password=lambda: b'')
    return context, start, end


@dataclass(frozen=True, slots=True, init=False, repr=False, eq=False)
class Settings:
    host: str
    port: int
    check_ports: tuple[int, ...]
    _clients: ipaddress.IPv4Network
    _cert: tuple
    _key: tuple
    _tls: ssl.SSLContext
    _start: datetime
    _end: datetime

    def __init__(self, *, host, port, clients, cert, key, check_ports=()):
        try:
            address = _address(host)
            network = ipaddress.IPv4Network(clients, strict=True)
            if (str(network) != clients or network.prefixlen < 24
                    or not network.subnet_of(ipaddress.IPv4Network((address, 24), strict=False))
                    or type(port) is not int or not 1024 <= port <= 65535):
                raise ValueError
            if (type(check_ports) is not tuple or len(check_ports) > 2
                    or any(type(p) is not int or not 1024 <= p <= 65535 for p in check_ports)
                    or len({port, *check_ports}) != len(check_ports) + 1):
                raise ValueError
            object.__setattr__(self, 'check_ports', check_ports)
            cert, key, tls, start, end = _load(address, cert, key)
            object.__setattr__(self, 'host', host)
            object.__setattr__(self, 'port', port)
            object.__setattr__(self, '_clients', network)
            object.__setattr__(self, '_cert', cert)
            object.__setattr__(self, '_key', key)
            object.__setattr__(self, '_tls', tls)
            object.__setattr__(self, '_start', start)
            object.__setattr__(self, '_end', end)
            return
        except Exception:
            pass
        raise VpnError(_INVALID)

    def __repr__(self):
        return 'Settings(<private>)'

    def __reduce__(self):
        raise TypeError('Private TLS settings cannot be serialized')

    @property
    def origin(self):
        return f'https://{self.host}:{self.port}'

    def allows(self, peer_ip):
        try:
            return _address(peer_ip) in self._clients
        except ValueError:
            return False

    def context(self) -> ssl.SSLContext:
        try:
            if (self._start <= datetime.now(timezone.utc) < self._end
                    and _current(self._cert, self._key)):
                return self._tls
        except Exception:
            pass
        raise VpnError(_INVALID)


def load_settings() -> Settings | None:
    host, clients, port, cert, key = (os.environ.get(_PREFIX + name) for name in _NAMES)
    extra = os.environ.get(_PREFIX + 'CHECK_PORTS', '')
    if not any((host, clients, port, cert, key, extra)):
        return None
    if not port or not re.fullmatch('[1-9][0-9]{3,4}', port):
        raise VpnError(_INVALID)
    if extra and not re.fullmatch('[1-9][0-9]{3,4}(,[1-9][0-9]{3,4})?', extra):
        raise VpnError(_INVALID)
    return Settings(host=host, port=int(port), clients=clients, cert=cert, key=key,
                    check_ports=tuple(map(int, extra.split(','))) if extra else ())
