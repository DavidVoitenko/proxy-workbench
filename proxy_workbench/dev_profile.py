"""Private, project-bound snapshots of developer tool configuration (POSIX)."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import stat


def _open(stack, name, flags, parent=None):
    fd = os.open(name, flags | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _folder(stack, path):
    fd = _open(stack, '/', os.O_RDONLY | os.O_DIRECTORY)
    for part in path.parts[1:]:
        fd = _open(stack, part, os.O_RDONLY | os.O_DIRECTORY, fd)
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
    actions = {'developer': ('create', 'run', 'rollback'), 'docker': ('create', 'check', 'rollback')}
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
    with ExitStack() as stack:
        project_fd = _folder(stack, folder)
        parent = _folder(stack, root.parent)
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
            record = json.loads(_read(fd, 'profile.json'))
            if not isinstance(record, dict):
                raise ValueError
            port = record.get('port')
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
