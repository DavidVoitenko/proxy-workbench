"""Publish an approved public CA snapshot and fixed, relocatable examples."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import ctypes
import os
from pathlib import Path
import stat
import sys

from . import project_sign
from .held import patiently


_VARIABLES = ('SSL_CERT_FILE', 'REQUESTS_CA_BUNDLE', 'PIP_CERT', 'NODE_EXTRA_CA_CERTS', 'GIT_SSL_CAINFO')
_GUIDE = """# Corporate CA for one task

Verify company-ca.pem against the ca_sha256 from the creation report.
Review all files before use. Anyone controlling this CA can issue
certificates for sites visited by the chosen process.

Run these examples from the bundle directory in a POSIX shell. Choose
one prefix for the intended program and replace the example arguments.
The setting lives only in that command and its children.

    SSL_CERT_FILE="$PWD/company-ca.pem" python /path/to/check.py
    REQUESTS_CA_BUNDLE="$PWD/company-ca.pem" python /path/to/requests-client.py
    PIP_CERT="$PWD/company-ca.pem" python -m pip --version
    NODE_EXTRA_CA_CERTS="$PWD/company-ca.pem" node /path/to/task.js
    GIT_SSL_CAINFO="$PWD/company-ca.pem" git -C /path/to/repository status

The pip and Git examples show local invocation only. They do not test TLS.
session.env lists the equivalent settings for tools that read KEY=VALUE
files with this directory as their working directory. Pick only what you
need. Use absolute paths when changing the working directory.

Python must use its default OpenSSL trust lookup. Requests must allow
environment settings. Node reads the extra roots at process startup and
an explicit client CA can override them. Some clients replace their
default CA file or retain additional system roots. Check your TLS backend.
Do not place these settings in a profile, global config or system store.

The optional container examples check that a public CA can be loaded.
Review the base image and use an approved, already available local image.
Dockerfile.example uses a BuildKit secret mount for a single build step.
Keep --no-cache so that the check runs again when the PEM changes.
--network=none applies to build steps. Use an offline builder if needed.
compose.example.yaml mounts just the PEM read-only for a single service.
Neither configures trust for the Docker daemon or registry operations.

    docker build --no-cache --network=none --secret id=company_ca,src=company-ca.pem -f Dockerfile.example .
    docker compose --project-name ca-check -f compose.example.yaml run --rm ca-check

## End this task or withdraw approval

Stop the selected clients, their child processes and any services using
the mount. Remove the per-command prefix, env-file reference or container
mount and restart from a clean environment. A running client may cache
the CA. Deleting the PEM alone cannot revoke it. Retire copies of the
bundle and ask the administrator about revocation or trust-store policy.
For a replacement CA, verify the new fingerprint independently and create
a new bundle. No system trust changes are needed to undo these examples.
"""
_DOCKERFILE = """FROM python:3.12-slim
RUN --mount=type=secret,id=company_ca,required=true \\
    SSL_CERT_FILE=/run/secrets/company_ca python -c \\
    "import os, ssl; ssl.create_default_context(cafile=os.environ['SSL_CERT_FILE'])"
"""
_COMPOSE = """services:
  ca-check:
    image: python:3.12-slim
    pull_policy: never
    network_mode: none
    read_only: true
    volumes:
      - type: bind
        source: ./company-ca.pem
        target: /run/company-ca.pem
        read_only: true
        bind:
          create_host_path: false
    environment:
      SSL_CERT_FILE: /run/company-ca.pem
    command:
      - python
      - -c
      - "import os, ssl; ssl.create_default_context(cafile=os.environ['SSL_CERT_FILE'])"
