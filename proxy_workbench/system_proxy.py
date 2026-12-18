"""Preview a local proxy route without reading or changing system settings."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time
from typing import Protocol

from .file_vault import _durable_file, _sync_directory
from .maintenance import exclusive_lock


class ProxyError(Exception):
    """Fixed codes only. Do not expose configuration data or backend errors."""


class RecoveryReadError(ProxyError):
    """A read failed after entering the native session. Never restart this check."""

    def __init__(self, cause):
        # Keep the adapter's read_failed contract. Only pass known reasons
        # to the desktop, never native exceptions or configuration values.
        super().__init__('read_failed')
        code = str(cause) if isinstance(cause, ProxyError) else ''
        self.reason = code if code in ('settings_changed', 'scope_changed', 'unsupported_settings') else 'read_failed'


def _port(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ProxyError('invalid_port')
    return value


# Deliberately narrow reversible subset. Reject userinfo, PAC URLs and
# unsupported per-protocol formats instead of persisting an opaque string.
_HOST = re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}')


class MacOS:
    """HTTP and secure web proxy keys of one selected network service."""
    name = 'macos'

    @staticmethod
    def target(port):
        return {'HTTPEnable': 1, 'HTTPProxy': '127.0.0.1', 'HTTPPort': _port(port),
                'HTTPSEnable': 1, 'HTTPSProxy': '127.0.0.1', 'HTTPSPort': port}

    @classmethod
    def validate(cls, fields):
        if type(fields) is not dict or fields.keys() - cls.target(1).keys():
            raise ProxyError('unsupported_settings')
        for key, value in fields.items():
            if key.endswith('Enable'):
                if type(value) is not int or value not in (0, 1):
                    raise ProxyError('unsupported_settings')
            elif key.endswith('Proxy'):
                if type(value) is not str or not _HOST.fullmatch(value):
                    raise ProxyError('unsupported_settings')
            else:
                _port(value)
        for scheme in ('HTTP', 'HTTPS'):
            if fields.get(scheme + 'Enable') and not {scheme + 'Proxy', scheme + 'Port'} <= fields.keys():
                raise ProxyError('unsupported_settings')


class Windows:
    """Manual proxy fields of one selected user and connection."""
    name = 'windows'

    @staticmethod
    def target(port):
        address = f'127.0.0.1:{_port(port)}'
        return {'ProxyEnable': 1, 'ProxyServer': f'http={address};https={address}'}

    @classmethod
    def validate(cls, fields):
        if type(fields) is not dict or fields.keys() - cls.target(1).keys():
            raise ProxyError('unsupported_settings')
        enabled = fields.get('ProxyEnable', 0)
        value = fields.get('ProxyServer', '')
        if type(enabled) is not int or enabled not in (0, 1) or type(value) is not str or len(value) > 1024:
            raise ProxyError('unsupported_settings')
        if not value and not enabled:
            return
        seen = set()
        for item in value.split(';'):
            scheme, _, address = item.rpartition('=')
            if '=' in value or ';' in value:
                if scheme not in ('http', 'https') or scheme in seen:
                    raise ProxyError('unsupported_settings')
                seen.add(scheme)
            host, _, port = address.rpartition(':')
            if not _HOST.fullmatch(host) or not re.fullmatch('[0-9]{1,5}', port):
                raise ProxyError('unsupported_settings')
            _port(int(port))


@dataclass(frozen=True)
class Snapshot:
    """Only owned fields, with a stable service or user/connection identifier."""
    scope: str
    fields: dict
    managed: bool
    pac: bool
    auto_detect: bool
    authenticated: bool


@dataclass(frozen=True)
class RecoveryPlan:
    """Bind an approval to one journal and one stored/effective route pair."""
    action: str
    port: int
    journal_digest: bytes


def pending_peer(stored, before, target):
    """The only possible other side of a commit interrupted before publication."""
    if stored == target:
        return before
    if stored == before:
        return target
    raise ProxyError('settings_changed')


class Operations(Protocol):
    def read(self) -> Snapshot: ...

    def compare_exchange(self, expected: Snapshot, replacement: dict) -> bool:
        """Verify scope, flags and fields and publish owned keys as one group.

        Preserve exclusions and unrelated settings. False guarantees no write.
        GNOME's batch commit cannot lock out external editors between
        comparison and publication. Recheck immediately before the commit
        and verify its result. Never fall back to per-key writes.
        """
        ...


@dataclass(frozen=True)
class Gateway:
    """Observation from a trusted local owner of the actual gateway instance."""
    instance: str
    host: str
    port: int
    available: int
    personal: bool
    requires_password: bool


def _ready(probe, port, allow_public):
    try:
        state = probe(port)
    except Exception:
        raise ProxyError('gateway_unavailable') from None
    if (not isinstance(state, Gateway) or state.host != '127.0.0.1' or _port(state.port) != port
            or not isinstance(state.instance, str) or not state.instance or state.requires_password is not False
            or type(state.personal) is not bool or type(state.available) is not int or state.available <= 0):
        raise ProxyError('gateway_unavailable')
    if not state.personal and allow_public is not True:
        raise ProxyError('public_pool_requires_separate_consent')
    return state.instance, state.personal


def _encode(body):
    payload = json.dumps(body, sort_keys=True, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(payload).hexdigest().encode('ascii') + b'\n' + payload


class Switch:
    """Blocking session and explicit recovery for injected operations only."""

    def __init__(self, directory, adapter, operations: Operations):
        self.directory = Path(directory)
        self.journal = self.directory / 'system-proxy-recovery.json'
        self.lock = self.directory / 'system-proxy.lock'
        self.adapter = adapter
        self.operations = operations

    def _guard(self):
        if self.directory.is_symlink() or self.lock.is_symlink() or self.journal.is_symlink():
            raise ProxyError('unsafe_storage')
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.directory.stat()
        if os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o022):
            raise ProxyError('unsafe_storage')
        return exclusive_lock(self.lock)

    def _read(self):
        state, _ = self._read_views()
        return state

    def _read_views(self, record=None):
        # Only restoration may accept an interrupted commit. Start, monitoring
        # and final verification always require matching native views.
        try:
            read_restore = getattr(self.operations, 'read_for_restore', None)
            if record is not None and read_restore is not None:
                state, pending = read_restore(record['before'].copy(), record['port'])
                if type(pending) is not bool:
                    raise ValueError
            else:
                state, pending = self.operations.read(), False
        except RecoveryReadError:
            raise
        except Exception:
            raise ProxyError('read_failed') from None
        if (not isinstance(state, Snapshot) or type(state.scope) is not str or not state.scope
                or any(flag is not False for flag in
                       (state.managed, state.pac, state.auto_detect, state.authenticated))):
            raise ProxyError('unsupported_settings')
        self.adapter.validate(state.fields)
        return replace(state, fields=state.fields.copy()), pending

    def _exchange(self, expected, replacement, *, restoring=False, pending_port=None):
        try:
            options = {} if pending_port is None else {'pending_port': pending_port}
            exchange = self.operations.compare_exchange
            if restoring:
                exchange = getattr(self.operations, 'restore_exchange', exchange)
            result = exchange(expected, replacement.copy(), **options)
        except Exception:
            raise ProxyError('write_failed') from None
        if type(result) is not bool:
            raise ProxyError('write_failed')
        return result

    def _record(self, state, port, *, watch=None):
        body = {'version': 1, 'platform': self.adapter.name, 'port': port, 'before': state.fields.copy(),
                'scope': hashlib.sha256(state.scope.encode('utf-8')).hexdigest()}
        if watch is not None:
            body.update(version=2, watch=watch)
        return body

    def _load(self):
        try:
            info = self.journal.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 8192
                    or os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
                raise ValueError
            with self.journal.open('rb') as stream:
                raw = stream.read(8193)
            body = json.loads(raw.partition(b'\n')[2])
            keys = {'version', 'platform', 'port', 'before', 'scope'}
            if type(body) is not dict or type(body.get('version')) is not int:
                raise ValueError
            if body['version'] == 2:
                keys.add('watch')
                if type(body.get('watch')) is not str or not re.fullmatch('[0-9a-f]{64}', body['watch']):
                    raise ValueError
            if (set(body) != keys or body['version'] not in (1, 2)
                    or body['platform'] != self.adapter.name or type(body['scope']) is not str
                    or not re.fullmatch('[0-9a-f]{64}', body['scope']) or _encode(body) != raw):
                raise ValueError
            self.adapter.validate(body['before'])
            if self.adapter.target(body['port']) == body['before']:
                raise ValueError
            return body
        except (OSError, ValueError, RecursionError, ProxyError):
            raise ProxyError('invalid_recovery_journal') from None

    def _save(self, record):
        try:
            fd = os.open(self.journal, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(_encode(record))
                stream.flush()
                _durable_file(stream.fileno())
            _sync_directory(self.directory)
        except OSError:
            raise ProxyError('journal_write_failed') from None
        if self._load() != record:
            raise ProxyError('invalid_recovery_journal')

    def _retire(self, record):
        if self._load() != record:
            raise ProxyError('invalid_recovery_journal')
        try:
            self.journal.unlink()
            _sync_directory(self.directory)
        except OSError:
            raise ProxyError('journal_cleanup_failed') from None

    def _plan(self, record, *, after_crash=False):
        # A dying owner can release its journal lock just before the OS
        # releases its native preferences lock. Retry only the initial read.
        attempts = 10 if after_crash else 1
        for attempt in range(attempts):
            try:
                state, pending = self._read_views(record)
                break
            except RecoveryReadError:
                # Another attempt could erase evidence of a conflicting edit.
                raise
            except ProxyError as exc:
                if str(exc) != 'read_failed' or attempt + 1 == attempts:
                    raise
                time.sleep(0.1)
        if self._load() != record:
            raise ProxyError('invalid_recovery_journal')
        if self._record(state, record['port'])['scope'] != record['scope']:
            raise ProxyError('scope_changed')
        if state.fields == record['before']:
            action = 'refresh' if pending else 'retire'
        else:
            pending_peer(state.fields, record['before'], self.adapter.target(record['port']))
            action = 'revert_saved' if pending else 'restore'
        return RecoveryPlan(action, record['port'], hashlib.sha256(_encode(record)).digest()), state, pending

    def inspect_recovery(self):
        """Read under the session lock. Never consume the journal or publish settings."""
        with self._guard():
            plan, _, _ = self._plan(self._load())
            return plan

    def _restore(self, record, *, after_crash=False, reviewed=None):
        plan, state, pending = self._plan(record, after_crash=after_crash)
        if reviewed is not None and reviewed != plan:
            raise ProxyError('stale_review')
        if plan.action != 'retire':
            try:
                restored = self._exchange(state, record['before'], restoring=True,
                                          pending_port=record['port'] if pending else None)
            except ProxyError:
                # The adapter may have committed before losing its reply.
                # Never repeat a write to resolve this uncertainty.
                restored = None
            if self._record(self._read(), record['port'], watch=record.get('watch')) != record:
                if restored is None:
                    raise ProxyError('write_failed')
                if not restored:
                    raise ProxyError('settings_changed')
                raise ProxyError('restore_unverified')
        self._retire(record)

    def recover(self, *, confirmed=False, reviewed=None):
        if confirmed is not True:
            raise ProxyError('recovery_requires_consent')
        with self._guard():
            self._restore(self._load(), reviewed=reviewed)

    def run(self, port, *, probe, stop, confirmed=False, allow_public=False, on_active=None, watch=None):
        """Notify once after read-back and gateway verification, then block until stopped.

        The zero-argument callback runs under the session lock. A failed
        notification ends the session and still runs normal restoration.
        """
        if confirmed is not True:
            raise ProxyError('switch_requires_consent')
        if getattr(self.operations, 'personal_only', False) is True and allow_public:
            raise ProxyError('gateway_unavailable')
        if on_active is not None and not callable(on_active):
            raise ProxyError('activation_callback_failed')
        target = self.adapter.target(port)
        with self._guard(), ExitStack() as session:
            if self.journal.exists():
                raise ProxyError('recovery_pending')
            identity = _ready(probe, port, allow_public)
            state = self._read()
            if state.fields == target:
                raise ProxyError('route_already_present')
            proof = secrets.token_bytes(32) if watch is not None else None
            record = self._record(state, port, watch=hashlib.sha256(proof).hexdigest() if proof else None)
            self._save(record)
            changed = False
            try:
                if stop.is_set():
                    return
                # Arm before the first write. Keep the child alive until the
                # normal guarded restore has finished, including read-back.
                check_watch = session.enter_context(watch(record, proof)) if watch is not None else None
                if _ready(probe, port, allow_public) != identity:
                    raise ProxyError('gateway_changed')
                if stop.is_set():
                    return
                if self._load() != record:
                    raise ProxyError('invalid_recovery_journal')
                if check_watch is not None:
                    check_watch()
                # A missing reply may mean the write already committed.
                changed = None
                changed = self._exchange(state, target)
                if not changed:
                    raise ProxyError('settings_changed')
                while True:
                    if _ready(probe, port, allow_public) != identity:
                        raise ProxyError('gateway_changed')
                    # The probe can block. Verify the route after it completes.
                    current = self._read()
                    if current.scope != state.scope or current.fields != target:
                        raise ProxyError('settings_changed')
                    if stop.is_set():
                        return
                    if check_watch is not None:
                        check_watch()
                    if on_active is not None:
                        if self._load() != record:
                            raise ProxyError('invalid_recovery_journal')
                        try:
                            on_active()
                        except Exception:
                            raise ProxyError('activation_callback_failed') from None
                        on_active = None
                    if stop.wait(1):
                        return
            finally:
                if changed is False:
                    self._retire(record)
                else:
                    self._restore(record)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--dry-run', required=True, action='store_true')
    parser.add_argument('--platform', required=True, choices=('macos', 'windows', 'gnome', 'linux'))
    parser.add_argument('--port', required=True, type=int)
    args = parser.parse_args(argv)
    if args.platform in ('gnome', 'linux'):
        from .system_proxy_gnome import DesktopGNOME as adapter
    else:
        adapter = MacOS if args.platform == 'macos' else Windows
    try:
        target = adapter.target(_port(args.port))
    except ProxyError:
        parser.error('Choose a port from 1 to 65535.')
    print('Preview only. No settings read or changed. Gateway availability was not checked.')
    print(json.dumps(target, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
