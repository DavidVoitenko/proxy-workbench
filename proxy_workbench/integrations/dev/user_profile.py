"""Opt-in POSIX user defaults. Undo stores hashes and insertion points, never old settings."""
from __future__ import annotations

import configparser
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys

from . import docker as dev_docker, profile as dev_profile


MARKER = '.proxy-workbench-dev.json'
TARGETS = {
    'git': '.gitconfig', 'pip': '.config/pip/pip.conf', 'npm': '.npmrc',
    'gradle': '.gradle/gradle.properties', 'apt': '.proxy-workbench-apt.conf',
    'docker': '.proxy-workbench-docker/config.json',
}
MAC_PIP = 'Library/Application Support/pip/pip.conf'
SHELL_PROFILES = {'profile': '.profile', 'bashrc': '.bashrc', 'zshrc': '.zshrc'}
_SHELL_MARK = 'proxy-workbench dev-clients setup'
_VARIABLES = {
    'apt': ('APT_CONFIG', TARGETS['apt']),
    'docker': ('DOCKER_CONFIG', '.proxy-workbench-docker'),
}
ACTIVATE = {tool: f'export {name}="$HOME/{path}"' for tool, (name, path) in _VARIABLES.items()}
_LIMIT = 1024 * 1024


class Conflict(ValueError):
    """The preview, saved state or ownership is no longer valid."""


@dataclass(frozen=True)
class _File:
    data: bytes
    mode: int

    @property
    def digest(self):
        return hashlib.sha256(self.data).hexdigest()


def _parent(stack, home, path, *, create=False):
    fd = home
    for part in Path(path).parts[:-1]:
        if not dev_profile._exists(fd, part):
            if not create:
                return None
            os.mkdir(part, 0o700, dir_fd=fd)
        fd = dev_profile._open(stack, part, os.O_RDONLY | os.O_DIRECTORY, fd)
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise Conflict
    return fd


def _read(fd, name):
    if fd is None or not dev_profile._exists(fd, name):
        return None
    with ExitStack() as stack:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise Conflict
        file = dev_profile._open(stack, name, os.O_RDONLY | os.O_NONBLOCK, fd)
        info = os.fstat(file)
        mode = stat.S_IMODE(info.st_mode)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or mode not in (0o600, 0o640, 0o644, 0o604)
                or info.st_size > _LIMIT):
            raise Conflict
        data = os.read(file, _LIMIT + 1)
        if len(data) != info.st_size or os.fstat(file).st_ctime_ns != info.st_ctime_ns:
            raise Conflict
        return _File(data, mode)


def _change(home, path, previous, desired):
    """Publish with create-only links. Never overwrite a racing editor's replacement."""
    with ExitStack() as stack:
        fd = _parent(stack, home, path, create=desired is not None)
        name = Path(path).name
        if _read(fd, name) != previous:
            raise Conflict
        staging = '.pwb-' + secrets.token_hex(12)
        os.mkdir(staging, 0o700, dir_fd=fd)
        stage = dev_profile._open(stack, staging, os.O_RDONLY | os.O_DIRECTORY, fd)
        try:
            if desired is not None:
                file = dev_profile._open(stack, 'new', os.O_WRONLY | os.O_CREAT | os.O_EXCL, stage)
                if os.write(file, desired.data) != len(desired.data):
                    raise OSError
                os.fchmod(file, desired.mode)
                os.fsync(file)
            if previous is not None:
                os.rename(name, 'old', src_dir_fd=fd, dst_dir_fd=stage)
            try:
                if previous is not None and _read(stage, 'old') != previous:
                    raise Conflict
                if desired is not None:
                    os.link('new', name, src_dir_fd=stage, dst_dir_fd=fd)
            except BaseException:
                if previous is not None:
                    # If an editor created another file, leave both versions intact.
                    os.link('old', name, src_dir_fd=stage, dst_dir_fd=fd, follow_symlinks=False)
                    os.unlink('old', dir_fd=stage)
                raise
            if previous is not None:
                if _read(stage, 'old') != previous:
                    raise Conflict
                os.unlink('old', dir_fd=stage)
        finally:
            if dev_profile._exists(stage, 'new'):
                os.unlink('new', dir_fd=stage)
            if not os.listdir(stage):
                os.rmdir(staging, dir_fd=fd)


