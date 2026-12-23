"""Private, project-bound snapshots of developer tool configuration (POSIX)."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat


PROJECT_MARKER = 'workbench-project.json'
SETUP_MARKER = 'workbench-setup.json'
SETUP_FILES = {'git': 'gitconfig', 'pip': 'pip.conf', 'npm': 'npmrc',
               'gradle': 'gradle.properties', 'apt': 'apt.conf', 'docker': 'config.json'}


class ProfileConflict(ValueError):
    """Only generated names may be reported, never directory entries or their contents."""

    def __init__(self, names=(), *, extra=False):
        self.names = sorted(names)
        self.extra = extra
        super().__init__('profile changed')


def _open(stack, name, flags, parent=None):
    fd = os.open(name, flags | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _exists(fd, name):
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def _folder(stack, path, *, project_profile=False, outside=None):
    fd = _open(stack, '/', os.O_RDONLY | os.O_DIRECTORY)
    for part in path.parts[1:]:
        fd = _open(stack, part, os.O_RDONLY | os.O_DIRECTORY, fd)
        # Never nest a new profile in an existing one. Check names only.
        if (_exists(fd, PROJECT_MARKER) or _exists(fd, SETUP_MARKER)
                or (project_profile and _exists(fd, 'profile.json')
                    and (_exists(fd, 'gitconfig') or _exists(fd, 'config.json')))
                or (outside is not None and _identity(fd) == outside)):
            raise ValueError
    return fd


def _identity(fd):
    info = os.fstat(fd)
    return [info.st_dev, info.st_ino]


def _files(project, project_fd, profile_fd, port, kind, binding, root):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError
    endpoint = f'http://127.0.0.1:{port}'
    record = dict(format='workbench-dev-1', port=port, project=str(project),
                  project_id=_identity(project_fd), profile_id=_identity(profile_fd))
    if kind in ('project', 'setup'):
        # Bind both paths as well as their device/inode pairs. Keep paths out
        # of the generated files, even when a project name is sensitive.
        record.pop('project')
        record.update(format='workbench-project-1', paths=hashlib.sha256(
            os.fsencode(project) + b'\0' + os.fsencode(root)).hexdigest())
        if kind == 'setup':
            return _setup_files(record, binding, endpoint)
        return {
            PROJECT_MARKER: json.dumps(record, sort_keys=True) + '\n',
            **_build_files(endpoint, port),
        }
    if kind == 'docker':
        from . import docker as dev_docker
        return dev_docker.files(record, binding)
    return {
        'profile.json': json.dumps(record, sort_keys=True) + '\n',
        **_developer_files(endpoint),
    }


def _build_files(endpoint, port):
    return {
        'apt.conf': ''.join(f'Acquire::{scheme}::Proxy "{endpoint}";\n'
                            for scheme in ('http', 'https')),
        'gradle.properties': ''.join(f'systemProp.{scheme}.proxyHost=127.0.0.1\n'
                                     f'systemProp.{scheme}.proxyPort={port}\n'
                                     for scheme in ('http', 'https')),
    }


def _developer_files(endpoint):
    return {
        'gitconfig': f'[http]\n\tproxy = {endpoint}\n\tfollowRedirects = false\n[credential]\n\thelper =\n',
        'pip.conf': f'[global]\nproxy = {endpoint}\ndisable-pip-version-check = true\nno-input = true\n',
        'npmrc': f'proxy={endpoint}\nhttps-proxy={endpoint}\nfetch-retries=0\nupdate-notifier=false\n',
    }


def _setup_files(record, selection, endpoint):
    """Reconstruct every byte from the closed tool list, never from saved filenames."""
    if not isinstance(selection, dict) or set(selection) != {'tools', 'docker'}:
        raise ValueError
    tools, docker = selection['tools'], selection['docker']
    if (not isinstance(tools, list) or not tools
            or tools != [name for name in SETUP_FILES if name in tools]):
        raise ValueError
    available = {**_developer_files(endpoint), **_build_files(endpoint, record['port'])}
    if 'docker' in tools:
        from . import docker as dev_docker
        available['config.json'] = dev_docker.files(record, docker)['config.json']
        name = docker['compose']
        if not name.isprintable() or Path(name).name != name or name == '..':
            raise ValueError
    elif docker is not None:
        raise ValueError
    result = {SETUP_FILES[tool]: available[SETUP_FILES[tool]] for tool in tools}
    marker = dict(record, format='workbench-setup-1', selection=selection)
    marker['checksum'] = hashlib.sha256(json.dumps(marker, sort_keys=True).encode()).hexdigest()
    result[SETUP_MARKER] = json.dumps(marker, sort_keys=True) + '\n'
    return result


def _read(fd, name):
    with ExitStack() as stack:
        if not stat.S_ISREG(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
            raise ValueError
        file = _open(stack, name, os.O_RDONLY | os.O_NONBLOCK, fd)
        info = os.fstat(file)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 32768):
            raise ValueError
        return os.read(file, 32769).decode('utf-8')


def _write_new(stack, parent, root, fd, files):
    created = {}
    try:
        for name, value in files.items():
            target = _open(stack, name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, fd)
            created[name] = (target, b'')
            data = value.encode('utf-8')
            written = os.write(target, data)
            created[name] = (target, data[:written])
            if written != len(data):
                raise OSError
    except OSError:
        # Undo a failed write only while every entry is still one of our
        # original files and matches what was written, including short writes.
        if (os.path.samestat(os.fstat(fd), os.stat(root.name, dir_fd=parent, follow_symlinks=False))
                and set(os.listdir(fd)) == set(created)
                and all(os.path.samestat(os.fstat(target), os.stat(name, dir_fd=fd, follow_symlinks=False))
                        and _read(fd, name).encode() == data
                        for name, (target, data) in created.items())):
            for name in created:
                os.unlink(name, dir_fd=fd)
            os.rmdir(root.name, dir_fd=parent)
        raise


def _verify_files(fd, files):
    names = set(os.listdir(fd))
    if names != set(files):
        raise ProfileConflict(set(files) - names, extra=bool(names - set(files)))
    changed = []
    for name, expected in files.items():
        try:
            if _read(fd, name) == expected:
                continue
        except (OSError, ValueError):
            pass
        changed.append(name)
    if changed:
        raise ProfileConflict(changed)


def manage(action, directory, project, *, confirm, port=None, kind='developer', binding=None):
    """No implicit creation, adoption, or recursive deletion of a directory."""
    actions = {'developer': ('create', 'run', 'rollback'), 'docker': ('create', 'check', 'rollback'),
               'project': ('create', 'check', 'rollback'),
               'setup': ('plan', 'create', 'check', 'rollback')}
    if (os.name != 'posix' or action not in actions.get(kind, ())
            or (action not in ('plan', 'check') and confirm is not True)):
        raise ValueError
    if not directory or not project or (action in ('create', 'plan')
                                        and (type(port) is not int or not 1 <= port <= 65535)):
        raise ValueError
    root, folder = Path(directory).absolute(), Path(project).absolute()
    for path in (root, folder):
        if (not path.name or '..' in path.parts or path.anchor != '/' or not str(path).isprintable()
                or path == Path.home().resolve()):
            raise ValueError
    if root.is_relative_to(folder) or folder.is_relative_to(root):
        raise ValueError
    build_tools = kind in ('project', 'setup')
    if build_tools:
        for path in (root, folder):
            folded = Path(str(path).casefold())
            if (set(folded.parts) & {'.gradle', '.docker'} or folded.is_relative_to('/etc')
                    or folded.is_relative_to('/private/etc')):
                raise ValueError
            for key in ('GRADLE_USER_HOME', 'DOCKER_CONFIG'):
                if os.environ.get(key) and folded.is_relative_to(os.path.abspath(os.environ[key]).casefold()):
                    raise ValueError
    with ExitStack() as stack:
        project_fd = _folder(stack, folder, project_profile=build_tools)
        parent = _folder(stack, root.parent, project_profile=build_tools, outside=_identity(project_fd))
        if action == 'run' and not os.path.samestat(os.stat('.'), os.fstat(project_fd)):
            raise ValueError
        if kind == 'setup' and action in ('plan', 'create'):
            if _exists(parent, root.name):
                raise FileExistsError
            # Validate the entire selection before creating even the directory.
            preview = _setup_files({'port': port}, binding, f'http://127.0.0.1:{port}')
            if action == 'plan':
                preview.pop(SETUP_MARKER)
                return port, preview
        if kind == 'setup' and action == 'check' and not _exists(parent, root.name):
            return None, {}
        if action == 'create':
            os.mkdir(root.name, 0o700, dir_fd=parent)
        fd = _open(stack, root.name, os.O_RDONLY | os.O_DIRECTORY, parent)
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError
        if action == 'create':
            files = _files(folder, project_fd, fd, port, kind, binding, root)
            _write_new(stack, parent, root, fd, files)
        else:
            marker = {'setup': SETUP_MARKER, 'project': PROJECT_MARKER}.get(kind, 'profile.json')
            record = json.loads(_read(fd, marker))
            if not isinstance(record, dict):
                raise ValueError
            port = record.get('port')
            if kind == 'docker':
                binding = record.get('docker')
            if kind == 'setup':
                binding = record.get('selection')
            files = _files(folder, project_fd, fd, port, kind, binding, root)
        _verify_files(fd, files)
        if not os.path.samestat(info, os.stat(root.name, dir_fd=parent, follow_symlinks=False)):
            raise ValueError
        if action == 'rollback':
            for name in files:
                os.unlink(name, dir_fd=fd)
            os.rmdir(root.name, dir_fd=parent)
        return port, files
