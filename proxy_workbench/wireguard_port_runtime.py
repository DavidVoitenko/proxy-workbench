"""One supervised instance per loopback port. No host routing or controller API."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import hmac
import os
from pathlib import Path
import select
import stat
import subprocess
import sys
import tempfile
import time

from . import db, vpn_core
from .vpn_exits import VpnError


# This isolated Python process owns and reaps exactly one core. Its last
# descriptor is a private pipe, never a data channel. EOF covers unexpected
# death of the CLI even when it cannot run its own cleanup.
_GUARD = """
import os, select, subprocess, sys
owner = int(sys.argv[1])
child = subprocess.Popen([sys.argv[2], '-d', os.getcwd(), '-f', '-'],
                         stdin=0, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
try:
    os.close(0)
    print(child.pid, flush=True)
    while child.poll() is None:
        if select.select([owner], [], [], .2)[0]:
            break
finally:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(3)
"""


@contextmanager
def verified_core(binary, digest, version):
    with tempfile.TemporaryDirectory(prefix='pwb-wg-') as name:
        root = Path(name)
        tool = root / 'core'
        if (stat.S_IMODE(root.stat().st_mode) != 0o700
                or not vpn_core._stage(binary, tool)
                or not hmac.compare_digest(db.sha256_file(tool), digest)):
            raise VpnError('binary_mismatch')
        tool.chmod(0o500)
        try:
            if not vpn_core._invoke(tool, root, 5, expected=version):
                raise VpnError('wrong_version')
        except subprocess.TimeoutExpired:
            raise VpnError('core_timeout') from None
        yield tool


def _owns(pid, port):
    # Confirm the listening socket itself without sending a password or
    # connecting to another process that might have raced the free port.
    if sys.platform == 'darwin':
        result = subprocess.run(['/usr/sbin/lsof', '-nP', '-a', '-p', str(pid),
                                 '-iTCP', '-sTCP:LISTEN', '-Fn'], env={'LC_ALL': 'C'},
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
        # Darwin lsof may include an implicit f<descriptor> line with -Fn.
        rows = result.stdout.splitlines()
        if len(rows) == 3 and rows[1].startswith(b'f') and rows[1][1:].isdigit():
            del rows[1]
        return result.returncode == 0 and rows == [f'p{pid}'.encode(), f'n127.0.0.1:{port}'.encode()]
    proc = Path('/proc') / str(pid)
    tag = f'0100007F:{port:04X}'
    with (proc / 'net/tcp').open(encoding='ascii') as table:
        listeners = {f'socket:[{row[9]}]' for row in map(str.split, table)
                     if len(row) >= 10 and row[3] == '0A' and row[1] == tag}
    if len(listeners) != 1:
        return False
    for fd in (proc / 'fd').iterdir():
        with suppress(FileNotFoundError):
            if os.readlink(fd) in listeners:
                return True
    return False


@contextmanager
def start(core, port, config):
    with tempfile.TemporaryDirectory(prefix='member-', dir=core.parent) as directory:
        try:
            if not vpn_core._invoke(core, Path(directory), 5, config=config):
                raise VpnError('invalid_core_config')
        except subprocess.TimeoutExpired:
            raise VpnError('core_timeout') from None
        environment = {key: directory for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
        reader, writer = os.pipe()
        guard = None
        try:
            guard = subprocess.Popen([sys.executable, '-I', '-S', '-c', _GUARD, str(reader), str(core)],
                                     cwd=directory, env=environment, umask=0o077, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     start_new_session=True, pass_fds=(reader,))
            if not select.select([guard.stdout], [], [], 5)[0]:
                raise VpnError('core_timeout')
            raw = guard.stdout.readline(32).strip()
            if not raw.isdigit() or not 1 < int(raw) < 2**31:
                raise VpnError('core_start_failed')
            pid = int(raw)
            with guard.stdin:
                guard.stdin.write(config.to_bytes())
            deadline = time.monotonic() + 8
            while guard.poll() is None:
                try:
                    if _owns(pid, port) and guard.poll() is None:
                        break
                except (OSError, subprocess.SubprocessError):
                    raise VpnError('listener_unverified') from None
                if time.monotonic() >= deadline:
                    raise VpnError('listener_unverified')
                time.sleep(.05)
            else:
                raise VpnError('core_start_failed')
            yield guard
        finally:
            os.close(writer)
            os.close(reader)
            if guard is not None:
                with suppress(OSError):
                    guard.stdin.close()
                guard.stdout.close()
                try:
                    if guard.wait(8) != 0:
                        raise VpnError('cleanup_unconfirmed')
                except subprocess.TimeoutExpired:
                    raise VpnError('cleanup_unconfirmed') from None
