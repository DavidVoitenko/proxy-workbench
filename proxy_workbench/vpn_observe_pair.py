"""Read-only continuity checks for the Desktop's opt-in two-sample run."""
from __future__ import annotations

from contextlib import contextmanager
import sys
import threading
import time

from . import host_vpn, host_vpn_panel
from .host_vpn_linux import NetworkManager, profile_uuid
from .vpn_observe import ObservationError
from .vpn_restore import RestoreJournal


def _check(condition):
    if not condition:
        raise ObservationError('run_expired')


class ProfileWatch:
    """One selected, inactive profile followed by exactly one owned activation.

    There is no watcher thread. The tab requests the second phase on a
    successful Desktop connect. Neither that event nor its UUID is evidence.
    """

    ttl = 120

    def __init__(self, app, uuid):
        self.app = app
        self.uuid = profile_uuid(uuid)
        self.wall, self.mono = time.time(), time.monotonic()
        self.activation = None
        with app.mutex:
            self.gateway = host_vpn_panel._local(app)
            self.generation = getattr(app, '_host_vpn_generation', 0)
            self.lock = app.__dict__.setdefault('_host_vpn_lock', threading.Lock())
            self.guard = app.vpn_preview.delivery
            self.network = self.guard.state()
        self.revision = self._read(False)

    def _current(self):
        elapsed = time.monotonic() - self.mono
        _check(0 <= elapsed < self.ttl and abs(time.time() - self.wall - elapsed) < 1)
        with self.app.mutex:
            _check(host_vpn_panel._local(self.app) is self.gateway
                   and getattr(self.app, '_host_vpn_generation', 0) == self.generation
                   and not self.app.vpn_preview.closed and self.app.vpn_preview.delivery is self.guard)
        blockers, status = RestoreJournal._network_blockers(self.guard)
        _check(not blockers and status['state'] in (None, 'satisfied')
               and self.guard.state() == self.network and self.guard.matches_revision(self.network['revision']))

    def _read(self, connected):
        self._current()
        _check(self.lock.acquire(blocking=False))
        try:
            if sys.platform == 'darwin':
                revision, activation = self._mac(connected)
            else:
                revision, activation = self._linux(connected)
        finally:
            self.lock.release()
        self._current()
        if connected:
            _check(activation is not None and (self.activation is None or activation == self.activation))
            self.activation = activation
        return revision

    def verify(self, phase):
        _check(self._read(phase == 'after') == self.revision)

    @contextmanager
    def observe_activation(self, review, manager, directory):
        """Called under both Linux locks, around a separately confirmed connect.

        Nothing here can authorize a change. Failures invalidate only this pair.
        Never infer a revision transition from a later receipt or a UI event.
        """
        profile = review.profile
        # Fail closed even if the request times out and finishes later.
        original, self.revision = self.revision, None
        matched = (self.activation is None and review.saved is None
                   and original == (manager.identity, profile, review.version))
        try:
            self._current()
        except Exception:
            matched = False
        before = None
        if matched and profile.kind == 'wireguard':
            try:
                from .wireguard_register import registration_settings
                before, _ = registration_settings(manager.identity, profile)
            except Exception:
                # Missing optional libnm bindings: only exact versions qualify.
                pass
        started = int(time.time())
        yield
        if not matched:
            return
        try:
            self._current()
            saved = host_vpn._load(directory)
            _check(saved is not None and saved.manager == manager.identity and saved.profile == profile)
            version = manager.profile_version(profile)
            if version != review.version:
                # NetworkManager 1.52 can advance VersionId once while loading
                # WireGuard keys. Compare all non-secret settings except last use.
                _check(before is not None and version == review.version + 1)
                after, stamp = registration_settings(manager.identity, profile)
                _check(before == after and type(stamp) is int and started <= stamp <= time.time()
                       and manager.profile_version(profile) == version)
        except Exception:
            return
        self.activation = saved
        self.revision = (manager.identity, profile, version)

    def _linux(self, connected):
        manager = NetworkManager()
        with host_vpn._runtime(create=False) as directory:
            saved = host_vpn._load(directory)
            profile = manager.profiles().get(self.uuid)
            _check(profile is not None)
            manager.check_saved(profile)
            version = manager.profile_version(profile)
            active, other = manager.active()
            _check(not other and manager.profile_version(profile) == version)
            if connected:
                _check(saved is not None and saved.manager == manager.identity and saved.profile == profile
                       and active == {saved: 'activated'})
            else:
                _check(not active and saved is None)
        return (manager.identity, profile, version), saved

    def _mac(self, connected):
        from .host_vpn_macos import desktop_snapshot

        holder = getattr(self.app, '_host_vpn_holder', None)
        # Both selectors are read-only preflight checks of the preferences
        # signature. The second additionally checks the live holder's stamp.
        if not connected:
            _check(holder is None or holder.ended.is_set())
            return desktop_snapshot(holder, 'connect', self.uuid), None
        _check(holder is not None and holder.uuid == self.uuid
               and holder.generation == self.generation and holder.revision == self.revision)
        view = desktop_snapshot(holder)
        _check(view['ownership'] == 'ok' and view['active_profiles'] == 1
               and all(row['state'] == 'inactive' or (
                   row['uuid'] == self.uuid and row['managed_by_workbench'] is True
                   and row['state'] == 'activated') for row in view['profiles']))
        return desktop_snapshot(holder, 'disconnect', self.uuid), (holder, holder.stamp)
