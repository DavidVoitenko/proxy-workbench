"""Best-effort memory headroom for sizing one check run, in bytes."""
from functools import lru_cache
from pathlib import Path
import re
import subprocess
import sys
import time


def _read(path):
    try:
        return path.read_text(encoding='ascii', errors='replace')
    except OSError:
        return ''


def _linux_limits():
    available = re.search(r'^MemAvailable:\s+(\d+) kB$', _read(Path('/proc/meminfo')), re.M)
    if available:
        yield int(available[1]) * 1024

    # A finite address-space limit also includes memory already mapped.
    try:
        import resource
        soft, _ = resource.getrlimit(resource.RLIMIT_AS)
        if soft != resource.RLIM_INFINITY:
            used = re.search(r'^VmSize:\s+(\d+) kB$', _read(Path('/proc/self/status')), re.M)
            if used:
                yield max(0, soft - int(used[1]) * 1024)
    except (ImportError, AttributeError, OSError, ValueError):
        pass

    # A cgroup v2 child can say "max" while its parent has a hard cap.
    root = Path('/sys/fs/cgroup')
    group = root
    member = re.search(r'^0::/(.*)$', _read(Path('/proc/self/cgroup')), re.M)
    if member and '..' not in Path(member[1]).parts:
        group = root / member[1].lstrip('/')
    while True:
        limit = _read(group / 'memory.max').strip()
        if limit.isdecimal():
            used = _read(group / 'memory.current').strip()
            if used.isdecimal():
                yield max(0, int(limit) - int(used))
        if group == root:
            break
        group = group.parent


def _mac_available():
    try:
        output = subprocess.check_output(['/usr/bin/vm_stat'], timeout=0.5,
                                         stderr=subprocess.DEVNULL, encoding='ascii')
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None
    # Page size varies between Macs. Inactive pages include reclaimable cache.
    size = re.search(r'page size of (\d+) bytes', output)
    free = re.search(r'^Pages free:\s+(\d+)', output, re.M)
    inactive = re.search(r'^Pages inactive:\s+(\d+)', output, re.M)
    if size and int(size[1]) and free and inactive:
        return int(size[1]) * (int(free[1]) + int(inactive[1]))
    return None


@lru_cache(maxsize=1)
def _mac_snapshot(second):
    # A CLI batch may finish in milliseconds. Share one vm_stat call
    # per monotonic second, then sample again even if that call failed.
    return _mac_available()


def available_memory_bytes():
    """Return None when no estimate is available. Zero indicates pressure."""
    if sys.platform == 'linux':
        return min(_linux_limits(), default=None)
    if sys.platform == 'darwin':
        return _mac_snapshot(int(time.monotonic()))
    return None
