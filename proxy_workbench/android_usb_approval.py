"""One owner-issued Desktop USB approval. The page supplies no executable or device."""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import android_usb_forward as forward, vpn_distribution as files
from .desktop_control import INSTANCE_LOCK_NAME
from .offline_delivery import _file_stamp
from .trusted_networks import _strict_json
from .vpn_exits import VpnError
from .vpn_lab_inputs import _local_volume

_NAME = '.android-usb.once'
_TTL = 300
_LIMIT = 16384


def _account():
    if (sys.platform not in ('darwin', 'linux') or not os.getuid()
            or os.getuid() != os.geteuid() or os.getgid() != os.getegid()):
        raise VpnError('usb_private_profile_required')
    return os.getuid()


@contextmanager
def _profile(data, *, issuing=False):
    """Serialize issue and redemption on the owner's existing local profile."""
    uid = _account()
    import fcntl

    try:
        if not data or not data.is_absolute():
            raise ValueError
        data = files._local(data)
        for directory in (*data.parents, data):
            info = directory.lstat()
            if (info.st_uid not in (0, uid)
                    or info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
                raise ValueError
        if info.st_uid != uid or info.st_mode & 0o022:
            raise ValueError
        fd = os.open(data, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if not os.path.samestat(info, os.fstat(fd)) or not _local_volume(fd):
                raise ValueError
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with files._read(data / INSTANCE_LOCK_NAME) as (stream, lock):
                if not 0 < lock.st_size <= _LIMIT:
                    raise ValueError
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    pass
                else:
                    raise ValueError
                instance = _strict_json(stream.read(_LIMIT + 1))
                if (type(instance) is not dict or not instance.get('url')
                        or not issuing and instance.get('pid') != os.getpid()):
                    raise ValueError
                # A restart or another profile must invalidate even an unused code.
                identity = [uid, str(data), info.st_dev, info.st_ino, _file_stamp(lock)]
            yield data / _NAME, identity
        finally:
            os.close(fd)
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, AttributeError):
        raise VpnError('usb_private_profile_required') from None


def _binding(identity, info, host, address):
    return json.dumps(['android-usb/1', identity, info.st_dev, info.st_ino, host, address]).encode('ascii')


def issue(args):
    """The CLI alone chooses the device, binary, pin, phone port and service."""
    _account()
    if args.password_stdin or args.phone_port is None:
        raise VpnError('invalid_arguments')
    if not args.adb_sha256 or not re.fullmatch('[a-f0-9]{64}', args.adb_sha256):
        raise VpnError('invalid_adb_sha256')
    stamp = forward.verify_adb(args.adb, args.adb_sha256)
    code = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    with _profile(args.allow_desktop_once, issuing=True) as (path, identity):
        if os.path.lexists(path):
            files._safe(path.lstat())
        body = json.dumps([str(args.adb), args.adb_sha256, args.serial, args.phone_port,
                           stamp, time.time_ns(), time.monotonic_ns()]).encode('ascii')
        if len(body) + 28 > _LIMIT:
            raise VpnError('invalid_tool_location')
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=_NAME + '-')
        try:
            with os.fdopen(fd, 'wb') as stream:
                info = os.fstat(stream.fileno())
                files._safe(info)
                aad = _binding(identity, info, args.host, args.address)
                stream.write(nonce + AESGCM(code).encrypt(nonce, body, aad))
            os.replace(tmp, path)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(tmp)
    return dict(outcome='approved', desktop_code=code.hex(), expires_in_seconds=_TTL)


@dataclass(frozen=True, repr=False)
class Approval:
    adb: Path
    adb_sha256: str
    serial: str
    phone_port: int
    stamp: list
    wall: int
    mono: int
    identity: list
    confirm_forward: bool = True

    def current(self):
        if any(not 0 <= age < _TTL * 10**9 for age in (
                time.time_ns() - self.wall, time.monotonic_ns() - self.mono)):
            raise VpnError('stale_review')

    def validate(self):
        self.current()
        forward.validate(self.adb, self.serial, self.confirm_forward)
        if list(forward.verify_adb(self.adb, self.adb_sha256)) != self.stamp:
            raise VpnError('android_tools_changed')

    def recheck(self, data):
        self.validate()
        with _profile(data) as (path, identity):
            if identity != self.identity or os.path.lexists(path):
                raise VpnError('stale_review')
        self.current()


def redeem(data, code, host, address):
    """A correct review spends the code, including on decline or tab closure."""
    if type(code) is not str or not re.fullmatch('[0-9a-f]{32}', code):
        raise VpnError('invalid_request')
    try:
        with _profile(data) as (path, identity):
            with files._read(path) as (stream, info):
                if not 28 < info.st_size <= _LIMIT:
                    raise ValueError
                raw = stream.read(_LIMIT + 1)
                aad = _binding(identity, info, host, address)
                plain = AESGCM(bytes.fromhex(code)).decrypt(raw[:12], raw[12:], aad)
                adb, pin, serial, port, stamp, wall, mono = _strict_json(plain)
                approval = Approval(Path(adb), pin, serial, port, stamp, wall, mono, identity)
            path.unlink()
        return approval
    except (OSError, ValueError, TypeError, InvalidTag):
        raise VpnError('usb_approval_required') from None
