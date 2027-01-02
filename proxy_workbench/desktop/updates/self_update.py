"""The application keeps itself up to date.

Shortly after a start and then once a day it asks GitHub for the newest release, fetches the file for this
system in the background and checks it. The exchange waits for the end of the application or for one press.
A connection that was on returns by itself, because the service of the connection remembers it.

Where another tool owns the program, such as pip or Docker, there is only the news with the command to type.
"""
from __future__ import annotations

from contextlib import ExitStack, suppress
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

from .. import host as desktop
from . import self_install as install, self_release as release, version_notice
from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.base.held import patiently
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.maintenance import DataBusy, exclusive_lock
from proxy_workbench.delivery import rollout, spare_note
from .self_release import Problem

STATE = 'self-update.json'
FOLDER = 'self-update'
LOCK = 'install.lock'
SWITCH = 'PROXY_WORKBENCH_UPDATES'
FIRST, HOUR, DAY = 20, 3600, version_notice.DAY
COMES_UP = 90                           # seconds for the new version to say on its own address that it is there
LINGER = 20                             # seconds for the old program to end after the new one has said its word
STARTS = 2                              # how often it may start in vain before the old one returns
SOON = frozenset(('offline', 'not_ready', 'cut'))       # a download with one of these goes on in an hour
PASSING = frozenset(('in_use', 'no_space', 'backup_failed', 'not_writable'))
_BASE_FIELDS = dict(auto=(bool, type(None)), checked_at=(int, type(None)), version=str, notes=str, code=str,
                    ready=(dict, type(None)), failed=(dict, type(None)), installed=(dict, type(None)))
_FIELDS = dict(_BASE_FIELDS, keep_connection=bool)
_EMPTY = dict(auto=None, checked_at=None, version='', notes='', code='', ready=None, failed=None, installed=None,
              keep_connection=False)


def _load(path, *, fallback=None):
    def _read():
        if path.is_symlink() or path.stat().st_size > 128 * 1024:
            return None
        return path.read_text(encoding='utf-8')
    try:
        raw = patiently(_read)
        if raw is None:
            return dict(_EMPTY)
        state = json.loads(raw)
    except PermissionError:
        return dict(_EMPTY if fallback is None else fallback)
    except (OSError, ValueError, RecursionError):
        return dict(_EMPTY)
    if not isinstance(state, dict):
        return dict(_EMPTY)
    if state.keys() == _BASE_FIELDS.keys():
        state = dict(state, keep_connection=False)
    if (state.keys() != _FIELDS.keys()
            or not all(isinstance(state[key], kind) for key, kind in _FIELDS.items())
            or type(state['keep_connection']) is not bool
            or state['version'] and not release.VERSION.fullmatch(state['version'])):
        # A damaged cache must not restart checks the owner switched off.
        return dict(_EMPTY, auto=False) if isinstance(state, dict) and state.get('auto') is False else dict(_EMPTY)
    for name, keys in (('ready', ('version', 'file', 'digest')), ('failed', ('version', 'code')),
                       ('installed', ('version', 'before', 'backup'))):
        row = state[name]
        if row is not None and (not all(isinstance(row.get(key), str) for key in keys)
                                or not release.VERSION.fullmatch(row['version'])
                                or name == 'ready' and type(row.get('rollout', False)) is not bool
                                or name != 'ready' and type(row.get('at', 0)) not in (int, float)):
            state[name] = None
    return state


def _newer(left, right):
    return desktop.compare_versions(left, right) > 0


