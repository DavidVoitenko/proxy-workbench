"""Opt-in proof of a running group port for a separate, local archive process."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import os
from pathlib import Path
import tempfile
import threading
import time

from proxy_workbench.gateway import browser_groups
from proxy_workbench.vpn import distribution as vpn_distribution


_PREFIX = '.pwb-local-'
_PULSE = 2


class ListenerLease:
    """The Desktop owns the exclusive lock. Only the listener loop renews its timestamp."""

    def __init__(self, manager, group, listener):
        current = manager._current_binding(group['id'])
        if current is None or current.listener is not listener:
            raise ValueError
        self.manager = manager
        self.listener = listener
        self.key = group['id']
        self.lock = threading.Lock()
        revision = browser_groups._selection(manager.data, group)['revision']
        prefix = _PREFIX + revision + '-'
        self.windows = None
        if os.name == 'nt':
            from .events_live_windows import WindowsFiles

            self.windows = WindowsFiles()
            self.fd, self.path = self.windows.create(manager.data, prefix)
        else:
            import fcntl

            self.fd, name = tempfile.mkstemp(dir=manager.data, prefix=prefix)
            self.path = Path(name)
        try:
            if self.windows is None:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            listener.loop.call_soon_threadsafe(self._pulse)
        except BaseException:
            self.close()
            raise

    def _pulse(self):
        with self.lock:
            if self.fd is None:
                return
            try:
                current = self.manager._current_binding(self.key)
                if current and current.listener is self.listener:
                    # Serialize with the manager's file replacement and stamp
                    # update. An external replacement still invalidates the lease.
                    self.manager._check_config()
                    if self.windows is None:
                        os.utime(self.fd)
                    else:
                        self.windows.pulse(self.fd, self.path)
                    self.listener.loop.call_later(_PULSE, self._pulse)
                    return
            except (OSError, RuntimeError, ValueError):
                pass
        self.close()

    def close(self):
        with self.lock:
            if self.fd is not None:
                if self.windows is None:
                    with suppress(OSError):
                        if os.path.samestat(self.path.lstat(), os.fstat(self.fd)):
                            self.path.unlink()
                with suppress(OSError):
                    os.close(self.fd)
                self.fd = None


@contextmanager
def _posix_probe(path, info):
    import fcntl

    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        current = os.fstat(fd)
        vpn_distribution._safe(current)
        if not os.path.samestat(current, info) or current.st_size:
            raise ValueError
        try:
            # Shared probes do not make a crashed writer look active
            # to another simultaneous probe.
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            yield current
        else:
            yield None
    finally:
        os.close(fd)


def bindings(folder, selections):
    """Reject missing, stale or ambiguous leases. A restart always changes the approval."""
    if os.name == 'nt':
        from .events_live_windows import WindowsFiles

        probe = WindowsFiles().probe
    elif os.name == 'posix':
        probe = _posix_probe
    else:
        raise ValueError

    wanted = {item['revision'] for item in selections}
    found = {}
    with os.scandir(folder) as listing:
        for entry in listing:
            if not entry.name.startswith(_PREFIX):
                continue
            revision = entry.name[len(_PREFIX):].partition('-')[0]
            if revision not in wanted:
                continue
            path = folder / entry.name
            info = path.lstat()
            vpn_distribution._safe(info)
            with probe(path, info) as current:
                if current is None:
                    continue
                if (revision in found or not 0 <= time.time() - current.st_mtime < 3 * _PULSE
                        or not os.path.samestat(current, path.lstat())):
                    raise ValueError
                found[revision] = (entry.name, current.st_dev, current.st_ino)
    return [found[item['revision']] for item in selections]
