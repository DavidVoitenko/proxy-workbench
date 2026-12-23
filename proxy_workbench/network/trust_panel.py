"""Owner-only controls for the Preview's existing advisory network tracker."""
from __future__ import annotations

from contextlib import nullcontext
import os
from pathlib import Path
import secrets
import stat
import sys
import threading
import time

from .trusted import networks as tn
from proxy_workbench.vpn.devices.android_usb import DesktopCheck
from .trusted.modems_desktop import DesktopModems
from proxy_workbench.vpn.exits import VpnError


_LIVE = {'darwin': 'macos', 'win32': 'windows', 'linux': 'networkmanager'}
_WIFI = ('macos', 'windows')
_RETURN_DELAY = 1.0
_LIVE_INTERVAL = 10


def _private(path):
    """Take a bounded snapshot of one fixed, single-link file in the application folder."""
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise VpnError('unsafe_file')
    raw = tn._read(path)
    after = path.lstat()
    if (not os.path.samestat(info, after) or info.st_mtime_ns != after.st_mtime_ns
            or info.st_ctime_ns != after.st_ctime_ns or info.st_size != len(raw)):
        raise VpnError('changed_file')
    return raw


def _label(policy, snapshot):
    # Labels and pinned profile IDs from CLI-created rules remain local.
    used = {rule['label'].casefold() for rule in policy.summary()}
    for index in range(1, tn.MAX_NETWORKS + 2):
        # Even a one-byte SSID such as 'e' must have an unrelated label.
        for prefix in ('Network', 'Rule', 'Link'):
            name = f'{prefix} {index}'
            if name.casefold() in used:
                continue
            if snapshot.name and snapshot.name.strip().casefold() in name.casefold():
                continue
            return name
    raise VpnError('label_unavailable')


class _NetworkLimit:
    """One session-only restriction on one previously confirmed operation."""

    def __init__(self, panel, identity):
        self.panel = panel
        self.identity = identity
        self.tracker, self.label = identity[:2]
        self.wall, self.mono = self.tracker._now()
        self.expired = False

    def remaining(self):
        wall, mono = self.tracker._now()
        left = 3600 - max(wall - self.wall, mono - self.mono)
        if wall < self.wall or mono < self.mono or left <= 0:
            self.expired = True
        return 0 if self.expired else left

    def allowed(self):
        # Schedule already owns its own lock. Never take the panel lock
        # here: the watcher may be waiting for Preview to close a delivery.
        panel = self.panel
        try:
            with panel.guard._lock, self.tracker._lock:
                if panel.guard._tracker is not self.tracker or not self.remaining():
                    return False
                panel._policy(self.tracker)
                state = self.tracker.status()
                return self._matches(panel._network_identity(self.tracker, state, port=self))
        except (OSError, ValueError, RuntimeError):
            return False

    def _matches(self, identity):
        return identity == self.identity


def _current_port(desk):
    """Only the live, finite, single-device meter can own a port restriction."""
    from proxy_workbench.gateway.listener_usage import ListenerUsage
    from proxy_workbench.proxies.own.gateway import PersonalListener

    listener = getattr(desk, 'listener', None)
    usage = getattr(desk, '_listener_usage', None)
    if (isinstance(listener, PersonalListener) and isinstance(usage, ListenerUsage)
            and not desk.closed and not listener._closed and listener.thread.is_alive()
            and listener.listen_host == '127.0.0.1' and not listener.lan and not listener.token
            and not listener.gateway.shutting_down and listener.gateway.traffic_budget is not None
            and listener.server is listener.gateway._grant_server
            and usage.controls_port(usage.device, listener.gateway._grant_guard)):
        return listener


