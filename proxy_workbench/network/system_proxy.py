"""Preview a local proxy route without reading or changing system settings."""

from __future__ import annotations

import argparse
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
import hashlib
import ipaddress
import json
import operator
import os
from pathlib import Path
import re
import secrets
import stat
import time
from typing import Protocol

from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.held import patiently
from proxy_workbench.base.maintenance import exclusive_lock


_ARCHIVE, _ARCHIVED = 'system-proxy-released-', 5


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

    @staticmethod
    def remains(fields, before, port):
        ours = [scheme for scheme in ('HTTP', 'HTTPS')
                if (fields.get(scheme + 'Proxy'), fields.get(scheme + 'Port')) == ('127.0.0.1', port)]
        return 'active' if any(fields.get(scheme + 'Enable') for scheme in ours) else 'saved' if ours else 'none'


class Windows:
    """Manual proxy fields of one selected user and connection.

    While Windows detects proxy settings automatically, the fields also have
    `AutoDetect`. Its value is the registry entry of that name, or None if there
    is none. A session's route never has the key: detection goes before a
    manual proxy, so it is off during a session.
    """
    name = 'windows'

    @staticmethod
    def target(port):
        address = f'127.0.0.1:{_port(port)}'
        return {'ProxyEnable': 1, 'ProxyServer': f'http={address};https={address}'}

    @staticmethod
    def same(one, other):
        """With detection on, Windows itself may add the entry that only repeats it."""
        def plain(fields):
            return dict(fields, AutoDetect=1) if fields.get('AutoDetect', 0) is None else fields

        return plain(one) == plain(other)

    @staticmethod
    def remains(fields, before, port):
        if re.search(rf'127\.0\.0\.1:{port}(?![0-9])', fields.get('ProxyServer', '')):
            return 'active' if fields.get('ProxyEnable') else 'saved'
        return 'saved' if 'AutoDetect' in before and 'AutoDetect' not in fields else 'none'

    @classmethod
    def validate(cls, fields):
        if type(fields) is not dict or fields.keys() - cls.target(1).keys() - {'AutoDetect'}:
            raise ProxyError('unsupported_settings')
        if type(fields.get('AutoDetect')) not in (int, type(None)) or fields.get('AutoDetect') not in (None, 0, 1):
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
            if host.startswith('[') and host.endswith(']') and '%' not in host:
                # Check the literal without normalizing the user's saved spelling.
                try:
                    ipaddress.IPv6Address(host[1:-1])
                except ValueError:
                    raise ProxyError('unsupported_settings') from None
            elif not _HOST.fullmatch(host):
                raise ProxyError('unsupported_settings')
            if not re.fullmatch('[0-9]{1,5}', port):
                raise ProxyError('unsupported_settings')
            _port(int(port))


@dataclass(frozen=True)
class Snapshot:
    """Only owned fields, with a stable service or user/connection identifier.

    A flag is a setting that the adapter can see but cannot give back.
    """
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


@dataclass(frozen=True)
class ReleasePlan:
    """Bind an approval to one journal and to what the system still has of its session."""
    remains: str            # 'none', 'saved' but not in use, 'active' or 'unknown'
    reason: str             # why the previous settings cannot be given back
    port: int | None        # None for a damaged journal
    journal_digest: bytes