"""


def _real_directory(info):
    return stat.S_ISDIR(info.st_mode) and not (
        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def local_path(value):
    """Refuse network paths, traversal and links before looking through them."""
    if not isinstance(value, (str, Path)) or not str(value) or not str(value).isprintable():
        raise ValueError
    path = Path(value)
    if str(value).startswith(('//', '\\\\')) or '://' in str(value) or '..' in path.parts:
        raise ValueError
    path = path.absolute()
    if os.name == 'posix' and path.parts[:2] in (('/', 'tmp'), ('/', 'var')):
        head = path.parts[1]
        root = Path('/', head)
        with suppress(OSError):
            if root.is_symlink() and os.readlink(root) in (f'private/{head}', f'/private/{head}'):
                path = Path('/private', *path.parts[1:])
    if str(path).startswith(('//', '\\\\')) or not path.name:
        raise ValueError
    for parent in reversed(path.parents):
        if not _real_directory(parent.lstat()):
            raise ValueError
    return path


@contextmanager
def _directory(path, parent_fd=None):
    if os.name == 'nt':
        yield None
        return
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def _publish(parent_fd, source, target):
    """A normal POSIX rename can overwrite an empty directory created by a racer."""
    if os.name == 'nt':
        patiently(lambda: os.rename(source, target))  # Windows refuses existing targets.
        return
    if sys.platform == 'darwin':
        operation, exclusive = 'renameatx_np', 4  # RENAME_EXCL
    elif sys.platform.startswith('linux'):
        operation, exclusive = 'renameat2', 1  # RENAME_NOREPLACE
    else:
        raise NotImplementedError
    rename = getattr(ctypes.CDLL(None, use_errno=True), operation, None)
    if rename is None:
        raise NotImplementedError
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent_fd, os.fsencode(source), parent_fd, os.fsencode(target), exclusive):
        raise OSError(ctypes.get_errno(), 'bundle rename failed')


def _write(directory_fd, name, content, created):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(name, flags, 0o600, dir_fd=directory_fd), 'wb') as stream:
        created[name] = os.fstat(stream.fileno())
        if stream.write(content) != len(content):
            raise OSError('incomplete bundle file')
        stream.flush()
        os.fsync(stream.fileno())


def publish_private_file(target, content, *, expected_parent=None):
    """Publish a complete owner-only sibling without overwriting an existing file."""
    target = local_path(target)
    parent = target.parent
    before = parent.lstat()
    if expected_parent is not None and not os.path.samestat(expected_parent, before):
        raise ValueError
    with _directory(parent) as fd:
        if fd is not None and not os.path.samestat(before, os.fstat(fd)):
            raise ValueError
        name = '.pwb-write-' + os.urandom(16).hex()
        stage = name if fd is not None else parent / name
        created = {}
        try:
            _write(fd, stage, content, created)
            info = os.stat(stage, dir_fd=fd, follow_symlinks=False)
            if (not os.path.samestat(info, created[stage]) or info.st_nlink != 1 or info.st_size != len(content)
                    or not os.path.samestat(before, local_path(target).parent.lstat())):
                raise ValueError
            _publish(fd, stage, target.name if fd is not None else target)
        except BaseException:
            if stage in created:
                with suppress(OSError):
                    def _clean():
                        if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                            os.unlink(stage, dir_fd=fd)
                    patiently(_clean)
            raise


def publish(target, pem):
    """Use a private sibling and publish it only after every file is complete."""
    files = {'company-ca.pem': pem, 'session.env': ''.join(f'{key}=./company-ca.pem\n' for key in _VARIABLES),
             'README.md': _GUIDE, 'Dockerfile.example': _DOCKERFILE,
             'compose.example.yaml': project_sign.comment() + _COMPOSE}
    parent = target.parent
    before = parent.lstat()
    with _directory(parent) as parent_fd:
        if parent_fd is not None and not os.path.samestat(before, os.fstat(parent_fd)):
            raise ValueError
        destination = target if parent_fd is None else target.name
        try:
            os.stat(destination, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError
        temp = '.pwb-ca-' + os.urandom(16).hex()
        stage = parent / temp if parent_fd is None else temp
        os.mkdir(stage, 0o700, dir_fd=parent_fd)
        made = os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)
        created = {}
        try:
            if not _real_directory(made):
                raise ValueError
            with _directory(stage, parent_fd) as fd:
                for name, text in files.items():
                    path = stage / name if fd is None else name
                    _write(fd, path, text.encode('utf-8'), created)
                if set(os.listdir(stage if fd is None else fd)) != set(files):
                    raise ValueError
                for path, info in created.items():
                    current = os.stat(path, dir_fd=fd, follow_symlinks=False)
                    if (current.st_nlink != 1 or not os.path.samestat(info, current)
                            or current.st_size != len(files[Path(path).name].encode('utf-8'))):
                        raise ValueError
                if not os.path.samestat(before, local_path(target).parent.lstat()) or not os.path.samestat(
                        made, os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)):
                    raise ValueError
                _publish(parent_fd, stage, destination)
        except BaseException:
            # No recursive deletion, even on a failed or interrupted write.
            with suppress(OSError):
                if os.path.samestat(made, os.stat(stage, dir_fd=parent_fd, follow_symlinks=False)):
                    with _directory(stage, parent_fd) as fd:
                        for path, info in created.items():
                            with suppress(OSError):
                                def _clean(p=path, expected=info):
                                    if os.path.samestat(expected, os.stat(p, dir_fd=fd, follow_symlinks=False)):
                                        os.unlink(p, dir_fd=fd)
                                patiently(_clean)
                    patiently(lambda: os.rmdir(stage, dir_fd=parent_fd))
            raise
    return sorted(files)