class _PortLimit(_NetworkLimit):
    """A network hold can only clear its own pause, never the phone's."""

    def __init__(self, panel, identity, listener, networks):
        super().__init__(panel, identity)
        self.listener = listener
        self.networks = networks
        self.returns = ()
        self.guest = self.label is None and identity[2][0] == 'wifi'
        self.all_guests = False
        self.suspended = None
        self.paused = False
        self.revocation = secrets.token_hex(16)
        self.routes = {}
        self.mixed = False
        self.active_network = identity
        self.native_return = None
        self.native_review = None
        self.switching = False
        self.settling = False
        self.route_sample = None
        self.recheck_at = None
        self.last_wifi_attempt = None
        self.extra_wifi_check = False
        self.deadline = None

    def remaining(self):
        left = super().remaining()
        if self.deadline is not None:
            wall, mono = self.deadline
            left = min(left, wall - time.time(), mono - time.monotonic())
            if left <= 0:
                self.expired = True
                return 0
        return left

    def pin_deadline(self):
        guard = self.listener.gateway._grant_guard
        wall = guard._expires_at
        hours = guard.time_remaining()
        mono = time.monotonic() + min(wall - time.time(), hours if hours is not None else 3600)
        if self.deadline:
            wall, mono = min(wall, self.deadline[0]), min(mono, self.deadline[1])
        self.deadline = wall, mono

    @property
    def auto(self):
        return bool(self.returns) and self.suspended is None

    def observed_since_pause(self):
        seq, wall = self.suspended
        return (self.tracker._last_seq > seq and self.tracker._last_observed is not None
                and self.tracker._last_observed >= wall)

    def includes(self, identity, *, returning=False):
        selected = self.returns if returning else self.networks
        # A guest exception only applies to an unlabelled Wi-Fi identity
        # from _network_identity. Retain the actual association in the
        # stability samples so two different hotspots cannot confirm each other.
        return identity in selected or bool(
            self.all_guests and selected and identity and identity[0] is self.tracker
            and identity[1] is None and identity[2][0] == 'wifi')

    def _matches(self, identity):
        # The grant monitor calls allowed() off the listener loop before
        # attempting a return. A stay-only connection cannot clear a pause.
        return self.auto and self.includes(identity, returning=True) and self._right_exit(identity)

    def reset_route(self):
        # A host event or observation gap invalidates even a pending first
        # reading. The same association can come back on a new timeline.
        self.route_sample = self.recheck_at = None
        self.extra_wifi_check = False
        self.settling = True

    def interrupt_unverified_wifi(self, snapshot, path):
        # Preview can wait for active deliveries to finish. Invalidate the
        # previous grant check and interrupt clients before that wait, even
        # if the new observation came from an owner-initiated read.
        if not any(item[2][0] == 'wifi' for item in self.networks):
            return
        connection = self.panel._association(self.tracker, snapshot), path
        changed = self.panel.observation and self.panel.observation[3:] != connection
        verified = (snapshot.online is True and snapshot.captive == 'no'
                    and (any(item[2:] == connection for item in self.networks)
                         or self.all_guests and snapshot.medium == 'wifi'
                         and self.tracker.policy.match(snapshot)[1] == 'unknown_network'))
        if (verified and (not self.routes or self.active_network[2:] == connection)
                and not ((self.paused or self.guest) and changed)):
            return
        if changed:
            self.panel.review = None
        self.panel.observation = None
        if self.auto and (not verified or self.guest):
            self.reset_route()
        self.pause()

    def observe_route(self, automatic, started):
        if self.panel.observer != 'networkmanager' or not self.auto:
            return
        with self.tracker._lock:
            identity = self.panel._network_identity(self.tracker, self.tracker.status(), verify_file=False, port=self)
            # Direct observations by the owner keep their existing behavior
            # unless a host event or watcher has already started a hold.
            # A port without exit assignments may stay open on a direct
            # transition between two selected networks.
            # Retain a confirmed candidate until the pending grant check
            # commits. An intervening read may replace it, even by hand.
            if not self.mixed and not self.settling and self.route_sample is None:
                # Mobile recovery always needs two independent readings.
                if not automatic and self.label is not None:
                    return
                if (not self.paused and self.includes(identity)
                        and (not self.routes or identity == self.active_network)):
                    return
            if not self.includes(identity, returning=True):
                self.reset_route()
                return
            revision = self.panel.guard._revision
            previous = self.route_sample
            if (previous is None or previous[:2] != (identity, revision)
                    or self.tracker._now()[0] - previous[2] > tn.MAX_EVENT_AGE):
                self.settling = True
                self.route_sample = identity, revision, self.tracker._last_observed
                # Mixed Wi-Fi/Ethernet exits keep their normal poll interval.
                # Other automatic returns get a prompt independent reread.
                if not self.mixed:
                    now = time.monotonic()
                    # A second Wi-Fi recovery attempt inside one normal
                    # poll interval needs a third independent reading. Keep
                    # just the timestamp across a gap, never the old proof.
                    wifi = identity[2][0] == 'wifi'
                    self.extra_wifi_check = (wifi and self.last_wifi_attempt is not None
                                             and now - self.last_wifi_attempt < _LIVE_INTERVAL)
                    if wifi:
                        self.last_wifi_attempt = now
                    self.recheck_at = now + _RETURN_DELAY
                    if not automatic:
                        self.panel.refresh.set()
                return
            if self.recheck_at is not None and started < self.recheck_at:
                return
            if self.recheck_at is not None and self.tracker._last_observed <= previous[2]:
                # A higher sequence number alone cannot confirm a cached
                # reading. Retry without counting the repeated sample.
                self.recheck_at = time.monotonic() + _RETURN_DELAY
                return
            self.route_sample = identity, revision, self.tracker._last_observed
            if self.extra_wifi_check:
                self.extra_wifi_check = False
                self.recheck_at = time.monotonic() + _RETURN_DELAY
                if not automatic:
                    self.panel.refresh.set()
                return
            self.settling = False
            self.recheck_at = None

    def _right_exit(self, identity):
        # A home connection is part of the reviewed set, but has no exit.
        if self.settling or self.switching:
            return False
        target = self.routes.get(identity)
        return not self.routes or (identity == self.active_network and target is not None
                                   and target.fresh() and target.matches(self.listener.gateway._grant_guard))

    def follow_network(self):
        # Called by the observer only, after permits() has closed admission.
        # Neither the listener loop nor the phone may initiate a change.
        from .trust_routes import switch
        panel = self.panel
        desk = panel.desk
        with desk.lock:
            old = self.listener
            if (old is not _current_port(desk) or old.phone_paused or desk.running or desk.sync.busy
                    or not old.gateway.can_admit_device()):
                return
            with panel.guard._lock, self.tracker._lock:
                if (not self.paused or not self.remaining() or panel.guard._tracker is not self.tracker
                        or not self.auto):
                    return
                identity = panel._network_identity(self.tracker, self.tracker.status())
                if self.settling or identity not in self.returns or self._right_exit(identity):
                    return
                target = self.routes[identity]
                # A host event must still reach this restriction while the
                # desk has closed the old socket and hasn't published its successor.
                self.switching = True
                panel.handoff = self
            try:
                if not target.matches(old.gateway._grant_guard):
                    if not switch(desk, self, target, identity):
                        return
                else:
                    target.resolve(desk, opening=False)
                with panel.guard._lock:
                    self.listener = desk.listener
                    self.pin_deadline()
                    self.active_network = identity
                # Only the existing idle, fresh-grant monitor clears the pause.
            except Exception:
                # A failed settlement or admission can leave no live socket.
                # Never retry automatically or fall back to the previous exit.
                panel.route_failed = True
                with panel.guard._lock:
                    self.pause(permanent=True)
            finally:
                with panel.guard._lock:
                    self.switching = False
                    panel.handoff = None

    def pause(self, *, permanent=False):
        # Called with the delivery lock. Close admission before scheduling
        # cancellation, including when the reading came from the GUI thread.
        if permanent or self.expired or not self.returns:
            self.expired = True
            self.suspended = None
            self.returns = ()
        if not self.auto and (self.settling or self.route_sample is not None and not self.mixed):
            self.reset_route()
        if not self.paused:
            self.paused = True
            if not self.listener._closed:
                try:
                    self.listener.loop.call_soon_threadsafe(self.listener.gateway.interrupt_clients)
                except RuntimeError:
                    # The listener loop can finish concurrently with a host event.
                    if not self.listener.loop.is_closed():
                        raise

    def resume_observation(self):
        # Capture before the off-loop grant and policy reads. Every accepted
        # snapshot is a new tuple, even after returning to the same network.
        with self.panel.guard._lock:
            if self.paused and self.auto:
                return self.panel.observation

    def permits(self, *, resume=None):
        # The listener loop must never take a desk or panel lock, or read
        # files. The watcher invalidates bad readings, including policy loss.
        panel = self.panel
        with panel.guard._lock, self.tracker._lock:
            try:
                identity = panel._network_identity(self.tracker, self.tracker.status(), verify_file=False, port=self)
                valid = (self.remaining() and panel.guard._tracker is self.tracker
                         and _current_port(panel.desk) is self.listener and self.includes(identity)
                         and self._right_exit(identity))
            except (OSError, ValueError, RuntimeError):
                valid = False
            if not valid:
                self.pause()
            elif resume is not None and resume is panel.observation and self._matches(identity):
                self.paused = False
                if not self.mixed:
                    self.route_sample = None
            return not self.paused


