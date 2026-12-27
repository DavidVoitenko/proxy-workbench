"""Trusted networks and sleep: a local, advisory policy. The optional modem port is separate.

The tracker classifies supplied snapshots and answers two questions for
the supervisor. Only opt-in observations invoke the local Linux, macOS or
Windows reader. No reader activates a connection or changes settings.

Integration contract (all failures are VpnError with a fixed code):

    policy = TrustPolicy.loads(raw)               # private file, see docs
    tracker = NetworkTracker(policy)              # mode='sample' for training data
    tracker.observe(event)                        # dict or JSON bytes, see EVENT_FIELDS
    tracker.note_sleep(); tracker.note_wake()     # native power signals, optional
    tracker.may_enable(profile_id, approved=ids)  # Decision; bool(decision) is True only if allowed
    tracker.may_disable()                         # Decision; never allowed on untrusted networks
    tracker.status(); tracker.journal()           # JSON-safe, no network identifiers

`approved` is the set of local profile IDs that the owner has ALREADY approved
elsewhere. This module never approves a profile and never widens trust. Create
a new tracker when the observer restarts: a tracker begins in `hold`, and the
event sequence numbers must increase strictly.
CLI: python -m proxy_workbench.trusted_networks {init,show,trust,forget,check,interactive,modems,android-usb}
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import threading
import time

from proxy_workbench.vpn.exits import VpnError


VERSION = 1
MAX_BYTES = 64 * 1024
MAX_NETWORKS = 64
MAX_ANCHORS = 8
MAX_EVENT_AGE = 30.0       # seconds between observation and arrival
MAX_FUTURE_SKEW = 5.0      # an observation from the future suggests a changed clock
ROLLBACK_TOLERANCE = 2.0   # wall clock running behind the monotonic clock
WAKE_GAP = 90.0            # equal to desktop.WAKE_GAP_S
CAPTIVE_PAUSE = 300.0      # "pause for 5 minutes" on a Wi-Fi login page
STATE_TTL = 300.0          # a classification older than this is unknown again
JOURNAL_SIZE = 200

MODES = ('operator', 'sample')
EVENT_TYPES = {'operator': 'snapshot', 'sample': 'sample'}
MEDIA = ('wifi', 'ethernet', 'cellular', 'none', 'unknown')
TRUSTABLE = ('wifi', 'ethernet')
VPN_RULES = ('optional', 'blocked_only')
EVENT_FIELDS = frozenset({'type', 'seq', 'observed_at', 'medium', 'name', 'anchors', 'captive', 'online'})
# A data record can never carry an instruction. These keys are refused
# instead of being ignored, so a crafted snapshot cannot look like a command.
CONTROL_FIELDS = frozenset({'command', 'action', 'trust', 'enable', 'disable', 'approve', 'approved',
                            'apply', 'policy', 'profile', 'label', 'vpn', 'confirm'})
_POLICY_FIELDS = frozenset({'version', 'salt', 'networks'})
_RULE_FIELDS = frozenset({'label', 'medium', 'name', 'anchors', 'vpn', 'profile'})
_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}')
_PROFILE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}')
_DIGEST = re.compile('[0-9a-f]{64}')
_MAC = re.compile(r'[0-9a-f]{2}(?::[0-9a-f]{2}){5}')
#: Addresses that a protocol prescribes, so they are the same all over the world: two routers that stand in for each other
#: (VRRP and CARP, HSRP, GLBP) and the router inside a virtual machine (VirtualBox, QEMU).
_SHARED = ('00:00:5e:00:01:', '00:00:5e:00:02:', '00:00:0c:07:ac:', '00:00:0c:9f:f', '00:05:73:a0:0', '00:07:b4:00:',
           '52:54:00:12:35:', '52:55:0a:00:02:')


def _no_constant(_):
    raise VpnError('invalid_input')


def _strict_json(raw):
    def pairs(items):
        keys = [key for key, _ in items]
        if len(keys) != len(set(keys)):
            raise VpnError('invalid_input')
        return dict(items)

    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_BYTES:
            raise VpnError('too_large')
        try:
            raw = bytes(raw).decode('utf-8')
        except UnicodeDecodeError:
            raise VpnError('invalid_input') from None
    if not isinstance(raw, str) or len(raw) > MAX_BYTES:
        raise VpnError('invalid_input')
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise VpnError('invalid_input') from None


def _anchor(value):
    if type(value) is not str or len(value) > 17:
        raise VpnError('invalid_anchor')
    mac = value.strip().lower().replace('-', ':')
    if not _MAC.fullmatch(mac) or mac in ('00:00:00:00:00:00', 'ff:ff:ff:ff:ff:ff') or int(mac[:2], 16) & 1:
        # Multicast and placeholder addresses never identify one access point.
        raise VpnError('invalid_anchor')
    if mac.startswith(_SHARED):                 # Any office with two routers would pass for the own one.
        raise VpnError('invalid_anchor')
    return mac


@dataclass(frozen=True, slots=True)
class Snapshot:
    """One explicitly supplied observation. repr() never shows identifiers."""
    type: str
    seq: int
    observed_at: float
    medium: str
    name: str | None = field(repr=False)
    anchors: frozenset = field(repr=False)
    captive: str
    online: bool | None


def _document(value):
    document = value if type(value) is dict else _strict_json(value)
    if type(document) is not dict:
        raise VpnError('invalid_input')
    keys = set(document)
    if keys & CONTROL_FIELDS:
        raise VpnError('data_cannot_command')
    if keys - EVENT_FIELDS:
        raise VpnError('unknown_field')
    return dict(document)


def stamped(value, *, seq, observed_at):
    """CLI only: the operator states that a hand-written file describes the network now."""
    document = _document(value)
    document.setdefault('seq', seq)
    document.setdefault('observed_at', observed_at)
    return document


def current_network(*, seq, with_path=False):
    """Explicit local operation. The caller must not store or expose the raw event."""
    from .networks_linux import snapshot
    return snapshot(seq, with_path=with_path)


def current_mac_wifi(*, seq):
    """Private Desktop-only reading. A route alone cannot rule out a login page."""
    from .networks_macos import snapshot
    return snapshot(seq)


def current_windows_wifi(*, seq):
    """Private opt-in reading. Never persist or expose the raw event."""
    from .networks_windows import snapshot
    return snapshot(seq)


def parse_event(value):
    """Validate an event dict or JSON document into a Snapshot."""
    document = _document(value)
    kind, seq, at = document.get('type'), document.get('seq'), document.get('observed_at')
    if kind not in EVENT_TYPES.values():
        raise VpnError('invalid_type')
    if type(seq) is not int or not 0 <= seq < 2 ** 63:
        raise VpnError('invalid_sequence')
    if type(at) not in (int, float) or not 0 <= at <= sys.float_info.max:
        raise VpnError('invalid_time')
    medium = document.get('medium', 'unknown')
    if medium not in MEDIA:
        raise VpnError('invalid_medium')
    name = document.get('name')
    if name is not None:
        if (type(name) is not str or not 1 <= len(name) <= 32
                or any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in name)
                or len(name.encode('utf-8')) > 32):
            raise VpnError('invalid_name')
    anchors = document.get('anchors', [])
    if type(anchors) is not list or len(anchors) > MAX_ANCHORS:
        raise VpnError('invalid_anchor')
    captive = document.get('captive', 'unknown')
    if captive not in ('no', 'yes', 'unknown'):
        raise VpnError('invalid_captive')
    online = document.get('online')
    if online is not None and type(online) is not bool:
        raise VpnError('invalid_online')
    return Snapshot(kind, seq, float(at), medium, name, frozenset(_anchor(item) for item in anchors),
                    captive, online)


def _redacted(rule):
    return dict(label=rule['label'], medium=rule['medium'], vpn=rule['vpn'], profile=rule['profile'],
                anchors=len(rule['anchors']))


class TrustPolicy:
    """Immutable. Names and anchors are kept only as salted HMAC digests.

    An SSID is guessable, so the policy file is still private: whoever holds
    it can test candidate names offline. It never holds a plaintext identifier.
    """

    def __init__(self, document):
        if type(document) is not dict or set(document) != _POLICY_FIELDS or document['version'] != VERSION:
            raise VpnError('invalid_policy')
        salt, networks = document['salt'], document['networks']
        if type(salt) is not str or not _DIGEST.fullmatch(salt):
            raise VpnError('invalid_policy')
        if type(networks) is not list or len(networks) > MAX_NETWORKS:
            raise VpnError('invalid_policy')
        rules, labels, names = [], set(), set()
        for rule in networks:
            if type(rule) is not dict or set(rule) != _RULE_FIELDS:
                raise VpnError('invalid_policy')
            label, anchors = rule['label'], rule['anchors']
            if (type(label) is not str or not _LABEL.fullmatch(label) or rule['medium'] not in TRUSTABLE
                    or rule['vpn'] not in VPN_RULES
                    or not (rule['profile'] is None or (type(rule['profile']) is str
                                                         and _PROFILE.fullmatch(rule['profile'])))
                    or not (rule['name'] is None or (type(rule['name']) is str and _DIGEST.fullmatch(rule['name'])))
                    or (rule['medium'] == 'wifi' and rule['name'] is None)
                    or type(anchors) is not list or not 1 <= len(anchors) <= MAX_ANCHORS
                    or any(type(item) is not str or not _DIGEST.fullmatch(item) for item in anchors)
                    or len(set(anchors)) != len(anchors)):
                raise VpnError('invalid_policy')
            key = (rule['medium'], rule['name'])
            if label.casefold() in labels or key in names:
                raise VpnError('invalid_policy')
            labels.add(label.casefold())
            names.add(key)
            rules.append(dict(rule, anchors=tuple(anchors)))
        self._salt = bytes.fromhex(salt)
        self._rules = tuple(rules)

    @classmethod
    def new(cls):
        return cls(dict(version=VERSION, salt=secrets.token_hex(32), networks=[]))

    @classmethod
    def loads(cls, raw):
        return cls(_strict_json(raw))

    def dumps(self):
        networks = [dict(rule, anchors=list(rule['anchors'])) for rule in self._rules]
        return (json.dumps(dict(version=VERSION, salt=self._salt.hex(), networks=networks),
                           sort_keys=True, indent=1) + '\n').encode()

    def __repr__(self):
        return f'TrustPolicy(networks={len(self._rules)})'

    def summary(self):
        return [_redacted(rule) for rule in self._rules]

    def _digest(self, kind, value):
        return hmac.new(self._salt, kind + b'\0' + value.encode('utf-8'), hashlib.sha256).hexdigest()

    def _keys(self, snapshot):
        name = None if snapshot.name is None else self._digest(b'name', snapshot.name)
        return name, {self._digest(b'anchor', item) for item in snapshot.anchors}

    def sign(self, snapshot, instead=''):
        """A salted name of this network for a note beside the policy. `instead` stands for one without any sign."""
        return self._digest(b'network', ' '.join(sorted(snapshot.anchors)) if snapshot is not None else instead)[:32]

    def match(self, snapshot):
        """Return (rule or None, reason). Name and an anchor must both match."""
        if snapshot.medium not in TRUSTABLE:
            return None, 'not_trustable_medium'
        name, anchors = self._keys(snapshot)
        named = None
        for rule in self._rules:
            if rule['medium'] != snapshot.medium or rule['name'] != name:
                continue
            if anchors & set(rule['anchors']):
                return dict(rule), 'trusted_match'
            named = rule
        if named is not None:
            # A shared or spoofed SSID. Never learn its new access point here.
            return None, 'name_only_match'
        return None, 'unknown_network'

    def with_network(self, snapshot, *, label, vpn='optional', profile=None):
        """Add a rule from an operator snapshot. Never extends an existing rule."""
        if snapshot.type != EVENT_TYPES['operator']:
            raise VpnError('sample_cannot_change_policy')
        if snapshot.medium not in TRUSTABLE:
            raise VpnError('not_trustable_medium')
        if snapshot.captive != 'no' or snapshot.online is not True:
            raise VpnError('network_not_settled')
        if not snapshot.anchors:
            raise VpnError('anchor_required')
        if snapshot.medium == 'wifi' and snapshot.name is None:
            raise VpnError('name_required')
        if type(label) is not str or not _LABEL.fullmatch(label):
            raise VpnError('invalid_label')
        if snapshot.name is not None and snapshot.name.strip().casefold() in label.casefold():
            raise VpnError('label_reveals_network')
        if vpn not in VPN_RULES:
            raise VpnError('invalid_vpn_rule')
        if profile is not None and (type(profile) is not str or not _PROFILE.fullmatch(profile)):
            raise VpnError('invalid_profile')
        if len(self._rules) >= MAX_NETWORKS:
            raise VpnError('too_many_networks')
        name, anchors = self._keys(snapshot)
        for rule in self._rules:
            if rule['label'].casefold() == label.casefold():
                raise VpnError('label_in_use')
            if rule['medium'] == snapshot.medium and rule['name'] == name:
                # Adding a new access point to a known name is the expansion
                # an attacker with a copied SSID would want. Forget it first.
                raise VpnError('name_already_trusted')
            if rule['medium'] == snapshot.medium and anchors & set(rule['anchors']):
                raise VpnError('anchor_already_trusted')
        rule = dict(label=label, medium=snapshot.medium, name=name, anchors=sorted(anchors), vpn=vpn,
                    profile=profile)
        networks = [dict(item, anchors=list(item['anchors'])) for item in self._rules] + [rule]
        return TrustPolicy(dict(version=VERSION, salt=self._salt.hex(), networks=networks))

    def without(self, label):
        kept = [dict(rule, anchors=list(rule['anchors'])) for rule in self._rules
                if type(label) is not str or rule['label'].casefold() != label.casefold()]
        if len(kept) == len(self._rules):
            raise VpnError('unknown_label')
        return TrustPolicy(dict(version=VERSION, salt=self._salt.hex(), networks=kept))


@dataclass(frozen=True, slots=True)
class Decision:
    """An answer only. `applied` is always False: nothing was changed."""
    action: str            # observe, sleep, wake, enable, disable
    outcome: str           # accepted, ignored, rejected, allowed, denied
    reason: str
    mode: str
    state: str             # protect, trusted, paused, hold
    network: str           # trusted, untrusted, cellular, captive, unknown
    vpn: str               # required, optional, blocked_only, unchanged
    label: str | None = None
    ref: str | None = None
    seq: int | None = None
    would: str | None = None   # sample mode: the operator-mode outcome

    def __bool__(self):
        return self.outcome == 'allowed'

    def public(self):
        return dict(action=self.action, outcome=self.outcome, reason=self.reason, mode=self.mode,
                    state=self.state, network=self.network, vpn=self.vpn, label=self.label, ref=self.ref,
                    seq=self.seq, would=self.would, applied=False)


@dataclass(frozen=True, slots=True)
class _State:
    state: str = 'hold'
    network: str = 'unknown'
    vpn: str = 'unchanged'
    reason: str = 'no_snapshot'
    rule: dict | None = None
    ref: str | None = None
    since: float = 0.0          # monotonic
    pause_until: float | None = None


class NetworkTracker:
    """Thread-safe state for one observer. Starts in hold; unknown never permits access."""

    def __init__(self, policy, *, mode='operator', wall=time.time, monotonic=time.monotonic):
        if not isinstance(policy, TrustPolicy):
            raise VpnError('invalid_policy')
        if mode not in MODES:
            raise VpnError('invalid_mode')
        self.policy, self.mode = policy, mode
        self._wall, self._mono = wall, monotonic
        self._lock = threading.RLock()
        self._key = secrets.token_bytes(32)       # journal refs, never persisted
        self._journal = deque(maxlen=JOURNAL_SIZE)
        self._sleeping = False
        self._observation_deadline = None
        self._last_seq = -1
        self._last_observed = None
        self._floor = None                         # observations before this wall time are stale
        wall_now, mono_now = self._now()
        self._offset, self._last_mono = wall_now - mono_now, mono_now
        self._state = _State(since=mono_now)

    def __repr__(self):
        return f'NetworkTracker(mode={self.mode!r}, state={self._state.state!r})'

    def _now(self):
        wall, mono = float(self._wall()), float(self._mono())
        if not (math.isfinite(wall) and math.isfinite(mono)):
            raise VpnError('clock_unavailable')
        return wall, mono

    def _hold(self, reason, mono):
        self._observation_deadline = None
        self._state = _State(reason=reason, since=mono)

    def limit_observation(self, seq, deadline):
        """Bound a desktop decision by the lifetime of separate operator evidence."""
        with self._lock:
            if self._last_seq != seq or self._sleeping:
                raise VpnError('stale_review')
            self._observation_deadline = deadline

    def _tick(self):
        """Detect a wall clock moved back (rollback) or forward (sleep)."""
        wall, mono = self._now()
        drift = (wall - mono) - self._offset
        rollback = mono < self._last_mono or drift <= -ROLLBACK_TOLERANCE
        self._offset, self._last_mono = wall - mono, max(mono, self._last_mono)
        if self._sleeping:
            return wall, mono
        if rollback:
            # Timestamps from the old timeline are meaningless now. The seq
            # check continues, and future-dated events are held below.
            self._last_observed = None
            self._floor = None
            self._hold('clock_rollback', mono)
        elif drift >= WAKE_GAP:
            self._floor = wall
            self._hold('woke_from_sleep', mono)
        elif self._state.state == 'paused' and mono >= self._state.pause_until:
            self._hold('pause_expired', mono)
        elif self._observation_deadline is not None and mono >= self._observation_deadline:
            self._hold('state_expired', mono)
        return wall, mono

    def _decide(self, action, outcome, reason, seq=None, would=None):
        state = self._state
        decision = Decision(action, outcome, reason, self.mode, state.state, state.network, state.vpn,
                            None if state.rule is None else state.rule['label'], state.ref, seq, would)
        self._journal.append(decision.public())
        return decision

    def _ref(self, snapshot):
        body = '\0'.join([snapshot.medium, snapshot.name or '', *sorted(snapshot.anchors)])
        return hmac.new(self._key, body.encode('utf-8'), hashlib.sha256).hexdigest()[:12]

    def observe(self, event):
        with self._lock:
            wall, mono = self._tick()
            if self._sleeping:
                return self._decide('observe', 'ignored', 'asleep')
            try:
                snapshot = parse_event(event)
            except VpnError as exc:
                # Garbage from the observer means the network is unknown now.
                self._hold(exc.code, mono)
                return self._decide('observe', 'rejected', exc.code)
            if snapshot.type != EVENT_TYPES[self.mode]:
                # Training data never reaches an operator tracker and vice versa.
                return self._decide('observe', 'rejected', 'mode_mismatch', snapshot.seq)
            if snapshot.seq <= self._last_seq:
                return self._decide('observe', 'ignored', 'stale_event', snapshot.seq)
            if snapshot.observed_at > wall + MAX_FUTURE_SKEW:
                self._last_seq = snapshot.seq
                self._hold('clock_skew', mono)
                return self._decide('observe', 'rejected', 'clock_skew', snapshot.seq)
            if (snapshot.observed_at < wall - MAX_EVENT_AGE
                    or (self._last_observed is not None and snapshot.observed_at < self._last_observed)
                    or (self._floor is not None and snapshot.observed_at < self._floor)):
                # A late event must not overwrite a newer network, above all
                # a delayed "home" after the move to an untrusted network.
                return self._decide('observe', 'ignored', 'stale_event', snapshot.seq)
            self._last_seq, self._last_observed = snapshot.seq, snapshot.observed_at
            self._classify(snapshot, mono)
            return self._decide('observe', 'accepted', self._state.reason, snapshot.seq)

    def _classify(self, snapshot, mono):
        ref = self._ref(snapshot)
        if snapshot.medium in ('none', 'unknown'):
            self._state = _State(reason='network_unknown', ref=ref, since=mono)
        elif snapshot.captive == 'yes':
            previous = self._state
            until = (previous.pause_until if previous.state == 'paused' and previous.ref == ref
                     else mono + CAPTIVE_PAUSE)   # repeating the signal does not extend the pause
            self._state = _State('paused', 'captive', 'unchanged', 'captive_portal', None, ref, mono, until)
        elif snapshot.captive == 'unknown':
            self._state = _State(reason='captive_unknown', ref=ref, since=mono)
        elif snapshot.online is not True:
            self._state = _State(reason='offline' if snapshot.online is False else 'connectivity_unknown',
                                 ref=ref, since=mono)
        elif snapshot.medium == 'cellular':
            self._state = _State('protect', 'cellular', 'required', 'cellular', None, ref, mono)
        else:
            rule, reason = self.policy.match(snapshot)
            if rule is None:
                self._state = _State('protect', 'untrusted', 'required', reason, None, ref, mono)
            else:
                self._state = _State('trusted', 'trusted', rule['vpn'], reason, rule, ref, mono)

    def note_sleep(self):
        with self._lock:
            _, mono = self._tick()
            self._sleeping = True
            self._hold('asleep', mono)
            return self._decide('sleep', 'accepted', 'asleep')

    def note_wake(self):
        with self._lock:
            wall, mono = self._tick()
            self._sleeping = False
            self._hold('woke_from_sleep', mono)
            self._floor = wall
            return self._decide('wake', 'accepted', 'woke_from_sleep')

    def _current(self, mono):
        state = self._state
        if state.state in ('protect', 'trusted') and mono - state.since > STATE_TTL:
            self._hold('state_expired', mono)
        return self._state

    def _answer(self, action, reason):
        """In sample mode every request is denied; `would` shows the operator outcome."""
        outcome = 'allowed' if reason is None else 'denied'
        if self.mode == 'sample':
            return self._decide(action, 'denied', 'sample_mode', would=outcome)
        return self._decide(action, outcome, reason or 'permitted')

    def may_enable(self, profile_id, *, approved):
        """May the supervisor enable this already approved local profile now?"""
        with self._lock:
            _, mono = self._tick()
            state = self._current(mono)
            if type(profile_id) is not str or not _PROFILE.fullmatch(profile_id):
                return self._answer('enable', 'invalid_profile')
            if type(approved) not in (set, frozenset, list, tuple) or profile_id not in approved:
                return self._answer('enable', 'profile_not_approved')
            if state.state not in ('protect', 'trusted'):
                return self._answer('enable', state.reason)
            if state.rule is not None and state.rule['profile'] not in (None, profile_id):
                return self._answer('enable', 'profile_not_for_network')
            return self._answer('enable', None)

    def may_disable(self):
        """May the supervisor turn the VPN off here? Only on a trusted 'optional' network."""
        with self._lock:
            _, mono = self._tick()
            state = self._current(mono)
            if state.state == 'trusted' and state.vpn == 'optional':
                return self._answer('disable', None)
            if state.state == 'trusted':
                return self._answer('disable', 'blocked_only_network')
            if state.state == 'protect':
                return self._answer('disable', 'untrusted_network')
            return self._answer('disable', state.reason)

    def status(self):
        with self._lock:
            _, mono = self._tick()
            state = self._current(mono)
            pause = None if state.pause_until is None else max(0.0, round(state.pause_until - mono, 1))
            return dict(mode=self.mode, state=state.state, network=state.network, vpn=state.vpn,
                        reason=state.reason, label=None if state.rule is None else state.rule['label'],
                        ref=state.ref, pause_left_s=pause, applied=False)

    def journal(self):
        with self._lock:
            return list(self._journal)


# -- offline CLI ---------------------------------------------------------------

class _VirtualClock:
    """Sample mode only: time moves by explicit commands, never by itself."""

    def __init__(self):
        self.wall = self.mono = 0.0

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds


def _read(path):
    if str(path).startswith(('//', '\\\\')):
        raise VpnError('unsafe_path')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise VpnError('invalid_file')
            raw = stream.read(MAX_BYTES + 1)
    except OSError:
        raise VpnError('unreadable_file') from None
    if len(raw) > MAX_BYTES:
        raise VpnError('too_large')
    return raw


def _write_policy(path, policy, *, create=False):
    path = Path(path)
    if str(path).startswith(('//', '\\\\')):
        raise VpnError('unsafe_path')
    if create and os.path.lexists(path):
        raise VpnError('policy_exists')
    if not create and (path.is_symlink() or not path.is_file()):
        raise VpnError('invalid_file')
    handle = tempfile.NamedTemporaryFile('wb', dir=path.parent, prefix='.trusted-', suffix='.tmp', delete=False)
    try:
        with handle:
            os.chmod(handle.name, 0o600)
            handle.write(policy.dumps())
        os.replace(handle.name, path)
    except BaseException:
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise


def _emit(stream, document):
    stream.write(json.dumps(document, sort_keys=True) + '\n')
    stream.flush()


_HELP = ('commands: event <json>  enable <profile>  disable  sleep  wake  status  journal  '
         'advance <s>  jump <s>  help  quit  (advance/jump: sample mode only)')


def interactive(tracker, lines, out, *, approved=frozenset(), clock=None):
    """A line protocol. Data enters only via `event`; policy changes are not available here."""
    for number, line in enumerate(lines, 1):
        verb, _, rest = line.strip().partition(' ')
        rest = rest.strip()
        if not verb or verb.startswith('#'):
            continue
        row = dict(line=number, mode=tracker.mode)
        try:
            if verb == 'quit':
                break
            if verb == 'help':
                row.update(input='command', help=_HELP)
            elif verb == 'event':
                row.update(input='data', **tracker.observe(rest.encode('utf-8')).public())
            elif verb == 'enable':
                row.update(input='command', **tracker.may_enable(rest, approved=approved).public())
            elif verb == 'disable' and not rest:
                row.update(input='command', **tracker.may_disable().public())
            elif verb in ('sleep', 'wake') and not rest:
                decision = tracker.note_sleep() if verb == 'sleep' else tracker.note_wake()
                row.update(input='command', **decision.public())
            elif verb == 'status' and not rest:
                row.update(input='command', **tracker.status())
            elif verb == 'journal' and not rest:
                row.update(input='command', journal=tracker.journal())
            elif verb in ('advance', 'jump'):
                if clock is None:
                    raise VpnError('sample_only')
                try:
                    seconds = float(rest)
                except ValueError:
                    raise VpnError('invalid_arguments') from None
                if not math.isfinite(seconds) or abs(seconds) > 10 ** 7 or (verb == 'advance' and seconds < 0):
                    raise VpnError('invalid_arguments')
                if verb == 'advance':
                    clock.advance(seconds)
                else:
                    clock.wall += seconds   # positive: a sleep; negative: a clock rollback
                row.update(input='command', clock=dict(wall=clock.wall, mono=clock.mono))
            elif verb.startswith(('{', '[')):
                raise VpnError('data_requires_event')
            elif verb in ('trust', 'forget', 'approve', 'init', 'apply'):
                raise VpnError('not_available_here')
            else:
                raise VpnError('unknown_command')
        except VpnError as exc:
            row.update(input='command', outcome='rejected', reason=exc.code, applied=False)
        _emit(out, row)
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"applied":false,"reason":"invalid_arguments"}\n')


def _parser():
    parser = _Parser(prog='python -m proxy_workbench.trusted_networks', description=__doc__.split('\n')[0],
                     allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)
    from proxy_workbench.vpn.devices import android_usb
    usb = commands.add_parser('android-usb', allow_abbrev=False,
                              help='check an approved service over an existing or temporary Android USB forward')
    android_usb.add_arguments(usb)
    modems = commands.add_parser('modems', allow_abbrev=False, help='inspect active Linux USB modems or serve one owned HTTPS destination')
    modems.add_argument('--save-journal', action='append', metavar='FILE',
                        help='validate one group JSONL stream on stdin and save a new private journal offline')
    modems.add_argument('--read-journal', action='store_true',
                        help='summarize one group JSONL stream or saved journal on stdin offline')
    modems.add_argument('--select', type=int, help='one-based USB profile (primary only for inspection)')
    modems.add_argument('--gateway', type=int, help='also check this metered Desktop port (owner session on stdin)')
    modems.add_argument('--preflight', type=int, nargs='+', action='extend', metavar='SLOT',
                        help='check routes and socket binding without connecting or opening listeners')
    modems.add_argument('--start-ports', type=int, nargs='+', action='extend', metavar='SLOT',
                        help='serve reviewed Linux USB slots together (private JSON with per-slot credentials, '
                             'limits, optional resume_seconds and an optional group_max_bytes ceiling)')
    modems.add_argument('--require-review', action='store_true',
                        help='require a matching preflight review on stdin before starting a port or rechecking')
    modems.add_argument('--watch-profile', action='store_true',
                        help='pin SIM and profile for this Linux GSM group preflight or supervised start')
    modems.add_argument('--diagnostic-port', type=int, help='Linux loopback CONNECT port, 0 for automatic')
    modems.add_argument('--seconds', type=int, help='diagnostic lifetime (1–900 seconds)')
    modems.add_argument('--max-bytes', type=int, help='combined tunnel limit (1–67108864 bytes)')
    modems.add_argument('--confirm-owned-service', action='store_true',
                        help='approve selected modems and one owned HTTPS service (private JSON on stdin)')
    for name in ('init', 'show', 'trust', 'forget', 'check', 'interactive'):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument('--policy', required=True, type=Path)
    for name in ('trust', 'check'):
        source = commands.choices[name].add_mutually_exclusive_group(required=True)
        source.add_argument('--snapshot')
        source.add_argument('--network-manager', action='store_true',
                            help='read the current Linux NetworkManager connection locally without a scan')
        source.add_argument('--windows-wifi', action='store_true',
                            help='read current Wi-Fi on Windows only (Windows may ask for location access)')
        commands.choices[name].add_argument('--connectivity', choices=('online', 'portal'),
                                            help='with --windows-wifi only, confirm internet without sign-in '
                                                 '(online) or a pending sign-in page (portal)')
    commands.choices['trust'].add_argument('--label', required=True)
    commands.choices['trust'].add_argument('--vpn', choices=VPN_RULES, default='optional')
    commands.choices['trust'].add_argument('--profile')
    commands.choices['forget'].add_argument('--label', required=True)
    for name in ('trust', 'forget'):
        commands.choices[name].add_argument('--confirm-change', action='store_true')
    for name in ('check', 'interactive'):
        commands.choices[name].add_argument('--profile', dest='check_profile')
        commands.choices[name].add_argument('--approved', action='append', default=[])
    commands.choices['interactive'].add_argument('--mode', choices=MODES, default='sample')
    return parser


def _cli_event(args):
    if args.windows_wifi:
        event, _ = current_windows_wifi(seq=1)
        if args.connectivity is None:
            return event
        online = args.connectivity == 'online'
        return dict(event, online=online, captive='no' if online else 'yes')
    if args.connectivity:
        raise VpnError('invalid_arguments')
    if args.network_manager:
        return current_network(seq=1)
    if args.command == 'trust':
        return stamped(_read(args.snapshot), seq=0, observed_at=0.0)
    return stamped(_read(args.snapshot), seq=1, observed_at=time.time())


def main(argv=None, *, stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'android-usb':
            from proxy_workbench.vpn.devices import android_usb
            result = android_usb.check(args, stdin)
            _emit(stdout, dict(result, command='android-usb', applied=False))
            return 0 if result['outcome'] in ('passed', 'approved') else 1
        if args.command == 'modems':
            if args.save_journal or args.read_journal:
                from . import modems_journal as trusted_modems_journal
                summary = trusted_modems_journal.run(args, stdin)
                _emit(stdout, dict(command='modems', applied=False, **summary))
                return 0 if summary['complete'] else 1
            if (args.preflight is not None or args.start_ports is not None or args.require_review or args.watch_profile
                    or args.confirm_owned_service
                    or args.diagnostic_port is not None or args.seconds is not None or args.max_bytes is not None):
                from . import modems_port as trusted_modems_port

                session_id = secrets.token_hex(16) if args.start_ports else None
                sequence = 0

                def report(**event):
                    nonlocal sequence
                    if session_id:
                        sequence += 1
                        event.update(session_id=session_id, sequence=sequence)
                    _emit(stdout, dict(command='modems', applied=False, **event))

                return trusted_modems_port.run(args, stdin, report)
            from . import modems as trusted_modems
            result = trusted_modems.inspect(args.select, args.gateway, stdin)
            _emit(stdout, dict(command='modems', applied=False, **result))
            return 0
        if args.command == 'init':
            _write_policy(args.policy, TrustPolicy.new(), create=True)
            _emit(stdout, dict(command='init', networks=[], applied=False))
            return 0
        policy = TrustPolicy.loads(_read(args.policy))
        if args.command == 'show':
            _emit(stdout, dict(command='show', networks=policy.summary(), applied=False))
            return 0
        if args.command in ('trust', 'forget'):
            if not args.confirm_change:
                raise VpnError('confirmation_required')
            if args.command == 'trust':
                snapshot = parse_event(_cli_event(args))
                if args.network_manager or args.windows_wifi:
                    fields = (args.label, args.profile or '') if args.windows_wifi else (args.label,)
                    for field in fields:
                        compact = re.sub('[^0-9a-f]', '', field.lower())
                        if ((snapshot.name and snapshot.name.strip().casefold() in field.casefold())
                                or any(mac.replace(':', '') in compact for mac in snapshot.anchors)):
                            raise VpnError('label_reveals_network')
                policy = policy.with_network(snapshot, label=args.label, vpn=args.vpn, profile=args.profile)
            else:
                policy = policy.without(args.label)
            _write_policy(args.policy, policy)
            _emit(stdout, dict(command=args.command, networks=policy.summary(), applied=False))
            return 0
        approved = frozenset(args.approved)
        if args.command == 'check':
            # Omitted seq/observed_at are stamped with the current time.
            event = _cli_event(args)
            mode = 'sample' if event.get('type') == 'sample' else 'operator'
            tracker = NetworkTracker(policy, mode=mode)
            report = dict(command='check', mode=mode, observe=tracker.observe(event).public(),
                          disable=tracker.may_disable().public(), applied=False)
            if args.check_profile is not None:
                report['enable'] = tracker.may_enable(args.check_profile, approved=approved).public()
            _emit(stdout, report)
            return 0
        clock = _VirtualClock() if args.mode == 'sample' else None
        tracker = (NetworkTracker(policy, mode='sample', wall=lambda: clock.wall, monotonic=lambda: clock.mono)
                   if clock else NetworkTracker(policy))
        _emit(stdout, dict(command='interactive', mode=tracker.mode, help=_HELP, applied=False))
        return interactive(tracker, stdin, stdout, approved=approved, clock=clock)
    except VpnError as exc:
        _emit(stdout, dict(command=args.command, outcome='rejected', reason=exc.code, applied=False))
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
