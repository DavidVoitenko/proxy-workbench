"""Opt-in desktop catalog with separate download and platform signature checks."""
from __future__ import annotations

from contextlib import suppress
import os
import re
import secrets
import threading
import time

from .. import artifacts, profile
from . import version_notice
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.held import patiently

STATE_NAME = 'desktop-updates.json'
PUBLIC_KEY = 'update-publisher.pub'
DIRECTORY = 'updates'
CATALOG = 'updates.json'
_DOWNLOAD_ACTIONS = {'catalog-download-macos': '.dmg', 'catalog-download-windows': '-windows-x64-setup.exe'}
_NATIVE_ACTIONS = {'catalog-verify-macos': '.dmg', 'catalog-verify-windows': '-windows-x64-setup.exe'}


def allow_startup(data, *, interactive):
    """Return a completion callback for a pending handoff, otherwise a simple decision."""
    if not artifacts.first_launch_pending(data):
        return True
    from . import desktop_startup as startup
    return startup.allow(data, interactive)


def _recovery_password(value):
    from proxy_workbench.workspace import transfer

    try:
        transfer._require_crypto()
        password = transfer._validate_passphrase(value)
        password.encode('utf-8')
        return password
    except (transfer.WorkspaceTransferError, UnicodeError):
        raise ValueError('invalid recovery passphrase') from None


def _load(path, *, strict=False):
    empty = dict(enabled=False, checked_at=None, catalog=None, remote=False, remote_at=None, highest='')
    if not os.path.lexists(path):
        return empty
    from proxy_workbench.delivery import update_preflight as check
    try:
        _, state = patiently(lambda: check._read_pointer(path))
        # A previous opt-in was explicitly offline. Never upgrade it to network access.
        if type(state) is dict and set(state) == {'enabled', 'checked_at', 'catalog'}:
            state = dict(empty, **state)
        if (type(state) is dict and state.keys() == empty.keys() and type(state['enabled']) is bool
                and type(state['remote']) is bool
                and (not state['remote'] or state['enabled'] and state['checked_at'] == state['remote_at'])
                and all(t is None or type(t) is int and 0 <= t < 10**12
                        for t in (state['checked_at'], state['remote_at']))
                and isinstance(state['highest'], str)
                and (not state['highest'] or check.VERSION.fullmatch(state['highest']))
                and (state['catalog'] is None or type(state['catalog']) is dict)):
            return state
    except (OSError, ValueError, RecursionError, check.Refusal):
        pass
    if strict and os.path.lexists(path):
        raise check.Refusal('invalid_update_history')
    return empty


def _read_key(path):
    from proxy_workbench.delivery import update_preflight as check
    try:
        before = check._stamp(path)
    except FileNotFoundError:
        return None, check._publisher_key(None)
    except (OSError, check.Refusal):
        raise check.Refusal('trusted_public_key_required') from None
    try:
        with check._checked_open(path, before) as source:
            raw = source.read(67)
    except (OSError, check.Refusal):
        raise check.Refusal('trusted_public_key_required') from None
    if not re.fullmatch(rb'[A-Fa-f0-9]{64}(?:\r?\n)?', raw):
        raise check.Refusal('trusted_public_key_required')
    return before, check._publisher_key(raw.strip().decode('ascii'))


def _require_key(path, stamp):
    """A missing local key can be pinned only by the running build itself."""
    from proxy_workbench.delivery import update_preflight as check
    if stamp is not None:
        check._require_unchanged(path, stamp)
    else:
        current, _ = _read_key(path)
        if current is not None:
            raise check.Refusal('changed_during_check')


def _catalog_path(data, remote):
    return data / STATE_NAME if remote else data / DIRECTORY / CATALOG


def _read_catalog(path, remote):
    from proxy_workbench.delivery import update_preflight as check
    stamp, payload = check._read_pointer(path)
    if remote:
        if not isinstance(payload, dict) or payload.get('remote') is not True:
            raise check.Refusal('changed_during_check')
        payload = payload.get('catalog')
    return stamp, payload


