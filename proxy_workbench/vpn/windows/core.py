"""Windows-only syntax check of a packaged Mihomo release. Never run a profile."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from .. import distribution, local_routes as vpn_local_routes
from ..core import CheckStatus, _VERSION
from ..exits import VpnError


def supported():
    # Windows mkdir(0700) restricts the ACL starting with Python 3.13.
    return sys.platform == 'win32' and sys.version_info >= (3, 13)


def _supports_acls(root):
    # _pin has already rejected mapped drives, links and volume mount points.
    flags = ctypes.c_uint32()
    query = ctypes.WinDLL('kernel32.dll', winmode=0x800).GetVolumeInformationW
    return bool(query(root, None, 0, None, None, ctypes.byref(flags), None, 0)
                and flags.value & 0x8)  # FILE_PERSISTENT_ACLS


@contextmanager
def _staging(source):
    if not _supports_acls(source.anchor):
        raise OSError
    with tempfile.TemporaryDirectory(dir=source.parent, prefix='pwb-core-') as name:
        yield Path(name) / 'core.exe'


def _invoke(binary, timeout, *, expected, config=None):
    directory = binary.parent
    version = config is None
    args = [str(binary), '-v'] if version else [str(binary), '-t', '-d', str(directory), '-f', '-']
    env = {key: str(directory) for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP')}
    env['SystemRoot'] = str(vpn_local_routes._windows_directory().parent)
    deadline = time.monotonic() + timeout

    # Windows pipes cannot be selected. A synchronous stdin write can itself
    # block if the child stops reading, so bound both directions from outside.
    complete = False

    def exchange():
        nonlocal complete
        try:
            if version:
                with child.stdout as pipe:
                    banner = pipe.read(4097)
                match = _VERSION.match(banner)
                complete = bool(len(banner) <= 4096 and match and match[1].decode('ascii') == expected)
            else:
                with child.stdin as pipe:
                    payload = config.to_bytes()
                    written = pipe.write(payload)
                complete = written == len(payload)
        except (OSError, ValueError):
            pass

    with subprocess.Popen(args, cwd=directory, env=env, shell=False, close_fds=True,
                          creationflags=subprocess.CREATE_NO_WINDOW,
                          stdin=subprocess.DEVNULL if version else subprocess.PIPE,
                          stdout=subprocess.PIPE if version else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as child:
        worker = threading.Thread(target=exchange, daemon=True)
        try:
            worker.start()
            worker.join(max(0, deadline - time.monotonic()))
            if worker.is_alive():
                raise subprocess.TimeoutExpired('core_check', timeout)
            return complete and child.wait(timeout=max(0, deadline - time.monotonic())) == 0
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            if worker.is_alive():
                worker.join(1)


def _check(adapter, config):
    from proxy_workbench.desktop.updates.desktop_install import _pin
    from proxy_workbench.delivery.update_preflight import Refusal

    try:
        # A caller-provided digest alone must never authorize a Windows executable.
        source = Path(adapter.path)
        target = distribution._target()
        if target not in ('windows-amd64', 'windows-arm64'):
            return CheckStatus.INVALID_BINARY
        if target == 'windows-amd64' and source.name.startswith('mihomo-windows-amd64-compatible-'):
            target = 'windows-amd64-compatible'
        pins = distribution._pins(target)
        release = pins.get(adapter.expected_version)
        if release is None:
            return CheckStatus.INVALID_VERSION
        if release.sha256 != adapter.sha256.lower():
            return CheckStatus.WRONG_HASH
        if source.name != release.filename or source.parent.name != 'vpn-core':
            return CheckStatus.INVALID_BINARY
        # Pin the local path before creating a private sibling. Never consult
        # inherited TEMP, PATH or the user's configuration for either launch.
        with _pin(source), _staging(source) as binary:
            active, _ = distribution._selection(source.parent, pins, strict=True)
            if active != release:
                return CheckStatus.INVALID_BINARY
            with distribution._read(source) as (stream, info), binary.open('xb') as copy:
                if info.st_size != release.size:
                    return CheckStatus.INVALID_BINARY
                distribution._verify(stream, release.size, release.sha256, 'binary_mismatch', copy)
            # Keep writers and replacement out through both child lifetimes.
            with _pin(binary):
                for profile in (None, config):
                    with distribution._read(binary, private=False) as (stream, _):
                        distribution._verify(stream, release.size, release.sha256, 'binary_mismatch')
                    if not _invoke(binary, adapter.timeout, expected=release.version, config=profile):
                        return CheckStatus.INVALID_VERSION if profile is None else CheckStatus.INVALID_CONFIG
                return CheckStatus.OK
    except VpnError as exc:
        if exc.code == 'binary_mismatch':
            return CheckStatus.WRONG_HASH
        return CheckStatus.INVALID_BINARY
    except Refusal:
        return CheckStatus.INVALID_BINARY
    except (RuntimeError, ctypes.ArgumentError, OverflowError):
        return CheckStatus.CHECK_UNAVAILABLE
