"""Short, owner-requested USB readiness observations. No listener or dial."""
from __future__ import annotations

import math
import secrets
import threading
import time

from . import trusted_modems_port as ports
from proxy_workbench.sites.browser_check import normalize_domain
from proxy_workbench.base.browser_origin import public_ipv4
from .trusted_modems_watch import ProfileReader
from proxy_workbench.vpn.exits import VpnError


_INTERVAL = 2
_MAX_LINKS = 4
_TRANSIENT = ports._PATH_LOSS | {'mobile_sim_unavailable', 'state_changed'}
_FIELDS = {
    'modem-status': set(),
    'modem-list': {'confirm'},
    'modem-start': {'confirm', 'revision', 'host', 'address', 'slots'},
    'modem-stop': {'revision'},
}
_FAILURES = {
    'mobile_sim_mismatch': 'sim', 'mobile_activation_changed': 'activation',
    'mobile_profile_mismatch': 'profile', 'mobile_bind_unavailable': 'binding',
    'mobile_sim_unavailable': 'noSim', 'stale_review': 'changed',
}


def _validate(body):
    fields = _FIELDS.get(body['action'])
    if (fields is None or body.keys() != fields | {'action'}
            or 'confirm' in fields and body['confirm'] is not True
            or 'revision' in fields and type(body['revision']) is not str):
        raise VpnError('invalid_request')
    if body['action'] != 'modem-start':
        return
    slots = body['slots']
    if (type(slots) is not list or not 1 <= len(slots) <= _MAX_LINKS
            or any(type(row) is not dict or row.keys() != {'slot', 'seconds', 'resume_seconds'}
                   or any(type(n) is not int for n in row.values())
                   or not 1 <= row['slot'] <= 64
                   or not 1 <= row['resume_seconds'] <= row['seconds'] <= 900 for row in slots)
            or len({row['slot'] for row in slots}) != len(slots)):
        raise VpnError('invalid_request')
    try:
        if normalize_domain(body['host']) != body['host']:
            raise ValueError
        public_ipv4(body['address'])
    except ValueError:
        raise VpnError('invalid_mobile_service') from None


class _SelectedReader(ProfileReader):
    """Check the list revision before reading SIM evidence for a numbered slot."""
    def _usb(self):
        inventory = super()._usb()
        if (self.identity, inventory) != self.expected:
            raise VpnError('stale_review')
        return inventory


def _deadline(seconds):
    return time.monotonic() + seconds, time.time() + seconds


def _left(deadline):
    mono, wall = deadline
    return min(mono - time.monotonic(), wall - time.time())


class _Link:
    def __init__(self, selection, address, spec):
        self.spec = spec
        self.end = _deadline(spec['seconds'])
        self.window = None
        self.state = 'checking'
        self.reason = None
        self.losses = 0
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.worker = threading.Thread(target=self._watch, args=(selection, address), daemon=True)

    def _stop(self, reason):
        self.state, self.reason = 'stopped', reason
        self.done.set()

    def _remaining(self):
        if self.done.is_set():
            return 0
        left = _left(self.end)
        if left <= 0:
            self._stop('expired')
        elif self.window and _left(self.window) <= 0:
            self._stop('timeout')
        else:
            return left
        return 0

    def stop(self):
        with self.lock:
            if self._remaining():
                self._stop('cancelled')

    def status(self):
        with self.lock:
            remaining = self._remaining()
            window = min(remaining, _left(self.window)) if self.window else 0
            return dict(self.spec, state=self.state, reason=self.reason, interruptions=self.losses,
                        remaining=math.ceil(remaining), resume_remaining=max(0, math.ceil(window)))

    def _active(self):
        with self.lock:
            return bool(self._remaining())

    def _watch(self, selection, address):
        slot = self.spec['slot']
        original = None
        try:
            while self._active():
                try:
                    if original is None:
                        reader = _SelectedReader()
                        reader.expected = selection
                        candidate = reader.read_route(slot, address)
                        del reader, selection
                    else:
                        # Keep the original activation, even during recovery.
                        candidate = ports._route(slot, address, original, watch=True)
                    if not self._active():
                        return
                    with ports._bound(candidate):
                        if not self._active():
                            return
                        ports._route(slot, address, candidate, watch=True)
                except VpnError as exc:
                    with self.lock:
                        if not self._remaining():
                            return
                        if original is None or exc.code not in _TRANSIENT:
                            self._stop(_FAILURES.get(exc.code, 'unavailable'))
                            return
                        if not self.window:
                            self.losses += 1
                            self.window = _deadline(self.spec['resume_seconds'])
                        self.state = 'paused'
                        self.reason = _FAILURES.get(exc.code)
                else:
                    with self.lock:
                        if not self._remaining():
                            return
                        original = candidate
                        self.state = 'returned' if self.losses else 'ready'
                        self.window = self.reason = None
                with self.lock:
                    delay = min(_INTERVAL, self._remaining())
                    if self.window:
                        delay = min(delay, _left(self.window), self.spec['resume_seconds'] / 2)
                self.done.wait(delay)
        except Exception:
            # Never let manager errors or private object paths reach stderr.
            with self.lock:
                if self._remaining():
                    self._stop('unavailable')


class DesktopModems:
    def __init__(self):
        self.lock = threading.Lock()
        self.closed = False
        self.selection = self.revision = None
        self.links = []

    def close(self):
        with self.lock:
            self.closed = True
            self.selection = self.revision = None
            for link in self.links:
                link.stop()
        for link in self.links:
            link.worker.join()

    def _list(self):
        if any(link.worker.is_alive() for link in self.links):
            raise VpnError('unavailable')
        self.selection = None
        try:
            reader = ProfileReader()
            inventory = reader._usb()
            if inventory != reader._usb() or reader.identity != reader._identity():
                raise VpnError('stale_review')
            reader._timeout()
            rows = [row for row in reader._public_usb(inventory) if row['kind'] == 'gsm']
        except (OSError, ValueError, TypeError, LookupError, OverflowError, RuntimeError):
            raise VpnError('unavailable') from None
        self.links = []
        self.revision = secrets.token_hex(16)
        self.selection = _deadline(300), (reader.identity, inventory), {row['slot'] for row in rows}
        return dict(revision=self.revision, profiles=rows)

    def action(self, body):
        _validate(body)
        with self.lock:
            if self.closed:
                raise VpnError('unavailable')
            action = body['action']
            if action == 'modem-list':
                return self._list()
            if 'revision' in body and body['revision'] != self.revision:
                raise VpnError('stale_review')
            if action == 'modem-start':
                if self.selection is None:
                    raise VpnError('stale_review')
                end, expected, available = self.selection
                self.selection = None
                if _left(end) <= 0 or any(row['slot'] not in available for row in body['slots']):
                    raise VpnError('stale_review')
                self.revision = secrets.token_hex(16)
                try:
                    for spec in body['slots']:
                        link = _Link(expected, body['address'], spec.copy())
                        link.worker.start()
                        self.links.append(link)
                except RuntimeError:
                    for link in self.links:
                        link.stop()
                    raise VpnError('unavailable') from None
            if action == 'modem-stop':
                if not self.links:
                    raise VpnError('stale_review')
                for link in self.links:
                    link.stop()
            return dict(revision=self.revision if self.links else None,
                        slots=[link.status() for link in self.links])