def _verify_native(package, candidate, original, recheck, publication=None):
    from proxy_workbench.delivery import update_preflight as check
    # System tools reopen by path. Detect swaps even if the original file is put back.
    directory = package.parent.lstat()

    def unchanged():
        recheck()
        current_dir = package.parent.lstat()
        if (not os.path.samestat(directory, current_dir)
                or current_dir.st_ctime_ns != directory.st_ctime_ns
                or current_dir.st_mtime_ns != directory.st_mtime_ns):
            raise check.Refusal('changed_during_check')
        check._require_unchanged(package, original)

    try:
        if package.suffix == '.exe':
            from . import desktop_windows as desktop_updates_windows
            certificate, pin = desktop_updates_windows.verify_setup(package, candidate, unchanged)
            # Windows ctime can reflect creation time even after a write.
            check._artifact_digest(package, original, candidate.sha256)
            details = dict(windows_verified=True, certificate_sha256=certificate, code='windows_signature_verified')
        else:
            from . import desktop_macos as desktop_updates_macos
            team = desktop_updates_macos.verify_image(package, candidate, unchanged)
            pin = publication(unchanged) if publication else None
            details = dict(macos_verified=True, developer_team=team, code='macos_installer_required')
    finally:
        unchanged()
    return details, pin


def _inspect(data, current, *, cached=None, expected=None, download=None, native_active=None,
             remote=False, fetch=None, highest='', verify_publication=None):
    """Authenticate all pointers before deriving a filename. Only explicit actions access package bytes."""
    from proxy_workbench.delivery import update_preflight as check
    key_path = data / PUBLIC_KEY
    key_stamp, key = _read_key(key_path)
    folder = data / DIRECTORY
    path = _catalog_path(data, remote)
    if fetch:
        catalog, digests = fetch()
    elif cached is not None:
        catalog = cached
    else:
        if remote and download:
            folder.mkdir(mode=0o700, exist_ok=True)
        check._require_release_dir(folder)
        stamp, catalog = _read_catalog(path, remote)
    name, candidate = check._select_catalog(catalog, key, require_newer=False)
    if remote and highest and artifacts.compare_versions(candidate.version, highest) < 0:
        raise check.Refusal('catalog_rollback')
    if fetch and any(digests.get(file) != entry['sha256'] for file, entry in catalog['entries'].items()):
        raise check.Refusal('artifact_mismatch')
    newer = artifacts.compare_versions(candidate.version, current) > 0
    result = dict(version=candidate.version, artifact=name, sha256=candidate.sha256,
                  size=candidate.size, key_id=candidate.key_id, publisher_verified=True,
                  available=newer, code='available' if newer else 'current')

    def recheck():
        from proxy_workbench.delivery import rollout
        rollout.require_available(data, candidate.version)
        if cached is None and not fetch:
            check._require_release_dir(folder)
            check._require_unchanged(path, stamp)
        _require_key(key_path, key_stamp)

    if expected is not None:
        from proxy_workbench.delivery import rollout
        if not newer or expected != (catalog, name):
            raise check.Refusal('changed_during_check')
        rollout.require_available(data, candidate.version)
        # The running GUI may have an active WAL. Do not open it or claim the
        # user's data was verified. The stopped-data CLI still gates that step.
        from proxy_workbench.base.storage import db
        check._check_schema(candidate, db.SCHEMA_VERSION)
        package = folder / name
        platform = 'windows' if package.suffix == '.exe' else 'macos'
        signature = None
        if download:
            # Keep installer bytes in staging through both checks. A failed
            # platform check must never leave a published package or an install token.
            def verify_staged(path, original, ready):
                return _verify_native(path, candidate, original, ready)

            try:
                original, signature = download(package, candidate, recheck, verify_staged if native_active else None)
                result.update(package_verified=True, code='downloaded')
            except check.Refusal as exc:
                if str(exc) == 'catalog_unpublished':
                    # The stop also applies if the profile could not save it.
                    raise
                result.update(download_failed=True, code=str(exc))
                if native_active and str(exc).startswith(platform + '_'):
                    result[platform + '_verified'] = False
        else:
            original = check._verify_package(package, candidate)
            result.update(package_verified=True, code='package_verified')
            if native_active:
                def active():
                    native_active()
                    recheck()

                def publication(unchanged):
                    if not remote and verify_publication:
                        return verify_publication(catalog, unchanged)

                try:
                    signature = _verify_native(package, candidate, original, active, publication)
                except check.Refusal as exc:
                    if not str(exc).startswith(platform + '_'):
                        raise
                    result[platform + '_verified'] = False
                    result['code'] = str(exc)
            check._require_unchanged(package, original)
        if signature:
            details, pin = signature
            result.update(details)
            if download:
                result['downloaded'] = True
            if remote or pin:
                result['_pins'] = (pin, key_stamp, stamp, original)
    recheck()
    return result, catalog


