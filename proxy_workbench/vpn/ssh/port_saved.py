"""Desktop-only SSH bookmarks. No routable endpoint, credentials or launch ticket."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from contextlib import suppress
from pathlib import Path

from proxy_workbench.base.held import BRIEF, patiently
from proxy_workbench.base.storage import backup_guard
from . import port_check as ssh_port_check
from ..exits import VpnError

NAME = re.compile('[a-z][a-z0-9_-]{0,31}')
_DIGEST = re.compile('[a-f0-9]{64}')
_MAX = 128


def digest(values):
    return hashlib.sha256(json.dumps(values, separators=(',', ':')).encode()).hexdigest()


def binding(args, plan):
    # File metadata permits passive drift detection without opening any key.
    # Also compare the actual reviewed endpoints and pin on every preview.
    identity, public, _, _, profile = plan['stamps']
    return {
        'files': digest([identity[1], public[1], profile[1]]),
        'scope': digest([args.server, args.ssh_port, args.user, args.allow, args.seconds, plan['fingerprint']]),
    }


def read_private(path):
    """Read a bounded owner-only JSON object. Missing is distinct from malformed."""
    try:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or os.name != 'nt' and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
            raise ValueError
        flags = os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0)
        flags |= getattr(os, 'O_BINARY', 0)
        with os.fdopen(patiently(lambda: os.open(path, flags)), 'rb') as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise ValueError
            rows = json.loads(stream.read(65537), object_pairs_hook=backup_guard.unique_members)
            if type(rows) is not dict:
                raise ValueError
            return rows
    except (ValueError, TypeError, RecursionError, OSError):
        raise VpnError('ssh_storage') from None


def write_private(path, rows):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(json.dumps(rows, sort_keys=True).encode())
            stream.flush()
            os.fsync(stream.fileno())
        patiently(lambda: os.replace(temp, path), BRIEF)
    except OSError:
        if temp:
            with suppress(OSError):
                patiently(lambda: temp.unlink(missing_ok=True), BRIEF)
        raise VpnError('ssh_storage') from None


class Bookmarks:
    def __init__(self, data):
        self.path = Path(data) / 'ssh-profiles.json'

    def read(self):
        try:
            rows = read_private(self.path)
            if rows is None:
                return {}
            if len(rows) > _MAX:
                raise ValueError
            for name, row in rows.items():
                if (not NAME.fullmatch(name) or type(row) is not dict or set(row) != {'files', 'scope', 'https'}
                        or not all(_DIGEST.fullmatch(row[field]) for field in ('files', 'scope'))
                        or row['https'] is not None and not ssh_port_check.valid(row['https'])):
                    raise ValueError
            return rows
        except (ValueError, TypeError, RecursionError, OSError):
            raise VpnError('ssh_storage') from None

    def _write(self, rows):
        if len(rows) > _MAX:
            raise VpnError('ssh_storage')
        write_private(self.path, rows)

    def save(self, name, pin, result=None):
        rows = self.read()
        current = rows.get(name)
        if current and current == dict(pin, https=current['https']):
            if result is None:
                return
        elif result is not None:
            # Never recreate a forgotten record or attach a late result to a replacement.
            raise VpnError('ssh_storage')
        rows[name] = dict(pin, https=result)
        self._write(rows)

    def forget(self, name):
        rows = self.read()
        if type(name) is not str or name not in rows:
            raise VpnError('invalid_request')
        del rows[name]
        self._write(rows)
