"""Exercise a fresh, trusted source AppDir in two disposable folders."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import tempfile


PAYLOAD = Path('usr/share/proxy-workbench')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def snapshot(root):
    return {path.relative_to(root): (path.stat().st_mode, path.read_bytes() if path.is_file() else None)
            for path in root.rglob('*')}


def verify(source, work):
    require(os.name == 'posix' and os.geteuid() != 0, 'Use an ordinary POSIX account')
    require((source / 'AppRun').is_file() and (source / PAYLOAD / 'portable-sha256.json').is_file()
            and not os.path.lexists(source / PAYLOAD / 'portable'), 'Expected an unused source AppDir')
    home, cwd = work / 'home', work / 'cwd'
    home.mkdir()
    cwd.mkdir()
    env = dict(os.environ, HOME=str(home), PYTHONUTF8='1')
    for key in ('APPIMAGE', 'APPDIR', 'PYTHONHOME'):
        env.pop(key, None)
    for key in ('DATA', 'LOGS', 'CACHE', 'PREVIOUS_DATA'):
        env['PROXY_WORKBENCH_' + key] = str(home)

    def launch(folder, *args, refused=False):
        result = subprocess.run([folder / 'AppRun', *args], cwd=cwd, env=env, capture_output=True,
                                encoding='utf-8', timeout=60, stdin=subprocess.DEVNULL)
        require(not any(home.iterdir()) and not any(cwd.iterdir()), 'Unexpected writes outside AppDir')
        require(result.returncode == (2 if refused else 0), f'Unexpected exit {result.returncode}: {result.stderr}')
        if refused:
            require(not result.stdout and result.stderr.startswith('Linux portable launch refused:'),
                    'Expected a launcher refusal')
            return
        return json.loads(result.stdout)

    def paths(folder):
        data = folder / PAYLOAD / 'portable/data'
        layout = launch(folder, '--print-paths')['layout']
        require(layout['mode'] == 'environment' and Path(layout['data']) == data
                and all(Path(layout[k]) == data / k for k in ('cache', 'logs')), 'Wrong profile paths')
        return data

    first = shutil.copytree(source, work / 'Первая копия.AppDir')
    old = paths(first)
    require(launch(first, 'profile', 'list', '--json') == [], 'Expected an empty profile list')
    example = first / PAYLOAD / 'proxy_workbench/gallery/service-basic.json'
    saved = launch(first, 'profile-gallery', 'install', example, '--db', old, '--confirm-sha256',
                   hashlib.sha256(example.read_bytes()).hexdigest(), '--json')['result']
    rows = launch(first, 'profile', 'list', '--json')
    require(len(rows) == 1 and saved and all(rows[0][key] == saved[key] for key in saved), 'Profile missing')
    second = shutil.copytree(first, work / 'Moved copy.AppDir')
    first.rename(work / 'retired')
    data = paths(second)
    require(launch(second, 'profile', 'list', '--json') == rows, 'Profile changed after transfer')
    database = data / 'proxies.sqlite3'
    for target in (database, data):
        mode = stat.S_IMODE(target.stat().st_mode)
        target.chmod(mode & ~0o222)
        try:
            before = snapshot(data)
            launch(second, '--print-paths', refused=True)
            launch(second, 'profile', 'list', '--json', refused=True)
            require(snapshot(data) == before, 'Profile changed during refused launch')
        finally:
            target.chmod(mode)
    require(launch(second, 'profile', 'list', '--json') == rows and not first.exists(),
            'Profile unavailable after restoring permissions')
    return dict(format='source AppDir', platform=platform.system(), machine=platform.machine(),
                uid=os.geteuid(), moved=True, profile_preserved=True, read_only_refused=['database', 'data'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--appdir', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(verify(args.appdir.resolve(), Path(temp).resolve())))
