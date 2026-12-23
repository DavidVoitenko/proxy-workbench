"""Password-protected private index. Secrets and SQLite pages stay in RAM until sealed."""
from __future__ import annotations

from dataclasses import asdict
import errno
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile

from . import paths as storage_paths
from . import secrets as vaults


FILENAME = storage_paths.PRIVATE_VAULT
MAGIC = b'PWBVAULT\x01'
SALT = 16
NONCE = 12
MAX_SIZE = 64 * 1024 * 1024


class VaultError(Exception):
    """Fixed codes only. Do not expose paths, untrusted JSON or passwords."""


def supported():
    if not (hasattr(sqlite3.Connection, 'serialize') and hasattr(sqlite3.Connection, 'deserialize')):
        return False
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except (ImportError, OSError):
        return False
    return callable(AESGCM) and callable(Scrypt)


def _cipher(password, salt):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    raw = password.encode('utf-8')
    return AESGCM(Scrypt(salt=salt, length=32, n=2**15, r=8, p=3).derive(raw))


def _stamp(path):
    if path.is_symlink():
        raise VaultError('invalid_storage')
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    if not path.is_file() or st.st_size > MAX_SIZE:
        raise VaultError('invalid_storage')
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _durable_file(fd):
    if sys.platform == 'darwin':
        import fcntl
        if hasattr(fcntl, 'F_FULLFSYNC'):
            try:
                fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
                return
            except OSError as exc:
                if exc.errno not in (errno.EINVAL, errno.ENOTSUP):
                    raise
    os.fsync(fd)


def _sync_directory(path):
    if os.name == 'posix':
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _publish_new(tmp, target, written, parent):
    """Keep creation exclusive even on a portable volume without hard links."""
    try:
        os.link(tmp, target)
    except OSError as exc:
        if sys.platform != 'linux' or exc.errno not in (errno.EPERM, errno.EOPNOTSUPP):
            raise
        from . import local_files as corporate_bundle
        from proxy_workbench.desktop import host as desktop
        layout = desktop._portable_session
        if layout is None or target != layout.data / FILENAME:
            raise
        # Pin the private directory and the file we flushed. Linux
        # RENAME_NOREPLACE refuses even a dangling link created by a racer.
        with corporate_bundle._directory(target.parent) as fd:
            folder = os.fstat(fd)
            info = os.stat(tmp.name, dir_fd=fd, follow_symlinks=False)
            if (not os.path.samestat(folder, parent)
                    or folder.st_uid != os.geteuid() or folder.st_mode & 0o777 != 0o700
                    or info.st_uid != os.geteuid() or info.st_mode & 0o077
                    or info.st_nlink != 1 or not os.path.samestat(info, written)):
                raise VaultError('vault_changed')
            try:
                corporate_bundle._publish(fd, tmp.name, target.name)
            except NotImplementedError:
                raise VaultError('invalid_storage') from None
    else:
        tmp.unlink()


