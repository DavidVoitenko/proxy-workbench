"""Private Ed25519 key files and public, rotation-aware Web Bot Auth directories."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


_MAX_PEM = 4096
_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')


class KeyErrorWBA(ValueError):
    """Report only a fixed code, never the path, PEM or submitted JWK."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@contextmanager
def _parent(path):
    if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
        raise KeyErrorWBA('key_storage_unsupported')
    if not isinstance(path, (str, Path)) or not str(path).isprintable() or str(path).startswith(('//', '\\\\')):
        raise KeyErrorWBA('key_unsafe_path')
    target = Path(path)
    if not target.name or '..' in target.parts or '://' in str(path):
        raise KeyErrorWBA('key_unsafe_path')
    target = target.absolute()
    if sys.platform == 'darwin' and target.parts[1:2] in (('var',), ('tmp',)):
        target = Path('/private', *target.parts[1:])

    # Pin every component, never resolving a symlink between lstat and open.
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open('/', flags)
    try:
        for component in target.parts[1:-1]:
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise KeyErrorWBA('key_unsafe_permissions')
        yield fd, target.name
    finally:
        os.close(fd)


def _private_file(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise KeyErrorWBA('key_unsafe_path')
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
        raise KeyErrorWBA('key_unsafe_permissions')


def _pem(private):
    return private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption())


def _publish(parent, name, data):
    # A same-directory hard link exposes only a fully written file, and fails
    # atomically if another creator (or a dangling symlink) won the name.
    stage = '.wba-' + os.urandom(16).hex()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(stage, flags, 0o600, dir_fd=parent)
    created = None
    try:
        try:
            created = os.fstat(fd)
            os.fchmod(fd, 0o600)
            _private_file(os.fstat(fd))
            if os.write(fd, data) != len(data):
                raise KeyErrorWBA('key_write_failed')
            os.fsync(fd)
        finally:
            os.close(fd)
        info = os.stat(stage, dir_fd=parent, follow_symlinks=False)
        _private_file(info)
        if not os.path.samestat(info, created) or info.st_size != len(data):
            raise KeyErrorWBA('key_write_failed')
        os.link(stage, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
    finally:
        if created is not None and os.path.samestat(created, os.stat(stage, dir_fd=parent, follow_symlinks=False)):
            os.unlink(stage, dir_fd=parent)
    published = os.stat(name, dir_fd=parent, follow_symlinks=False)
    _private_file(published)
    if not os.path.samestat(created, published):
        raise KeyErrorWBA('key_write_failed')


def generate(path) -> Ed25519PrivateKey:
    """Create a new, owner-only PKCS8 PEM. Never replace an existing entry."""
    try:
        with _parent(path) as (parent, name):
            private = Ed25519PrivateKey.generate()
            _publish(parent, name, _pem(private))
            return private
    except KeyErrorWBA:
        raise
    except FileExistsError:
        raise KeyErrorWBA('key_exists') from None
    except (UnsupportedAlgorithm, NotImplementedError):
        raise KeyErrorWBA('key_storage_unsupported') from None
    except (OSError, ValueError):
        raise KeyErrorWBA('key_write_failed') from None


def _snapshot(info):
    _private_file(info)
    if not 0 < info.st_size <= _MAX_PEM:
        raise KeyErrorWBA('key_invalid')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def load(path) -> Ed25519PrivateKey:
    """Read one stable, canonical unencrypted Ed25519 PKCS8 file."""
    try:
        with _parent(path) as (parent, name):
            before = _snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            try:
                if _snapshot(os.fstat(fd)) != before:
                    raise KeyErrorWBA('key_unavailable')
                data = os.read(fd, _MAX_PEM + 1)
                if (len(data) != before[2] or _snapshot(os.fstat(fd)) != before
                        or _snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False)) != before):
                    raise KeyErrorWBA('key_unavailable')
            finally:
                os.close(fd)
        private = serialization.load_pem_private_key(data, password=None)
        if not isinstance(private, Ed25519PrivateKey) or not hmac.compare_digest(_pem(private), data):
            raise KeyErrorWBA('key_invalid')
        return private
    except KeyErrorWBA:
        raise
    except OSError:
        raise KeyErrorWBA('key_unavailable') from None
    except (ValueError, TypeError, UnsupportedAlgorithm):
        raise KeyErrorWBA('key_invalid') from None


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def _public_fields(public):
    if not isinstance(public, Ed25519PublicKey):
        raise KeyErrorWBA('key_invalid')
    return {'crv': 'Ed25519', 'kty': 'OKP', 'x': _encode(public.public_bytes_raw())}


def thumbprint(public: Ed25519PublicKey) -> str:
    """RFC 8037 JWK thumbprint, excluding all optional metadata."""
    canonical = json.dumps(_public_fields(public), sort_keys=True, separators=(',', ':'))
    return _encode(hashlib.sha256(canonical.encode('ascii')).digest())


def directory(private: Ed25519PrivateKey) -> dict:
    if not isinstance(private, Ed25519PrivateKey):
        raise KeyErrorWBA('key_invalid')
    public = private.public_key()
    return {'keys': [{**_public_fields(public), 'kid': thumbprint(public), 'use': 'sig'}]}


def lookup(document: dict, keyid: str) -> Ed25519PublicKey:
    """Validate the entire public directory before accepting any one key."""
    if type(document) is not dict or document.keys() != {'keys'}:
        raise KeyErrorWBA('key_directory_invalid')
    keys = document['keys']
    if type(keys) is not list or not 1 <= len(keys) <= 16:
        raise KeyErrorWBA('key_directory_invalid')
    public_keys = {}
    for entry in keys:
        if (type(entry) is not dict or entry.keys() != {'crv', 'kty', 'x', 'kid', 'use'}
                or any(type(value) is not str for value in entry.values())
                or entry['crv'] != 'Ed25519' or entry['kty'] != 'OKP' or entry['use'] != 'sig'
                or not _TOKEN.fullmatch(entry['x']) or not _TOKEN.fullmatch(entry['kid'])):
            raise KeyErrorWBA('key_directory_invalid')
        raw = base64.urlsafe_b64decode(entry['x'] + '=')
        try:
            public = Ed25519PublicKey.from_public_bytes(raw)
        except (ValueError, UnsupportedAlgorithm):
            raise KeyErrorWBA('key_directory_invalid') from None
        if (_encode(raw) != entry['x'] or thumbprint(public) != entry['kid']
                or entry['kid'] in public_keys):
            raise KeyErrorWBA('key_directory_invalid')
        public_keys[entry['kid']] = public
    if type(keyid) is not str or not _TOKEN.fullmatch(keyid) or keyid not in public_keys:
        raise KeyErrorWBA('key_not_found')
    return public_keys[keyid]
