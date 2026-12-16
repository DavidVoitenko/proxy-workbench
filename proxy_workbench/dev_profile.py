"""Private, project-bound snapshots of developer tool configuration (POSIX)."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat


PROJECT_MARKER = 'workbench-project.json'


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
        if (_exists(fd, PROJECT_MARKER)
                or (project_profile and _exists(fd, 'profile.json')
                    and (_exists(fd, 'gitconfig') or _exists(fd, 'config.json')))
                or (outside is not None and _identity(fd) == outside)):
            raise ValueError
    return fd


def _identity(fd):
    info = os.fstat(fd)
    return [info.st_dev, info.st_ino]


def _files(project, project_fd, profile_fd, port, kind, binding):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError
    endpoint = f'http://127.0.0.1:{port}'
    record = dict(format='workbench-dev-1', port=port, project=str(project),
                  project_id=_identity(project_fd), profile_id=_identity(profile_fd))
    if kind == 'project':
        # Bind both paths as well as their device/inode pairs. Keep paths out
        # of the generated files, even when a project name is sensitive.
        record.pop('project')
        record.update(format='workbench-project-1', paths=hashlib.sha256(
            os.fsencode(project) + b'\0' + os.fsencode(binding)).hexdigest())
        return {
            PROJECT_MARKER: json.dumps(record, sort_keys=True) + '\n',
            'apt.conf': ''.join(f'Acquire::{scheme}::Proxy "{endpoint}";\n'
                                for scheme in ('http', 'https')),
            'gradle.properties': ''.join(f'systemProp.{scheme}.proxyHost=127.0.0.1\n'
                                         f'systemProp.{scheme}.proxyPort={port}\n'
                                         for scheme in ('http', 'https')),
        }
    if kind == 'docker':
        from . import dev_docker
        return dev_docker.files(record, binding)
    return {
        'profile.json': json.dumps(record, sort_keys=True) + '\n',
        'gitconfig': f'[http]\n\tproxy = {endpoint}\n\tfollowRedirects = false\n[credential]\n\thelper =\n',
        'pip.conf': f'[global]\nproxy = {endpoint}\ndisable-pip-version-check = true\nno-input = true\n',
        'npmrc': f'proxy={endpoint}\nhttps-proxy={endpoint}\nfetch-retries=0\nupdate-notifier=false\n',
    }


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


def manage(action, directory, project, *, confirm, port=None, kind='developer', binding=None):
    """No implicit creation, adoption, or recursive deletion of a directory."""
    actions = {'developer': ('create', 'run', 'rollback'), 'docker': ('create', 'check', 'rollback'),
               'project': ('create', 'check', 'rollback')}
    if (os.name != 'posix' or action not in actions.get(kind, ())
            or (action != 'check' and confirm is not True)):
        raise ValueError
    if not directory or not project or (action == 'create' and (type(port) is not int or not 1 <= port <= 65535)):
        raise ValueError
    root, folder = Path(directory).absolute(), Path(project).absolute()
    for path in (root, folder):
        if (not path.name or '..' in path.parts or path.anchor != '/' or not str(path).isprintable()
                or path == Path.home().resolve()):
            raise ValueError
    if root.is_relative_to(folder) or folder.is_relative_to(root):
        raise ValueError
    build_tools = kind == 'project'
    if build_tools:
        for path in (root, folder):
            folded = Path(str(path).casefold())
            if (set(folded.parts) & {'.gradle', '.docker'} or folded.is_relative_to('/etc')
                    or folded.is_relative_to('/private/etc')):
                raise ValueError
            for key in ('GRADLE_USER_HOME', 'DOCKER_CONFIG'):
                if os.environ.get(key) and folded.is_relative_to(os.path.abspath(os.environ[key]).casefold()):
                    raise ValueError
        binding = root
    with ExitStack() as stack:
        project_fd = _folder(stack, folder, project_profile=build_tools)
        parent = _folder(stack, root.parent, project_profile=build_tools, outside=_identity(project_fd))
        if action == 'run' and not os.path.samestat(os.stat('.'), os.fstat(project_fd)):
            raise ValueError
        if action == 'create':
            os.mkdir(root.name, 0o700, dir_fd=parent)
        fd = _open(stack, root.name, os.O_RDONLY | os.O_DIRECTORY, parent)
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError
        if action == 'create':
            files = _files(folder, project_fd, fd, port, kind, binding)
            for name, value in files.items():
                target = _open(stack, name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, fd)
                data = value.encode('utf-8')
                if os.write(target, data) != len(data):
                    raise OSError
        else:
            record = json.loads(_read(fd, PROJECT_MARKER if build_tools else 'profile.json'))
            if not isinstance(record, dict):
                raise ValueError
            port = record.get('port')
            if kind == 'docker':
                binding = record.get('docker')
            files = _files(folder, project_fd, fd, port, kind, binding)
        if set(os.listdir(fd)) != set(files):
            raise ValueError
        saved = {name: _read(fd, name) for name in files}
        if saved != files:
            raise ValueError
        if not os.path.samestat(info, os.stat(root.name, dir_fd=parent, follow_symlinks=False)):
            raise ValueError
        if action == 'rollback':
            for name in files:
                os.unlink(name, dir_fd=fd)
            os.rmdir(root.name, dir_fd=parent)
        return port, saved
