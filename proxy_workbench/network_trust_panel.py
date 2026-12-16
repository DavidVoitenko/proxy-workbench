"""Owner-only controls for the Preview's existing advisory network tracker."""
from __future__ import annotations

from contextlib import nullcontext
import os
from pathlib import Path
import secrets
import stat
import sys
import threading

from . import trusted_networks as tn
from .vpn_exits import VpnError


_LIVE = {'darwin': 'macos', 'win32': 'windows', 'linux': 'networkmanager'}
_WIFI = ('macos', 'windows')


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
        for prefix in ('Network', 'Rule'):
            name = f'{prefix} {index}'
            if name.casefold() in used:
                continue
            if snapshot.name and snapshot.name.strip().casefold() in name.casefold():
                continue
            return name
    raise VpnError('label_unavailable')


class _Panel:
    def __init__(self, app):
        self.preview = app.vpn_preview
        self.guard = self.preview.delivery
        self.source = Path(app.data) / 'network-snapshot.json'
        self.path = Path(app.data) / 'trusted-networks.json'
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        self.observer = None
        self.watching = False
        self.live_binding = None
        self.wifi_path = self.wifi_evidence = None
        self.problem = None
        self.seen = self.observed_revision = self.review = self.revision = None
        self.failed = False

    def _tracker(self):
        with self.guard._lock:
            tracker = self.guard._tracker
        if tracker is not None and tracker.mode != 'operator':
            raise VpnError('sample_mode')
        return tracker

    def _policy(self, tracker):
        try:
            policy = tn.TrustPolicy.loads(_private(self.path))
        except FileNotFoundError:
            if tracker is not None and tracker.policy.summary():
                raise VpnError('policy_changed')
            return tracker.policy if tracker is not None else None
        if tracker is not None and tracker.policy.dumps() != policy.dumps():
            raise VpnError('policy_changed')
        return policy

    def _wifi_read(self, seq, tracker, delivery, statement):
        """Combine passive association data with a short-lived, explicit owner statement."""
        reader = tn.current_windows_wifi if sys.platform == 'win32' else tn.current_mac_wifi
        raw, path = reader(seq=seq)
        snapshot = tn.parse_event(raw)
        if (snapshot.medium != 'wifi' or not snapshot.name or len(snapshot.anchors) != 1
                or snapshot.type != 'snapshot' or snapshot.seq != seq or not path):
            raise VpnError('network_ambiguous')
        # A host offline signal takes priority over an operator statement.
        if delivery['network_online'] is False:
            return dict(raw, online=False, captive='no'), path, None
        evidence = None
        if tracker is not None:
            with tracker._lock:
                state = tracker.status()
                wall, mono = tracker._now()
                name, anchors = tracker.policy._keys(snapshot)
                same = (tracker._last_observed is not None and path == self.wifi_path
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

    def _observe(self, automatic, *, live=False, statement=None):
        tracker = self._tracker()
        policy = self._policy(tracker)
        path = evidence = None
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
                raw = tn.current_network(seq=seq)
            if (not self.guard.matches_revision(delivery['revision']) or self._tracker() is not tracker
                    or evidence and self.guard.state()['network_online'] is False):
                raise VpnError('stale_review')
        else:
            raw = _private(self.source)
        snapshot = tn.parse_event(raw)
        if snapshot.type != 'snapshot':
            raise VpnError('sample_mode')
        if automatic and tracker is not None and self.seen is not None and snapshot.seq <= self.seen:
            return
        if self.stop.is_set():
            raise VpnError('unavailable')
        if tracker is None:
            if self.guard.state()['sleeping']:
                raise VpnError('asleep')
            tracker = tn.NetworkTracker(policy or tn.TrustPolicy.new())
            self.preview.attach_network_tracker(tracker)
        result = self.preview.observe_network(raw)
        if result.outcome == 'accepted':
            self.seen = result.seq
            self.observed_revision = self.guard.state()['revision']
            self.failed = False
            self.problem = None
            self.observer = _LIVE[sys.platform] if live else 'file'
            if live:
                name, anchors = tracker.policy._keys(snapshot)
                self.live_binding = (snapshot.medium, name, frozenset(anchors))
                if self.observer in _WIFI:
                    self.wifi_path, self.wifi_evidence = path, evidence
                    tracker.limit_observation(result.seq, evidence[1] if evidence else None)
            return snapshot
        elif live or result.reason != 'stale_event':
            raise VpnError('snapshot_unavailable')

    def _missing(self):
        # A broken feed must not leave the previous network trusted. Only
        # interrupt once, and only for a baseline this observer established.
        if self.failed or self.seen is None or self.stop.is_set():
            return
        self.failed = True
        with self.guard._lock:
            tracker = self.guard._tracker
            if tracker is None or self.guard._sleeping or self.guard._stopping:
                return
            with tracker._lock:
                if tracker._last_seq != self.seen or tracker.mode != 'operator':
                    return
                tracker._hold('snapshot_unavailable', tracker._last_mono)
        self.guard.interrupt('network', self.preview.close)

    def _live(self, automatic, *, statement=None):
        try:
            return self._observe(automatic, live=True, statement=statement)
        except (OSError, ValueError, RuntimeError) as error:
            self.problem = ('ambiguous' if isinstance(error, VpnError) and error.code == 'network_ambiguous'
                            else 'hidden' if isinstance(error, VpnError) and error.code == 'wifi_hidden'
                            else 'asleep' if isinstance(error, VpnError) and error.code == 'asleep'
                            else 'unavailable')
            self.wifi_path = self.wifi_evidence = None
            self.review = self.live_binding = None
            self._missing()
            return None

    def _start_watch(self, observer):
        self.observer = observer
        self.watching = True
        if self.thread is None:
            self.thread = threading.Thread(target=self.watch, name='network-trust', daemon=True)
            self.thread.start()

    def watch(self):
        while not self.stop.wait(10 if self.observer in _LIVE.values() else 2):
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

    def _view(self, payload, live_snapshot=None):
        # Keep DeliveryGuard -> NetworkTracker lock order. Never call Preview.close
        # or observe_network while either lock is held.
        tracker = self._tracker()
        with self.guard._lock:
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
                    can_confirm = bool(fresh and self.observer in _WIFI and self.wifi_path
                                       and self.guard._network_online is not False and state.get('ref'))
                    candidate = live_snapshot if can_trust else None
                    medium = binding[0] if binding and ready and tracker and tracker._last_seq == self.seen else None
                else:
                    binding = tracker._last_seq if tracker else None
                    candidate = self._candidate(tracker, state) if ready else None
                    can_trust = candidate is not None
                    medium = candidate.medium if candidate else None
                stamp = (policy.dumps() if policy else None, tracker, self.observer, binding, self.wifi_path,
                         self.guard._revision, state['state'], state['reason'], can_trust)
                if self.review != stamp:
                    self.review, self.revision = stamp, secrets.token_hex(16)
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
                    try:
                        current = tn.TrustPolicy.loads(_private(self.path))
                    except FileNotFoundError:
                        if policy.summary():
                            raise VpnError('policy_changed') from None
                        tn._write_policy(self.path, updated, create=True)
                    else:
                        if current.dumps() != policy.dumps():
                            raise VpnError('policy_changed')
                        tn._write_policy(self.path, updated)
                    if tracker:
                        tracker.policy = updated
                        if payload['action'] == 'trust':
                            tracker._classify(candidate, tracker._now()[1])
                        elif state['label'] == removed:
                            tracker._hold('no_snapshot', tracker._now()[1])
                    return None
                return dict(
                    watching=self.watching, failed=self.failed, revision=self.revision,
                    live_available=sys.platform in _LIVE, live_platform=_LIVE.get(sys.platform),
                    observer=self.observer, live_problem=self.problem, can_confirm_network=can_confirm,
                    state=state['state'], reason=state['reason'], interruption=self.guard._reason,
                    can_trust=can_trust, medium=medium,
                    rules=[dict(medium=row['medium'], vpn=row['vpn'], pinned=row['profile'] is not None,
                                current=row['label'] == state['label']) for row in rules])

    def dispatch(self, payload):
        with self.lock:
            if self.stop.is_set() or self.preview.closed:
                raise VpnError('unavailable')
            action = payload['action']
            live_snapshot = None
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
                self.review = None
            elif action in ('mac-connectivity', 'windows-connectivity'):
                previous = self._view({'action': 'status'})
                platform = 'macos' if action == 'mac-connectivity' else 'windows'
                if (self.observer != platform or not previous['can_confirm_network']
                        or previous['revision'] != payload['revision']):
                    raise VpnError('stale_review')
                live_snapshot = self._live(False, statement=payload['state'])
                if live_snapshot is None or self.wifi_evidence is None:
                    raise VpnError('stale_review')
            elif action == 'trust' and self.observer in _LIVE.values():
                previous = self._view({'action': 'status'})
                if not previous['can_trust'] or previous['revision'] != payload['revision']:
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
            result = self._view(payload, live_snapshot)
            return result if result is not None else self._view({'action': 'status'})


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
        if panel.thread is not None:
            panel.thread.join()


def action(app, payload):
    panel = getattr(app, '_network_trust', None)
    if panel is None:
        raise VpnError('unavailable')
    fields = {'status': set(), 'observe': {'confirm'}, 'trust': {'confirm', 'revision', 'vpn'},
              'observe-live': {'confirm'}, 'watch-live': {'confirm'}, 'stop-live': {'confirm'},
              'mac-connectivity': {'state', 'confirm', 'revision'},
              'windows-connectivity': {'state', 'confirm', 'revision'},
              'forget': {'confirm', 'revision', 'index'}}
    if type(payload) is not dict or type(payload.get('action')) is not str:
        raise VpnError('invalid_request')
    keys = fields.get(payload['action'])
    if (keys is None or set(payload) != keys | {'action'}
            or 'confirm' in keys and payload['confirm'] is not True
            or 'revision' in keys and type(payload['revision']) is not str
            or 'state' in keys and payload['state'] not in ('online', 'portal')
            or 'vpn' in keys and payload['vpn'] not in tn.VPN_RULES
            or 'index' in keys and type(payload['index']) is not int):
        raise VpnError('invalid_request')
    try:
        return panel.dispatch(payload)
    except VpnError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError):
        raise VpnError('unavailable') from None
