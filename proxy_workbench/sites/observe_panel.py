"""One short-lived, explicitly consented before/after pair for the desktop."""
from __future__ import annotations

import secrets
import threading
import time

from proxy_workbench.vpn import leaks, observe


_REVIEW = {'action', 'origin', 'policy'}
_CAPTURE = {'action', 'ticket', 'confirm', 'tab', 'external'}
_TTL = 300


def _require(ok):
    if not ok:
        raise ValueError


def _raw(text):
    _require(type(text) is str and 0 < len(text) <= leaks.MAX_BYTES)
    return text.encode('utf-8')


def _tab(document, policy, previous, now):
    """Only counts and fixed codes can leave the tab. Never use these as egress IPs."""
    fields = {'captured_at', 'state', 'ipv4', 'ipv6', 'comparison'}
    _require(type(document) is dict)
    if previous and 'baseline_matches' in document:
        fields.add('baseline_matches')
    _require(document.keys() == fields)
    stamp = document['captured_at']
    _require(type(stamp) is int and policy['valid_from'] <= stamp <= now and now - stamp <= 60)
    _require(document['state'] in ('visible', 'partial', 'unavailable'))
    codes = document['comparison']
    _require(type(codes) is dict and codes.keys() == {'ipv4', 'ipv6'})
    result = dict(state=document['state'], comparison={})
    if previous:
        matches = document.get('baseline_matches', {})
        if 'baseline_matches' in document:
            _require(type(matches) is dict and matches.keys() == codes.keys())
        result['baseline_matches'] = {}
    for channel in ('ipv4', 'ipv6'):
        count = document[channel]
        _require(type(count) is int and 0 <= count <= leaks.MAX_ADDRESSES)
        _require(codes[channel] in ('rtcSame', 'rtcChanged', 'rtcUnknown'))
        if codes[channel] != 'rtcUnknown':
            _require(previous and previous['state'] == document['state'] == 'visible'
                     and previous[channel] and count)
            _require(codes[channel] != 'rtcSame' or previous[channel] == count)
        if previous:
            # Older tabs reported set equality only. A changed set alone
            # cannot establish that all addresses have been replaced.
            same = codes[channel] == 'rtcSame'
            overlap = matches.get(channel, count if same else None)
            if codes[channel] == 'rtcUnknown':
                _require(overlap is None)
            elif matches:
                _require(type(overlap) is int and 0 <= overlap <= min(previous[channel], count))
                _require((previous[channel] == count == overlap) == same)
            result['baseline_matches'][channel] = overlap
        result[channel] = count
        result['comparison'][channel] = codes[channel]
    return result


def _include_tab(report, before, after):
    matches = after['baseline_matches'].values()
    status = 'retained' if any(matches) else 'inconclusive' if None in matches else 'disjoint'
    report['tab_webrtc'] = dict(before=before, after=after, status=status)
    # Host candidates can raise uncertainty, never prove an egress leak
    # or replace missing independent evidence.
    if status != 'disjoint' and report['verdict'] == 'no_leak_observed':
        report['verdict'] = 'incomplete'


def _external(raw, policy, phase, now, first, *, earliest=0):
    if raw is None:
        return 'unknown'
    doc = leaks._decode(_raw(raw))
    _require(leaks._pair_shape(doc, leaks._SNAPSHOT) and doc['phase'] == phase
             and all(doc[key] == policy[key] for key in leaks._COMMON))
    stamp = doc['captured_at']
    _require(type(stamp) is int and policy['valid_from'] <= stamp <= now and now - stamp <= 60
             and stamp >= earliest and (first is None or first['captured_at'] < stamp))
    fields = doc['channels']
    _require(type(fields) is dict and fields.keys() == {'webrtc'})
    kind, ips = leaks._sample(fields['webrtc'], phase, 'webrtc')
    _require(kind == 'addresses' and ips and not any(leaks._example(ip) for ip in ips))
    return sorted(map(str, ips))


def _display(snapshot):
    """Only normalized observed addresses, never the independent expected list."""
    result = {}
    for channel in leaks.CHANNELS:
        _, addresses = leaks._sample(snapshot['channels'].get(channel), snapshot['phase'], channel)
        result[channel] = sorted(map(str, addresses))
    return result


