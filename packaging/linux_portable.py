"""Start the source distribution with a private Linux portable profile."""
from __future__ import annotations

import os
from pathlib import Path
import stat
import sys
import tempfile


def private_folder(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError(f'{path} must be a private directory owned by you (mode 0700)')
    # os.access can be misleading on a read-only mount or with a full quota.
    with tempfile.NamedTemporaryFile(dir=path, prefix='.write-check-') as probe:
        probe.write(b'1')
        probe.flush()
        os.fsync(probe.fileno())
    return path


def check_entries(folder):
    """Refuse redirects inside a profile, including a linked SQLite file."""
    with os.scandir(folder) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                check_entries(entry.path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                continue
            elif stat.S_ISSOCK(info.st_mode) and entry.name == 'desktop-control.sock':
                continue
            else:
                raise ValueError(f'unsafe portable profile entry: {entry.path}')


def portable_environment(root):
    if not (root / 'proxy_workbench' / '__main__.py').is_file():
        raise ValueError(f'missing application in {root}')
    if os.pathsep in str(root):
        raise ValueError('the application path cannot contain the Python path separator')
    base = private_folder(root / 'portable')
    data = private_folder(base / 'data')
    check_entries(data)
    cache = private_folder(data / 'cache')
    logs = private_folder(data / 'logs')
    home = private_folder(data / 'home')
    tmp = private_folder(data / 'tmp')
    env = os.environ.copy()
    env.pop('PROXY_WORKBENCH_PREVIOUS_DATA', None)
    env.update(
        PROXY_WORKBENCH_DATA=str(data), PROXY_WORKBENCH_CACHE=str(cache),
        PROXY_WORKBENCH_LOGS=str(logs), HOME=str(home), TMPDIR=str(tmp),
        XDG_CONFIG_HOME=str(home / '.config'), XDG_CACHE_HOME=str(cache),
        XDG_DATA_HOME=str(home / '.local/share'), XDG_STATE_HOME=str(home / '.local/state'),
        PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring',
        PYTHONNOUSERSITE='1', PYTHONSAFEPATH='1', PYTHONDONTWRITEBYTECODE='1',
        PYTHONPATH=os.pathsep.join(filter(None, (str(root), env.get('PYTHONPATH')))),
    )
    return env


def main(argv):
    if os.name != 'posix':
        print('Linux portable mode requires POSIX file permissions.', file=sys.stderr)
        return 2
    for arg in argv:
        option = arg.split('=', 1)[0]
        # argparse accepts unambiguous abbreviations of --data. The marker
        # command would instead write next to the Python interpreter.
        if option in ('--d', '--da', '--dat', '--data', '--portable', '--autostart'):
            print(f'Linux portable mode does not accept {option}', file=sys.stderr)
            return 2
    os.umask(0o077)
    try:
        env = portable_environment(Path(__file__).resolve().parents[1])
        os.execve(sys.executable, [sys.executable, '-m', 'proxy_workbench', *argv], env)
    except (OSError, ValueError, RecursionError) as exc:
        print(f'Linux portable launch refused: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