def _settings(tool, port, docker):
    url = f'http://127.0.0.1:{port}'
    if tool == 'git':
        return f'[http]\n\tproxy = {url}\n'
    if tool == 'npm':
        return f'proxy={url}\nhttps-proxy={url}\n'
    if tool == 'pip':
        return f'[global]\nproxy = {url}\n'
    if tool == 'docker':
        return dev_docker.files({'port': port}, docker)['config.json']
    return dev_profile._build_files(url, port)[dev_profile.SETUP_FILES[tool]]


def _shell_settings(tools):
    lines = [f'# >>> {_SHELL_MARK} >>>']
    for tool, (name, _) in _VARIABLES.items():
        if tool in tools:
            lines.extend([f'if [ -n "${{HOME:-}}" ] && [ -z "${{{name}+x}}" ]; then',
                          '    ' + ACTIVATE[tool], 'fi'])
    if len(lines) == 1:
        raise Conflict
    return '\n'.join([*lines, f'# <<< {_SHELL_MARK} <<<', ''])


def _insert(tool, raw, settings):
    """Exactly one insertion per file. Refuse ambiguous INI and continuation syntax."""
    if b'\x00' in raw or len(raw) > _LIMIT - 2048:
        raise Conflict
    end = len(raw)
    prefix = b'\n' if raw and not raw.endswith(b'\n') else b''
    block = settings.encode()
    if tool == 'pip':
        try:
            parser = configparser.RawConfigParser()
            parser.read_string(raw.decode('utf-8'))
            if parser.has_section('global'):
                section = re.search(rb'(?m)^\[global\][ \t]*\r?$', raw)
                if not section:
                    raise Conflict
                after = raw.find(b'\n', section.end())
                end = len(raw) if after < 0 else after + 1
                prefix = b'\n' if after < 0 else b''
                block = block.split(b'\n', 1)[1]
                if parser.has_option('global', 'proxy'):
                    # Shadow the old one-line assignment by commenting it in place.
                    match = re.match(rb'(?ims)^(?:(?!^\[).)*?^proxy[ \t]*[=:]', raw[end:])
                    if not match or '\n' in parser.get('global', 'proxy'):
                        raise Conflict
                    end += raw[end:end + match.end()].rfind(b'\n') + 1
                    block += b'# '
            combined = raw[:end] + prefix + block + raw[end:]
            check = configparser.RawConfigParser()
            check.read_string(combined.decode('utf-8'))
            if check.get('global', 'proxy') != settings.split(' = ')[-1].strip():
                raise Conflict
        except configparser.Error:
            raise Conflict from None
    elif raw.rstrip(b'\r\n').endswith(b'\\'):
        raise Conflict
    elif tool == 'shell':
        if _SHELL_MARK.encode() in raw or any(
                name in settings and name.encode() in raw for name, _ in _VARIABLES.values()):
            raise Conflict
    return end, prefix + block


def _target(tool):
    overrides = {'git': ('GIT_CONFIG_GLOBAL',), 'npm': ('NPM_CONFIG_USERCONFIG', 'npm_config_userconfig'),
                 'gradle': ('GRADLE_USER_HOME',), 'pip': ('PIP_CONFIG_FILE',)}
    if any(os.getenv(key) for key in overrides.get(tool, ())):
        raise Conflict
    if tool == 'pip':
        if sys.platform == 'darwin' and (Path.home() / MAC_PIP).parent.is_dir():
            return MAC_PIP
        if os.getenv('XDG_CONFIG_HOME') and Path(os.environ['XDG_CONFIG_HOME']) != Path.home() / '.config':
            raise Conflict
    return TARGETS[tool]


