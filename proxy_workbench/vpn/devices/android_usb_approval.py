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

from . import android_usb_forward as forward
from .. import distribution as files
from proxy_workbench.desktop.control import INSTANCE_LOCK_NAME
from proxy_workbench.delivery.offline_delivery import _file_stamp
from proxy_workbench.network.trusted_networks import _strict_json
from ..exits import VpnError
from ..lab_inputs import _local_volume

_NAME = '.android-usb.once'
_TTL = 300
_LIMIT = 16384


def _account():
    if forward.WINDOWS:
        from .android_usb_windows import account
        return account()
    if (sys.platform not in ('darwin', 'linux') or not os.getuid()
            or os.getuid() != os.geteuid() or os.getgid() != os.getegid()):
        raise VpnError('usb_private_profile_required')
    return os.getuid()


@contextmanager
def _profile(data, *, issuing=False):
    """Serialize issue and redemption on the owner's existing local profile."""
    uid = _account()
    if forward.WINDOWS:
        from .android_usb_windows import profile
        with profile(data, uid, issuing=issuing) as receipt:
            yield receipt
        return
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
            yield _Receipt(data / _NAME, identity)
        finally:
            os.close(fd)
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, AttributeError):
        raise VpnError('usb_private_profile_required') from None


@dataclass(frozen=True)
class _Receipt:
    path: Path
    identity: list

    def pending(self):
        return os.path.lexists(self.path)

    def write(self, seal):
        if self.pending():
            files._safe(self.path.lstat())
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=_NAME + '-')
        try:
            with os.fdopen(fd, 'wb') as stream:
                info = os.fstat(stream.fileno())
                files._safe(info)
                stream.write(seal((info.st_dev, info.st_ino)))
            os.replace(tmp, self.path)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(tmp)

    def consume(self, unseal):
        with files._read(self.path) as (stream, info):
            if not 28 < info.st_size <= _LIMIT:
                raise ValueError
            result = unseal((info.st_dev, info.st_ino), stream.read(_LIMIT + 1))
        self.path.unlink()
        return result


def _binding(identity, file_id, host, address):
    return json.dumps(['android-usb/1', identity, *file_id, host, address]).encode('ascii')


def _stamp(path, digest, dlls):
    if forward.WINDOWS:
        from .android_usb_windows import verify
        return verify(path, (digest, *dlls))
    return list(forward.verify_adb(path, digest))


def issue(args):
    """The CLI alone chooses the device, binary, pin, phone port and service."""
    _account()
    if args.password_stdin or args.phone_port is None:
        raise VpnError('invalid_arguments')
    if not args.adb_sha256 or not re.fullmatch('[a-f0-9]{64}', args.adb_sha256):
        raise VpnError('invalid_adb_sha256')
    dlls = (args.adb_winapi_sha256, args.adb_winusbapi_sha256) if forward.WINDOWS else ()
    stamp = _stamp(args.adb, args.adb_sha256, dlls)
    code = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    with _profile(args.allow_desktop_once, issuing=True) as receipt:
        body = json.dumps([str(args.adb), args.adb_sha256, args.serial, args.phone_port,
                           stamp, time.time_ns(), time.monotonic_ns(), *dlls]).encode('ascii')
        if len(body) + 28 > _LIMIT:
            raise VpnError('invalid_tool_location')

        def seal(file_id):
            aad = _binding(receipt.identity, file_id, args.host, args.address)
            return nonce + AESGCM(code).encrypt(nonce, body, aad)

        receipt.write(seal)
    return dict(outcome='approved', desktop_code=code.hex(), expires_in_seconds=_TTL)


def check_expiry(wall, mono):
    if any(not 0 <= age < _TTL * 10**9 for age in (
            time.time_ns() - wall, time.monotonic_ns() - mono)):
        raise VpnError('stale_review')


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
    dlls: tuple = ()

    def current(self):
        check_expiry(self.wall, self.mono)

    def validate(self):
        self.current()
        forward.validate(self.adb, self.serial, self.confirm_forward)
        if _stamp(self.adb, self.adb_sha256, self.dlls) != self.stamp:
            raise VpnError('android_tools_changed')

    def recheck(self, data):
        self.validate()
        with _profile(data) as receipt:
            if receipt.identity != self.identity or receipt.pending():
                raise VpnError('stale_review')
        self.current()


def redeem(data, code, host, address):
    """A correct review spends the code, including on decline or tab closure."""
    if type(code) is not str or not re.fullmatch('[0-9a-f]{32}', code):
        raise VpnError('invalid_request')
    try:
        with _profile(data) as receipt:
            def unseal(file_id, raw):
                aad = _binding(receipt.identity, file_id, host, address)
                plain = AESGCM(bytes.fromhex(code)).decrypt(raw[:12], raw[12:], aad)
                adb, pin, serial, port, stamp, wall, mono, *dlls = _strict_json(plain)
                if len(dlls) != (2 if forward.WINDOWS else 0):
                    raise ValueError
                return Approval(Path(adb), pin, serial, port, stamp, wall, mono, receipt.identity, dlls=tuple(dlls))

            return receipt.consume(unseal)
    except (OSError, ValueError, TypeError, InvalidTag):
        raise VpnError('usb_approval_required') from None
