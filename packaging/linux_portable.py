"""Start the source distribution with a private Linux portable profile."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile


BUNDLED = False
MANIFEST = 'portable-sha256.json'


def verify_bundle(root, expected=None):
    """Compare actual relative names and hashes. Never open a path from JSON."""
    if sys.version_info < (3, 11):
        raise ValueError('Python 3.11 or newer is required')
    manifest = root / MANIFEST
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 1024 * 1024:
        raise ValueError(f'missing or unsafe {MANIFEST}')
    content = manifest.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError('manifest SHA-256 mismatch')
    recorded = json.loads(content)
    required = {'packaging/linux_portable.py', 'requirements.txt', 'proxy_workbench/__init__.py',
                'proxy_workbench/__main__.py', 'proxy_workbench/ui/index.html'}
    if not isinstance(recorded, dict) or not required.issubset(recorded):
        raise ValueError('incomplete portable manifest')
    pending = [root]
    seen = set()
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                if name != 'portable':
                    pending.append(path)
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError(f'unsafe bundle entry: {name}')
            if name == MANIFEST:
                continue
            if name not in recorded:
                raise ValueError(f'unexpected bundle file: {name}')
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != recorded[name]:
                    raise ValueError(f'damaged bundle file: {name}')
            seen.add(name)
    if recorded.keys() - seen:
        raise ValueError(f'missing bundle file: {min(recorded.keys() - seen)}')
    return dict(files=len(seen), manifest_sha256=digest)


def check_dependencies(root):
    """Check declared pins using metadata, without importing third-party code."""
    from importlib import metadata
    import site

    requirements = (root / 'requirements.txt').read_text(encoding='utf-8').splitlines()
    # The launcher disables user installations. Match that search scope.
    paths = [entry for entry in sys.path if entry != site.getusersitepackages()]
    failures = []
    for line in [*requirements, 'socksio']:
        package, _, version = line.partition('==')
        name = package.partition('[')[0]
        found = next(metadata.distributions(name=name, path=paths), None)
        if found is None:
            failures.append(f'missing {line}')
        elif version and found.version != version:
            failures.append(f'need {line}, found {found.version}')
    if failures:
        raise ValueError('dependency check failed: ' + ', '.join(failures))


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


def profile_base(root):
    """Only an AppDir payload may select a profile beside the outer image."""
    appdir = os.environ.get('APPDIR')
    image = os.environ.get('APPIMAGE')
    if appdir and image and root == Path(appdir) / 'usr/share/proxy-workbench':
        path = Path(image)
        if (not path.is_absolute() or path.is_symlink() or not path.is_file()
                or path.resolve().is_relative_to(Path(appdir).resolve())):
            raise ValueError('invalid outer AppImage path')
        return path.resolve().with_name(path.name + '.profile')
    return root / 'portable'


def portable_environment(root):
    if not (root / 'proxy_workbench' / '__main__.py').is_file():
        raise ValueError(f'missing application in {root}')
    if os.pathsep in str(root):
        raise ValueError('the application path cannot contain the Python path separator')
    base = private_folder(profile_base(root))
    data = private_folder(base / 'data')
    check_entries(data)
    # A writable folder can still contain a read-only database or WAL
    # sidecar after a move. Keep this launcher independent of app imports
    # until the portable environment is in effect.
    for suffix in ('', '-wal', '-shm', '-journal'):
        try:
            with (data / ('proxies.sqlite3' + suffix)).open('r+b'):
                pass
        except FileNotFoundError:
            pass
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


def portable_arguments(argv, root):
    """Allow commands requiring --data to name only this copy's profile."""
    data = profile_base(root) / 'data'
    forwarded = []
    supplied = False
    tokens = iter(argv)
    for arg in tokens:
        option, equals, value = arg.partition('=')
        # argparse accepts unambiguous abbreviations of --data. The marker
        # command would instead write next to the Python interpreter.
        if option in ('--d', '--da', '--dat', '--portable', '--autostart'):
            raise ValueError(f'Linux portable mode does not accept {option}')
        if option == '--data':
            if not equals:
                value = next(tokens, '')
            # Compare lexically without opening a caller-supplied path. Always
            # forward our own absolute path, even if the caller used "..".
            if supplied or not value or os.path.abspath(value) != str(data):
                raise ValueError(f'--data may only name this portable profile once: {data}')
            supplied = True
            forwarded.extend(('--data', str(data)))
        else:
            forwarded.append(arg)
    return forwarded


