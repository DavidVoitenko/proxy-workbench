"""Opt-in desktop catalog with separate download and platform signature checks."""
from __future__ import annotations

import os
import re
import secrets
import threading
import time

from . import db, desktop, desktop_updates_download, desktop_updates_macos, desktop_updates_windows
from . import update_preflight as check, version_notice
from .branding import PRODUCT_VERSION

STATE_NAME = 'desktop-updates.json'
PUBLIC_KEY = 'update-publisher.pub'
DIRECTORY = 'updates'
CATALOG = 'updates.json'
_NATIVE_ACTIONS = {'catalog-verify-macos': '.dmg', 'catalog-verify-windows': '-windows-x64-setup.exe'}


def _load(path):
    empty = dict(enabled=False, checked_at=None, catalog=None)
    try:
        _, state = check._read_pointer(path)
        if (type(state) is dict and state.keys() == empty.keys() and type(state['enabled']) is bool
                and (state['checked_at'] is None or
                     type(state['checked_at']) is int and 0 <= state['checked_at'] < 10**12)
                and (state['catalog'] is None or type(state['catalog']) is dict)):
            return state
    except (OSError, ValueError, RecursionError, check.Refusal):
        pass
    return empty


def _read_key(path):
    try:
        before = check._stamp(path)
        with check._checked_open(path, before) as source:
            raw = source.read(67)
        if re.fullmatch(rb'[A-Fa-f0-9]{64}(?:\r?\n)?', raw):
            return before, raw.strip().decode('ascii')
    except (OSError, check.Refusal):
        pass
    raise check.Refusal('trusted_public_key_required')


def _inspect(data, current, *, cached=None, expected=None, download=None, native_active=None):
    """Authenticate all pointers before deriving a filename. Only explicit actions access package bytes."""
    key_path = data / PUBLIC_KEY
    key_stamp, key = _read_key(key_path)
    folder = data / DIRECTORY
    path = folder / CATALOG
    if cached is None:
        check._require_release_dir(folder)
        stamp, catalog = check._read_pointer(path)
    else:
        catalog = cached
    name, candidate = check._select_catalog(catalog, key, require_newer=False)
    newer = desktop.compare_versions(candidate.version, current) > 0
    result = dict(version=candidate.version, artifact=name, sha256=candidate.sha256,
                  size=candidate.size, key_id=candidate.key_id, publisher_verified=True,
                  available=newer, code='available' if newer else 'current')

    def recheck():
        if cached is None:
            check._require_release_dir(folder)
            check._require_unchanged(path, stamp)
        check._require_unchanged(key_path, key_stamp)

    if expected is not None:
        if not newer or expected != (catalog, name):
            raise check.Refusal('changed_during_check')
        # The running GUI may have an active WAL. Do not open it or claim the
        # user's data was verified. The stopped-data CLI still gates that step.
        check._check_schema(candidate, db.SCHEMA_VERSION)
        package = folder / name
        if download:
            try:
                download(package, candidate, recheck)
                result.update(package_verified=True, code='downloaded')
            except check.Refusal as exc:
                result.update(download_failed=True, code=str(exc))
        else:
            original = check._verify_package(package, candidate)
            result.update(package_verified=True, code='package_verified')
            if native_active:
                # The native tools reopen by path. Detect temporary swaps of the
                # directory entry, even when the previous file is put back.
                directory = folder.lstat()

                def unchanged():
                    native_active()
                    recheck()
                    current_dir = folder.lstat()
                    if (not os.path.samestat(directory, current_dir)
                            or current_dir.st_ctime_ns != directory.st_ctime_ns
                            or current_dir.st_mtime_ns != directory.st_mtime_ns):
                        raise check.Refusal('changed_during_check')
                    check._require_unchanged(package, original)

                platform = 'windows' if package.suffix == '.exe' else 'macos'
                try:
                    if platform == 'windows':
                        certificate, app = desktop_updates_windows.verify_setup(package, candidate, unchanged)
                        result['_pins'] = (app, key_stamp, stamp, original)
                        # Windows ctime can reflect creation time even after a write.
                        check._artifact_digest(package, original, candidate.sha256)
                        result.update(windows_verified=True, certificate_sha256=certificate,
                                      code='windows_signature_verified')
                    else:
                        team = desktop_updates_macos.verify_image(package, candidate, unchanged)
                        # Opening the released DMG would mount an image, not run Installer.
                        result.update(macos_verified=True, developer_team=team, code='macos_installer_required')
                except check.Refusal as exc:
                    if not str(exc).startswith(platform + '_'):
                        raise
                    result[platform + '_verified'] = False
                    result['code'] = str(exc)
                unchanged()
            check._require_unchanged(package, original)
    recheck()
    return result, catalog


