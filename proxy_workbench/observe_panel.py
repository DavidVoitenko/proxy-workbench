"""One short-lived, explicitly consented before/after pair for the desktop."""
from __future__ import annotations

import secrets
import threading
import time

from . import vpn_leaks as leaks, vpn_observe as observe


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
    _require(type(document) is dict and document.keys() == fields)
    stamp = document['captured_at']
    _require(type(stamp) is int and policy['valid_from'] <= stamp <= now and now - stamp <= 60)
    _require(document['state'] in ('visible', 'partial', 'unavailable'))
    codes = document['comparison']
    _require(type(codes) is dict and codes.keys() == {'ipv4', 'ipv6'})
    result = dict(state=document['state'], comparison={})
    for channel in ('ipv4', 'ipv6'):
        count = document[channel]
        _require(type(count) is int and 0 <= count <= leaks.MAX_ADDRESSES)
        _require(codes[channel] in ('rtcSame', 'rtcChanged', 'rtcUnknown'))
        if codes[channel] != 'rtcUnknown':
            _require(previous and previous['state'] == document['state'] == 'visible'
                     and previous[channel] and count)
            _require(codes[channel] != 'rtcSame' or previous[channel] == count)
        result[channel] = count
        result['comparison'][channel] = codes[channel]
    return result


def _external(raw, policy, phase, now, first):
    if raw is None:
        return 'unknown'
    doc = leaks._decode(_raw(raw))
    _require(leaks._pair_shape(doc, leaks._SNAPSHOT) and doc['phase'] == phase
             and all(doc[key] == policy[key] for key in leaks._COMMON))
    stamp = doc['captured_at']
    _require(type(stamp) is int and policy['valid_from'] <= stamp <= now and now - stamp <= 60
             and (first is None or first['captured_at'] < stamp))
    fields = doc['channels']
    _require(type(fields) is dict and fields.keys() == {'webrtc'})
    kind, ips = leaks._sample(fields['webrtc'], phase, 'webrtc')
    _require(kind == 'addresses' and ips and not any(leaks._example(ip) for ip in ips))
    return sorted(map(str, ips))


class _Pair:
    def __init__(self, origin, policy, now):
        self.origin, self.policy = origin, policy
        self.ticket = secrets.token_hex(24)
        self.started = now
        self.until = min(policy['valid_until'], now + _TTL)
        self.end = time.monotonic() + self.until - now
        self.cancelled = threading.Event()
        self.first = self.tab = None

    def active(self):
        return (not self.cancelled.is_set() and time.monotonic() < self.end
                and self.started <= time.time() < self.until)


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

    def request(self, payload):
        action = payload['action']
        with self.lock:
            if action == 'review':
                _require(payload.keys() == _REVIEW and not self.busy)
                observe._origin(payload['origin'])
                policy = leaks.observation_policy(_raw(payload['policy']))
                now = time.time()
                if not policy['valid_from'] <= now < policy['valid_until']:
                    return dict(ok=False, code='expired')
                self._clear()
                pair = self.current = _Pair(payload['origin'], policy, now)
                self.timer = threading.Timer(pair.until - now, self.expire, args=(pair.ticket,))
                self.timer.daemon = True
                self.timer.start()
                return dict(ok=True, ticket=pair.ticket, until=int(pair.until))

            pair = self.current
            if (pair is None or type(payload.get('ticket')) is not str
                    or not secrets.compare_digest(pair.ticket, payload['ticket'])):
                return dict(ok=False, code='expired')
            if action == 'reset':
                _require(payload.keys() == {'action', 'ticket'})
                self._clear()
                return dict(ok=True)
            _require(not self.busy and payload.keys() == _CAPTURE and payload['confirm'] is True
                     and action == ('before' if pair.first is None else 'after'))
            if not pair.active():
                self._clear()
                return dict(ok=False, code='expired')
            now = int(time.time())
            tab = _tab(payload['tab'], pair.policy, pair.tab, now)
            if pair.first is not None:
                _require(pair.first['captured_at'] < payload['tab']['captured_at'])
            external = _external(payload['external'], pair.policy, action, now, pair.first)
            self.busy = True

        # A reset must be able to cancel the next step while a socket or
        # resolver is busy. Never hold a desktop or panel lock across I/O.
        keep = False
        try:
            try:
                snapshot = observe._measure(pair.origin, pair.policy, action, active=pair.active)
            except observe.ObservationError as exc:
                # Preserve independent browser evidence even when no address
                # family replied. An unreachable observer never proves blocking.
                if str(exc) not in ('origin_unavailable', 'no_verified_response'):
                    raise
                snapshot = dict({k: pair.policy[k] for k in leaks._COMMON}, phase=action,
                                captured_at=int(time.time()), channels=dict.fromkeys(leaks.CHANNELS, 'unknown'))
            snapshot['channels']['webrtc'] = external
            with self.lock:
                if self.current is not pair or not pair.active():
                    return dict(ok=False, code='expired')
                if action == 'before':
                    pair.first, pair.tab = snapshot, tab
                    keep = True
                    return dict(ok=True, captured_at=snapshot['captured_at'], tab=tab,
                                measured=[key for key, value in snapshot['channels'].items() if type(value) is list])
                report = leaks.evaluate_pair(observe._json(pair.first), observe._json(snapshot),
                                             observe._json(pair.policy))
                _require(report['verdict'] != 'invalid_input')
                report['tab_webrtc'] = {'before': pair.tab, 'after': tab}
                report['external_webrtc'] = {
                    'before': pair.first['channels']['webrtc'] != 'unknown',
                    'after': external != 'unknown',
                }
                return dict(ok=True, report=report)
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
        _require(type(payload) is dict and payload.get('action') in ('review', 'before', 'after', 'reset'))
        panel = app.__dict__.setdefault('_vpn_observe_panel', _Panel())
        return panel.request(payload)
    except observe.ObservationError as exc:
        code = 'expired' if exc.args[0] in ('run_expired', 'outside_policy_window') else 'unavailable'
        return dict(ok=False, code=code)
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return dict(ok=False, code='invalid')
    except Exception:
        return dict(ok=False, code='unavailable')