def _client_file(home, tool, path):
    with ExitStack() as stack:
        parent = _parent(stack, home, path)
        if tool == 'docker' and parent is not None:
            if stat.S_IMODE(os.fstat(parent).st_mode) != 0o700 or set(os.listdir(parent)) - {'config.json'}:
                raise Conflict
        return _read(parent, Path(path).name)


def _plan_file(home, tool, path, settings):
    previous = _client_file(home, tool, path)
    if tool in ACTIVATE and previous is not None:
        raise Conflict
    raw = previous.data if previous else b''
    at, delta = _insert(tool, raw, settings)
    updated = _File(raw[:at] + delta + raw[at:], previous.mode if previous else 0o600)
    return dict(path=path, before=previous.digest if previous else None,
                after=updated.digest, mode=updated.mode, offset=at, length=len(delta))


def _plan(home, tools, port, docker, project, shell_profile):
    rows = {}
    for tool in tools:
        rows[tool] = _plan_file(home, tool, _target(tool), _settings(tool, port, docker))
    record = dict(schema=1, home=dev_profile._identity(home), tools=rows, port=port,
                  docker=docker, project=str(Path(project).absolute()) if docker else None)
    if shell_profile is not None:
        # Zsh reads $ZDOTDIR/.zshrc when set. Never edit a different file or
        # follow a custom path. A later change of ZDOTDIR must not block undo.
        if shell_profile == 'zshrc' and 'ZDOTDIR' in os.environ and Path(os.environ['ZDOTDIR']) != Path.home():
            raise Conflict
        if any(name in os.environ for tool, (name, _) in _VARIABLES.items() if tool in tools):
            raise Conflict
        # Older versions must refuse to restore only the tool files.
        record.update(schema=2, shell=_plan_file(home, 'shell', SHELL_PROFILES[shell_profile],
                                                 _shell_settings(tools)))
    return record


def _materialize(home, record):
    """Reconstruct originals in memory and prove the same insertion recreates each file."""
    changes, preview = [], []
    port, rows, docker = record['port'], record['tools'], record['docker']
    if (record['schema'] != (2 if 'shell' in record else 1) or record['home'] != dev_profile._identity(home)
            or not isinstance(rows, dict) or not rows or rows.keys() - TARGETS.keys()
            or ('docker' in rows) != (docker is not None) or type(port) is not int or not 1 <= port <= 65535):
        raise Conflict
    if 'shell' in record:
        # Always apply activation last and remove it first, regardless of key order on disk.
        rows = dict(rows, shell=record['shell'])
    for tool, row in rows.items():
        path = row['path']
        if tool == 'shell':
            if path not in SHELL_PROFILES.values():
                raise Conflict
            settings = _shell_settings(rows)
        else:
            if path != TARGETS[tool] and not (tool == 'pip' and path == MAC_PIP):
                raise Conflict
            settings = _settings(tool, port, docker)
        at, size = row['offset'], row['length']
        current = _client_file(home, tool, path)
        if current and current.mode != row['mode']:
            raise Conflict
        if current and current.digest == row['after']:
            raw = current.data[:at] + current.data[at + size:]
        elif (current.digest if current else None) == row['before']:
            raw = current.data if current else b''
        else:
            raise Conflict
        original = _File(raw, row['mode']) if row['before'] is not None else None
        offset, delta = _insert(tool, raw, settings)
        updated = _File(raw[:offset] + delta + raw[offset:], row['mode'])
        if (not original and (raw or row['mode'] != 0o600)
                or original and (tool in ACTIVATE or original.digest != row['before'])
                or (offset, len(delta)) != (at, size) or updated.digest != row['after']):
            raise Conflict
        changes.append((path, original, updated, current))
        preview.append(dict(tool=tool, file='~/' + path, existing=bool(original), settings=settings,
                            activation=None if 'shell' in record else ACTIVATE.get(tool)))
    return changes, preview