class _Catalog(version_notice.VersionNotice):
    """Reuse the daily scheduler, condition, generation and shutdown contract."""

    def __init__(self, data, *, clock, current_version, transport):
        super().__init__(data, clock=clock, current_version=current_version, transport=transport,
                         state_name=STATE_NAME, load_state=_load)
        self._result = {}
        self._downloading = self._mirror_fetching = False
        self._host = self._pins = self._pending = self._published = None
        self._installation = self._restore = None
        self._mirror = None

    def _remaining(self):
        # A backwards clock must neither grant a new network slot nor extend trust.
        if self._state['remote'] and (self._state['remote_at'] or 0) > self._clock():
            return version_notice.DAY
        return super()._remaining()

    def bind_installer(self, host):
        """Only the installed Desktop entry point can arrange an orderly shutdown."""
        with self._condition:
            self._host = host
            if os.path.lexists(self._path.parent / artifacts.INSTALL_DIRECTORY):
                # Native certificate checks may be slow. Never block GUI startup
                # or invoke tools from a status poll.
                self._installation = dict(code='checking')
                threading.Thread(target=self._check_installation, name='desktop-receipt', daemon=True).start()

    def _check_installation(self):
        from proxy_workbench.delivery import update_preflight as check
        from . import desktop_receipt as receipt

        try:
            result, restore = receipt.inspect(self._path.parent)
        except (ImportError, OSError, ValueError, RecursionError, check.Refusal, artifacts.UpdateError):
            result, restore = dict(code='invalid_receipt'), None
        with self._condition:
            self._installation, self._restore = result, restore
            self._condition.notify_all()

    def request_restore(self, payload):
        with self._condition:
            state = self._installation
            if (self._closed or self._pending or self._host is None or self._current != PRODUCT_VERSION
                    or not self._restore or not state.get('restore_token')
                    or self._host._quitting or self._host.server.server_address[0] != '127.0.0.1'
                    or self._host.app.version_notice.catalog is not self
                    or set(payload) != {'action', 'confirm', 'restore_token', 'point_id', 'sha256', 'passphrase'}
                    or payload['confirm'] is not True or payload['restore_token'] != state['restore_token']
                    or payload['sha256'] != state['recovery_sha256']
                    or not isinstance(payload['point_id'], str) or not re.fullmatch('[a-f0-9]{16}', payload['point_id'])):
                raise ValueError('invalid recovery request')
            password = _recovery_password(payload['passphrase'])
            del state['restore_token']
            state['restore_state'] = 'working'
            worker = threading.Thread(target=self._restore_copy, name='desktop-recovery', daemon=True,
                                      args=(self._restore, payload['point_id'], password))
            try:
                worker.start()
            except RuntimeError:
                state.update(restore_state='failed', restore_token=secrets.token_hex(16))
                raise ValueError('recovery unavailable') from None

    def _restore_copy(self, restore, point_id, password):
        from proxy_workbench.delivery import update_preflight as check
        def active():
            with self._condition:
                if self._closed or self._restore is not restore or self._host._quitting:
                    raise check.Refusal('recovery_cancelled')

        try:
            folder = restore(point_id, password, active)
        except Exception:
            # Paths and decrypted details must not reach status, logs or thread tracebacks.
            folder = None
        with self._condition:
            if self._restore is restore:
                if folder is None:
                    self._installation.update(restore_state='failed', restore_token=secrets.token_hex(16))
                else:
                    self._restore = None
                    self._installation.update(restore_state='done', folder=folder)
            self._condition.notify_all()

    def request_install(self, payload):
        with self._condition:
            state = self.status()
            mac = payload.get('action') == 'catalog-open-macos'
            signer = 'developer_team' if mac else 'certificate_sha256'
            fields = {'version', 'artifact', 'size', 'sha256', 'key_id', signer, 'install_token'}
            if (self._closed or self._pending or self._host is None or self._current != PRODUCT_VERSION
                    or state.get('installation', {}).get('restore_state') == 'working'
                    or not self._pins or not state.get('install_token') or not state['package_verified']
                    or not state.get('macos_verified' if mac else 'windows_verified')
                    or (mac and self._published != (self._state['catalog'], self._pins[0]))
                    or not state['available'] or set(payload) != fields | {'action', 'confirm', 'passphrase'}
                    or payload['confirm'] is not True or type(payload['size']) is not int
                    or any(payload[key] != state[key] for key in fields)):
                raise ValueError('invalid installation request')
            password = _recovery_password(payload['passphrase'])
            self._pending = dict(install=(self._path.parent, self._state['catalog'], state, self._pins, password))
            self._pins = None
            self._checking = True
        self._quit_for_update(self._finish_install)

    def _quit_for_update(self, finish):
        # The host may read app status during shutdown. Never hold the condition here.
        try:
            if not self._host.quit(reason='update'):
                raise ValueError('already closing')
            self._host._finish_update = finish
        except Exception:
            with self._condition:
                self._pending = None
                self._checking = False
                self._result = {'code': 'check_required'}
            raise ValueError('shutdown failed') from None

    def _finish_install(self):
        from proxy_workbench.delivery import update_preflight as check
        from . import desktop_install as installer

        with self._condition:
            request, self._pending = self._pending, None
            if not request or 'install' not in request or not self._closed:
                return 1

        def stopped():
            from proxy_workbench.delivery import rollout
            rollout.require_available(self._path.parent, request['install'][2]['version'])
            if not self._remaining() or self._clock() < self._state['checked_at'] or self._host.app.running():
                raise check.Refusal('instance_running')

        return installer.finish(*request['install'], stopped)

    def _desktop_ready(self):
        return (self._host is not None and not getattr(self._host, '_quitting', True) and self._current == PRODUCT_VERSION
                and self._host.server.server_address[0] == '127.0.0.1'
                and self._host.app.version_notice.catalog is self)

    def _can_use_mirror(self):
        return self._desktop_ready() and not self._state['remote']

    def _require_direct(self):
        # The signed catalog uses direct HTTPS and gh. Neither can use the local tunnel.
        from proxy_workbench.delivery import update_preflight as check
        from .self_release import Problem

        try:
            if self._port and self._port():
                raise check.Refusal('github_unavailable')
        except Problem:
            raise check.Refusal('github_unavailable') from None

    def _check_mirror(self, generation, action, approved):
        from proxy_workbench.delivery import update_preflight as check, update_preflight_mirrors as mirrors

        def active():
            with self._condition:
                if self._closed or generation != self._generation or not self._can_use_mirror():
                    raise check.Refusal('download_cancelled')
            self._require_direct()

        if action == 'catalog-mirror-check':
            result = mirrors.inspect_cache(self._path.parent)
        else:
            result = mirrors.desktop_download(self._path.parent, approved, active)
        with self._condition:
            self._checking = self._mirror_fetching = False
            self._condition.notify_all()
            if self._closed or generation != self._generation:
                return
            review = action == 'catalog-mirror-plan' and 'version' in result
            if review or (result.get('publisher_verified') and result.get('package_verified')):
                highest = self._state['highest']
                if highest and artifacts.compare_versions(result['version'], highest) < 0:
                    result = dict(code='catalog_rollback')
                else:
                    token = 'fetch_token' if review else 'stage_token'
                    result[token] = secrets.token_hex(16)
                    result['checked_at'] = int(self._clock())
            self._mirror = result

    def request_mirror(self, payload):
        with self._condition:
            if self._closed or self._pending or not self._can_use_mirror() or self.status()['checking']:
                raise ValueError('mirror cache unavailable')
            action = payload['action']
            selected = self._mirror
            approved = None
            if action in ('catalog-mirror-fetch', 'catalog-mirror-stage'):
                token = 'fetch_token' if action == 'catalog-mirror-fetch' else 'stage_token'
                if (not selected or not selected.get(token)
                        or not 0 <= self._clock() - selected['checked_at'] < version_notice.DAY
                        or payload.get('confirm') is not True
                        or payload != {'action': action, 'confirm': True, token: selected[token]}):
                    raise ValueError('invalid mirror selection')
                if action == 'catalog-mirror-fetch':
                    approved = {k: v for k, v in selected.items() if k not in (token, 'checked_at')}
            elif action not in ('catalog-mirror-plan', 'catalog-mirror-check') or set(payload) != {'action'}:
                raise ValueError('invalid mirror request')
            self._mirror = self._pins = None
            self._checking = True
            if action != 'catalog-mirror-stage':
                self._mirror_fetching = action == 'catalog-mirror-fetch'
                self._result = {}
                try:
                    threading.Thread(target=self._check_mirror, args=(self._generation, action, approved),
                                     name='desktop-mirror', daemon=True).start()
                except RuntimeError:
                    self._checking = self._mirror_fetching = False
                    raise ValueError('mirror check unavailable') from None
                return
            self._pending = dict(mirror=selected)
        self._quit_for_update(self._finish_mirror)

    def _finish_mirror(self):
        from . import desktop_install as installer
        from proxy_workbench.delivery import update_preflight as check, update_preflight_mirrors as mirrors

        with self._condition:
            request, self._pending = self._pending, None
            if not request or 'mirror' not in request or not self._closed or not self._host._quitting:
                return 1
        selection = request['mirror']

        def stage():
            if self._host.app.running():
                raise check.Refusal('instance_running')
            if not 0 <= self._clock() - selection['checked_at'] < version_notice.DAY:
                raise check.Refusal('check_required')
            return mirrors.stage_desktop(self._path.parent, selection)

        return installer.finish_mirror(stage, selection['artifact'])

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
                            checked_at=None, code='closing', closing=True, closing_mirror='mirror' in self._pending,
                            closing_mac=bool('install' in self._pending and
                                             self._pending['install'][2].get('macos_verified')))
            checked = self._state['checked_at']
            state = dict(enabled=self._state['enabled'], remote=self._state['remote'],
                         checking=self._checking, checked_at=checked,
                         available=False, version='', publisher_verified=False, package_verified=False,
                         code='checking' if self._checking else 'unchecked', downloading=self._downloading)
            if not self._checking and checked is not None and not self._mirror:
                if self._remaining() and self._clock() >= checked:
                    if self._result and self._result.get('version'):
                        from proxy_workbench.delivery import rollout
                        if rollout.stopped(self._path.parent, self._result.get('version')):
                            self._pins = self._published = None
                            self._result = dict(code='catalog_unpublished')
                    state.update(self._result or {'code': 'check_required'})
                    if state['remote'] and self._state['catalog']:
                        state['cached'] = True
                else:
                    state.update(code='expired')
            if self._host is not None:
                state['mirror_supported'] = True
                if self._mirror_fetching:
                    state['mirror_fetching'] = True
                if state['available'] and not state['package_verified'] and self._desktop_ready():
                    state['signature_download'] = True
                    # A cached notification alone cannot offer a guided update.
                    if (state['remote'] and self._published == (self._state['catalog'], None)
                            and state['artifact'].endswith(tuple(_DOWNLOAD_ACTIONS.values()))):
                        state['guided_update'] = True
                if self._mirror and not self._checking:
                    if self._mirror.get('version'):
                        from proxy_workbench.delivery import rollout
                        if rollout.stopped(self._path.parent, self._mirror.get('version')):
                            self._mirror = dict(code='catalog_unpublished')
                    if ('checked_at' in self._mirror
                            and not 0 <= self._clock() - self._mirror['checked_at'] < version_notice.DAY):
                        self._mirror = dict(code='expired')
                    state['mirror'] = self._mirror.copy()
            if self._installation:
                state['installation'] = self._installation.copy()
                if (self._installation['code'] == 'checking'
                        or self._installation.get('restore_state') == 'working'):
                    state['checking'] = True
            return state

    def _check_mirror_publication(self, catalog, unchanged):
        """One explicit metadata check shares the daily GitHub slot. Never change the source."""
        from proxy_workbench.delivery import update_preflight as check, update_preflight_mirrors as mirrors
        from . import desktop_catalog as desktop_updates_catalog, desktop_macos as desktop_updates_macos

        with self._condition:
            if not self._can_use_mirror():
                return None
        version = catalog['version']
        pin = mirrors.staged_digest(self._path.parent, version)
        if not pin:
            return None
        with self._condition:
            unchanged()
            last = self._state['remote_at']
            if last is not None and self._clock() - last < version_notice.DAY:
                return pin if self._clock() >= last and self._published == (catalog, pin) else None

        if desktop_updates_macos.confirm_publication(version, pin) is not True:
            return None
        if mirrors.staged_digest(self._path.parent, version) != pin:
            raise check.Refusal('changed_during_check')
        with self._condition:
            unchanged()
            if not self._can_use_mirror() or not self._remaining():
                raise check.Refusal('check_required')
            now = int(self._clock())
            self._published = None
            self._state['remote_at'] = now
            profile._write_json(self._path, self._state)
            highest = self._state['highest']

        def active():
            unchanged()
            self._require_direct()

        tag, digests, digest, _ = desktop_updates_catalog.publication(
            self._transport, self._current, highest, active, data=self._path.parent)
        unchanged()
        if tag != 'v' + version or pin != digest:
            raise check.Refusal('catalog_mismatch')
        if mirrors.staged_digest(self._path.parent, version) != pin:
            raise check.Refusal('changed_during_check')
        if any(digests.get(name) != entry['sha256'] for name, entry in catalog['entries'].items()):
            raise check.Refusal('artifact_mismatch')
        with self._condition:
            unchanged()
            if not self._can_use_mirror() or not 0 <= self._clock() - now < version_notice.DAY:
                raise check.Refusal('check_required')
            self._state['highest'] = version
            profile._write_json(self._path, self._state)
            self._published = (catalog, pin)
        return pin

    def _fetch(self, generation, *, cached=None, expected=None, downloading=False, native=False):
        from proxy_workbench.delivery import update_preflight as check
        def active():
            with self._condition:
                if self._closed or generation != self._generation:
                    raise check.Refusal('download_cancelled')
                if downloading and native and not self._desktop_ready():
                    raise check.Refusal('download_cancelled')
                if downloading and not 0 <= self._clock() - self._state['checked_at'] < version_notice.DAY:
                    raise check.Refusal('check_required')
            if downloading:
                self._require_direct()

        def publish(source, destination):
            from proxy_workbench.delivery import rollout
            with self._condition:
                active()
                rollout.require_available(self._path.parent, expected[0]['version'])
                os.link(source, destination)

        def download(package, candidate, recheck, verify):
            from . import desktop_download as desktop_updates_download
            return desktop_updates_download.download(package, candidate, recheck, active, publish, verify)

        with self._condition:
            remote = self._state['remote']
            highest = self._state['highest']

        release_notes = ''

        def fetch():
            nonlocal release_notes
            from . import desktop_catalog as desktop_updates_catalog

            def available():
                active()
                self._require_direct()

            document, digests, release_notes = desktop_updates_catalog.latest(
                self._transport, self._current, highest, available, data=self._path.parent)
            return document, digests

        lookup = remote and cached is None and expected is None
        catalog = None
        try:
            if lookup:
                # Reserve the slot before any network I/O, even if the app exits mid-request.
                with self._condition:
                    active()
                    now = int(self._clock())
                    self._state.update(checked_at=now, remote_at=now, catalog=None)
                    profile._write_json(self._path, self._state)
            result, catalog = _inspect(self._path.parent, self._current, cached=cached, expected=expected,
                                       remote=remote, fetch=fetch if lookup else None, highest=highest,
                                       download=download if downloading else None,
                                       native_active=active if native else None,
                                       verify_publication=self._check_mirror_publication)
        except check.Refusal as exc:
            result = dict(code=str(exc))
        except (ValueError, RecursionError, artifacts.UpdateError):
            result = dict(code='invalid_manifest')
        except OSError:
            result = dict(code='file_unavailable')
        with self._condition:
            self._checking = self._downloading = False
            self._condition.notify_all()
            if self._closed or generation != self._generation:
                return
            # Only a live release lookup binds the signed catalog to the published
            # tag and asset hashes. A cache loaded from disk is not such evidence.
            if lookup:
                self._published = (catalog, None) if catalog else None
                # GitHub's description is unsigned. Keep it separate from
                # the signed catalog and the on-disk verification record.
                if catalog and release_notes:
                    result['release_notes'] = release_notes
            elif result['code'] == 'catalog_unpublished':
                self._published = None
            self._mirror = None
            self._pins = result.pop('_pins', None)
            if self._pins and result.get('macos_verified') and self._published != (catalog, self._pins[0]):
                self._pins = None
            if self._pins and self._host is not None:
                result['install_token'] = secrets.token_hex(16)
                if result.get('macos_verified'):
                    result['code'] = 'macos_image_ready'
            self._result = result
            # Package actions never extend remote freshness or replace the pinned state file.
            if lookup and catalog:
                self._state.update(highest=result['version'], catalog=catalog)
            elif not remote and cached is None and not downloading:
                # A repeat signature check must not renew a one-shot publication.
                matched = result.get('macos_verified') and self._pins
                self._state.update(checked_at=self._state['remote_at'] if matched else int(self._clock()),
                                   catalog=catalog)
            else:
                return
            try:
                profile._write_json(self._path, self._state)
            except OSError:
                if lookup:
                    self._state['catalog'] = None
                    self._result = {'code': 'file_unavailable'}
                self._result['save_failed'] = True

    def _reset(self, state):
        self._generation += 1
        self._state = state
        self._result = {}
        self._mirror = self._pins = self._published = None
        self._condition.notify_all()

    def action(self, payload):
        with self._condition:
            if self._closed or self._pending:
                raise ValueError('closed')
            if (set(payload) == {'action', 'enabled'} and payload['action'] in ('catalog-configure', 'catalog-remote')
                    and type(payload['enabled']) is bool):
                remote = payload['enabled'] and payload['action'] == 'catalog-remote'
                state = dict(self._state, enabled=payload['enabled'], remote=remote)
                reset = not state['enabled'] or remote != self._state['remote']
                if reset:
                    state.update(checked_at=state['remote_at'] if remote else None, catalog=None)
                if state == self._state and state['enabled']:
                    return
                try:
                    profile._write_json(self._path, state)
                except OSError:
                    if state['enabled']:
                        raise ValueError('preferences unavailable') from None
                    # Stop immediately even when we cannot persist the user's opt-out.
                    self._reset(state)
                    raise ValueError('preferences unavailable') from None
                if reset:
                    self._reset(state)
                self._state = state
                self._schedule()
                return
            expected = cached = None
            combined = _DOWNLOAD_ACTIONS.get(payload.get('action'))
            downloading = bool(combined) or payload.get('action') == 'catalog-download'
            native = combined or _NATIVE_ACTIONS.get(payload.get('action'))
            if downloading or native or payload.get('action') == 'catalog-preview':
                fields = {'version', 'sha256'}
                if downloading or native:
                    fields.update(('artifact', 'size', 'key_id'))
                    if payload.get('confirm') is not True or type(payload.get('size')) is not int:
                        raise ValueError('confirmation required')
                keys = fields | ({'action', 'confirm'} if downloading or native else {'action'})
                status = self.status()
                if combined:
                    keys.add('confirm_signature')
                    if not status.get('signature_download') or payload.get('confirm_signature') is not True:
                        raise ValueError('signature confirmation required')
                if (set(payload) != keys or not status['available']
                        or (native and not status['artifact'].endswith(native))
                        or (native and not combined and not status['package_verified'])
                        or any(payload[key] != self._result[key] for key in fields)):
                    raise ValueError('invalid catalog selection')
                expected = self._state['catalog'], status['artifact']
            elif payload != {'action': 'catalog-check'}:
                raise ValueError('invalid catalog action')
            elif self._state['remote']:
                if not self.status().get('cached'):
                    raise ValueError('no recent catalog')
                cached = self._state['catalog']  # A manual check cannot initiate a remote request.
            if not self._checking:
                self._checking = True
                self._downloading = downloading
                threading.Thread(target=self._fetch, args=(self._generation,),
                                 kwargs={'expected': expected, 'cached': cached,
                                         'downloading': downloading, 'native': bool(native)},
                                 name='desktop-catalog', daemon=True).start()