class _Panel:
    def __init__(self, app, *, preview=None):
        self.app = app
        self.usb = DesktopCheck(Path(app.data))
        self.modems = DesktopModems()
        self.preview = app.vpn_preview if preview is None else preview
        self.guard = self.preview.delivery
        self.desk = getattr(app, 'personal', None)
        self.schedule = getattr(self.desk, 'schedule', None)
        self.observation = self.review_deadline = None
        # One exact association and route per trusted rule reviewed in the
        # panel. The watcher alone never populates this list or grants consent.
        self.port_choices = {}
        self.exits = {}
        self.route_failed = False
        self.restricted = False
        self.source = Path(app.data) / 'network-snapshot.json'
        self.path = Path(app.data) / 'trusted-networks.json'
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.refresh = threading.Event()
        self.refresh_due = False
        self.port_interruption = self.handoff = None
        self.thread = None
        self.observer = None
        self.watching = False
        self.live_binding = None
        self.live_path = self.wifi_evidence = None
        self.wifi_activation = None
        self.problem = None
        self.seen = self.observed_revision = self.review = self.revision = None
        self.failed = False

    def _port_limit(self):
        listener = getattr(self.desk, 'listener', None)
        return getattr(getattr(listener, 'gateway', None), 'network_limit', None) or self.handoff

    def interrupt_port(self):
        # Called inside Desktop's delivery hold, before any potentially slow
        # shutdown. Never wait for the observer, a disk read or the desk lock.
        with self.guard._lock:
            limit = self._port_limit()
            if not limit and self.observer not in _WIFI:
                return
            self.port_interruption = (self.guard._revision, time.time())
            self.observation = None
            if limit:
                limit.pause()
                if self.observer == 'networkmanager' and limit.returns:
                    limit.reset_route()
                limit.native_return = None
                if self.observer == 'windows' and self.guard._network_state in ('captive_portal', 'requires_connection'):
                    limit.native_review = 'captive_portal'
            # Native Wi-Fi can report a roam with no other path change. Invalidate
            # even a manual reading before the next review, including a read
            # already between its revision check and tracker.observe().
            tracker = self.guard._tracker
            if (self.observer in _WIFI and tracker is not None and not self.guard._sleeping
                    and self.guard._reason == 'network'):
                with tracker._lock:
                    tracker._floor = self.port_interruption[1]
                    tracker._hold('no_snapshot', tracker._last_mono)

    def refresh_port(self):
        with self.guard._lock:
            limit = self._port_limit()
            if ((self.observer in _WIFI or limit and limit.returns)
                    and self.watching and not self.guard._sleeping and not self.guard._failed):
                if self.guard._stopping:
                    # The watcher can be closing deliveries after its own
                    # reading. Keep this request for the end of that reading
                    # instead of waiting for the next periodic one.
                    self.refresh_due = True
                else:
                    self.refresh.set()

    def _tracker(self):
        with self.guard._lock:
            tracker = self.guard._tracker
        if tracker is not None and tracker.mode != 'operator':
            raise VpnError('sample_mode')
        return tracker

    def _read_policy(self, expected):
        # Called under the delivery lock, including the final check before
        # a policy write. A damaged or unreadable file also breaks consent.
        try:
            policy = tn.TrustPolicy.loads(_private(self.path))
            if expected is not None and policy.dumps() != expected.dumps():
                raise VpnError('policy_changed')
            return policy
        except (OSError, ValueError, RuntimeError) as error:
            missing = isinstance(error, FileNotFoundError)
            if missing and (expected is None or not expected.summary()):
                return None
            limit = self._port_limit()
            if limit:
                limit.pause(permanent=True)
            if missing:
                raise VpnError('policy_changed') from None
            raise

    def _policy(self, tracker):
        expected = tracker.policy if tracker is not None else None
        return self._read_policy(expected) or expected

    def _windows_events(self):
        host = getattr(self.app, '_desktop_host', None)
        return getattr(getattr(host, 'observer', None), '_windows_events', None)

    def _watch_roaming(self, enabled):
        # Windows can restrict roaming notifications to location-authorized
        # apps. Subscribe only for the opted-in live watcher.
        events = self._windows_events()
        if events is not None:
            events.watch_roaming(enabled)

    def _return_hint(self, tracker, snapshot, path):
        # NCSI is aggregate. Require the exact single-interface route and
        # association already reviewed for this listener. Never turn a full
        # hint into a statement on behalf of the operator or the tracker.
        with self.guard._lock:
            limit = self._port_limit()
            if not limit or not limit.auto or not self.watching or limit.tracker is not tracker:
                return None
            if (limit.native_review or not (limit.paused or limit.native_return)
                    or self.guard._network_state != 'internet_access' or self.guard._connectivity_locked()[0] is not True
                    or limit.active_network not in limit.returns
                    or limit.active_network[2:] != (self._association(tracker, snapshot), path)):
                return None
            events = self._windows_events()
        if events:
            token = events.confirm_internet()
            if token is not None:
                return limit, token

    def _wifi_read(self, seq, tracker, delivery, statement):
        """Combine passive association data with a short-lived, explicit owner statement."""
        reader = tn.current_windows_wifi if sys.platform == 'win32' else tn.current_mac_wifi
        raw, path = reader(seq=seq)
        if self.watching and self.observer == 'windows' and not self.stop.is_set():
            # Includes opt-in at startup, before Desktop adopted this app.
            self._watch_roaming(True)
        snapshot = tn.parse_event(raw)
        if (snapshot.medium != 'wifi' or not snapshot.name or len(snapshot.anchors) != 1
                or snapshot.type != 'snapshot' or snapshot.seq != seq or not path):
            raise VpnError('network_ambiguous')
        # A host restriction takes priority over an operator statement.
        if snapshot.captive == 'yes' or delivery['network_state'] == 'captive_portal':
            return dict(raw, online=False, captive='yes'), path, None
        if delivery['network_online'] is False:
            return dict(raw, online=False, captive='no'), path, None
        evidence = None
        if tracker is not None:
            with tracker._lock:
                state = tracker.status()
                wall, mono = tracker._now()
                name, anchors = tracker.policy._keys(snapshot)
                same = (tracker._last_observed is not None and path == self.live_path
                        and self.live_binding == ('wifi', name, frozenset(anchors))
                        and self.seen == tracker._last_seq and self.observed_revision == delivery['revision']
                        and state.get('ref') == tracker._ref(snapshot)
                        and -tn.MAX_FUTURE_SKEW <= wall - tracker._last_observed <= tn.MAX_EVENT_AGE)
                if same and statement is not None:
                    evidence = (statement, mono + tn.STATE_TTL)
                elif same and self.wifi_evidence and mono < self.wifi_evidence[1]:
                    evidence = self.wifi_evidence
        if evidence is None:
            return dict(raw, online=None, captive='unknown'), path, None
        online = evidence[0] == 'online'
        return dict(raw, online=online, captive='no' if online else 'yes'), path, evidence

    def _observe(self, automatic, *, live=False, statement=None, usb=None):
        with self.guard._lock:
            interruption = self.port_interruption
        tracker = self._tracker()
        path = evidence = hint = activation = None
        started = time.monotonic()
        if live:
            delivery = self.guard.state()
            if delivery['sleeping']:
                raise VpnError('asleep')
            seq = 1
            if tracker is not None:
                with tracker._lock:
                    seq = tracker._last_seq + 1
            if _LIVE.get(sys.platform) in _WIFI:
                raw, path, evidence = self._wifi_read(seq, tracker, delivery, statement)
            else:
                from .trusted import networks_linux as trusted_networks_linux
                if usb is None:
                    raw, path = tn.current_network(seq=seq, with_path=True)
                else:
                    raw, path = trusted_networks_linux.snapshot(seq, with_path=True, usb=usb)
                if isinstance(path, trusted_networks_linux.WifiActivation):
                    # The reviewed rule can still match after reconnecting.
                    # Only the current run of good readings must start over.
                    activation, path = path, None
                # The delivery guard compares tracker references, not paths.
                # Give distinct mobile profiles distinct private references
                # even when both need protection and neither has an SSID.
                if raw.get('medium') == 'cellular' and type(path) is bytes and len(path) == 32:
                    raw = dict(raw, name=path.hex()[:32])
            if (not self.guard.matches_revision(delivery['revision']) or self._tracker() is not tracker
                    or evidence and self.guard.state()['network_online'] is False):
                raise VpnError('stale_review')
        else:
            raw = _private(self.source)
        # Read the policy after the potentially slow native or file read.
        with self.guard._lock:
            policy = self._policy(tracker)
        snapshot = tn.parse_event(raw)
        if snapshot.type != 'snapshot':
            raise VpnError('sample_mode')
        if automatic and tracker is not None and self.seen is not None and snapshot.seq <= self.seen:
            self._check_repeated_file(tracker, snapshot)
            return
        if interruption and snapshot.observed_at < interruption[1]:
            return
        if self.stop.is_set():
            raise VpnError('unavailable')
        if (live and self.observer == 'windows' and not evidence and statement is None
                and snapshot.captive == 'unknown'):
            hint = self._return_hint(tracker, snapshot, path)
            if hint and not self.guard.matches_revision(delivery['revision']):
                raise VpnError('stale_review')
        if tracker is None:
            if self.guard.state()['sleeping']:
                raise VpnError('asleep')
            tracker = tn.NetworkTracker(policy or tn.TrustPolicy.new())
            self.preview.attach_network_tracker(tracker)
        if live and self.observer == 'networkmanager':
            with self.guard._lock:
                limit = self._port_limit()
                reconnected = (activation is not None and self.wifi_activation is not None
                               and activation != self.wifi_activation and self.observation is not None
                               and self.observation[3] == self._association(tracker, snapshot))
                if reconnected:
                    self.observation = self.review = None
                    if limit and limit.tracker is tracker:
                        limit.pause()
                        if limit.auto:
                            limit.reset_route()
                elif limit and limit.tracker is tracker:
                    limit.interrupt_unverified_wifi(snapshot, path)
            if reconnected:
                # Close the old deliveries before accepting an otherwise
                # identical reading, just like a native network signal.
                self.guard.interrupt('network', self.preview.close)
        result = self.preview.observe_network(raw)
        if result.outcome == 'accepted':
            self.observer = _LIVE[sys.platform] if live else 'file'
            if live:
                name, anchors = tracker.policy._keys(snapshot)
                self.live_binding = (snapshot.medium, name, frozenset(anchors))
                self.live_path = path
                if self.observer in _WIFI:
                    self.wifi_evidence = evidence
                    tracker.limit_observation(result.seq, evidence[1] if evidence else None)
            # The tracker itself can rotate the delivery revision. Check the
            # host event separately so a racing read cannot inherit a wake.
            with self.guard._lock:
                if self.port_interruption != interruption or self.guard._stopping or self.stop.is_set():
                    raise VpnError('stale_review')
                self.port_interruption = None
                self.seen = result.seq
                self.observed_revision = self.guard._revision
                self.failed = False
                self.problem = None
                association = self._association(tracker, snapshot)
                if self.observation and self.observation[3:] != (association, path):
                    # An A → B → A route change can leave the tracker ref and
                    # delivery revision untouched between two panel requests.
                    self.review = None
                self.observation = (tracker, result.seq, self.observed_revision, association, path)
                self.wifi_activation = activation
                limit = self._port_limit()
                if limit:
                    limit.observe_route(automatic, started)
                if limit and self.observer == 'windows':
                    limit.native_return = None
                    if snapshot.captive == 'yes':
                        limit.native_review = 'captive_portal'
                    elif limit.active_network[2:] != (association, path):
                        limit.native_review = limit.native_review or 'network_changed'
                    elif statement == 'online' and evidence:
                        limit.native_review = None
                    elif hint and hint[0] is limit:
                        limit.native_return = hint[1]
            self._notify_limits()
            return snapshot
        elif live or result.reason != 'stale_event':
            raise VpnError('snapshot_unavailable')
        else:
            self._check_repeated_file(tracker, snapshot)

    def _check_repeated_file(self, tracker, snapshot):
        # A stale sequence cannot supply a new decision. An altered file
        # also cannot keep an earlier approval alive until the age cutoff.
        with self.guard._lock, tracker._lock:
            if not self.observation or self._same_snapshot(tracker, snapshot):
                return
            self.observation = None
        self._notify_limits()

    def _same_snapshot(self, tracker, snapshot):
        observed, seq, _, association, _ = self.observation
        return (observed is tracker and snapshot.type == 'snapshot' and snapshot.seq == seq
                and snapshot.observed_at == tracker._last_observed and snapshot.captive == 'no'
                and snapshot.online is True and self._association(tracker, snapshot) == association)

    def _missing(self):
        # A broken feed must not leave the previous network trusted. Only
        # interrupt once, and only for a baseline this observer established.
        if self.failed or self.seen is None or self.stop.is_set():
            return
        self.failed = True
        self._notify_limits()
        with self.guard._lock:
            tracker = self.guard._tracker
            if tracker is None or self.guard._sleeping or self.guard._stopping:
                return
            with tracker._lock:
                if tracker._last_seq != self.seen or tracker.mode != 'operator':
                    return
                tracker._hold('snapshot_unavailable', tracker._last_mono)
        self.guard.interrupt('network', self.preview.close)

    def _live(self, automatic, *, statement=None, usb=None):
        try:
            return self._observe(automatic, live=True, statement=statement, usb=usb)
        except (OSError, ValueError, RuntimeError) as error:
            self.problem = ('ambiguous' if isinstance(error, VpnError) and error.code == 'network_ambiguous'
                            else 'hidden' if isinstance(error, VpnError) and error.code == 'wifi_hidden'
                            else 'asleep' if isinstance(error, VpnError) and error.code == 'asleep'
                            else 'unavailable')
            self.live_path = self.wifi_evidence = None
            self.review = self.live_binding = None
            self._missing()
            return None

    def _start_watch(self, observer):
        self.observer = observer
        self.watching = True
        if observer == 'windows' and self.live_path:
            self._watch_roaming(True)
        if self.thread is None:
            self.thread = threading.Thread(target=self.watch, name='network-trust', daemon=True)
            self.thread.start()

    def watch(self):
        while not self.stop.is_set():
            recheck_at = None
            delay = _LIVE_INTERVAL if self.observer in _LIVE.values() else 2
            with self.guard._lock:
                limit = self._port_limit()
                if (self.watching and limit and limit.auto and limit.recheck_at is not None
                        and not self.guard._sleeping and not self.failed):
                    recheck_at = limit.recheck_at
                    delay = max(0.1, recheck_at - time.monotonic())
            woke = self.refresh.wait(delay)
            stale = False
            while not woke and not self.stop.is_set() and recheck_at is not None:
                remaining = recheck_at - time.monotonic()
                if remaining <= 0:
                    break
                with self.guard._lock:
                    limit = self._port_limit()
                    if (not self.watching or not limit or not limit.auto
                            or limit.recheck_at != recheck_at or self.guard._sleeping or self.failed):
                        stale = True
                        break
                woke = self.refresh.wait(max(0.001, remaining))
            if stale:
                continue
            self.refresh.clear()
            with self.lock:
                if not self.watching or self.stop.is_set() or self.guard.state()['sleeping']:
                    continue
                try:
                    if self.observer in _LIVE.values():
                        self._live(True)
                    else:
                        self._observe(True)
                except (OSError, ValueError, RuntimeError):
                    try:
                        self._missing()
                    except (OSError, ValueError, RuntimeError):
                        self.failed = True
            with self.guard._lock:
                due, self.refresh_due = self.refresh_due, False
            if due:
                self.refresh_port()

    def _candidate(self, tracker, state):
        if not tracker or state['reason'] != 'unknown_network' or self.failed:
            return None
        try:
            snapshot = tn.parse_event(_private(self.source))
        except (OSError, ValueError):
            return None
        wall, _ = tracker._now()
        if (snapshot.type != 'snapshot' or snapshot.medium not in tn.TRUSTABLE
                or not snapshot.anchors or snapshot.online is not True or snapshot.captive != 'no'
                or snapshot.medium == 'wifi' and not snapshot.name
                or not -tn.MAX_FUTURE_SKEW <= wall - snapshot.observed_at <= tn.MAX_EVENT_AGE
                or snapshot.seq != tracker._last_seq or snapshot.observed_at != tracker._last_observed
                or tracker._ref(snapshot) != state['ref']):
            return None
        return snapshot

    def _notify_limits(self):
        limit = self._port_limit()
        if limit and self.observer == 'networkmanager' and (self.failed or not self.watching):
            with self.guard._lock:
                limit.reset_route()
        if limit and not limit.permits() and limit.routes and limit.auto:
            limit.follow_network()
        self._wake_schedule()

    def _wake_schedule(self):
        if self.restricted:
            self.schedule.wake.set()

    @staticmethod
    def _association(tracker, snapshot):
        name, anchors = tracker.policy._keys(snapshot)
        return snapshot.medium, name, frozenset(anchors)

    def _network_identity(self, tracker, state, *, verify_file=True, port=None, port_review=False):
        """Require the entire association reviewed by the owner, including the route when available."""
        if (not self.watching or self.stop.is_set() or self.preview.closed or self.failed or self.problem
                or tracker.mode != 'operator' or not self.observation
                or self.guard._sleeping or self.guard._stopping or self.guard._failed
                or self.guard._connectivity_locked()[0] is False or tracker._last_observed is None
                or not -tn.MAX_FUTURE_SKEW <= tracker._now()[0] - tracker._last_observed <= tn.MAX_EVENT_AGE):
            return None
        observed, seq, revision, association, path = self.observation
        if observed is not tracker or seq != tracker._last_seq or revision != self.guard._revision:
            return None
        if state['state'] != 'trusted':
            # Only the existing personal port can use an untrusted
            # connection. A name-only match must never qualify as a guest.
            if ((port_review or isinstance(port, _PortLimit) and port.label is None)
                    and self.observer == 'networkmanager' and state['state'] == 'protect'):
                if (state['reason'] == 'cellular' and association[0] == 'cellular'
                        and type(path) is bytes and len(path) == 32):
                    return tracker, None, association, path
                if (state['reason'] == 'unknown_network' and association[0] == 'wifi'
                        and association[1] and len(association[2]) == 1 and self.wifi_activation is not None):
                    return tracker, None, association, None
            # Recheck the callback token at admission as well as after the
            # grant read. An OS restriction can be queued before Desktop's
            # interrupt has run. Schedules never use the port exception.
            if (isinstance(port, _PortLimit) and port.auto and not port.native_review and port.native_return
                    and state['reason'] == 'captive_unknown' and self.observer == 'windows'
                    and self.guard._network_state == 'internet_access'
                    and self.guard._connectivity_locked()[0] is True
                    and port.active_network in port.returns and port.active_network[2:] == (association, path)
                    and port.native_return is getattr(self._windows_events(), 'internet_token', None)):
                return port.active_network
            return None
        if verify_file and self.observer == 'file':
            # After a changed or lost file even a verbatim replay needs a
            # new accepted sequence before the schedule can run again.
            try:
                snapshot = tn.parse_event(_private(self.source))
                same = self._same_snapshot(tracker, snapshot)
            except (OSError, ValueError, RuntimeError):
                same = False
            if not same:
                self.observation = None
                return None
        return tracker, state['label'], association, path

    def _plan_rows(self, tracker, state, rules):
        rows, stamp = [], []
        if not self.schedule or self.schedule.closed or not self.schedule.plans:
            return rows, (), None
        try:
            identity = self._network_identity(tracker, state)
        except (OSError, ValueError, RuntimeError):
            identity = None
        indices = {row['label']: i for i, row in enumerate(rules)}
        for index, plan in enumerate(self.schedule.plans.values()):
            if plan['state'] != 'active':
                continue
            limit = plan.get('network_limit')
            remaining = limit.remaining() if limit else None
            matched = bool(identity and (not limit or limit.identity == identity))
            eligible = matched and rules[indices[state['label']]]['profile'] in (None, plan['profile_id'])
            rows.append(dict(index=index, interval_min=plan['interval_min'], count=len(plan['ids']),
                             rule=indices.get(limit.label) if limit and limit.identity else None,
                             remaining=remaining, allowed=bool(remaining and eligible), can_limit=eligible))
            stamp.append((index, plan['id'], limit, bool(remaining), eligible))
        return rows, tuple(stamp), identity

    def _limit_plan(self, payload):
        from proxy_workbench.proxies.own.desk import PersonalError
        schedule = self.schedule
        if not schedule:
            raise VpnError('unavailable')
        # Revalidate the original selection before accepting consent. Avoid
        # holding delivery locks across a desk operation. Recheck the review
        # afterwards in case the connection changed while verifying.
        with schedule.lock, schedule.desk.lock:
            view = self._view({'action': 'status'})
            index = payload['index']
            if (view['revision'] != payload['revision']
                    or not any(p['index'] == index and p['can_limit'] for p in view['plans'])):
                raise VpnError('stale_review')
            plan = list(schedule.plans.values())[index]
            try:
                listing = schedule.desk.handle('list', {})
            except PersonalError:
                raise VpnError('unavailable') from None
            profile = next((p for p in listing.get('profiles', ())
                            if p['storage'] == plan['storage'] and p['id'] == plan['profile_id']), None)
            reason = schedule._verify(plan, listing, profile)
            if reason:
                schedule._pause(plan, reason)
                raise VpnError('stale_review')
            # Seal the restriction before a grant can make this plan runnable.
            # Do file I/O outside the delivery and network tracker locks.
            from proxy_workbench.proxies.own import schedule_saved as personal_schedule_saved
            try:
                personal_schedule_saved.restrict(schedule.desk, plan)
            except PersonalError:
                schedule._pause(plan, 'vault_locked')
                raise VpnError('unavailable') from None
            self._view(payload, approved={profile['id']})

    def _port_row(self, listener, identity, rules):
        positions = {rule['label']: i for i, rule in enumerate(rules)}
        index = positions.get(identity[1]) if identity else None
        if index is not None and rules[index]['profile'] is None:
            self.port_choices[identity[1]] = identity
        if listener is None:
            return None, None
        gateway = listener.gateway
        limit = gateway.network_limit
        private = bool(identity and identity[1] is None)
        private_limit = bool(limit and limit.label is None)
        guest = private and identity[2][0] == 'wifi'
        guest_limit = bool(limit and limit.guest)
        mobile_limit = private_limit and not guest_limit
        eligible = bool((private or index is not None and rules[index]['profile'] is None)
                        and not listener.phone_paused and gateway.can_admit_device()
                        and (not limit or limit.includes(identity)))
        remaining = limit.remaining() if limit else None
        if limit and (not limit.includes(identity) or not remaining):
            limit.pause()
        can_resume = bool(eligible and limit and not limit.paused and not limit.auto)
        suspended = bool(limit and limit.suspended is not None)
        can_continue = bool(suspended and eligible and limit.includes(identity, returning=True)
                            and (self.observer != 'file' or limit.observed_since_pause()))
        choices = ()
        if limit and not limit.expired and not private_limit:
            choices = limit.networks
        elif not limit and eligible and not private:
            choices = tuple(self.port_choices[label] for label in positions
                            if label in self.port_choices and self.port_choices[label][0] is identity[0])
        indices = [positions[item[1]] for item in choices]
        returns = [positions[item[1]] for item in limit.returns] if limit and not private_limit else []
        row = dict(number=listener.port, rule=index, phone=listener.phone_paused,
                   choices=indices if not limit else [], networks=indices if limit else [], returns=returns,
                   can_limit=eligible and not limit and not private, can_resume=can_resume and not private_limit,
                   mobile=mobile_limit, can_limit_mobile=private and not guest and eligible and not limit,
                   can_resume_mobile=mobile_limit and can_resume,
                   guest=guest_limit, all_guests=bool(guest_limit and limit.all_guests),
                   can_limit_guest=guest and eligible and not limit, can_resume_guest=guest_limit and can_resume,
                   suspended=suspended, can_continue=can_continue,
                   remaining=0 if limit and limit.expired else remaining,
                   paused=bool(limit and limit.paused), auto=bool(limit and limit.auto),
                   revocation=limit.revocation if limit and not limit.expired else None)
        saved = next((entry for entry in self.exits.values() if entry.matches(gateway._grant_guard)
                      and entry.fresh()), None)
        row['can_save_exit'] = bool(eligible and not private and not limit and not saved and gateway._asset_cache is None
                                    and len(self.exits) < tn.MAX_NETWORKS)
        row['exit'] = saved.number if saved else None
        row['exits'] = [dict(number=entry.number, port=entry.port) for entry in self.exits.values()
                        if entry.fresh() and entry.document == gateway._grant_guard._destination_document]
        row['can_route'] = bool(can_resume and saved and len(indices) > 1 and gateway._asset_cache is None)
        row['routes'] = ([limit.routes[item].number if item in limit.routes else 'home' for item in choices]
                         if limit and limit.routes else [])
        return row, (listener.phone_binding, listener.port, choices, tuple(returns), eligible,
                     row['can_save_exit'], row['exit'], row['can_route'], tuple(e['number'] for e in row['exits']),
                     row['phone'], row['paused'], row['revocation'], suspended, can_continue)

    def _select_exits(self, payload, port, listener, identity):
        from . import trust_routes as routes
        if (payload['revision'] != self.revision or not port or payload['port'] != port['number']):
            raise VpnError('stale_review')
        try:
            if payload['action'] == 'save-exit':
                if not port['can_save_exit']:
                    raise VpnError('stale_review')
                number = len(self.exits) + 1
                self.exits[number] = routes.capture(self.desk, listener, number)
            else:
                numbers = payload['exits']
                assigned = set(numbers) - {'home'}
                if (not port['can_route'] or payload['rules'] != port['networks']
                        or numbers[port['networks'].index(port['rule'])] not in (port['exit'], 'home')
                        or not assigned <= {entry['number'] for entry in port['exits']}):
                    raise VpnError('stale_review')
                for number in assigned | {port['exit']}:
                    self.exits[number].resolve(self.desk, opening=number != port['exit'])
                limit = listener.gateway.network_limit
                if (not limit.remaining() or identity != self._network_identity(limit.tracker, limit.tracker.status())
                        or not listener.gateway.can_admit_device()):
                    raise VpnError('stale_review')
                limit.pin_deadline()
                limit.active_network = identity
                limit.routes = {item: self.exits[n] for item, n in zip(limit.networks, numbers) if n != 'home'}
                limit.returns = tuple(limit.routes)
                limit.mixed = len({item[2][0] for item in limit.routes}) > 1
                if limit.mixed:
                    limit.route_sample = identity, self.guard._revision, limit.tracker._last_observed
                if identity not in limit.routes:
                    limit.pause()
            self.route_failed = False
            self.review = None
        except Exception:
            raise VpnError('stale_review') from None

    def _select_port(self, payload, port, listener, identity, rules):
        initial = payload['action'] == 'limit-port'
        if (payload['revision'] != self.revision or not port
                or not port['can_limit' if initial else 'can_resume']):
            raise VpnError('stale_review')
        # Older clients confirmed only the one current connection. Never
        # interpret that confirmation as consent for an entire list.
        selected = payload.get('rules', [port['rule']])
        available = port['choices' if initial else 'networks']
        if (payload.get('port', port['number']) != port['number']
                or not set(selected).issubset(available)
                or initial and port['rule'] not in selected
                or not initial and len(available) > 1 and 'rules' not in payload):
            raise VpnError('stale_review')
        if initial:
            networks = tuple(self.port_choices[rules[i]['label']] for i in selected)
            listener.gateway.network_limit = _PortLimit(self, identity, listener, networks)
        else:
            limit = listener.gateway.network_limit
            limit.returns = tuple(item for i, item in zip(available, limit.networks) if i in selected)
        self.review = None

    def _view(self, payload, live_snapshot=None, *, approved=()):
        # Keep DeliveryGuard -> NetworkTracker lock order. Never call Preview.close
        # or observe_network while either lock is held.
        tracker = self._tracker()
        # Match the schedule's order before taking delivery/tracker locks.
        with (self.schedule.lock if self.schedule else nullcontext()), \
                getattr(self.desk, 'lock', nullcontext()), self.guard._lock:
            if self.guard._tracker is not tracker or self.stop.is_set():
                raise VpnError('busy')
            with (tracker._lock if tracker is not None else nullcontext()):
                policy = self._policy(tracker)
                state = tracker.status() if tracker else dict(state='hold', reason='no_snapshot', label=None)
                if (tracker and self.seen is not None and tracker._last_seq == self.seen
                        and self.observed_revision != self.guard._revision):
                    state = dict(state='hold', reason='no_snapshot', label=None)
                rules = policy.summary() if policy else []
                live = self.observer in _LIVE.values()
                ready = not (self.guard._sleeping or self.guard._stopping or self.guard._failed)
                can_confirm = False
                if live:
                    # The review survives a refresh of the same access point.
                    # Never retain its name or MAC between actions.
                    binding = self.live_binding
                    fresh = bool(ready and binding and tracker and not self.failed and not self.problem
                                     and tracker._last_seq == self.seen and self.observed_revision == self.guard._revision
                                     and tracker._last_observed is not None
                                     and binding[0] in tn.TRUSTABLE and binding[2]
                                     and -tn.MAX_FUTURE_SKEW <= tracker._now()[0] - tracker._last_observed
                                     <= tn.MAX_EVENT_AGE)
                    can_trust = fresh and state['reason'] == 'unknown_network'
                    can_confirm = bool(fresh and self.observer in _WIFI and self.live_path
                                       and self.guard._connectivity_locked()[0] is not False and state.get('ref'))
                    candidate = live_snapshot if can_trust else None
                    medium = binding[0] if binding and ready and tracker and tracker._last_seq == self.seen else None
                else:
                    binding = tracker._last_seq if tracker else None
                    candidate = self._candidate(tracker, state) if ready else None
                    can_trust = candidate is not None
                    medium = candidate.medium if candidate else None
                plans, plan_stamp, identity = self._plan_rows(tracker, state, rules)
                listener = _current_port(self.desk)
                if (identity is None and tracker and
                        (state['state'] == 'trusted' or listener and state['reason'] in ('cellular', 'unknown_network'))):
                    identity = self._network_identity(tracker, state, port_review=True)
                limit = listener.gateway.network_limit if listener else None
                if identity is None and limit and limit.native_return and tracker is limit.tracker:
                    identity = self._network_identity(tracker, state, port=limit)
                port, port_stamp = self._port_row(listener, identity, rules)
                if limit and self.observer == 'windows':
                    port['native_return'] = bool(limit.native_return and identity)
                    if limit.paused and not identity and limit.native_review == 'captive_portal':
                        state = dict(state='paused', reason='captive_portal', label=None)
                stamp = (policy.dumps() if policy else None, tracker, self.observer, binding, self.live_path,
                         self.guard._revision, state['state'], state['reason'], can_trust, plan_stamp, port_stamp, identity)
                now = tracker._now()[1] if identity else None
                if self.review != stamp or identity and now >= self.review_deadline:
                    self.review, self.revision = stamp, secrets.token_hex(16)
                    self.review_deadline = now + tn.MAX_EVENT_AGE if identity else None
                if payload['action'] in ('save-exit', 'route-port'):
                    self._select_exits(payload, port, listener, identity)
                    return None
                if payload['action'] == 'continue-port':
                    if (payload['revision'] != self.revision or not port or not port['can_continue']
                            or not listener.gateway.network_limit.observed_since_pause()):
                        raise VpnError('stale_review')
                    # The grant monitor alone may reopen admission. Keep the
                    # original return subset, exit mapping and deadlines.
                    limit.suspended = None
                    if limit.settling:
                        # Only the fresh read made by this confirmation may
                        # start a new check after a suspended recovery.
                        limit.observe_route(False, time.monotonic())
                    self.review = None
                    return None
                if payload['action'] in ('limit-mobile', 'resume-mobile', 'limit-guest', 'resume-guest'):
                    initial = payload['action'].startswith('limit-')
                    field = 'can_' + payload['action'].replace('-', '_')
                    if (payload['revision'] != self.revision or not port or payload['port'] != port['number']
                            or not port[field]):
                        raise VpnError('stale_review')
                    if initial:
                        listener.gateway.network_limit = _PortLimit(self, identity, listener, (identity,))
                    else:
                        limit.returns = (identity,)
                        limit.all_guests = payload.get('scope') == 'all'
                    self.review = None
                    return None
                if payload['action'] in ('limit-port', 'resume-port'):
                    self._select_port(payload, port, listener, identity, rules)
                    return None
                if payload['action'] == 'limit-plan':
                    index = payload['index']
                    if (payload['revision'] != self.revision or not identity
                            or not any(row['index'] == index and row['can_limit'] for row in plans)):
                        raise VpnError('stale_review')
                    plan = list(self.schedule.plans.values())[index]
                    if not tracker.may_enable(plan['profile_id'], approved=approved):
                        raise VpnError('stale_review')
                    plan['network_limit'] = _NetworkLimit(self, identity)
                    self.restricted = True
                    self.review = None
                    self._wake_schedule()
                    return None
                if payload['action'] in ('trust', 'forget'):
                    if payload['revision'] != self.revision or not policy:
                        raise VpnError('stale_review')
                    self.review = self.revision = None
                    if payload['action'] == 'trust':
                        if candidate is None:
                            raise VpnError('snapshot_unavailable')
                        updated = policy.with_network(candidate, label=_label(policy, candidate), vpn=payload['vpn'])
                    else:
                        index = payload['index']
                        if not 0 <= index < len(rules):
                            raise VpnError('unknown_rule')
                        removed = rules[index]['label']
                        updated = policy.without(removed)
                    create = self._read_policy(policy) is None
                    tn._write_policy(self.path, updated, create=create)
                    if tracker:
                        # Forgetting home must not silently add it to the
                        # set of unfamiliar networks allowed to return.
                        if limit and limit.guest:
                            limit.pause(permanent=True)
                        tracker.policy = updated
                        if payload['action'] == 'trust':
                            tracker._classify(candidate, tracker._now()[1])
                        else:
                            self.port_choices.pop(removed, None)
                            if state['label'] == removed:
                                tracker._hold('no_snapshot', tracker._now()[1])
                            if listener:
                                limit = listener.gateway.network_limit
                                if limit and any(item[1] == removed for item in limit.networks):
                                    limit.pause(permanent=True)
                            if self.schedule:
                                for plan in self.schedule.plans.values():
                                    limit = plan.get('network_limit')
                                    if limit and limit.label == removed:
                                        limit.expired = True
                                        limit.identity = None
                                self._wake_schedule()
                    return None
                return dict(
                    watching=self.watching, failed=self.failed, revision=self.revision,
                    live_available=sys.platform in _LIVE, live_platform=_LIVE.get(sys.platform),
                    observer=self.observer, live_problem=self.problem, can_confirm_network=can_confirm,
                    state=state['state'], reason=state['reason'], interruption=self.guard._reason,
                    can_trust=can_trust, medium=medium, plans=plans, port=port, route_failed=self.route_failed,
                    rules=[dict(medium=row['medium'], vpn=row['vpn'], pinned=row['profile'] is not None,
                                current=row['label'] == state['label']) for row in rules])

    def _inspect_mobile(self, port, slot):
        from .trusted.networks_linux import check_selection
        if sys.platform != 'linux' or self.observer != 'networkmanager' or not self.watching:
            raise VpnError('mobile_watch_required')
        with self.desk.lock:
            listener = _current_port(self.desk)
            limit = listener.gateway.network_limit if listener else None
            if not limit or limit.label is not None or limit.guest or listener.port != port:
                raise VpnError('mobile_limit_required')
        # Read through the watcher so a lost path also interrupts traffic.
        # Neither the desk nor the delivery lock may span the D-Bus reads.
        profiles = []
        if self._live(False, usb=profiles) is None:
            raise VpnError('mobile_path_unavailable')
        check_selection(profiles, slot)
        # permits() takes the delivery lock itself.
        with self.desk.lock:
            if listener is not _current_port(self.desk) or listener.gateway.network_limit is not limit:
                raise VpnError('mobile_limit_required')
            if not self.live_path or limit.identity[3] != self.live_path:
                raise VpnError('mobile_path_mismatch')
            if not limit.permits() or listener.phone_paused or not listener.gateway.can_admit_device():
                raise VpnError('mobile_port_paused')
        return dict(matched=True)

    def dispatch(self, payload):
        action = payload['action']
        # Do not queue withdrawal behind a slow NetworkManager read. The
        # desk and delivery locks pin this exact listener. Release both
        # before waiting for the panel lock to render the response.
        if action in ('revoke-port', 'suspend-port'):
            with getattr(self.desk, 'lock', nullcontext()), self.guard._lock:
                if self.stop.is_set() or self.preview.closed:
                    raise VpnError('unavailable')
                listener = _current_port(self.desk)
                limit = listener.gateway.network_limit if listener else None
                if not limit or payload['revocation'] != limit.revocation:
                    raise VpnError('stale_review')
                if action == 'suspend-port':
                    if not limit.auto or not limit.remaining():
                        raise VpnError('stale_review')
                    with limit.tracker._lock:
                        limit.suspended = (limit.tracker._last_seq, limit.tracker._now()[0])
                limit.pause(permanent=action == 'revoke-port')
                self.review = None
        with self.lock:
            if self.stop.is_set() or self.preview.closed:
                raise VpnError('unavailable')
            live_snapshot = None
            if action == 'inspect-mobile':
                return self._inspect_mobile(payload['port'], payload['slot'])
            if action in ('observe-live', 'watch-live'):
                if sys.platform not in _LIVE or self.observer == 'file':
                    raise VpnError('unavailable')
                live_snapshot = self._live(False)
                if action == 'watch-live' and live_snapshot is not None:
                    self._start_watch(_LIVE[sys.platform])
            elif action == 'stop-live':
                if self.observer not in _LIVE.values():
                    raise VpnError('unavailable')
                self.watching = False
                if self.observer == 'windows':
                    self._watch_roaming(False)
                self.wifi_evidence = None
                self._notify_limits()
                self.review = None
            elif action in ('mac-connectivity', 'windows-connectivity'):
                previous = self._view({'action': 'status'})
                platform = 'macos' if action == 'mac-connectivity' else 'windows'
                if (self.observer != platform or not previous['can_confirm_network']
                        or previous['revision'] != payload['revision']):
                    raise VpnError('stale_review')
                if self.observer == 'windows' and payload['state'] == 'portal':
                    # A concurrent wake or failed re-read must not lose a
                    # reported portal while verifying the owner's statement.
                    with self.guard._lock:
                        limit = self._port_limit()
                        if limit:
                            self.observation = None
                            limit.native_review = 'captive_portal'
                            limit.native_return = None
                            limit.pause()
                live_snapshot = self._live(False, statement=payload['state'])
                if live_snapshot is None or self.wifi_evidence is None:
                    raise VpnError('stale_review')
            elif (action in ('trust', 'limit-plan', 'limit-port', 'resume-port', 'save-exit', 'route-port',
                             'limit-mobile', 'resume-mobile', 'limit-guest', 'resume-guest', 'continue-port')
                  and self.observer in _LIVE.values()):
                previous = self._view({'action': 'status'})
                if action == 'trust':
                    eligible = previous['can_trust']
                elif action == 'limit-plan':
                    eligible = any(p['index'] == payload['index'] and p['can_limit'] for p in previous['plans'])
                else:
                    field = {'limit-port': 'can_limit', 'resume-port': 'can_resume',
                             'save-exit': 'can_save_exit', 'route-port': 'can_route',
                             'limit-mobile': 'can_limit_mobile', 'resume-mobile': 'can_resume_mobile',
                             'limit-guest': 'can_limit_guest', 'resume-guest': 'can_resume_guest',
                             'continue-port': 'can_continue'}[action]
                    eligible = previous['port'] and previous['port'][field]
                if not eligible or previous['revision'] != payload['revision']:
                    raise VpnError('stale_review')
                # Read outside the guard and tracker locks. A changed identity
                # rotates the review before any policy write can take place.
                live_snapshot = self._live(False)
                if live_snapshot is None:
                    raise VpnError('stale_review')
            elif action == 'observe':
                if self.observer in _LIVE.values():
                    raise VpnError('unavailable')
                try:
                    self._observe(False)
                except (OSError, ValueError, RuntimeError):
                    self._missing()
                    raise
            if action == 'limit-plan':
                self._limit_plan(payload)
                return self._view({'action': 'status'})
            result = self._view(payload, live_snapshot)
            if action == 'continue-port':
                self._notify_limits()
            return result if result is not None else self._view({'action': 'status'})