class DesktopBrowser:
    """Keep the external Linux browser's files out of the portable profile."""

    def __init__(self):
        # Snapshot before prepare() redirects HOME and XDG. A browser can leave
        # lock symlinks there, preventing even --quit from opening the profile.
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(('PROXY_WORKBENCH_', '_PYI_', 'APPIMAGE'))
                    and k not in ('APPDIR', 'ARGV0', 'OWD', 'LD_LIBRARY_PATH')}
        if 'LD_LIBRARY_PATH_ORIG' in self.env:
            self.env['LD_LIBRARY_PATH'] = self.env.pop('LD_LIBRARY_PATH_ORIG')

    def open(self, url, new=0, autoraise=True):
        import shlex
        import subprocess

        # Honour BROWSER's ordered commands and %s placeholder without a shell.
        choices = self.env.get('BROWSER', '').split(os.pathsep)
        for choice in [*choices, 'xdg-open', 'gio open', 'x-www-browser']:
            try:
                args = [choice] if choice.startswith('/') and os.path.isfile(choice) else shlex.split(choice)
                if args and args[-1] == '&':
                    args.pop()
                if not args or '%s' in args[0]:
                    continue
                if '%s' not in choice:
                    args.append('%s')
                subprocess.Popen([arg.replace('%s', url) for arg in args], env=self.env,
                                 start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except (OSError, ValueError):
                continue
        return False


def frozen_main(argv):
    """Run the self-contained Linux image and every worker through one guard."""
    import sqlite3
    from proxy_workbench import portable_profile

    os.umask(0o077)
    appdir = Path(sys.executable).resolve().parents[2]
    base = appdir.with_name(appdir.name + '.profile')
    try:
        if os.geteuid() == 0:
            raise ValueError('Run Proxy Workbench as your normal user.')
        if (not os.environ.get('APPDIR') or Path(os.environ['APPDIR']).resolve() != appdir
                or Path(sys.executable).resolve() != appdir / 'usr/bin/proxy-workbench'):
            raise ValueError('Start the AppImage or its extracted AppRun.')
        if argv and argv[0] in ('--wireguard-guard', '--wireguard-desktop'):
            # A private re-exec reads the pinned core from its staging area.
            # It must not open another portable profile inside the mounted image.
            from proxy_workbench.__main__ import main as launch_guard
            return launch_guard(argv)
        # A manually extracted AppRun has no APPIMAGE. Put its profile beside
        # the extracted tree, even if the unpacked program itself is writable.
        if os.environ.get('APPIMAGE'):
            base = profile_base(Path(os.environ['APPDIR']) / 'usr/share/proxy-workbench')
        if base.resolve().is_relative_to(appdir):
            raise ValueError('The portable profile must be outside the AppDir.')
        if '--portable' in argv:
            raise ValueError('This AppImage is already portable.')
        browser = DesktopBrowser()
        if portable_profile.prepare(base, argv, linux=True):
            return 0
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as exc:
        return portable_profile.failure(exc, base, linux=True)
    from proxy_workbench.__main__ import _launches_app, main as launch
    if (_launches_app(argv) and (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'))
            and (not argv or argv[0] not in ('--quit', '--status', '--print-paths'))):
        import webbrowser
        webbrowser.register('appimage-desktop', None, browser, preferred=True)
    return launch(argv)


def main(argv):
    if getattr(sys, 'frozen', False):
        return frozen_main(argv)
    if os.name != 'posix':
        print('Linux portable mode requires POSIX file permissions.', file=sys.stderr)
        return 2
    os.umask(0o077)
    try:
        root = Path(__file__).resolve().parents[1]
        argv = portable_arguments(argv, root)
        verify = argv[:1] == ['--verify-bundle']
        if verify and len(argv) > 2:
            raise ValueError('usage: --verify-bundle [SHA256]')
        if BUNDLED or verify:
            result = verify_bundle(root, argv[1] if verify and len(argv) == 2 else None)
            check_dependencies(root)
            if verify:
                print(json.dumps(dict(result, dependencies='metadata checked')))
                return 0
        env = portable_environment(root)
        os.execve(sys.executable, [sys.executable, '-m', 'proxy_workbench', *argv], env)
    except (OSError, ValueError, RecursionError) as exc:
        print(f'Linux portable launch refused: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