def manage(action, *, tools=None, port=None, docker=None, project=None, confirm=False,
           revision=None, desktop=False, recover=False, shell_profile=None):
    """Serialize plan/apply and preflight the complete selection before any restore."""
    if os.name != 'posix' or os.getuid() == 0 or os.getuid() != os.geteuid():
        raise ValueError
    import fcntl

    creating = action in ('plan', 'apply')
    if action not in ('plan', 'apply', 'status', 'restore', 'check') or (
            action in ('apply', 'restore', 'check') and confirm is not True):
        raise ValueError
    with ExitStack() as stack:
        root = Path.home()
        if root.anchor != '/' or not root.name or '..' in root.parts:
            raise ValueError
        home = dev_profile._folder(stack, root)
        info = os.fstat(home)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise Conflict
        fcntl.flock(home, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker = _read(home, MARKER)
        if creating:
            if marker or not tools or not set(tools) <= TARGETS.keys():
                raise Conflict
            if shell_profile is not None and (desktop or shell_profile not in SHELL_PROFILES):
                raise Conflict
            record = _plan(home, tools, port, docker, project, shell_profile)
            marker = _File(json.dumps(record, sort_keys=True).encode(), 0o600)
        elif marker is None:
            if action == 'status':
                return dict(action=action, state='absent', executed=False)
            raise Conflict
        else:
            if marker.mode != 0o600:
                raise Conflict
            record = json.loads(marker.data)
        if (action == 'apply' or revision is not None) and revision != marker.digest:
            raise Conflict
        if desktop and 'shell' in record:
            raise Conflict
        changes, preview = _materialize(home, record)
        if record['docker']:
            if desktop:
                raise Conflict
            if action in ('status', 'check'):
                binding = record['docker']
                if (not project or str(Path(project).absolute()) != record['project']
                        or Path(binding['compose']).name != binding['compose']
                        or dev_docker.review_binding(project, Path(project) / binding['compose'],
                                                     binding['service'], binding['network'], record['port']) != binding):
                    raise Conflict
        if creating and any(old != current for _, old, _, current in changes):
            raise Conflict
        if not creating and not (action == 'restore' and recover) and any(
                new != current for _, _, new, current in changes):
            raise Conflict
        if action == 'apply':
            _change(home, MARKER, None, marker)
            completed = []
            try:
                for path, old, new, _ in changes:
                    _change(home, path, old, new)
                    completed.append((path, old, new))
                if any(new != current for _, _, new, current in _materialize(home, record)[0]):
                    raise Conflict
            except (OSError, ValueError):
                # The marker survives any conflict for a subsequent explicit recovery.
                for path, old, new in reversed(completed):
                    try:
                        _change(home, path, new, old)
                    except (OSError, ValueError):
                        pass
                raise
        elif action == 'restore':
            for path, old, new, current in reversed(changes):
                if current != old:
                    _change(home, path, new, old)
            if any(old != current for _, old, _, current in _materialize(home, record)[0]):
                raise Conflict
            _change(home, MARKER, marker, None)
        state = {'plan': 'planned', 'apply': 'applied', 'restore': 'restored',
                 'status': 'verified', 'check': 'verified'}[action]
        result = dict(action=action, state=state, port=record['port'], tools=list(record['tools']),
                      preview=preview, revision=marker.digest, executed=False, connectivity_verified=False)
        if 'shell' in record:
            shell = preview.pop()
            result['shell_profile'] = dict(file=shell['file'], existing=shell['existing'], settings=shell['settings'])
            if action in ('status', 'check'):
                for item in preview:
                    if item['tool'] in _VARIABLES:
                        name, path = _VARIABLES[item['tool']]
                        value = os.getenv(name)
                        item['variable'] = name
                        item['session'] = ('unset' if value is None else
                                           'active' if value == str(root / path) else 'conflict')
        return result