class SelfUpdate:
    """One application, one thread that asks, one install at the very end of the process."""

    def __init__(self, data, cache, *, place=None, source=None, clock=time.time, current=PRODUCT_VERSION,
                 port=lambda: None, leave=lambda: False, start=None):
        data, cache = Path(data), Path(cache)
        if os.name == 'posix':          # A home or a folder for temporary files that was moved to another disk, behind a link.
            data, cache = data.resolve(), cache.resolve()
        self.data, self.folder = data, cache / FOLDER
        self.place = install.detect() if place is None else place
        self.source = release.Release() if source is None else source
        self.current, self.clock, self.port, self.leave = current, clock, port, leave
        if isinstance(self.source, release.Release):
            self.source.data, self.source.current, self.source.port = self.data, self.current, self.port
        self.start_program = start or start_program
        self._path = self.data / STATE
        self._state = _load(self._path)
        self._wake = threading.Condition(threading.RLock())
        self._worker, self._busy, self._asked, self._closed = None, '', '', False
        self._share, self._now, self._lock, self.held = 0.0, False, None, False
        self._handover_lease = None
        from proxy_workbench.delivery import handover as delivery_handover
        delivery_handover.enable_for_data(self.data, self._state['keep_connection'])
        self._tidy()

    # What is known

    def _tidy(self):
        state = self._state
        if state['version'] and not _newer(state['version'], self.current):
            state.update(version='', notes='', code='')
        if state['ready'] and not _newer(state['ready']['version'], self.current):
            state['ready'] = None
        if state['failed'] and not _newer(state['failed']['version'], self.current):
            state['failed'] = None

    def _save(self, **changes):
        """Returns whether it is on the disk. On a full one the state lives as long as the process."""
        with self._wake:
            self._state.update(changes)
            try:
                desktop._write_json(self._path, self._state)
                if os.name == 'posix':
                    os.chmod(self._path, 0o600)
            except OSError:
                return False
            return True

    @property
    def auto(self):
        """The switch. On from the beginning, except for the sources and for a person who had said no before."""
        if os.environ.get(SWITCH, '').strip().lower() in ('0', 'off', 'no', 'false'):
            return False
        chosen = self._state['auto']
        if chosen is None:
            path = self.data / version_notice.STATE_NAME
            old = version_notice._load(path)
            # The old question was off until somebody switched it on. So only a switch that was turned off again is
            # a no, and that also cleared the date of the last check. One check by hand is none.
            chosen = old['enabled'] or self.place.kind != 'source' and not (path.is_file() and old['checked_at'] is None)
        return chosen

    def take_over(self):
        """The person had the old daily question on. From now on there is one switch."""
        if self._state['auto'] is None:
            self._save(auto=True)

    @property
    def keep_connection(self):
        """Whether seamless VPN core handover during update is opted in. Off by default."""
        return bool(self._state.get('keep_connection', False))

    def attach_handover(self, lease):
        """Attach a prepared HandoverLease to transfer during finish()."""
        self._handover_lease = lease

    def status(self):
        """For the page and the menu. Nothing is asked here."""
        from proxy_workbench.delivery import fallback_sources, handover as delivery_handover
        support = delivery_handover.support_status()
        fb = fallback_sources.load_settings(self.data)
        fb_snap = fallback_sources.diagnostic_snapshot(self.data).get('updates') or {}
        with self._wake:
            state, ready, failed = self._state, self._state['ready'], self._state['failed']
            version = ready['version'] if ready else state['version']
            if rollout.stopped(self.data, version):
                version, ready = '', None
            if self._busy:
                phase = self._busy
            elif ready:
                phase = 'by_hand' if ready.get('by_hand') else 'ready'
            elif version:
                phase = 'available'
            else:
                phase = 'current' if state['checked_at'] is not None and not state['code'] else 'unchecked'
            updated = state['installed']
            return dict(
                kind=self.place.kind, can_install=self.place.target is not None, auto=self.auto, phase=phase,
                current=self.current, version=version, notes=state['notes'] if version else '',
                url=f'{PROJECT_URL}/releases/tag/v{version}' if version else '',
                command=self.place.command(version) if version else '', checked_at=state['checked_at'],
                progress=round(self._share * 100) if phase == 'downloading' else None,
                code=(failed or {}).get('code') or state['code'], failed=(failed or {}).get('version', ''), file=ready['file'] if ready else '',
                updated=updated['before'] if updated and updated.get('confirmed') and updated['version'] == self.current
                and self.clock() - updated.get('at', 0) < DAY else '',
                keep_connection=self.keep_connection,
                handover_supported=support['supported'],
                handover_code=support['code'],
                handover_reason=support['reason'],
                fallback_enabled=fb['enabled'],
                custom_mirror=fb['custom_mirror'],
                spare_configured=spare_note.configured(),
                source=fb_snap.get('source', ''),
                source_verified=fb_snap.get('verified', ''))

    def available(self):
        """The version for the menu near the clock, and whether one click there is enough."""
        status = self.status()
        return status['version'], status['phase'] == 'ready'

    # Asking and fetching

    def run(self):
        with self._wake:
            if self._worker is None and not self._closed:
                self._worker = threading.Thread(target=self._loop, name='self-update', daemon=True)
                self._worker.start()

    def _due(self, fresh):
        """A start asks when the last question is more than an hour old, a running application once a day."""
        checked = self._state['checked_at']
        if not self.auto or checked is None:
            return self.auto
        age = self.clock() - checked
        if age < 0:                     # The clock went backwards. That brings no additional questions.
            self._save(checked_at=int(self.clock()))
            return False
        return age >= (HOUR if fresh or self._state['code'] in SOON else DAY)

    def _loop(self):
        first, fresh = time.monotonic() + FIRST, True
        while True:
            with self._wake:
                while not (self._closed or self._asked or time.monotonic() >= first and self._due(fresh)):
                    fresh = fresh and time.monotonic() < first
                    self._wake.wait(max(.05, min(60, first - time.monotonic() if fresh else 60)))
                if self._closed:
                    return
                asked, self._asked, fresh = self._asked, '', False
            self.look(fetch=asked == 'install' or not asked)
            if asked == 'install' and self._usable(self._state['ready']):
                self._finish_or_open()

    def _still(self):
        if self._closed:
            raise Problem('stopped')

    def _step(self, name, share=0.0):
        with self._wake:
            self._busy, self._share = name, share

    def _progress(self, share):
        self._share = share

    def _sync_fallback(self):
        from proxy_workbench.delivery import fallback_sources
        if isinstance(self.source, release.Release):
            self.source._fallback_origins = fallback_sources.update_fallback_origins(self.data)

    def _record_source(self, version):
        from proxy_workbench.delivery import fallback_sources
        kind = getattr(self.source, 'last_source', ('', ''))[0]
        verified = getattr(self.source, 'last_verified', '')
        if kind:
            fallback_sources.record_update_source(self.data, kind, verified=verified, version=version or self.current)

    def look(self, *, fetch=True):
        """Ask for the newest version, and fetch it when it is wanted. The outcome is in `status`."""
        self._step('looking')
        try:
            self._still()
            self._sync_fallback()
            port = self.port()
            proxy = f'http://127.0.0.1:{port}' if port else None
            version, notes = self.source.latest(proxy)
            self._still()
            self._record_source(version)
            ready = self._state['ready']
            known = ready['version'] if ready else self._state['version']
            if (known and _newer(known, version) and not rollout.stopped(self.data, known)
                    and getattr(self.source, 'last_source', ('',))[0] not in ('', 'github')):
                version, notes = known, self._state['notes']    # A spare place can be behind. Only GitHub takes back.
            if ready and ready['version'] != version:
                ready = None            # It was replaced or taken back.
            newer = _newer(version, self.current)
            self._save(checked_at=int(self.clock()), code='', version=version if newer else '',
                       notes=notes if newer else '', ready=ready if newer else None)
            if not newer:
                self._clear()
            elif fetch and self.place.target is not None and not self._usable(ready):
                self._fetch(version, proxy)
        except Problem as exc:
            if exc.code != 'stopped':
                self._save(checked_at=int(self.clock()), code=exc.code)
        except Exception:               # The rest of the application goes on, whatever happened here.
            self._save(checked_at=int(self.clock()), code='offline')
        finally:
            self._step('')

    def bring(self, version):
        """The new version out of a file without internet. `open_kit` has saved it and the signature that vouches for it."""
        from proxy_workbench.unblock.nodes.model import UnblockError
        from proxy_workbench.unblock.sharing import open_kit
        with self._wake:
            if self.place.target is None or self._closed or self._busy or not _newer(version, self.current):
                raise ValueError('nothing to install')
            self._busy = 'looking'
        name, received = self.place.file(version), self.data / 'unblock' / 'received'
        try:
            digest = open_kit.sealed(received, version).get(name)
            if digest is None or rollout.stopped(self.data, version):
                raise Problem('not_ready')
            self._clear()
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            file = self.folder / name
            temp = self.folder / (name + '.bring-' + secrets.token_hex(6))
            try:
                src_flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
                with os.fdopen(os.open(received / name, src_flags), 'rb') as source:
                    sinfo = os.fstat(source.fileno())
                    if not paths.regular_file(sinfo) or sinfo.st_nlink != 1 or sinfo.st_size > release.MAX_FILE:
                        raise Problem('wrong_checksum')
                    tflags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
                    actual = hashlib.sha256()
                    with os.fdopen(os.open(temp, tflags, 0o600), 'wb') as output:
                        while block := source.read(desktop.READ_CHUNK):
                            actual.update(block)
                            output.write(block)
                        output.flush()
                        os.fsync(output.fileno())
                if actual.hexdigest() != digest:
                    raise Problem('wrong_checksum')
                os.replace(temp, file)
            except (Problem, OSError):          # Half of a copy would only fill the disk.
                with suppress(OSError):
                    temp.unlink(missing_ok=True)
                with suppress(OSError):
                    file.unlink(missing_ok=True)
                raise
            self._for_all(version)
            self._save(version=version, notes='', code='')
            self._keep(version, name, digest, file)
        except (UnblockError, Problem, OSError) as exc:
            # The page has offered only what fits, so something has changed on the disk meanwhile.
            self._save(code=exc.code if isinstance(exc, Problem) else
                       'no_space' if isinstance(exc, OSError) and release._full(exc) else 'wrong_checksum')
            raise ValueError('nothing to install') from None
        finally:
            self._step('')

    def _for_all(self, version):
        """The signature of the project says that this version is out for everybody. See `rollout`, which keeps another word."""

    def _usable(self, ready):
        return bool(ready) and (self.folder / ready['file']).is_file()

    def _fetch(self, version, proxy):
        names = self.place.files(version)
        self._step('downloading')
        # `.spare` has the pieces of a spare place.
        self._clear(keep=[name + part for name in names for part in ('', '.part', '.spare')])
        digests = self.source.digests(version, proxy)
        names = [name for name in names if name in digests]
        if not names:
            raise Problem('not_ready')
        for name in names:
            digest = digests[name]
            try:
                self.source.signed(version, name, digest, proxy)
                break
            except Problem as exc:          # A signed catalog may name only the other file that fits.
                if exc.code != 'not_signed' or name == names[-1]:
                    raise
        file = self.source.fetch(version, name, digest, self.folder, proxy=proxy, active=self._still,
                                 progress=self._progress)
        self._record_source(version)
        self._keep(version, name, digest, file)

    def _keep(self, version, name, digest, file):
        """A checked file in the folder of the updates is ready for the press, or for the next end of the program."""
        by_hand = not os.access(self.place.target.parent, os.W_OK | os.X_OK)
        if self.place.kind == 'macos-app':
            install.quarantine(file)
            by_hand = not install.mac_ready(file, self.place, version)
        self._still()
        if rollout.stopped(self.data, version):
            file.unlink(missing_ok=True)
            raise Problem('not_ready')
        failed = self._state['failed']
        self._save(ready=dict(version=version, file=name, digest=digest, by_hand=by_hand),
                   failed=failed if failed and failed['version'] == version else None)

    def _clear(self, keep=()):
        with suppress(OSError, ValueError):
            folder = local_files.local_path(self.folder / LOCK).parent
            with local_files._directory(folder) as fd, os.scandir(folder if fd is None else fd) as entries:
                for item in entries:
                    if item.name not in (*keep, LOCK) and paths.regular_file(item.stat(follow_symlinks=False)):
                        os.unlink(item.path, dir_fd=fd)

    # The page and the menu

    def action(self, payload):
        """One request of the page. Raises ValueError when it is not one of these."""
        name = payload.get('action')
        if set(payload) == {'action', 'enabled'} and name == 'self-configure' and type(payload['enabled']) is bool:
            self._save(auto=payload['enabled'])
            with self._wake:
                self._wake.notify_all()
        elif set(payload) == {'action', 'enabled'} and name == 'self-keep-connection' and type(payload['enabled']) is bool:
            self._save(keep_connection=payload['enabled'])
            from proxy_workbench.delivery import handover as delivery_handover
            delivery_handover.enable_for_data(self.data, payload['enabled'])
            with self._wake:
                self._wake.notify_all()
        elif payload == {'action': 'self-check'}:
            self._ask('check')
        elif payload == {'action': 'self-install'}:
            self.install()
        elif set(payload) == {'action', 'version'} and name == 'self-kit' and release.VERSION.fullmatch(str(payload['version'])):
            self.bring(payload['version'])
        elif (name == 'self-fallback' and set(payload) <= {'action', 'enabled', 'mirror'}
              and type(payload.get('enabled')) is bool
              and ('mirror' not in payload or type(payload['mirror']) is str)):
            from proxy_workbench.delivery import fallback_sources
            fallback_sources.save_settings(self.data, enabled=payload['enabled'],
                                           custom_mirror=payload.get('mirror', ''))
            self._sync_fallback()
            with self._wake:
                self._wake.notify_all()
        else:
            raise ValueError('invalid update action')

    def _ask(self, what):
        with self._wake:
            if not self._closed and not self._busy:
                self._asked = what
                self._busy = 'looking'
                self._wake.notify_all()
        self.run()

    def install(self):
        """The one press. What is still missing is fetched first."""
        with self._wake:
            if self.place.target is None or self._closed or self._busy:
                raise ValueError('nothing to install')
            if self._state['ready'] and rollout.stopped(self.data, self._state['ready']['version']):
                return
            if not self._usable(self._state['ready']):
                self._ask('install')
                return
        self._finish_or_open()

    def _finish_or_open(self):
        ready = self._state['ready']
        if not ready or rollout.stopped(self.data, ready['version']):
            return
        if ready.get('by_hand'):
            file = self.folder / ready['file']
            try:
                info = local_files.local_path(file).lstat()
                if not paths.regular_file(info) or info.st_nlink != 1 or info.st_size > release.MAX_FILE:
                    raise Problem('wrong_checksum')
                rflags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
                with os.fdopen(os.open(file, rflags), 'rb') as stream:
                    opened = os.fstat(stream.fileno())
                    if not os.path.samestat(info, opened) or hashlib.file_digest(stream, 'sha256').hexdigest() != ready['digest']:
                        raise Problem('wrong_checksum')
            except (Problem, OSError, ValueError):
                with suppress(OSError):
                    file.unlink(missing_ok=True)
                self._save(ready=None, code='wrong_checksum')
                return
            open_file(file)
            return
        self._step('installing')
        self._now = True
        if not self.leave():
            self._now = False
            self._step('')

    def close(self):
        with self._wake:
            self._closed = True
            keep_flag = self._handover_lease is not None
            self._wake.notify_all()
        if not keep_flag:
            from proxy_workbench.delivery import handover as delivery_handover
            delivery_handover.enable_for_data(self.data, False)

    # The end of the process, after the ports and the data folder are free

    def wanted(self):
        """Whether this end of the application installs something."""
        ready, failed = self._state['ready'], self._state['failed']
        if (not self._usable(ready) or ready.get('by_hand') or self.place.target is None
                or rollout.stopped(self.data, ready['version'])):
            return False
        if self._now or not self.auto:
            return self._now
        # A version that failed once is not tried in silence again, unless the reason was the computer of that day.
        return not failed or failed['version'] != ready['version'] or (
            failed['code'] in PASSING and self.clock() - failed.get('at', 0) > DAY)

    def hold(self):
        """From here on another start waits. Taken before the data folder is free, so that none slips between."""
        if not self.held and self.wanted():
            with suppress(DataBusy, OSError), ExitStack() as stack:
                stack.enter_context(exclusive_lock(self.folder / LOCK))
                self._lock, self.held = stack.pop_all(), True
        return self.held

    def finish(self, arguments=(), environment=None):
        """Install, and start the program again after a press. Whatever goes wrong, the old version stays."""
        _nothing_left_to_import(self.data)
        exchange = install.Exchange(self.place, self._state['ready']['version'])
        installed = self._install(exchange)
        self._lock.close()              # The program that starts now must not wait for this one.
        if self._handover_lease is not None:
            return self._finish_with_handover(exchange, installed, arguments, environment)
        if self._now:
            if not installed:
                self.start_program(self.place, arguments, environment)
            elif not self._came_up(child := self.start_program(self.place, arguments, dict(
                    os.environ if environment is None else environment, **{install.QUIET: '1'}))):
                install.end(child, self.place)
                self._give_back(exchange)
                self.start_program(self.place, arguments, environment)
        return 0

    def _finish_with_handover(self, exchange, installed, arguments, environment):
        from . import handover as update_handover
        lease, self._handover_lease = self._handover_lease, None
        # The new version takes the connection while it starts, so it has as long for that as for the start itself.
        coordinator = update_handover.HandoverCoordinator(self.data, lease, timeout=COMES_UP)
        try:
            if not self._now:
                return 0
            if not installed:
                coordinator.publish('rollback')
                coordinator.start_waiting()
                self.start_program(self.place, arguments, environment)
                coordinator.wait_accepted(COMES_UP)
                return 0
            row = self._state['installed']
            coordinator.publish(row['token'])
            coordinator.start_waiting()
            child = self.start_program(self.place, arguments, dict(
                os.environ if environment is None else environment, **{install.QUIET: '1'}))
            came_up = self._came_up(child, abort=lambda: coordinator.rejected)
            if came_up and coordinator.wait_accepted(min(5.0, COMES_UP)):
                return 0
            install.end(child, self.place)
            self._give_back(exchange)
            coordinator.reset_for_rollback()
            self.start_program(self.place, arguments, environment)
            coordinator.wait_accepted(COMES_UP)
            return 0
        finally:
            coordinator.close()

    def _install(self, exchange):
        ready = self._state['ready']
        file = self.folder / ready['file']
        try:
            if not _newer(ready['version'], self.current) or release.file_digest(file) != ready['digest']:
                file.unlink(missing_ok=True)
                raise Problem('wrong_checksum')
            if rollout.stopped(self.data, ready['version']):
                raise Problem('not_ready')
            backup = install.copy_data(self.data, self.current)
            if rollout.stopped(self.data, ready['version']):
                raise Problem('not_ready')
            exchange.apply(file, expected_digest=ready['digest'])
        except Exception as exc:        # Of whatever kind: the program that is there has to start again.
            code = (exc.code if isinstance(exc, Problem) else
                    'no_space' if isinstance(exc, OSError) and release._full(exc) else 'in_use')
            if code == 'wrong_checksum':
                with suppress(OSError):
                    file.unlink(missing_ok=True)
            self._save(failed=dict(version=ready['version'], code=code, at=int(self.clock())),
                       ready=ready if file.is_file() else None)
            return False
        earlier = dict(self._state)
        if not self._save(ready=None, failed=None, version='', notes='', code='', installed=dict(
                version=ready['version'], before=self.current, backup=backup, at=int(self.clock()), confirmed=False, starts=0,
                token=secrets.token_hex(16), old=install.myself())):
            # Without this record nobody would give the old version back when the new one does not start.
            exchange.undo()
            install.list_version(self.place, self.current)
            self._state = earlier
            self._save(failed=dict(version=ready['version'], code='in_use', at=int(self.clock())))
            return False
        self._clear()
        return True

    def _came_up(self, child, *, abort=None):
        """Whether the new version has said so itself: on its own address, with its number and the token of this update.

        A process that lives says nothing. On Windows a program that has crashed lives on behind the window that
        reports it, and the old version was never given back.
        """
        row = self._state['installed']
        end = time.monotonic() + COMES_UP
        while time.monotonic() < end:
            if abort is not None and abort():
                return False
            if word(self.data) == (row['version'], row['token']):
                return True
            now = _load(self._path, fallback=self._state)['installed']
            if now is not None and now.get('token') != row['token'] or now is None and self._path.is_file():
                return True                 # It has given its place back by itself already.
            if child is not None and child.poll() not in (None, 0):
                return False
            time.sleep(.25)
        return False

    def _give_back(self, exchange):
        """The new version did not start. The old one returns, and with it the data it can read."""
        _nothing_left_to_import(self.data)
        row = _load(self._path, fallback=self._state)['installed'] or {}
        if exchange.restore():
            exchange.forget()
            install.list_version(self.place, row.get('before'))
            install.give_data_back(self.data, row.get('backup'))
            self._state = _load(self._path, fallback=self._state)
            self._save(installed=None, failed=dict(version=exchange.version, code='does_not_start', at=int(self.clock())))
            return True
        return False

    # The start of the process

    def confirm(self):
        """The page of this version is up, so the old program is not needed any more."""
        os.environ.pop(install.QUIET, None)
        row = self._state['installed']
        if row and row['version'] == self.current and not row.get('confirmed'):
            if not self._reads_the_data():
                return                      # The old version could, so it comes back.
            self._save(installed=dict(row, confirmed=True))
        if self.place.target is not None:
            from . import newer_copy
            with suppress(Exception):           # A login item that cannot be changed stays as it is.
                newer_copy.follow_login(self.data)
            install.Exchange(self.place, self.current).forget()
            if row and type(row.get('old')) is list and row['old']:
                threading.Thread(target=self._see_off, args=(row['old'],), name='self-update-old', daemon=True).start()

    def _see_off(self, rows):
        """The old program should have ended by now. On a real Windows it stayed after an update at a login: its file could
        not be deleted, and the next update would have found it in use. So these very processes are ended."""
        time.sleep(LINGER)
        with suppress(Exception):               # A row of another version or a system that says no.
            if install.end_old([row for row in rows if len(row) == 3]):
                time.sleep(1)
        install.Exchange(self.place, self.current).forget()
        row = self._state['installed']
        if row and row.get('old'):
            self._save(installed=dict(row, old=[]))

    @property
    def on_trial(self):
        """This version was installed a moment ago and has not shown its page yet."""
        row = self._state['installed']
        return bool(row and row['version'] == self.current and not row.get('confirmed'))

    def _reads_the_data(self):
        path = self.data / 'proxies.sqlite3'
        for pause in (0, .5, 2):            # A checkpoint can hold it for a moment.
            time.sleep(pause)
            if (path.is_symlink() or not path.is_file() or not path.stat().st_size
                    or desktop.data_schema_version(self.data) is not None):
                return True
        return False

    def word(self):
        """What an update that waits for this version wants to hear, else nothing."""
        row = self._state['installed']
        return row.get('token') if row and row['version'] == self.current and row.get('confirmed') else None

    def broken(self, exc):
        """This new version has never shown its page, and now it ends with a mistake of its own. The next start, which has
        to follow at once, gives the place back to the old one: this process still holds the database.

        After a press the old program is still there and does that itself.
        """
        from proxy_workbench.base import startup_help
        row = self._state['installed']
        return (row is not None and row['version'] == self.current and not row.get('confirmed')
                and self.place.target is not None and install.QUIET not in os.environ
                and startup_help.classify(exc) is None and self._save(installed=dict(row, starts=STARTS)))

    def before_start(self, *, quiet):
        """What comes before the application itself, or None.

        A new version that ended twice without showing its page gives the place back to the old one. A quiet start
        after a login installs what is ready: many computers are switched off without an end of the application.
        """
        if desktop.interface_holder(SimpleNamespace(data=self.data)):
            return None
        if self._crashed():
            return lambda arguments, environment: start_again(arguments, environment, self.place)
        if quiet and self.wanted() and self.hold():
            # The try is written down before it begins. Otherwise a full disk or a computer that goes off in the
            # middle would bring the same try with every start, and each of them starts the program again.
            if self._save(failed=dict(version=self._state['ready']['version'], code='in_use', at=int(self.clock()))):
                self._now = True
                return self.finish
            self._lock.close()
            self.held = False
        return None

    def _crashed(self):
        row = self._state['installed']
        if not row or row['version'] != self.current or row.get('confirmed') or self.place.target is None:
            return False
        starts = row.get('starts') if type(row.get('starts')) is int else 0
        if starts < STARTS:
            self._save(installed=dict(row, starts=starts + 1))
            return False
        return self._give_back(install.Exchange(self.place, self.current))