def _remains_by_mode(fields, before, port):
    """For GNOME, which has one `mode` and a host and port for each protocol."""
    if any((fields.get(scheme + '.host'), fields.get(scheme + '.port')) == ('127.0.0.1', port)
           for scheme in ('http', 'https')):
        return 'saved' if fields.get('mode', 'none') == 'none' else 'active'
    ours = fields.get('use-same-proxy') is False and 'use-same-proxy' not in before
    return 'saved' if ours else 'none'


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

    def _read_views(self, record=None, *, verify=False):
        # Only restoration may accept an interrupted commit. Start, monitoring
        # and final verification always require matching native views.
        try:
            read_restore = getattr(self.operations, 'read_for_restore', None)
            saved = getattr(self.operations, 'read_saved_service', None)
            if record is not None and saved is not None:
                state, pending = saved(record['scope'], record['before'].copy(), record['port'], verify=verify)
            elif record is not None and not verify and read_restore is not None:
                state, pending = read_restore(record['before'].copy(), record['port'])
            else:
                state, pending = self.operations.read(), False
            if type(pending) is not bool or verify and pending:
                raise ValueError
        except RecoveryReadError:
            raise
        except Exception:
            raise ProxyError('read_failed') from None
        if (not isinstance(state, Snapshot) or type(state.scope) is not str or not state.scope
                or type(state.pac) is not bool
                or any(flag is not False for flag in (state.managed, state.auto_detect, state.authenticated))):
            raise ProxyError('unsupported_settings')
        if state.pac:
            # The owner can turn a configuration script off, and has to be told about it.
            raise ProxyError('pac_in_use')
        self.adapter.validate(state.fields)
        return replace(state, fields=state.fields.copy()), pending

    def _tell(self, news):
        """Let the system's own part know that the record of a session is there or gone. It may keep a way back at the next sign-in."""
        with suppress(Exception):           # That is a help on top. Without it the session works as before.
            getattr(self.operations, news, lambda: None)()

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

    def _same(self, fields, other):
        return getattr(self.adapter, 'same', operator.eq)(fields, other)

    def _record(self, state, port, *, watch=None):
        body = {'version': 1, 'platform': self.adapter.name, 'port': port, 'before': state.fields.copy(),
                'scope': hashlib.sha256(state.scope.encode('utf-8')).hexdigest()}
        if watch is not None:
            body.update(version=2, watch=watch)
        return body

    def _load(self):
        try:
            def _once():
                info = self.journal.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 8192
                        or os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
                    raise ValueError
                with self.journal.open('rb') as stream:
                    return stream.read(8193)
            raw = patiently(_once)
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
            if self.adapter.target(body['port']).items() <= body['before'].items():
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
        self._tell('record_kept')

    def _retire(self, record):
        if self._load() != record:
            raise ProxyError('invalid_recovery_journal')
        try:
            patiently(self.journal.unlink)
            _sync_directory(self.directory)
        except OSError:
            raise ProxyError('journal_cleanup_failed') from None
        self._tell('record_gone')

    def _plan(self, record, *, after_crash=False):
        # A dying owner can release its journal lock just before the OS
        # releases its native preferences lock. Retry only the initial read.
        attempts = 10 if after_crash else 1
        for attempt in range(attempts):
            try:
                state, pending = self._read_views(record)
                break
            except RecoveryReadError as exc:
                if self.adapter is MacOS and exc.reason == 'scope_changed':
                    raise ProxyError(exc.reason) from None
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
        if self._same(state.fields, record['before']):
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

    def _restore(self, record, *, after_crash=False, reviewed=None, early=False):
        """True when the original settings are back. With `early` untouched settings keep their record: whoever asks looks
        again, because a command of the killed program may still be on its way."""
        plan, state, pending = self._plan(record, after_crash=after_crash)
        if reviewed is not None and reviewed != plan:
            raise ProxyError('stale_review')
        if early and plan.action == 'retire':
            return False
        if plan.action != 'retire':
            try:
                restored = self._exchange(state, record['before'], restoring=True,
                                          pending_port=record['port'] if pending else None)
            except ProxyError:
                # The adapter may have committed before losing its reply.
                # Never repeat a write to resolve this uncertainty.
                restored = None
            state, _ = self._read_views(record, verify=True)
            if (self._record(state, record['port'])['scope'] != record['scope']
                    or not self._same(state.fields, record['before'])):
                if restored is None:
                    raise ProxyError('write_failed')
                if not restored:
                    raise ProxyError('settings_changed')
                raise ProxyError('restore_unverified')
        self._retire(record)
        return True

    def recover(self, *, confirmed=False, reviewed=None):
        if confirmed is not True:
            raise ProxyError('recovery_requires_consent')
        with self._guard():
            self._restore(self._load(), reviewed=reviewed)

    def _remains(self, record):
        """How much of the session the system still has. Anything unreadable is unknown."""
        try:
            before, port = record['before'].copy(), record['port']
            look = getattr(self.operations, 'remains', None)
            if look is not None:
                scope, found = look(before, port)
            else:
                state = self.operations.read()
                scope = state.scope
                found = getattr(self.adapter, 'remains', _remains_by_mode)(state.fields, before, port)
            ours = hashlib.sha256(scope.encode('utf-8')).hexdigest() == record['scope']
            return found if ours and found in ('none', 'saved', 'active') else 'unknown'
        except Exception:
            return 'unknown'

    def _release_plan(self):
        try:
            record = self._load()
        except ProxyError as exc:
            raw = b''
            with suppress(OSError):
                def _raw():
                    if stat.S_ISREG(self.journal.lstat().st_mode):
                        with self.journal.open('rb') as stream:
                            return stream.read(65536)
                    return b''
                raw = patiently(_raw)
            return ReleasePlan('unknown', str(exc), None, hashlib.sha256(raw).digest())
        try:
            self._plan(record)
        except ProxyError as exc:
            reason = exc.reason if isinstance(exc, RecoveryReadError) else str(exc)
        else:
            raise ProxyError('recovery_available')
        return ReleasePlan(self._remains(record), reason, record['port'], hashlib.sha256(_encode(record)).digest())

    def inspect_release(self):
        """Say what giving up the session would leave behind. Changes nothing."""
        with self._guard():
            if not self.journal.exists():
                raise ProxyError('stale_review')
            return self._release_plan()

    def release(self, *, confirmed=False, reviewed=None):
        """Give up a session that can no longer be restored, so that a new one may start.

        The current settings stay exactly as they are and the journal is archived.
        Without the owner's confirmation of the reviewed plan this works only when
        nothing of the session is left in the settings.
        """
        with self._guard():
            if not self.journal.exists():
                raise ProxyError('stale_review')
            plan = self._release_plan()
            if reviewed is not None and reviewed != plan:
                raise ProxyError('stale_review')
            if plan.remains != 'none' and (confirmed is not True or reviewed is None):
                raise ProxyError('release_requires_consent')
            self._archive()
            return plan

    def _archive(self):
        # The original settings may still be useful to the owner. Keep the last few records.
        stamp = time.strftime('%Y%m%d-%H%M%S', time.gmtime())
        try:
            patiently(lambda: os.replace(self.journal, self.directory / f'{_ARCHIVE}{stamp}-{secrets.token_hex(3)}.json'))
            _sync_directory(self.directory)
        except OSError:
            raise ProxyError('journal_cleanup_failed') from None
        self._tell('record_gone')
        with suppress(OSError):
            for old in sorted(self.directory.glob(_ARCHIVE + '*.json'))[:-_ARCHIVED]:
                old.unlink()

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
            if target.items() <= state.fields.items():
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
                verified, read_misses = False, 0
                while True:
                    if _ready(probe, port, allow_public) != identity:
                        raise ProxyError('gateway_changed')
                    # The probe can block. Verify the route after it completes.
                    try:
                        current = self._read()
                        read_misses = 0
                    except ProxyError as exc:
                        if not verified or str(exc) != 'read_failed' or read_misses >= 2:
                            raise
                        read_misses += 1
                    else:
                        if current.scope != state.scope or current.fields != target:
                            raise ProxyError('settings_changed')
                        verified = True
                    if stop.is_set():
                        return
                    if check_watch is not None:
                        check_watch()
                    if verified and on_active is not None:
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
