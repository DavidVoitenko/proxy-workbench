"""Owner-only controls for the Preview's existing advisory network tracker."""
from __future__ import annotations

from contextlib import nullcontext
import os
from pathlib import Path
import secrets
import stat
import threading

from . import trusted_networks as tn
from .vpn_exits import VpnError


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

    def _observe(self, automatic):
        tracker = self._tracker()
        policy = self._policy(tracker)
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
        elif result.reason != 'stale_event':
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

    def watch(self):
        while not self.stop.wait(2):
            with self.lock:
                try:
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

    def _view(self, payload):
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
                candidate = None if self.guard._sleeping or self.guard._stopping or self.guard._failed else (
                    self._candidate(tracker, state))
                stamp = (policy.dumps() if policy else None, tracker, tracker._last_seq if tracker else None,
                         self.guard._revision, state['state'], state['reason'], candidate is not None)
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
                    watching=self.thread is not None, failed=self.failed, revision=self.revision,
                    state=state['state'], reason=state['reason'], interruption=self.guard._reason,
                    can_trust=candidate is not None, medium=candidate.medium if candidate else None,
                    rules=[dict(medium=row['medium'], vpn=row['vpn'], pinned=row['profile'] is not None,
                                current=row['label'] == state['label']) for row in rules])

    def dispatch(self, payload):
        with self.lock:
            if self.stop.is_set() or self.preview.closed:
                raise VpnError('unavailable')
            if payload['action'] == 'observe':
                try:
                    self._observe(False)
                except (OSError, ValueError, RuntimeError):
                    self._missing()
                    raise
            result = self._view(payload)
            return result if result is not None else self._view({'action': 'status'})


def attach(app):
    """Call once after constructing Preview. No observer by default."""
    if getattr(app, 'vpn_preview', None) is None or getattr(app, '_network_trust', None) is not None:
        return
    panel = app._network_trust = _Panel(app)
    if os.environ.get('PROXY_WORKBENCH_NETWORK_WATCH') == '1':
        panel.thread = threading.Thread(target=panel.watch, name='network-trust', daemon=True)
        panel.thread.start()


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
              'forget': {'confirm', 'revision', 'index'}}
    if type(payload) is not dict or type(payload.get('action')) is not str:
        raise VpnError('invalid_request')
    keys = fields.get(payload['action'])
    if (keys is None or set(payload) != keys | {'action'}
            or 'confirm' in keys and payload['confirm'] is not True
            or 'revision' in keys and type(payload['revision']) is not str
            or 'vpn' in keys and payload['vpn'] not in tn.VPN_RULES
            or 'index' in keys and type(payload['index']) is not int):
        raise VpnError('invalid_request')
    try:
        return panel.dispatch(payload)
    except VpnError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError):
        raise VpnError('unavailable') from None
