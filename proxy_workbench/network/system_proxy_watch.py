"""Short-lived recovery process for an explicitly confirmed desktop session.

The only operation available to this process is guarded restoration of a
specific existing record. No PID, proxy settings or paths are accepted.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
import hashlib
import os
import secrets
import stat
import subprocess
import sys
import threading
import time

from proxy_workbench.base import paths
from . import system_proxy as sp


#: Seconds for the watching process to begin. In a packed program it unpacks a hundred megabytes first, and a virus scanner
#: reads them. With eight seconds a busy Windows had no system proxy at all after some starts. One that has ended is seen
#: at once.
BEGINS = 60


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


@contextmanager
def watch(record, proof):
    child = None
    try:
        try:
            child = _spawn()
            _arm(child, record, proof)
        except Exception:
            raise sp.ProxyError('watch_failed') from None

        def check():
            if child.poll() is not None:
                raise sp.ProxyError('watch_failed')

        check()
        yield check
    finally:
        if child is not None:
            # Explicit disarm even on conflict. A failed normal restore
            # requires a user decision, never a second write by this child.
            with suppress(OSError):
                child.stdin.write(b'D')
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


def _recover(switch, record):
    # EOF and the release of the process's file locks can arrive in either
    # order. Retry only lock contention, never an uncertain native write.
    for attempt in range(40):
        locked = False
        try:
            with switch._guard():
                locked = True
                if switch._load() != record:
                    return 1
                switch._restore(record, after_crash=True)
                return 0
        except RuntimeError:
            if locked:
                raise
            if attempt < 39:
                time.sleep(0.1)
    return 1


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
        return _recover(switch, record)
    except Exception:
        # The next launch can still offer explicit recovery from the journal.
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