# -- the program itself ----------------------------------------------------

def start_program(place, arguments=(), environment=None):
    """Start the installed program as a person does, free from this process. Returns it, or None."""
    env = install.clean_environment(environment)
    if place.kind == 'macos-app':
        command = ['/usr/bin/open', '-n', place.target]
        if env.get(desktop.DATA_ENV) and '--data' not in arguments:     # `open` does not pass variables on.
            arguments = [*arguments, '--data', env[desktop.DATA_ENV]]
        command += ['--args', *arguments] if arguments else []
    else:
        command = [place.target, *arguments]
    home = env.get('HOME') if os.name == 'posix' else None      # That of the login, not the one inside of a profile.
    flags = 0x00000200 | 0x00000008 if sys.platform == 'win32' else 0       # A group of its own, without a console.
    with install.without_windows(install.QUIET in env):
        try:
            return subprocess.Popen([str(item) for item in command], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                                    cwd=home or str(Path.home()), creationflags=flags,
                                    start_new_session=os.name == 'posix')
        except OSError:
            return None


def word(data):
    """(version, token) that the application of this folder gives on its own address, or None."""
    try:
        port = json.loads((Path(data) / 'gui-address.json').read_text(encoding='utf-8'))['port']
        if type(port) is not int or not 1 <= port <= 65535:
            return None
        # By hand, because nothing may be imported here any more, see `_nothing_left_to_import`.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as link:
            link.settimeout(2)
            link.connect(('127.0.0.1', port))
            link.sendall(f'HEAD / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n'.encode('ascii'))
            reply = b''
            while b'\r\n\r\n' not in reply and len(reply) < 65536 and (part := link.recv(4096)):
                reply += part
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    rows = dict(line.partition(b': ')[::2] for line in reply.partition(b'\r\n\r\n')[0].lower().split(b'\r\n'))
    found = [rows.get(name) for name in (b'x-workbench-version', b'x-workbench-update')]
    return tuple(value and value.decode('ascii', 'replace') for value in found)


