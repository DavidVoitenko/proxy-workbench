"""One private undo record per user file, written before publishing any change."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

from proxy_workbench.base import local_files, paths
from . import settings_json, settings_lines, user_profile

SHELLS = ('sh', 'fish', 'ps1')
LIMIT = 1024 * 1024


def locations(home, data, platform, environ):
    config = home / '.config'
    pip = home / user_profile.TARGETS['pip']
    if platform == 'win32':
        config = type(home)(environ.get('APPDATA') or home / 'AppData/Roaming')
        pip = config / 'pip/pip.ini'
    elif platform == 'darwin':
        config = home / 'Library/Application Support'
    return dict(git=home / '.gitconfig', npm=home / '.npmrc', pip=pip,
                gradle=home / user_profile.TARGETS['gradle'], cargo=home / '.cargo/config.toml',
                docker=home / '.docker/config.json', vscode=config / 'Code/User/settings.json',
                **{name: data / f'proxy.{name}' for name in SHELLS})


def target(name, folder, saved):
    home = Path.home().resolve()
    path = locations(home, folder, sys.platform, os.environ)[name]
    if name == 'pip' and sys.platform == 'darwin':
        mac = home / user_profile.MAC_PIP
        legacy = saved['legacy'] if saved else safe_path(mac).parent.is_dir()
        if legacy:
            return mac, True
    if name == 'cargo':
        old = home / '.cargo/config'
        legacy = saved['legacy'] if saved else os.path.lexists(safe_path(old))
        if legacy:
            return old, True
    if not saved:
        overrides = {'docker': 'DOCKER_CONFIG', 'cargo': 'CARGO_HOME', 'vscode': 'VSCODE_PORTABLE'}
        if name in overrides and os.getenv(overrides[name]):
            raise ValueError
        if name in ('git', 'npm', 'gradle', 'pip'):
            user_profile._target(name)
        if name == 'vscode' and sys.platform.startswith('linux') and os.getenv('XDG_CONFIG_HOME'):
            if Path(os.environ['XDG_CONFIG_HOME']) != home / '.config':
                raise ValueError
    return path, False


def safe_path(path, create=False):
    if not path.is_absolute() or '..' in path.parts or str(path).startswith(('//', '\\\\')):
        raise ValueError
    if os.name == 'nt' and not paths.windows_local_path(path):
        raise ValueError
    if sys.platform == 'darwin' and path.parts[1:2] in (('tmp',), ('var',)):
        path = Path('/private', *path.parts[1:])
    for parent in reversed(path.parents):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            if not create:
                break
            parent.mkdir(mode=0o700)
            info = parent.lstat()
        if not local_files._real_directory(info):
            raise ValueError
    return path


def read(path):
    path = safe_path(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, None
    if not paths.regular_file(info) or info.st_nlink != 1 or info.st_size > LIMIT:
        raise ValueError
    mode = stat.S_IMODE(info.st_mode)
    if os.name != 'nt' and (info.st_uid != os.getuid() or mode & 0o7002 or mode & 0o600 != 0o600):
        raise ValueError
    with path.open('rb') as stream:
        opened = os.fstat(stream.fileno())
        raw = stream.read(LIMIT + 1)
        if len(raw) != info.st_size or not paths.unchanged_read(info, opened, os.fstat(stream.fileno()), path.lstat()):
            raise ValueError
    return raw.decode('utf-8'), mode


def write(path, before, after):
    if after == before[0] and read(path) == before:
        return  # Nothing to do: do not even make the folder of a removed file again.
    path = safe_path(path, create=True)
    if read(path) != before:
        raise ValueError
    original, mode = before
    if after is None:
        path.unlink()
        return
    if original is None:
        local_files.publish_private_file(path, after.encode())
        return
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(after.encode())
            stream.flush()
            os.fsync(stream.fileno())
        if read(path) != before:
            raise ValueError
        if os.name == 'nt':
            # ReplaceFile preserves the existing DACL. Do not ignore merge errors.
            import ctypes
            if not ctypes.windll.kernel32.ReplaceFileW(str(path), str(temp), None, 0, None, None):
                raise ctypes.WinError()
        else:
            group = path.lstat().st_gid
            if temp.stat().st_gid != group:
                os.chown(temp, -1, group)
            temp.chmod(mode)
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest() if text is not None else None


def docker_url(port):
    """Inside a container 127.0.0.1 is the container. Docker Desktop has a name for this computer."""
    host = 'host.docker.internal' if sys.platform in ('darwin', 'win32') else '127.0.0.1'
    return f'http://{host}:{port}'


def _change(name, original, port, undo):
    bom = '\ufeff' if original and original.startswith('\ufeff') else ''
    text = (original or '').removeprefix(bom)
    if name in ('docker', 'vscode'):
        if original is not None and not text:
            raise ValueError
        url = docker_url(port) if name == 'docker' else f'http://127.0.0.1:{port}'
        result, record = settings_json.change(name, text, url, undo)
    else:
        result, record = settings_lines.change(name, text, port, undo)
    return bom + result, record


@dataclass
class Edit:
    path: Path
    before: tuple
    after: str | None
    journal: Path
    saved: tuple
    record: dict
    replacing: bool = False
    left: tuple = ()

    def apply(self):
        if read(self.journal) != self.saved or read(self.path) != self.before:
            raise ValueError
        if self.saved[0] is None:
            write(self.journal, self.saved, json.dumps(self.record))
            write(self.path, self.before, self.after)
        else:
            write(self.path, self.before, self.after)
            write(self.journal, self.saved, None)


def inspect(folder, name, port=None, source=None, shell=None, owners=None):
    journal = folder / (name + '.json')
    saved = read(journal)
    record = json.loads(saved[0]) if saved[0] is not None else None
    if saved[0] is not None and not isinstance(record, dict):
        raise ValueError
    if record is None and port is None:
        return None
    path, legacy = target(name, folder, record)
    before = read(path)
    original = before[0]
    identity = _digest(str(path))
    if record is not None:
        if (record['path'] != identity or type(record['port']) is not int or not 1 <= record['port'] <= 65535
                or record['source'] not in ('vpn', 'gateway')):
            raise ValueError
        left = ()
        if _digest(original) == record['before']:
            # Either write may have been interrupted just before a rename.
            after = original
        elif name in SHELLS:
            # Our own file, but an edited or removed one is not ours to delete.
            after = None if _digest(original) == record['after'] else original
            if after is not None or original is None:
                left = (('', None),)
        elif original is None:
            after = None
            left = tuple(('', value) for value in record['undo'].get('values', record['undo']).values() if value)
            left = left or (('', None),)
        else:
            after, left = _change(name, original, record['port'], record['undo'])
            if record['before'] is None and after in ('', '{}'):
                after = None
        return Edit(path, before, after, journal, saved, record, left=tuple(left))

    if name in SHELLS:
        if original is not None:
            raise ValueError
        after, undo, replacing = shell, {}, False
    else:
        after, undo = _change(name, original, port, None)
        restored, _ = _change(name, after, port, undo)
        if restored != (original if original is not None else '{}' if name in ('docker', 'vscode') else ''):
            raise ValueError
        replacing = (any(value is not None for value in undo.values()) if name in ('docker', 'vscode')
                     else bool(undo['values']))
    if len(after.encode()) > LIMIT:
        raise ValueError
    record = dict(path=identity, before=_digest(original), after=_digest(after), undo=undo,
                  source=source, port=port, legacy=legacy, owners=owners)
    return Edit(path, before, after, journal, saved, record, replacing)