class _Pair:
    def __init__(self, origin, policy, now, watch=None, *, display_addresses=False, external_file=False):
        self.external_file = external_file
        self.ready_at = 0
        self.display_addresses = display_addresses
        self.watch = watch
        self.ready = False
        self.origin, self.policy = origin, policy
        self.ticket = secrets.token_hex(24)
        self.started = now
        self.until = min(policy['valid_until'], watch.wall + watch.ttl if watch else now + _TTL)
        self.end = time.monotonic() + self.until - now
        self.cancelled = threading.Event()
        self.first = self.tab = None

    def active(self):
        return (not self.cancelled.is_set() and time.monotonic() < self.end
                and self.started <= time.time() < self.until)

    def continuing(self):
        if self.watch and self.active():
            self.watch.verify('before' if self.first is None else 'after')
        return self.active()


class _Panel:
    def __init__(self):
        self.lock = threading.Lock()
        self.current = self.timer = None
        self.busy = False

    def _clear(self):
        if self.current is not None:
            self.current.cancelled.set()
            self.current = None
            self.timer.cancel()
            self.timer = None

    def expire(self, ticket):
        with self.lock:
            if self.current is not None and self.current.ticket == ticket:
                self._clear()

    def pending_watch(self):
        """Only an approved, completed baseline can follow a Desktop activation."""
        with self.lock:
            pair = self.current
            if pair and pair.first is not None and not self.busy and not pair.ready and pair.active():
                return pair.watch
        return None

    def _review(self, app, payload):
        paired = payload['action'] == 'pair-review'
        fields = _REVIEW | {'uuid'} if paired else _REVIEW
        external_file = payload.get('external_file', False)
        if 'external_file' in payload:
            _require(paired and external_file is True)
            fields.add('external_file')
        show = payload.get('display_addresses', False)
        _require(type(show) is bool and payload.keys() - {'display_addresses'} == fields)
        observe._origin(payload['origin'])
        policy = leaks.observation_policy(_raw(payload['policy']))
        if not policy['valid_from'] <= time.time() < policy['valid_until']:
            return dict(ok=False, code='expired')
        with self.lock:
            _require(not self.busy)
            previous = self.current
        watch = None
        if paired:
            from proxy_workbench.vpn.observe_pair import ProfileWatch
            watch = ProfileWatch(app, payload['uuid'])
        with self.lock:
            _require(not self.busy and self.current is previous)
            now = time.time()
            pair = _Pair(payload['origin'], policy, now, watch, display_addresses=show,
                         external_file=external_file)
            if not policy['valid_from'] <= now < pair.until:
                return dict(ok=False, code='expired')
            self._clear()
            self.current = pair
            self.timer = threading.Timer(pair.until - now, self.expire, args=(pair.ticket,))
            self.timer.daemon = True
            self.timer.start()
            return dict(ok=True, ticket=pair.ticket, until=int(pair.until))

    def request(self, payload, app=None):
        action = payload['action']
        if action in ('review', 'pair-review'):
            return self._review(app, payload)
        with self.lock:
            pair = self.current
            if (pair is None or type(payload.get('ticket')) is not str
                    or not secrets.compare_digest(pair.ticket, payload['ticket'])):
                return dict(ok=False, code='expired')
            if action == 'reset':
                _require(payload.keys() == {'action', 'ticket'})
                self._clear()
                return dict(ok=True)
            _require(not self.busy)
            phase = 'before' if pair.first is None else 'after'
            checking = action == 'pair-ready'
            if checking:
                _require(pair.watch and phase == 'after' and not pair.ready
                         and payload.keys() == {'action', 'ticket'})
            elif pair.watch:
                _require(action == 'pair-' + phase and (phase == 'before' or pair.ready))
                keys = {'action', 'ticket', 'tab'}
                if phase == 'before':
                    keys.update(('confirm_pair', 'origin', 'uuid'))
                    _require(payload['confirm_pair'] is True and payload['origin'] == pair.origin
                             and payload['uuid'] == pair.watch.uuid)
                if pair.external_file:
                    keys.add('external')
                    if phase == 'before':
                        keys.add('confirm_external')
                        _require(payload.get('confirm_external') is True)
                _require(payload.keys() == keys)
            else:
                _require(action == phase and payload.keys() == _CAPTURE and payload['confirm'] is True)
            if not pair.active():
                self._clear()
                return dict(ok=False, code='expired')
            if not checking:
                now = int(time.time())
                tab = _tab(payload['tab'], pair.policy, pair.tab, now)
                if pair.first is not None:
                    _require(pair.first['captured_at'] < payload['tab']['captured_at'])
                try:
                    external = _external(payload.get('external'), pair.policy, phase, now, pair.first,
                                         earliest=pair.ready_at)
                except (ValueError, TypeError, RecursionError):
                    if not pair.external_file:
                        raise
                    # A writer may have left the previous phase or an unfinished
                    # file. Never reuse that evidence or suppress a network signal.
                    external = 'unknown'
            self.busy = True

        # A reset must be able to cancel the next step while a socket or
        # resolver is busy. Never hold a desktop or panel lock across I/O.
        keep = False
        try:
            if checking:
                # Check the transition before the tab starts gathering ICE.
                if not pair.continuing():
                    return dict(ok=False, code='expired')
                with self.lock:
                    if self.current is not pair or not pair.active():
                        return dict(ok=False, code='expired')
                    # Whole-second snapshots cannot order an observation
                    # made in the same second as activation verification.
                    pair.ready_at = int(time.time()) + 1
                    keep = pair.ready = True
                    return dict(ok=True)
            try:
                snapshot = observe._measure(pair.origin, pair.policy, phase, active=pair.continuing)
            except observe.ObservationError as exc:
                # Preserve independent browser evidence even when no address
                # family replied. An unreachable observer never proves blocking.
                if pair.watch or str(exc) not in ('origin_unavailable', 'no_verified_response'):
                    raise
                snapshot = dict({k: pair.policy[k] for k in leaks._COMMON}, phase=phase,
                                captured_at=int(time.time()), channels=dict.fromkeys(leaks.CHANNELS, 'unknown'))
            snapshot['channels']['webrtc'] = external
            with self.lock:
                if self.current is not pair or not pair.active():
                    return dict(ok=False, code='expired')
                if phase == 'before':
                    pair.first, pair.tab = snapshot, tab
                    keep = True
                    return dict(ok=True, captured_at=snapshot['captured_at'], tab=tab,
                                measured=[key for key, value in snapshot['channels'].items() if type(value) is list])
                report = leaks.evaluate_pair(observe._json(pair.first), observe._json(snapshot),
                                             observe._json(pair.policy))
                _require(report['verdict'] != 'invalid_input')
                _include_tab(report, pair.tab, tab)
                report['external_webrtc'] = {
                    'before': pair.first['channels']['webrtc'] != 'unknown',
                    'after': external != 'unknown',
                }
                response = dict(ok=True, report=report)
                if pair.display_addresses:
                    # Consent is fixed at review, never supplied by a follow-up
                    # request. Keep these out of the report and saved data.
                    response['display'] = dict(before=_display(pair.first), after=_display(snapshot))
                return response
        finally:
            with self.lock:
                self.busy = False
                if not keep and self.current is pair:
                    self._clear()


def handler(app, payload):
    """For the authenticated desktop POST route only. No path or free-form request options."""
    try:
        if getattr(app, 'vpn_preview', None) is None:
            return dict(ok=False, code='unavailable')
        _require(type(payload) is dict and payload.get('action') in (
            'review', 'before', 'after', 'reset', 'pair-review', 'pair-before', 'pair-ready', 'pair-after'))
        panel = app.__dict__.setdefault('_vpn_observe_panel', _Panel())
        return panel.request(payload, app)
    except observe.ObservationError as exc:
        code = 'expired' if exc.args[0] in ('run_expired', 'outside_policy_window') else 'unavailable'
        return dict(ok=False, code=code)
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return dict(ok=False, code='invalid')
    except Exception:
        return dict(ok=False, code='unavailable')
