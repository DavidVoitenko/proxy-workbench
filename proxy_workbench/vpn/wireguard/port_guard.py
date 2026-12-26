"""Private child supervisor. Accept only the staged Workbench core and anonymous pipes."""
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import select
import shutil
import stat
import subprocess
import sys

_MANIFEST = Path(__file__).parents[2].joinpath('vpn-cores.json')


def _check_pipe(fd):
    info = os.fstat(fd)
    if not stat.S_ISFIFO(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError
    return info


# Also used by vpn_distribution. The standalone guard starts with
# -I -S, so this native host check must depend only on the standard library.
def mac_translation():
    """Only a kernel-confirmed Rosetta process should switch core architectures."""
    import ctypes
    import errno

    try:
        query = ctypes.CDLL(None, use_errno=True).sysctlbyname
        query.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                          ctypes.c_void_p, ctypes.c_size_t]
        query.restype = ctypes.c_int
        flag = ctypes.c_int()
        size = ctypes.c_size_t(ctypes.sizeof(flag))
        if query(b'sysctl.proc_translated', ctypes.byref(flag), ctypes.byref(size), None, 0) == 0:
            if size.value == ctypes.sizeof(flag) and flag.value in (0, 1):
                return bool(flag.value)
        elif ctypes.get_errno() == errno.ENOENT:
            return False  # Intel systems without the Rosetta flag.
    except (AttributeError, OSError):
        pass
    return None


def _staged_core(directory):
    if (not re.fullmatch(r'member-[a-z0-9_]{8}', directory.name)
            or not re.fullmatch(r'pwb-wg-[a-z0-9_]{8}', directory.parent.name)):
        raise ValueError
    for folder in (directory, directory.parent):
        info = folder.lstat()
        if (not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700
                or info.st_uid != os.getuid()):
            raise ValueError
    machine = platform.machine().lower()
    arch = {'aarch64': 'arm64', 'x86_64': 'amd64'}.get(machine, machine)
    if sys.platform == 'darwin' and arch == 'amd64':
        translated = mac_translation()
        if translated is None:
            raise ValueError
        if translated:
            arch = 'arm64'
    target = sys.platform + '-' + arch
    manifest = json.loads(_MANIFEST.read_bytes())
    # The worker takes no executable path or digest from the caller.
    pins = set()
    for entry in (manifest, manifest.get('previous')):
        if entry and target in entry['targets']:
            pin = entry['targets'][target]
            pins.add((pin['size'], pin['sha256']))
            if arch == 'amd64' and 'compatible' in entry:
                other = entry['compatible'].get(target + '-compatible')
                if other is not None:
                    pins.add((other['size'], other['sha256']))
    core = directory.parent / 'core'
    fd = os.open(core, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as binary:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o500
                or not 0 < info.st_size <= 256 * 1024 * 1024
                or (info.st_size, hashlib.file_digest(binary, 'sha256').hexdigest()) not in pins
                or not os.path.samestat(info, core.lstat())):
            raise ValueError
    return core


def _discard(directory):
    """Remove what a dead owner cannot: the files of this core and the staged copy of the program."""
    stage = directory.parent
    os.chdir('/')
    shutil.rmtree(directory, ignore_errors=True)
    with suppress(OSError):
        if not any(stage.glob('member-*')):     # Another core of the same owner may still be stopping.
            (stage / 'core').unlink()
            stage.rmdir()


def main(args):
    """Run one verified non-elevated core. A byte or EOF on the owner's pipe stops it.

    A living owner writes the byte and cleans up by itself. EOF alone means that it is gone.
    """
    if args[:1] == ['device']:
        # The packaged program has one private entry. This part of it runs as administrator, see `unblock.elevated`.
        from proxy_workbench.unblock.connection import elevated_host
        return elevated_host.run(args[1:])
    if sys.platform not in ('darwin', 'linux') or len(args) != 1 or not re.fullmatch('[0-9]{1,8}', args[0]):
        return 2
    try:
        if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
            return 2
        owner = int(args[0])
        if owner <= 2:
            return 2
        pipes = [_check_pipe(n) for n in (owner, 0, 1)]
        if any(os.path.samestat(pipes[i], p) for i in range(3) for p in pipes[i+1:]):
            return 2
        directory = Path.cwd()
        core = _staged_core(directory)
        if select.select([owner], [], [], 0)[0]:
            return 2
        with suppress(ImportError, OSError, ValueError):
            import resource
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if sys.platform.startswith('linux'):
            with suppress(ImportError, OSError, AttributeError, ValueError):
                import ctypes
                ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)
        # Do not pass the bootloader's library paths, credentials or runtime
        # configuration into the separately distributed executable.
        env = {name: str(directory) for name in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
        child = subprocess.Popen([str(core), '-d', str(directory), '-f', '-'],
                                 stdin=0, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True, close_fds=True, env=env, umask=0o077)
        try:
            os.close(0)
            os.write(1, f'{child.pid}\n'.encode('ascii'))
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
        if select.select([owner], [], [], 0)[0] and not os.read(owner, 1):
            _discard(directory)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
