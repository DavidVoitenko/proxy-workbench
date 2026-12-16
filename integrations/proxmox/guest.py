"""Trusted helper passed directly to the guest's isolated Python interpreter."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile


BASE = Path('/var/lib/proxy-workbench')
DIGEST = re.compile('[a-f0-9]{64}')
APP = re.compile(r'proxy_workbench-([0-9][A-Za-z0-9.]{0,40})-py3-none-any\.whl')


def environment():
    return dict(PATH='/usr/bin:/bin', HOME=str(BASE), PIP_CONFIG_FILE='/dev/null',
                PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_CACHE_DIR='1')


def run(*args):
    subprocess.run(args, cwd=BASE, env=environment(), stdin=subprocess.DEVNULL, capture_output=True,
                   check=True, timeout=180)


def private(folder):
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError('unsafe directory')


def unpack(source, digest, scratch):
    kit = scratch / 'kit'
    kit.mkdir(mode=0o700)
    app = None
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 330 << 20:
            raise ValueError('invalid bundle')
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError('unexpected bundle')
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            if len(entries) > 131 or sum(entry.file_size for entry in entries) > 330 << 20:
                raise ValueError('oversized bundle')
            for entry in entries:
                name = entry.filename
                if (entry.compress_type != zipfile.ZIP_STORED or entry.file_size > 64 << 20
                        or name != entry.orig_filename):
                    raise ValueError('unsupported file')
                if APP.fullmatch(name) and app is None:
                    dest = app = scratch / name
                elif (name in ('requirements.lock', 'requirements.txt') or
                      re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,239}\.whl', name)):
                    dest = kit / name
                else:
                    raise ValueError('unsupported member')
                with dest.open('xb') as handle:
                    handle.write(archive.read(entry))
    if app is None:
        raise ValueError('missing app wheel')
    return app, kit


def install(source, digest, release):
    with tempfile.TemporaryDirectory(dir=BASE) as folder:
        scratch = Path(folder)
        app, kit = unpack(source, digest, scratch)
        # Reuse the standalone verifier from the independently pinned application wheel.
        verifier = scratch / 'verify.py'
        with zipfile.ZipFile(app) as wheel:
            verifier.write_bytes(wheel.read('proxy_workbench/portable_wheels.py'))
        lock = (kit / 'requirements.lock').read_bytes()
        target = f'# target {sys.implementation.cache_tag}-{sys.platform}-{platform.machine()}'
        if lock.decode('ascii').splitlines()[1] != target:
            raise ValueError('wrong wheel target')
        release.mkdir(mode=0o700)
        try:
            # Build in its final location. Moving a virtualenv breaks entry-point paths.
            run('/usr/bin/python3', '-I', '-B', '-m', 'venv', '--copies', release)
            python = release / 'bin/python'
            run(python, '-I', '-B', verifier, '--kit', kit, '--lock-sha256', hashlib.sha256(lock).hexdigest())
            pip = (python, '-I', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir')
            run(*pip, 'install', '--no-index', '--only-binary=:all:', '--no-deps', app, *sorted(kit.glob('*.whl')))
            run(*pip, 'check')
            (release / '.version').write_text(APP.fullmatch(app.name)[1], encoding='ascii')
            validate(release)
        except BaseException:
            shutil.rmtree(release)
            raise


def validate(release):
    private(release)
    version = (release / '.version').read_text(encoding='ascii')
    if not re.fullmatch(r'[0-9][A-Za-z0-9.]{0,40}', version):
        raise ValueError('invalid version')
    run(release / 'bin/python', '-I', '-B', '-c',
        'import sys,proxy_workbench.api; from importlib.metadata import version; '
        'sys.exit(version("proxy-workbench") != sys.argv[1])', version)


def activate(action, digest, source):
    if action not in ('install', 'rollback', 'serve') or not DIGEST.fullmatch(digest):
        raise ValueError('invalid operation')
    private(BASE)
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW
    with os.fdopen(os.open(BASE / '.lock', flags, 0o600), 'r+b') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = BASE / 'current'
        previous = None
        if os.path.lexists(current):
            match = re.fullmatch(r'releases/([0-9a-f]{64})', os.readlink(current))
            if not match:
                raise ValueError('unexpected pointer')
            previous = match[1]
        releases, data = BASE / 'releases', BASE / 'data'
        for folder in (releases, data):
            if action == 'install':
                folder.mkdir(mode=0o700, exist_ok=True)
            private(folder)
        release = releases / digest
        if action == 'serve' and previous != digest:
            raise ValueError('release is not active')
        if os.path.lexists(release):
            validate(release)
        elif action == 'install':
            install(source, digest, release)
        else:
            raise ValueError('missing release')
        if action == 'serve':
            # Keep the switch lock across exec, for the lifetime of the foreground service.
            os.set_inheritable(handle.fileno(), True)
            python = str(release / 'bin/python')
            os.execve(python, [python, '-I', '-B', '-m', 'proxy_workbench', 'serve',
                               '--data', str(data), '--host', '127.0.0.1', '--port', '8765'], environment())
        if previous == digest:
            return dict(status='unchanged', previous=previous, current=digest)
        with tempfile.TemporaryDirectory(dir=BASE) as folder:
            link = Path(folder) / 'current'
            link.symlink_to('releases/' + digest)
            os.replace(link, current)
        return dict(status='activated', previous=previous, current=digest)


if __name__ == '__main__':
    os.umask(0o077)
    if os.geteuid() == 0 or sys.version_info < (3, 11) or platform.freedesktop_os_release().get('ID') != 'debian':
        raise SystemExit(1)
    action, digest, filename = sys.argv[1:]
    source = Path(filename)
    if action == 'install' and (source.parent != BASE or not re.fullmatch(r'\.incoming-[a-f0-9]{32}', source.name)):
        raise SystemExit(1)
    try:
        print(json.dumps(activate(action, digest, source)))
    finally:
        if action == 'install':
            source.unlink(missing_ok=True)