class FileVault(vaults.MemoryVault):
    name = 'file'

    def __init__(self, path, conn, password, *, create):
        super().__init__()
        # A restored copy can repeat account IDs, revision counters and
        # timestamps. Grants for a previous unlock must never become valid.
        self.unlock_id = secrets.token_bytes(32)
        self.path = Path(path)
        self.stamp = _stamp(self.path)
        self._changes = -1
        self._cipher = None
        self.reuse_check_credentials(False)
        if not supported():
            raise VaultError('vault_unsupported')
        if not isinstance(password, str) or not 12 <= len(password) <= 1024 or not password.strip():
            raise VaultError('vault_password')
        if create:
            if self.stamp is not None:
                raise VaultError('vault_exists')
            self.header = MAGIC + secrets.token_bytes(SALT)
            self._cipher = _cipher(password, self.header[len(MAGIC):])
            self.save(conn)
        else:
            if self.stamp is None:
                raise VaultError('vault_missing')
            try:
                with self.path.open('rb') as handle:
                    blob = handle.read(MAX_SIZE + 1)
                if (len(blob) > MAX_SIZE or not blob.startswith(MAGIC) or self.stamp != _stamp(self.path)):
                    raise ValueError
                count = len(MAGIC) + SALT
                self.header = blob[:count]
                self._cipher = _cipher(password, self.header[len(MAGIC):])
                data = self._cipher.decrypt(blob[count:count + NONCE], blob[count + NONCE:], self.header)
                size = int.from_bytes(data[:8], 'big')
                if not 0 < size < len(data) - 8:
                    raise ValueError
                payloads = json.loads(data[8:8 + size])
                expected = conn.execute('PRAGMA application_id').fetchone()[0]
                conn.deserialize(data[8 + size:])
                conn.execute('PRAGMA trusted_schema=OFF')
                conn.execute('PRAGMA foreign_keys=ON')
                if (conn.execute('PRAGMA application_id').fetchone()[0] != expected
                        or conn.execute('PRAGMA user_version').fetchone()[0] != 1
                        or conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok'
                        or conn.execute('PRAGMA foreign_key_check').fetchone() is not None):
                    raise ValueError
                for ref, obj in payloads.items():
                    self.stage(ref, vaults.SecretPayload(**obj))
                    self.mark_ready(ref)
                self._changes = conn.total_changes
            except Exception:
                self.close()
                raise VaultError('vault_unauthorized') from None

    def require_current(self, unlock_id):
        """Reject a delayed write or admission against a different unlock or file."""
        self._check()
        if self.unlock_id != unlock_id or _stamp(self.path) != self.stamp:
            raise VaultError('vault_changed')

    def reuse_check_credentials(self, enabled):
        """Keep at most one encoding, only during this unlock's saved check."""
        self._reuse_credentials = enabled
        self._packed_credentials = None

    def stage(self, ref, payload):
        # Rotation can replace a frozen payload without changing its ref.
        self._packed_credentials = None
        return super().stage(ref, payload)

    def delete(self, ref):
        self._packed_credentials = None
        return super().delete(ref)

    def lock(self):
        self.reuse_check_credentials(False)
        super().lock()

    def _credentials(self, conn):
        # Recheck the committed references and readiness on *every* seal.
        # This also covers DB-only removals and changes to provider keys.
        refs = {ref for ref, in conn.execute('SELECT secret_ref FROM accesses WHERE secret_ref IS NOT NULL')}
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_account'").fetchone():
            refs.update(ref for ref, in conn.execute('SELECT ref FROM provider_account'))
        if any(self.state(ref) != vaults.STATE_READY for ref in refs):
            raise VaultError('invalid_record')
        if self._packed_credentials is not None and self._packed_credentials[0] == refs:
            return self._packed_credentials[1]
        keys = json.dumps({ref: asdict(self.get(ref)) for ref in refs}, separators=(',', ':')).encode()
        if self._reuse_credentials:
            self._packed_credentials = refs, keys
        return keys

    def save(self, conn):
        """Atomically replace only the file that this instance opened."""
        self._check()
        if self._changes == conn.total_changes:
            return
        if conn.in_transaction or _stamp(self.path) != self.stamp:
            raise VaultError('vault_changed')
        keys = self._credentials(conn)
        raw = b''.join((len(keys).to_bytes(8, 'big'), keys, conn.serialize()))
        if len(raw) + len(self.header) + NONCE + 16 > MAX_SIZE:
            raise VaultError('vault_size')
        nonce = secrets.token_bytes(NONCE)
        encrypted = self._cipher.encrypt(nonce, raw, self.header)
        parent = self.path.parent.lstat() if self.stamp is None else None
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix='.pwb-sealed-', delete=False) as handle:
                created = os.fstat(handle.fileno())
                tmp = Path(handle.name)
                handle.write(self.header + nonce)
                handle.write(encrypted)
                handle.flush()
                _durable_file(handle.fileno())
                stat = os.fstat(handle.fileno())
                written = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
            if _stamp(self.path) != self.stamp:
                raise VaultError('vault_changed')
            if self.stamp is None:
                # A concurrent creator must never be overwritten.
                _publish_new(tmp, self.path, stat, parent)
            else:
                os.replace(tmp, self.path)
            tmp = None
            _sync_directory(self.path.parent)
            current = _stamp(self.path)
            # Rename/link can change ctime. Only remember it after checking
            # that the destination still identifies the file we flushed.
            if current is None or current[:4] != written:
                raise VaultError('vault_changed')
            self.stamp = current
            self._changes = conn.total_changes
        finally:
            if tmp is not None:
                # Do not remove another writer's file after a path swap.
                try:
                    if os.path.samestat(tmp.lstat(), created):
                        tmp.unlink()
                except FileNotFoundError:
                    pass

    def close(self):
        self.lock()
        super().close()
        self._cipher = None