def attach_session(app, preview):
    """Prepare the panel before publishing a new session. No background observer."""
    app._network_trust = _Panel(app, preview=preview)


def attach(app):
    """Call once after constructing Preview. No observer by default."""
    if getattr(app, 'vpn_preview', None) is None or getattr(app, '_network_trust', None) is not None:
        return
    panel = app._network_trust = _Panel(app)
    mode = os.environ.get('PROXY_WORKBENCH_NETWORK_WATCH')
    if mode == '1':
        panel._start_watch('file')
    elif mode and mode == _LIVE.get(sys.platform):
        panel._start_watch(mode)


def close(app):
    """Stop the observer before taking Preview or desktop shutdown locks."""
    panel = getattr(app, '_network_trust', None)
    if panel is not None:
        panel.stop.set()
        panel.usb.close()
        panel.refresh.set()
        with panel.guard._lock:
            limit = panel._port_limit()
            if limit:
                limit.pause(permanent=True)
        panel.modems.close()
        if panel.thread is not None:
            panel.thread.join()
        if panel.observer == 'windows':
            panel._watch_roaming(False)


def action(app, payload):
    panel = getattr(app, '_network_trust', None)
    if panel is None:
        raise VpnError('unavailable')
    fields = {'status': set(), 'observe': {'confirm'}, 'trust': {'confirm', 'revision', 'vpn'},
              'inspect-mobile': {'confirm', 'port', 'slot'},
              'observe-live': {'confirm'}, 'watch-live': {'confirm'}, 'stop-live': {'confirm'},
              'mac-connectivity': {'state', 'confirm', 'revision'},
              'windows-connectivity': {'state', 'confirm', 'revision'},
              'limit-plan': {'confirm', 'revision', 'index'},
              'limit-port': {'confirm', 'revision'}, 'resume-port': {'confirm', 'revision'},
              'limit-mobile': {'confirm', 'revision', 'port'}, 'resume-mobile': {'confirm', 'revision', 'port'},
              'limit-guest': {'confirm', 'revision', 'port'}, 'resume-guest': {'confirm', 'revision', 'port', 'scope'},
              'save-exit': {'confirm', 'revision', 'port'},
              'route-port': {'confirm', 'revision', 'port', 'rules', 'exits'},
              'revoke-port': {'confirm', 'revocation'}, 'suspend-port': {'confirm', 'revocation'},
              'continue-port': {'confirm', 'revision'},
              'forget': {'confirm', 'revision', 'index'}}
    if type(payload) is not dict or type(payload.get('action')) is not str:
        raise VpnError('invalid_request')
    if payload['action'].startswith('modem-'):
        if panel.stop.is_set() or panel.preview.closed or sys.platform != 'linux':
            raise VpnError('unavailable')
        return panel.modems.action(payload)
    if payload['action'] in ('usb-review', 'usb-check', 'usb-cancel', 'usb-forward-review', 'usb-forward-check'):
        if panel.stop.is_set() or panel.preview.closed:
            raise VpnError('unavailable')
        return panel.usb.action(payload)
    keys = fields.get(payload['action'])
    if payload['action'] == 'inspect-mobile' and (type(payload.get('slot')) is not int
                                                   or not 1 <= payload['slot'] <= 64):
        raise VpnError('invalid_request')
    if (payload['action'] in ('save-exit', 'limit-mobile', 'resume-mobile', 'inspect-mobile', 'limit-guest', 'resume-guest')
            and (type(payload.get('port')) is not int or not 1 <= payload['port'] <= 65535)):
        raise VpnError('invalid_request')
    if payload['action'] == 'route-port':
        numbers = payload.get('exits')
        if (type(numbers) is not list or type(payload.get('rules')) is not list
                or len(numbers) != len(payload['rules']) or len(numbers) > tn.MAX_NETWORKS
                or any(n != 'home' and (type(n) is not int or not 1 <= n <= tn.MAX_NETWORKS) for n in numbers)
                or len(set(numbers)) < 2):
            raise VpnError('invalid_request')
    if payload['action'] in ('limit-port', 'resume-port', 'route-port') and ('port' in payload or 'rules' in payload):
        keys = keys | {'port', 'rules'}
        selected = payload.get('rules')
        if (type(payload.get('port')) is not int or not 1 <= payload['port'] <= 65535
                or type(selected) is not list or not 1 <= len(selected) <= tn.MAX_NETWORKS
                or any(type(i) is not int or not 0 <= i < tn.MAX_NETWORKS for i in selected)
                or selected != sorted(set(selected))):
            raise VpnError('invalid_request')
    if (keys is None or set(payload) != keys | {'action'}
            or 'confirm' in keys and payload['confirm'] is not True
            or 'revision' in keys and type(payload['revision']) is not str
            or 'revocation' in keys and type(payload['revocation']) is not str
            or 'state' in keys and payload['state'] not in ('online', 'portal')
            or 'scope' in keys and payload['scope'] not in ('this', 'all')
            or 'vpn' in keys and payload['vpn'] not in tn.VPN_RULES
            or 'index' in keys and type(payload['index']) is not int):
        raise VpnError('invalid_request')
    try:
        return panel.dispatch(payload)
    except VpnError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError):
        raise VpnError('unavailable') from None