def _nothing_left_to_import(data):
    """A packed program on Windows reads its modules out of its own file, at the moment of each import. After the exchange
    another program has that name, so a late import ends in a crash. At a login the application has not begun, and little
    is there yet: the old program ended with `Unhandled exception in script` and stayed in the memory behind that window.
    """
    from ctypes import wintypes as _
    import encodings.idna as _                  # noqa: F811
    from proxy_workbench.base.storage import db as _    # noqa: F811
    from proxy_workbench.base import startup_help as _    # noqa: F811
    from proxy_workbench.delivery import handover as _, update_preflight as _    # noqa: F811
    import httpx as _                           # noqa: F811
    from proxy_workbench.unblock.connection import handover as _    # noqa: F811
    from . import handover as _    # noqa: F811
    install.myself()
    word(data)


def start_again(arguments, environment, place=None):
    start_program(install.detect() if place is None else place, arguments, environment)
    return 0


def open_file(path):
    """Show the checked file with the program that the system has for it."""
    with suppress(OSError):
        if sys.platform == 'win32':
            os.startfile(path if path.suffix == '.exe' else path.parent)
        elif sys.platform == 'darwin':
            subprocess.run(['/usr/bin/open', str(path)], stdin=subprocess.DEVNULL, check=False, timeout=30)
        else:
            what = path if path.suffix in ('.deb', '.rpm') else path.parent      # The installer of the system opens these.
            subprocess.Popen(['xdg-open', str(what)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=install.clean_environment(), start_new_session=True)


def wait_for_install(layout):
    """Wait for an exchange that is going on now. False when there was none."""
    lock = Path(layout.cache) / FOLDER / LOCK
    waited, end = False, time.monotonic() + install.SETUP_SECONDS
    while lock.is_file() and time.monotonic() < end:
        try:
            with exclusive_lock(lock):
                return waited
        except DataBusy:
            waited = True
            time.sleep(.2)
        except OSError:                 # A folder that may not be written. Nobody installs from there.
            return waited
    return waited


def connection_port(app):
    """The local port of the connection, None without one. A connection that is broken now is not gone around."""
    panel = getattr(app, '_unblock', None)
    service = getattr(panel, 'service', None)
    if service is None:
        return None
    view = service.connection.view()
    if view['phase'] == 'stopped':
        promise = getattr(service, 'promise', None)
        if promise is not None and (
                promise.closed_wish() or not promise.disconnected or service.guard.holds
                or service.restoring or service.coming or service.returning or service.dns_recovery
                or service.marks.get('system_proxy')):
            raise Problem('offline')
        return None
    if view['phase'] not in ('connected', 'paused') or not view['port'] or (
            view['phase'] == 'paused' and service.promise.hidden_wish()):   # The port leads directly now. That was not agreed to.
        raise Problem('offline')
    return view['port']


def container_news():
    """For the log of a container: one line when there is a newer image. Everybody else gets the news on the page."""
    place = install.detect()
    if place.kind != 'docker' or os.environ.get(SWITCH, '').strip().lower() in ('0', 'off', 'no', 'false'):
        return None

    def look():
        while True:
            with suppress(Problem):
                version, _ = release.Release().latest()
                if _newer(version, PRODUCT_VERSION):
                    print(tr(f'Вышла версия {version}. Обновить: {place.command(version)}',
                             f'Version {version} is out. To update: {place.command(version)}'), flush=True)
            time.sleep(DAY)

    thread = threading.Thread(target=look, name='release-news', daemon=True)
    thread.start()
    return thread
