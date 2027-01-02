"""Short-lived recovery process for an explicitly confirmed desktop session.

The only operation available to this process is guarded restoration of a
specific existing record. No PID, proxy settings or paths are accepted.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, suppress
import hashlib
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import threading
import time

from proxy_workbench.base import paths
from proxy_workbench.base.maintenance import exclusive_lock
from . import system_proxy as sp


#: Seconds for the watching process to begin. In a packed program it unpacks a hundred megabytes first, and a virus scanner
#: reads them. With eight seconds a busy Windows had no system proxy at all after some starts. One that has ended is seen
#: at once.
BEGINS = 60
#: Seconds that a command for the settings can live without the program that has started it: `gdbus` waits ten.
OUTLIVES = 12
#: Held by the recovery process as long as it lives, see `standing_by`.
WATCHES = 'system-proxy-watch.lock'


def _fingerprint(record):
    return hashlib.sha256(sp._encode(record)).hexdigest().encode('ascii')


def _spawn():
    if paths.FROZEN:
        command = [sys.executable, '--system-proxy-watch']
    else:
        command = [sys.executable, '-m', 'proxy_workbench.system_proxy_watch']
    options = (dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
               if os.name == 'nt' else dict(start_new_session=True))
    if paths.FROZEN:
        # A one-file child can outlive the parent's extracted application.
        options['env'] = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
    directory = os.path.dirname(sys.executable) if paths.FROZEN else paths.PACKAGE.parent
    return subprocess.Popen(command, cwd=directory, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            bufsize=0, close_fds=True, **options)


def _arm(child, record, proof):
    # Neither the one-use proof nor its digest goes on the command line.
    packet = proof.hex().encode('ascii') + _fingerprint(record)
    if child.stdin.write(packet) != len(packet):
        raise sp.ProxyError('watch_failed')
    ready = threading.Event()
    answer = []

    def receive():
        try:
            answer.append(child.stdout.read(1))
        except (OSError, ValueError):
            pass
        finally:
            ready.set()

    threading.Thread(target=receive, name='proxy-watch-ready', daemon=True).start()
    if not ready.wait(BEGINS) or answer != [b'R']:
        raise sp.ProxyError('watch_failed')


class Standby:
    """The recovery process of one session, and another one when it has died although the session goes on.

    A virus scanner, a lack of memory or a hand in the list of processes can end it. Giving the settings back for that
    would send every browser past the connection, also of somebody who was promised that nothing goes past it. The
    settings stay, and for the second or two without a recovery process they are as safe as they were before there was one.
    """

    TRIES, LASTING = 3, 60.0            # Ends in a row, each sooner than this, after which the session gives up.

    def __init__(self, record, proof):
        self._record, self._proof, self._lock = record, proof, threading.Lock()
        self._child = self._arming = self._thread = None
        self._over, self._ended, self._begun = False, 0, 0.0

    def begin(self):
        """Blocks until the process stands by. Nothing may be written before that."""
        child = _spawn()
        with self._lock:
            self._arming = child
            over = self._over
        try:
            if over:
                raise sp.ProxyError('watch_failed')
            _arm(child, self._record, self._proof)
            if child.poll() is not None:
                raise sp.ProxyError('watch_failed')
        except BaseException:
            _dismiss(child)
            raise
        finally:
            with self._lock:
                self._arming = None
        with self._lock:
            if not self._over:
                self._child, self._begun = child, time.monotonic()
                return
        _dismiss(child)                     # The session has ended meanwhile.

    def _again(self):
        try:
            self.begin()
        except Exception:                   # `check` counts it and tries once more, or gives up.
            self._ended += 1

    def check(self):
        """Once a second, from the session. Never waits for the new process."""
        if self._thread is not None and self._thread.is_alive():
            return
        child = self._child
        if child is not None:
            if child.poll() is None:
                return
            self._ended = 1 if time.monotonic() - self._begun > self.LASTING else self._ended + 1
            self._child = None
            _dismiss(child)
        if self._ended > self.TRIES:
            raise sp.ProxyError('watch_failed')
        self._thread = threading.Thread(target=self._again, name='proxy-watch-again', daemon=True)
        self._thread.start()

    def end(self):
        with self._lock:
            self._over, child, arming = True, self._child, self._arming
        for each in (child, arming):
            if each is not None:
                _dismiss(each)
        if self._thread is not None:
            self._thread.join(3)


def _dismiss(child):
    """Explicit disarm even on conflict. A failed normal restore requires a user decision, never a second write by this child."""
    with suppress(OSError, ValueError):
        child.stdin.write(b'D')
    with suppress(OSError):
        child.stdin.close()
    try:
        child.wait(timeout=1)
    except subprocess.TimeoutExpired:
        # A child stuck during startup may never read the disarm
        # byte. Release the ready reader and reap our process.
        with suppress(OSError, subprocess.TimeoutExpired):
            child.kill()
            child.wait(timeout=1)
    finally:
        child.stdout.close()


@contextmanager
def watch(record, proof):
    standby = Standby(record, proof)
    try:
        try:
            standby.begin()
        except Exception:
            raise sp.ProxyError('watch_failed') from None
        yield standby.check
    finally:
        standby.end()


def standing_by(directory):
    """Whether a recovery process is there that will give the settings back by itself.

    After a power cut, or when everything was ended at once, nobody is, and then there is nobody to wait for.
    """
    lock = Path(directory) / WATCHES
    if not lock.exists():
        return False
    try:
        with exclusive_lock(lock):
            return False
    except RuntimeError:
        return True
    except OSError:
        return False


def _pipe(fd):
    # A windowed Windows executable can have no Python sys.stdin/stdout
    # even with inherited anonymous pipes. Use the actual standard handles.
    if os.name == 'nt':
        import ctypes
        import msvcrt
        get_handle = ctypes.WinDLL('kernel32.dll', winmode=0x800).GetStdHandle
        get_handle.argtypes = [ctypes.c_ulong]
        get_handle.restype = ctypes.c_void_p
        handle = get_handle(-10 - fd)
        if not handle or handle == ctypes.c_void_p(-1).value:
            raise ValueError
        try:
            existing = msvcrt.get_osfhandle(fd)
        except (OSError, ValueError):
            existing = None
        if existing != handle:
            fd = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_WRONLY if fd else os.O_RDONLY))
        msvcrt.setmode(fd, os.O_BINARY)
    if not stat.S_ISFIFO(os.fstat(fd).st_mode):
        raise ValueError
    return fd


def _receive(fd):
    packet = bytearray()
    while len(packet) < 128:
        part = os.read(fd, 128 - len(packet))
        if not part:
            raise ValueError
        packet.extend(part)
    return bytes.fromhex(packet[:64].decode('ascii')), bytes(packet[64:])


def _recover(switch, record, untouched=lambda: None):
    """Put the settings back, or close the record when nothing was changed. `untouched` is called when it looks like that.

    GNOME is changed by a command of its own. A program that was killed in that very moment leaves it behind: the settings
    look untouched, and a moment later the command sends every browser to a port where nobody is. With a closed record
    nothing would ever put that back. So untouched settings are looked at until every such command has given up.
    """
    deadline, attempts = time.monotonic() + OUTLIVES, 40
    while True:
        locked = False
        try:
            with switch._guard():
                locked = True
                if switch._load() != record:
                    return 1                    # Also the next start of the program, which was quicker.
                if switch._restore(record, after_crash=True, early=time.monotonic() < deadline):
                    return 0
            untouched()
        except RuntimeError:
            # EOF and the release of the process's file locks can arrive in either
            # order. Retry only lock contention, never an uncertain native write.
            attempts -= 1
            if locked:
                raise
            if not attempts:
                return 1
        time.sleep(0.1)


def main():
    if sys.platform not in ('darwin', 'win32', 'linux') or (os.name == 'posix' and os.geteuid() == 0):
        return 1
    try:
        reader, writer = _pipe(0), _pipe(1)
        proof, digest = _receive(reader)
        from .system_proxy_runtime import check_storage, default_dir, native
        directory = default_dir()
        check_storage(directory)
        switch = sp.Switch(directory, *native())
        if sys.platform == 'linux' and not switch.operations.write_supported:
            return 1
        record = switch._load()
        if (len(proof) != 32 or record['version'] != 2
                or not secrets.compare_digest(record['watch'], hashlib.sha256(proof).hexdigest())
                or not secrets.compare_digest(digest, _fingerprint(record))):
            return 1
        with ExitStack() as held:
            with suppress(RuntimeError, OSError):       # It only tells others that somebody is here.
                held.enter_context(exclusive_lock(directory / WATCHES))
            if os.write(writer, b'R') != 1:
                return 1
            # The parent alone holds the non-inheritable write end. Its lifetime
            # is independent of PID recycling. Any byte means normal disarm.
            try:
                disarmed = os.read(reader, 1)
            except BrokenPipeError:
                disarmed = b''
            if disarmed:
                return 0
            check_storage(directory)
            return _recover(switch, record, held.close)     # Without anything to give back nobody has to wait for us.
    except Exception:
        # The next launch can still offer explicit recovery from the journal.
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
