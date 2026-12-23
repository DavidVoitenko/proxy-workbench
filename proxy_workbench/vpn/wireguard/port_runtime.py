"""One supervised instance per loopback port. No host routing or TCP controller."""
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
from dataclasses import dataclass
import time

from proxy_workbench.base.storage import db
from .. import core as vpn_core
from ..exits import VpnError


def _guard_command(reader):
    if getattr(sys, 'frozen', False):
        return [sys.executable, '--wireguard-guard', str(reader)]
    script = Path(__file__).with_name('port_guard.py').resolve()
    return [sys.executable, '-I', '-S', str(script), str(reader)]


def _parent_of(pid):
    # The comm field in /proc/PID/stat can itself contain spaces and ')'.
    return int(Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()[1])


def launcher_alive():
    """Track only our Linux bundle wrappers, never the calling shell."""
    if not (sys.platform == 'linux' and getattr(sys, 'frozen', False)
            and os.environ.get('APPDIR')):
        return lambda: True
    parent = os.getppid()
    try:
        image = os.environ.get('APPIMAGE')
        # PyInstaller onefile forks a child. In extract-and-run mode the
        # outer AppImage runtime also waits, but need not forward signals.
        if not os.path.samefile(f'/proc/{parent}/exe', sys.executable):
            if image and os.path.samefile(f'/proc/{parent}/exe', image):
                return lambda: os.getppid() == parent
            return lambda: True
        outer = _parent_of(parent)
        watch_outer = bool(image and outer > 1 and os.path.samefile(f'/proc/{outer}/exe', image))
    except (OSError, ValueError, IndexError):
        raise VpnError('launcher_unverified') from None

    def alive():
        try:
            return os.getppid() == parent and (not watch_outer or _parent_of(parent) == outer)
        except (OSError, ValueError, IndexError):
            return False
    return alive


@contextmanager
def verified_core(binary, digest, version, *, scheduled=False):
    base = None
    if scheduled:
        # Keep a Unix-domain controller under the private member directory.
        # Avoid exceeding the 104-byte address limit on macOS.
        if len(os.fsencode(tempfile.gettempdir())) + 55 >= 104:
            base = '/private/tmp' if sys.platform == 'darwin' else '/tmp'
    with tempfile.TemporaryDirectory(prefix='pwb-wg-', dir=base) as name:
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


@dataclass(frozen=True, repr=False)
class Member:
    guard: subprocess.Popen
    pid: int
    directory: Path

    def poll(self):
        return self.guard.poll()


@contextmanager
def start(core, port, config, reservation=None):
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
            if getattr(sys, 'frozen', False):
                environment['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
                if sys.platform == 'linux' and os.environ.get('APPDIR'):
                    # The AppImage launcher checks this against its own executable.
                    # Never inherit the user's profile, Python paths or secrets.
                    environment['APPDIR'] = os.environ['APPDIR']
            guard = subprocess.Popen(_guard_command(reader),
                                     cwd=directory, env=environment, umask=0o077, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     start_new_session=True, pass_fds=(reader,))
            if not select.select([guard.stdout], [], [], 12)[0]:
                raise VpnError('core_timeout')
            raw = guard.stdout.readline(32).strip()
            if not raw.isdigit() or not 1 < int(raw) < 2**31:
                raise VpnError('core_start_failed')
            pid = int(raw)
            with guard.stdin:
                payload = config.to_bytes()
                if reservation is not None:
                    reservation.close()
                guard.stdin.write(payload)
            deadline = time.monotonic() + 8
            while guard.poll() is None:
                try:
                    if _owns(pid, port) and guard.poll() is None:
                        break
                except subprocess.TimeoutExpired:
                    # A busy host may delay lsof. Do not send credentials
                    # until ownership is actually proved within the deadline.
                    pass
                except (OSError, subprocess.SubprocessError):
                    raise VpnError('listener_unverified') from None
                if time.monotonic() >= deadline:
                    raise VpnError('listener_unverified')
                time.sleep(.05)
            else:
                raise VpnError('core_start_failed')
            yield Member(guard, pid, Path(directory))
        finally:
            with suppress(OSError):
                os.write(writer, b'D')      # Without it the guard takes this process for dead and removes the files.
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
