"""Private child supervisor. Accept only the staged Workbench core and anonymous pipes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import select
import stat
import subprocess
import sys


def _check_pipe(fd):
    info = os.fstat(fd)
    if not stat.S_ISFIFO(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError
    return info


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
    target = sys.platform + '-' + arch
    manifest = json.loads(Path(__file__).with_name('vpn-cores.json').read_bytes())
    # The worker takes no executable path or digest from the caller.
    pins = set()
    for entry in (manifest, manifest.get('previous')):
        if entry and target in entry['targets']:
            pin = entry['targets'][target]
            pins.add((pin['size'], pin['sha256']))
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


def main(args):
    """Run one verified non-elevated core. EOF on the owner's pipe stops it."""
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
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
