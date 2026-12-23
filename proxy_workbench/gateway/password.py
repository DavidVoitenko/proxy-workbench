"""The password of the rotating proxy, kept between starts: a program that has it once needs nothing more.

The file lies in the data folder and only its owner can read it. A file that is damaged, or that others could
read, is not used: the next password replaces it. No export, backup or report takes this file along.
"""
from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import re
import stat

from . import server as gateway
from proxy_workbench.base.held import patiently
from proxy_workbench.proxies.checks.engine import retry_file_access


FILENAME = 'gateway-password.json'
_PASSWORD = re.compile(r'[A-Za-z0-9_-]{32}')


def _saved(path):
    """The password in the file, or None when nobody should go on using it."""
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        with os.fdopen(patiently(lambda: os.open(path, flags)), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if os.name == 'posix' and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
                return None
            password = json.loads(stream.read(1024))['password']
        return password if _PASSWORD.fullmatch(password) else None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def load(data):
    """The password of the previous start, or a new one. Where it cannot be saved, it is good for this start."""
    path = Path(data) / FILENAME
    password = _saved(path)
    if password is None:
        password = gateway.new_gateway_token()
        with suppress(OSError):
            _save(path, password)
    return password


def renew(data):
    """A new password in place of the saved one. Raises OSError when it cannot be saved."""
    password = gateway.new_gateway_token()
    _save(Path(data) / FILENAME, password)
    return password


def _save(path, password):
    temporary = path.with_name(path.name + '.tmp')      # One name: what a killed process has left is replaced.
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        temporary.unlink(missing_ok=True)
        with os.fdopen(os.open(temporary, flags, 0o600), 'wb') as stream:
            stream.write(json.dumps(dict(password=password)).encode())
            stream.flush()
            os.fsync(stream.fileno())
        retry_file_access(lambda: os.replace(temporary, path))
    except OSError:
        with suppress(OSError):
            temporary.unlink(missing_ok=True)
        raise