class _Catalog(version_notice.VersionNotice):
    """Reuse the daily scheduler, condition, generation and shutdown contract."""

    def __init__(self, data, *, clock, current_version):
        super().__init__(data, clock=clock, current_version=current_version, state_name=STATE_NAME, load_state=_load)
        self._result = {}
        self._downloading = False
        self._host = self._pins = self._pending = None

    def bind_installer(self, host):
        """Only the installed Desktop entry point can arrange an orderly shutdown."""
        self._host = host

    def request_install(self, payload):
        from . import workspace_transfer as transfer

        with self._condition:
            state = self.status()
            fields = {'version', 'artifact', 'size', 'sha256', 'key_id', 'certificate_sha256', 'install_token'}
            if (self._closed or self._pending or self._host is None or self._current != PRODUCT_VERSION
                    or not self._pins or not state.get('windows_verified') or not state['package_verified']
                    or not state['available'] or set(payload) != fields | {'action', 'confirm', 'passphrase'}
                    or payload['confirm'] is not True or type(payload['size']) is not int
                    or any(payload[key] != state[key] for key in fields)):
                raise ValueError('invalid installation request')
            try:
                transfer._require_crypto()
                password = transfer._validate_passphrase(payload['passphrase'])
                password.encode('utf-8')
            except (transfer.WorkspaceTransferError, UnicodeError):
                raise ValueError('invalid recovery passphrase') from None
            self._pending = (self._path.parent, self._state['catalog'], state, self._pins, password)
            self._pins = None
            self._checking = True
        # The host may read app status during shutdown. Never hold the condition here.
        try:
            if not self._host.quit(reason='update'):
                raise ValueError('already closing')
            self._host._finish_update = self._finish_install
        except Exception:
            with self._condition:
                self._pending = None
                self._checking = False
                self._result = {'code': 'check_required'}
            raise ValueError('shutdown failed') from None

    def _finish_install(self):
        from . import desktop_updates_install as installer

        with self._condition:
            request, self._pending = self._pending, None
            if not request or not self._closed:
                return 1

        def stopped():
            if not self._remaining() or self._host.app.running():
                raise check.Refusal('instance_running')

        return installer.finish(*request, stopped)

    def _loop(self):
        # Restore a recent notification without polling the source again. A cached
        # version or verification flag alone is never evidence of a signature.
        with self._condition:
            restore = (not self._closed and self._state['enabled'] and self._remaining()
                       and not self._checking and not self._result and self._state['catalog'])
            if restore:
                self._checking = True
                generation = self._generation
        if restore:
            self._fetch(generation, cached=restore)
        super()._loop()

    def status(self):
        with self._condition:
            if self._pending:
                return dict(enabled=self._state['enabled'], available=False, checking=False,
                            checked_at=None, code='closing', closing=True)
            checked = self._state['checked_at']
            state = dict(enabled=self._state['enabled'], checking=self._checking, checked_at=checked,
                         available=False, version='', publisher_verified=False, package_verified=False,
                         code='checking' if self._checking else 'unchecked', downloading=self._downloading)
            if not self._checking and checked is not None:
                if self._remaining():
                    state.update(self._result or {'code': 'check_required'})
                else:
                    state.update(code='expired')
            return state

    def _fetch(self, generation, *, cached=None, expected=None, downloading=False, native=False):
        def active():
            with self._condition:
                if self._closed or generation != self._generation:
                    raise check.Refusal('download_cancelled')

        def publish(source, destination):
            with self._condition:
                active()
                os.link(source, destination)

        def download(package, candidate, recheck):
            desktop_updates_download.download(package, candidate, recheck, active, publish)

        catalog = None
        try:
            result, catalog = _inspect(self._path.parent, self._current, cached=cached, expected=expected,
                                       download=download if downloading else None,
                                       native_active=active if native else None)
        except check.Refusal as exc:
            result = dict(code=str(exc))
        except (ValueError, RecursionError, desktop.UpdateError):
            result = dict(code='invalid_manifest')
        except OSError:
            result = dict(code='file_unavailable')
        with self._condition:
            self._checking = self._downloading = False
            self._condition.notify_all()
            if self._closed or generation != self._generation:
                return
            self._pins = result.pop('_pins', None)
            if self._pins and self._host is not None:
                result['install_token'] = secrets.token_hex(16)
            self._result = result
            if cached is None:
                self._state.update(checked_at=int(self._clock()), catalog=catalog)
                try:
                    desktop._write_json(self._path, self._state)
                except OSError:
                    self._result['save_failed'] = True

    def action(self, payload):
        with self._condition:
            if self._closed or self._pending:
                raise ValueError('closed')
            if (set(payload) == {'action', 'enabled'} and payload['action'] == 'catalog-configure'
                    and type(payload['enabled']) is bool):
                state = dict(self._state, enabled=payload['enabled'])
                if not state['enabled']:
                    self._generation += 1
                    state.update(checked_at=None, catalog=None)
                    self._state = state
                    self._result = {}
                    self._condition.notify_all()
                try:
                    desktop._write_json(self._path, state)
                except OSError:
                    raise ValueError('preferences unavailable') from None
                self._state = state
                self._schedule()
                return
            expected = None
            downloading = payload.get('action') == 'catalog-download'
            native = _NATIVE_ACTIONS.get(payload.get('action'))
            if downloading or native or payload.get('action') == 'catalog-preview':
                fields = {'version', 'sha256'}
                if downloading or native:
                    fields.update(('artifact', 'size', 'key_id'))
                    if payload.get('confirm') is not True or type(payload.get('size')) is not int:
                        raise ValueError('confirmation required')
                keys = fields | ({'action', 'confirm'} if downloading or native else {'action'})
                status = self.status()
                if (set(payload) != keys or not status['available']
                        or (native and (not status['package_verified'] or not status['artifact'].endswith(native)))
                        or any(payload[key] != self._result[key] for key in fields)):
                    raise ValueError('invalid catalog selection')
                expected = self._state['catalog'], status['artifact']
            elif payload != {'action': 'catalog-check'}:
                raise ValueError('invalid catalog action')
            if not self._checking:
                self._checking = True
                self._downloading = downloading
                threading.Thread(target=self._fetch, args=(self._generation,),
                                 kwargs={'expected': expected, 'downloading': downloading, 'native': bool(native)},
                                 name='desktop-catalog', daemon=True).start()


class DesktopUpdates(version_notice.VersionNotice):
    """Two independent opt-ins on the existing authenticated version-notice endpoint."""

    def __init__(self, data, *, clock=time.time, current_version=PRODUCT_VERSION, transport=None):
        super().__init__(data, clock=clock, current_version=current_version, transport=transport)
        self.catalog = _Catalog(data, clock=clock, current_version=current_version)

    def start(self):
        super().start()
        self.catalog.start()

    def close(self):
        self.catalog.close()
        super().close()

    def status(self):
        return dict(super().status(), catalog=self.catalog.status())

    def action(self, payload):
        if isinstance(payload, dict) and payload.get('action') == 'catalog-install-windows':
            self.catalog.request_install(payload)
            return self.status()
        if isinstance(payload, dict) and payload.get('action') in (
                'catalog-configure', 'catalog-check', 'catalog-preview', 'catalog-download', *_NATIVE_ACTIONS):
            self.catalog.action(payload)
            return self.status()
        return super().action(payload)