class DesktopUpdates(version_notice.VersionNotice):
    """Two independent opt-ins on the existing authenticated version-notice endpoint."""

    def __init__(self, data, *, clock=time.time, current_version=PRODUCT_VERSION, transport=None):
        super().__init__(data, clock=clock, current_version=current_version, transport=transport)
        self.catalog = _Catalog(data, clock=clock, current_version=current_version, transport=transport)
        self.own = None

    def start(self):
        if self.own is None:
            super().start()
        self.catalog.start()

    def bind(self, updater):
        """The installed application updates itself. Its own daily question replaces the one of the notice."""
        with self._condition:
            asked = self._state['enabled']
            self._port = self.catalog._port = updater.port
            self.own, self._started = updater, False
            self._state = dict(self._state, enabled=False)
            self._generation += 1
            self._condition.notify_all()
        if asked:                       # On the disk as well, or the old question comes back with every start.
            updater.take_over()
            with suppress(OSError):
                profile._write_json(self._path, self._state)
        updater.confirm()
        updater.run()

    def word(self):
        return None if self.own is None else self.own.word()

    def close(self):
        if self.own is not None:
            self.own.close()
        self.catalog.close()
        super().close()

    def status(self):
        from proxy_workbench.delivery import fallback_sources, spare_note
        fb = fallback_sources.load_settings(self._path.parent)
        fb_snap = fallback_sources.diagnostic_snapshot(self._path.parent).get('updates') or {}
        status = dict(super().status(), catalog=self.catalog.status(),
                      fallback=dict(enabled=fb['enabled'], custom_mirror=fb['custom_mirror'],
                                    spare_configured=spare_note.configured(),
                                    source=fb_snap.get('source', ''),
                                    source_verified=fb_snap.get('verified', '')))
        return status if self.own is None else dict(status, own=self.own.status())

    def action(self, payload):
        if isinstance(payload, dict) and payload.get('action') == 'self-fallback':
            if (set(payload) > {'action', 'enabled', 'mirror'}
                    or type(payload.get('enabled')) is not bool
                    or ('mirror' in payload and type(payload['mirror']) is not str)):
                raise ValueError('invalid update action')
            if self.own is not None:
                self.own.action(payload)
            else:
                from proxy_workbench.delivery import fallback_sources
                fallback_sources.save_settings(self._path.parent, enabled=payload['enabled'],
                                               custom_mirror=payload.get('mirror', ''))
            return self.status()
        if self.own is not None and isinstance(payload, dict) and str(payload.get('action')).startswith('self-'):
            self.own.action(payload)
            return self.status()
        if isinstance(payload, dict) and payload.get('action') in (
                'catalog-mirror-plan', 'catalog-mirror-fetch', 'catalog-mirror-check', 'catalog-mirror-stage'):
            self.catalog.request_mirror(payload)
            return self.status()
        if isinstance(payload, dict) and payload.get('action') == 'catalog-restore':
            self.catalog.request_restore(payload)
            return self.status()
        if isinstance(payload, dict) and payload.get('action') in ('catalog-install-windows', 'catalog-open-macos'):
            self.catalog.request_install(payload)
            return self.status()
        if isinstance(payload, dict) and payload.get('action') in (
                'catalog-configure', 'catalog-remote', 'catalog-check', 'catalog-preview', 'catalog-download',
                *_NATIVE_ACTIONS, *_DOWNLOAD_ACTIONS):
            self.catalog.action(payload)
            return self.status()
        return super().action(payload)
