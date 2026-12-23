"""Integrated loopback bad-network lab bound to local Workbench group ports."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import json
from math import gcd
from pathlib import Path
import re
import secrets
import signal
import socket
import sys
import threading

from . import group_ports
from proxy_workbench.base import maintenance, paths
from proxy_workbench.network import lab

SCHEMA_VERSION = 1
HOST = '127.0.0.1'
UDP_SCOPE = 'udp_loopback_echo'
UDP_MAX_BYTES = 1200
UDP_MAX_SECONDS = 120
TRANSPORT_SCOPE = 'tcp_connection_level'
TRANSPORT_NOTE = (
    'TCP connection-level impairments on 127.0.0.1 only '
    '(delay, jitter, per-connection and shared rate caps, mid-stream cutoffs, '
    'connection resets and recovery waits). Does not emulate IP packet loss, '
    'modify protocols, or log addresses, payloads or credentials.'
)

# Integrated bad-network presets for Group Ports: reproducible delay + jitter,
# shared aggregate throughput cap, partial mid-stream drop, and connection-level
# outages with recovery.
GROUP_PROFILES = {
    '3g': {
        'delay_ms': 120,
        'jitter_ms': 60,
        'rate_kib_s': 128,
        'shared_rate_kib_s': 128,
        'loss_percent': 2,
        'disconnect_after_bytes': 32768,
        'disconnect_connections': 1,
        'fail_first_connections': 0,
        'outage_cycle': (5, 1),
    },
    'poor-wifi': {
        'delay_ms': 60,
        'jitter_ms': 80,
        'rate_kib_s': 512,
        'shared_rate_kib_s': 512,
        'loss_percent': 5,
        'disconnect_after_bytes': 65536,
        'disconnect_connections': 1,
        'fail_first_connections': 0,
        'outage_cycle': (4, 1),
    },
}

PROFILE_META = {
    '3g': {
        'label': '3G mobile',
        'summary': '120 ms delay + 0..60 ms jitter, 128 KiB/s shared cap, 2% TCP recovery waits, '
                   '1st stream cut at 32 KiB, 1/5 connection outage',
    },
    'poor-wifi': {
        'label': 'Poor Wi-Fi',
        'summary': '60 ms delay + 0..80 ms jitter, 512 KiB/s shared cap, 5% TCP recovery waits, '
                   '1st stream cut at 64 KiB, 1/4 connection outage',
    },
    'slow-response': {
        'label': 'Slow response',
        'summary': '1000 ms one-way delay and 64 KiB/s per connection',
    },
    'mid-stream-drop': {
        'label': 'Mid-stream drop',
        'summary': 'Cuts the first forwarded stream at 16 KiB, later connections complete',
    },
    'recover-after-failures': {
        'label': 'Recover after failures',
        'summary': 'Resets the first 3 connections before forwarding, later connections succeed',
    },
    'periodic-outage': {
        'label': 'Periodic outage',
        'summary': '40 ms delay + 0..60 ms jitter, 512 KiB/s, forwards 3 then resets 2 connections',
    },
    'stream-stalls': {
        'label': 'TCP stream pauses',
        'summary': '30 ms delay, 512 KiB/s, 0..45 ms jitter per 16 KiB and a 180 ms pause before every third block',
    },
}

_INT_FIELDS = (
    'delay_ms',
    'loss_percent',
    'jitter_ms',
    'stream_jitter_ms',
    'stall_ms',
    'rate_kib_s',
    'shared_rate_kib_s',
    'disconnect_after_bytes',
    'disconnect_connections',
    'fail_first_connections',
)
_SETTING_KEYS = frozenset((*_INT_FIELDS, 'outage_cycle'))
_DESKTOP_CUSTOM = {'delay_ms', 'shared_rate_kib_s', 'loss_percent', 'disconnect_after_bytes'}
_GROUP_ID_RE = re.compile(r'^[a-f0-9]{16}$')
_BINDING_RE = re.compile(r'^[a-f0-9]{32}$')
_START_FIELDS = {
    'action',
    'group_id',
    'profile',
    'listen_port',
    'expected_port',
    'expected_binding',
    'start_group',
    *_SETTING_KEYS,
}


class GroupNetworkLabError(ValueError):
    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or code)


@dataclass(frozen=True)
class UdpEchoLimits:
    datagrams: int = lab.MAX_DATAGRAMS
    seconds: int = 60

    def __post_init__(self):
        if type(self.datagrams) is not int or not 1 <= self.datagrams <= lab.MAX_DATAGRAMS:
            raise GroupNetworkLabError('invalid_settings', f'--datagrams must be in 1..{lab.MAX_DATAGRAMS}')
        if type(self.seconds) is not int or not 1 <= self.seconds <= UDP_MAX_SECONDS:
            raise GroupNetworkLabError('invalid_settings', f'--udp-seconds must be in 1..{UDP_MAX_SECONDS}')


def _profile_defaults(name):
    if name in GROUP_PROFILES:
        return dict(GROUP_PROFILES[name])
    if name in lab.SCENARIOS:
        return dict(lab.SCENARIOS[name])
    raise GroupNetworkLabError('invalid_settings', f'Unknown profile: {name}')


def _parse_cycle(value):
    if isinstance(value, str):
        return lab._cycle(value)
    if (isinstance(value, (tuple, list)) and len(value) == 2
            and all(type(part) is int for part in value)):
        return tuple(value)
    raise GroupNetworkLabError('invalid_settings', 'Expected outage_cycle N:M')


def _settings_dict(settings):
    period, resets = settings.outage_cycle
    return {
        'delay_ms': settings.delay_ms,
        'loss_percent': settings.loss_percent,
        'jitter_ms': settings.jitter_ms,
        'stream_jitter_ms': settings.stream_jitter_ms,
        'stall_ms': settings.stall_ms,
        'rate_kib_s': settings.rate_kib_s,
        'shared_rate_kib_s': settings.shared_rate_kib_s,
        'disconnect_after_bytes': settings.disconnect_after_bytes,
        'disconnect_connections': settings.disconnect_connections,
        'fail_first_connections': settings.fail_first_connections,
        'outage_cycle': f'{period}:{resets}',
    }


def _profile_row(name):
    raw = _profile_defaults(name)
    settings = lab.Settings(1, **raw)
    meta = PROFILE_META[name]
    return {
        'id': name,
        'label': meta['label'],
        'summary': meta['summary'],
        'settings': _settings_dict(settings),
    }


def form_schema():
    """Describe the user-facing form fields, profiles, and transport scope."""
    return {
        'schema': SCHEMA_VERSION,
        'transport_scope': TRANSPORT_SCOPE,
        'ip_packet_loss_emulated': False,
        'transport_note': TRANSPORT_NOTE,
        'profiles': [_profile_row(name) for name in PROFILE_META],
        'fields': [
            {'name': 'group_id', 'type': 'group_select', 'required': True, 'label': 'Group port'},
            {'name': 'profile', 'type': 'select', 'required': False, 'default': '3g', 'label': 'Network profile'},
            {'name': 'listen_port', 'type': 'integer', 'min': 0, 'max': 65535, 'default': 0,
             'label': 'Lab loopback port (0 = auto)'},
            {'name': 'delay_ms', 'type': 'integer', 'min': 0, 'max': 10000, 'label': 'One-way delay (ms)'},
            {'name': 'loss_percent', 'type': 'integer', 'min': 0, 'max': 100,
             'label': 'Share of 1 KiB blocks with simulated TCP recovery waits (%)'},
            {'name': 'jitter_ms', 'type': 'integer', 'min': 0, 'max': 10000, 'label': 'Jitter (ms)'},
            {'name': 'stream_jitter_ms', 'type': 'integer', 'min': 0, 'max': 10000,
             'label': 'Jitter per 16 KiB (ms)'},
            {'name': 'stall_ms', 'type': 'integer', 'min': 0, 'max': 10000,
             'label': 'Pause before every third 16 KiB block (ms)'},
            {'name': 'rate_kib_s', 'type': 'integer', 'min': 0, 'max': 1024 * 1024,
             'label': 'Per-connection cap (KiB/s)'},
            {'name': 'shared_rate_kib_s', 'type': 'integer', 'min': 0, 'max': 1024 * 1024,
             'label': 'Shared group cap (KiB/s)'},
            {'name': 'disconnect_after_bytes', 'type': 'integer', 'min': 0, 'label': 'Cut stream after bytes'},
            {'name': 'disconnect_connections', 'type': 'integer', 'min': 0, 'max': lab.MAX_SCENARIO_CONNECTIONS,
             'label': 'Cut first N connections'},
            {'name': 'fail_first_connections', 'type': 'integer', 'min': 0, 'max': lab.MAX_SCENARIO_CONNECTIONS,
             'label': 'Reset first N connections'},
            {'name': 'outage_cycle', 'type': 'cycle', 'pattern': r'^[0-9]{1,3}:[0-9]{1,3}$',
             'label': 'Outage cycle (N:M)'},
            {'name': 'start_group', 'type': 'boolean', 'default': False,
             'label': 'Start stopped group automatically'},
        ],
        'actions': ['status', 'start', 'switch', 'stop'],
    }


def build_settings(gateway_port, *, profile=None, listen_port=0, overrides=None):
    """Validate and assemble network_lab.Settings for a bound group port."""
    if type(gateway_port) is not int or not 1 <= gateway_port <= 65535:
        raise GroupNetworkLabError('invalid_settings', 'Invalid group port')
    if type(listen_port) is not int or not 0 <= listen_port <= 65535:
        raise GroupNetworkLabError('invalid_settings', 'Invalid listen port')
    if listen_port == gateway_port:
        raise GroupNetworkLabError('same_port', 'Lab listen port must differ from group port')
    values = _profile_defaults(profile) if profile is not None else {}
    overrides = dict(overrides or {})
    unknown = set(overrides) - _SETTING_KEYS
    if unknown:
        raise GroupNetworkLabError('invalid_settings', f'Unsupported setting(s): {", ".join(sorted(unknown))}')
    for key in _INT_FIELDS:
        if key in overrides and overrides[key] is not None:
            if type(overrides[key]) is not int:
                raise GroupNetworkLabError('invalid_settings', f'{key} must be an integer')
            values[key] = overrides[key]
    if 'outage_cycle' in overrides and overrides['outage_cycle'] is not None:
        try:
            values['outage_cycle'] = _parse_cycle(overrides['outage_cycle'])
        except argparse.ArgumentTypeError as exc:
            raise GroupNetworkLabError('invalid_settings', str(exc)) from None
    if (overrides.get('disconnect_after_bytes') == 0
            and overrides.get('disconnect_connections') is None):
        values['disconnect_connections'] = 0
    try:
        return lab.Settings(gateway_port, listen_port=listen_port, **values)
    except ValueError as exc:
        if 'different port' in str(exc):
            raise GroupNetworkLabError('same_port', str(exc)) from None
        raise GroupNetworkLabError('invalid_settings', str(exc)) from None


class _BackgroundLab:
    """Own one loopback lab listener on a dedicated asyncio event loop thread."""

    def __init__(self, settings, binding, *, profile, owns_group_listener, verify_target,
                 detect_stop_reason, on_finished=None, max_clients=None, idle_seconds=None, udp_echo=None):
        self.settings = settings
        self.binding = binding
        self.session_id = secrets.token_hex(16)
        self.profile = profile
        self.owns_group_listener = owns_group_listener
        self.counters = lab.LabCounters()
        self.udp_echo = udp_echo
        if udp_echo is not None:
            self._udp_counts = dict(received=0, rejected=0, intentional_losses=0, delivered=0,
                                    request_bytes=0, reply_bytes=0)
        self.listen_port = None
        self._verify_target = verify_target
        self._detect_stop_reason = detect_stop_reason
        self._on_finished = on_finished
        self._max_clients = max_clients
        self._idle_seconds = idle_seconds
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._finished = threading.Event()
        self._stop_event = None
        self._startup_error = None
        self._reason_lock = threading.RLock()
        self._stop_reason = None
        self._summary = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait()
        if self._startup_error is not None:
            self._thread.join(timeout=5)
            raise self._startup_error

    def _set_reason(self, reason):
        with self._reason_lock:
            if self._stop_reason is None:
                self._stop_reason = reason

    def _trigger_binding_lost(self):
        self._set_reason(self._detect_stop_reason(self.binding))
        if self._stop_event is not None and not self._loop.is_closed():
            try:
                self._loop.call_soon_threadsafe(self._stop_event.set)
            except RuntimeError:
                pass

    def _build_summary(self, *, include_stop_reason=False):
        data = {
            'group_id': self.binding.group_id,
            'group_name': self.binding.group_name,
            'group_port': self.binding.port,
            'host': HOST,
            'listen_port': self.listen_port,
            'profile': self.profile,
            'owns_group_listener': self.owns_group_listener,
            'settings': _settings_dict(self.settings),
            'counters': self.counters.snapshot(),
        }
        if self.udp_echo is not None:
            counts = self._udp_counts.copy()
            counts['unfinished'] = (counts['received'] - counts['rejected']
                                    - counts['intentional_losses'] - counts['delivered'])
            counts['duration_s'] = data['counters']['duration_s']
            data.update(transport_scope=UDP_SCOPE, settings=self.settings.udp_settings(), counters=counts,
                        limits=dict(datagrams=self.udp_echo.datagrams, seconds=self.udp_echo.seconds,
                                    max_datagram_bytes=UDP_MAX_BYTES))
        if include_stop_reason:
            with self._reason_lock:
                data['stop_reason'] = self._stop_reason or 'stopped'
        return data

    def snapshot(self):
        return self._build_summary(include_stop_reason=False)

    def summary(self):
        with self._reason_lock:
            if self._summary is not None:
                return dict(self._summary)
        return self._build_summary(include_stop_reason=True)

    def is_alive(self):
        return self._thread.is_alive() and not self._finished.is_set()

    def _run(self):
        try:
            self._loop.run_until_complete(self._serve())
        except BaseException as exc:
            if not self._ready.is_set():
                self._startup_error = exc
                self._ready.set()
        finally:
            try:
                if not self._loop.is_closed():
                    self._loop.close()
            finally:
                self._finished.set()

    async def _serve_udp(self):
        """Echo only to the first local client. Never open an upstream or parse data."""
        counts = self._udp_counts
        rate = self.settings.udp_settings()['rate_kib_s'] * 1024
        peer = None
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((HOST, self.settings.listen_port))
            sock.setblocking(False)
            endpoint = sock.getsockname()
            if endpoint[1] == self.binding.port:
                raise GroupNetworkLabError('same_port')
            self.listen_port = endpoint[1]
            deadline = self._loop.time() + self.udp_echo.seconds
            self._ready.set()
            # Check binding and stop even while idle or delaying a single reply.
            async def wait_until(when):
                while not self._stop_event.is_set():
                    if not self._verify_target():
                        self._set_reason(self._detect_stop_reason(self.binding))
                        return False
                    now = self._loop.time()
                    if now >= deadline:
                        self._set_reason('time_limit')
                        return False
                    if now >= when:
                        return True
                    try:
                        await asyncio.wait_for(self._stop_event.wait(), min(.2, when - now, deadline - now))
                    except TimeoutError:
                        pass
                return False

            async def receive_one():
                # Keep the same read across health polls. Cancelling it on
                # every tick can drop data already dequeued by the OS.
                pending = self._loop.create_task(self._loop.sock_recvfrom(sock, 65535))
                try:
                    while True:
                        done, _ = await asyncio.wait((pending,), timeout=.1)
                        if not await wait_until(0):
                            return None
                        if done:
                            return pending.result()
                finally:
                    if not pending.done():
                        pending.cancel()
                        await asyncio.gather(pending, return_exceptions=True)

            index = 0
            while counts['received'] < self.udp_echo.datagrams:
                if not await wait_until(0):
                    return
                result = await receive_one()
                if result is None:
                    return
                data, sender = result
                counts['received'] += 1
                if (sender[0] != HOST or not sender[1] or sender == endpoint
                        or (peer is not None and peer != sender) or not 1 <= len(data) <= UDP_MAX_BYTES):
                    counts['rejected'] += 1
                    continue
                peer = sender
                counts['request_bytes'] += len(data)
                drop = self.settings.loss_at(index)
                delay = self.settings.latency_ms(index) / 1000 + (len(data) / rate if rate else 0)
                index += 1
                if not await wait_until(self._loop.time() + delay * (1 if drop else 2)):
                    return
                if drop:
                    counts['intentional_losses'] += 1
                else:
                    if sock.sendto(data, peer) != len(data):
                        raise OSError('Incomplete UDP echo')
                    counts['delivered'] += 1
                    counts['reply_bytes'] += len(data)
            self._set_reason('datagram_limit')

    async def _serve(self):
        self._stop_event = asyncio.Event()
        try:
            if self.udp_echo is not None:
                await self._serve_udp()
                return
            async with lab.listen(
                self.settings,
                verify_target=self._verify_target,
                counters=self.counters,
                on_binding_lost=self._trigger_binding_lost,
                max_clients=self._max_clients,
                idle_seconds=self._idle_seconds,
            ) as port:
                if port == self.binding.port:
                    raise GroupNetworkLabError('same_port', 'Lab listen port matched group port')
                self.listen_port = port
                self._ready.set()
                await self._stop_event.wait()
        except Exception as exc:
            if not self._ready.is_set():
                if isinstance(exc, GroupNetworkLabError):
                    self._startup_error = exc
                elif isinstance(exc, OSError):
                    self._startup_error = GroupNetworkLabError('port_unavailable', 'Lab listen port unavailable')
                elif isinstance(exc, ValueError) and 'Automatic port matches' in str(exc):
                    self._startup_error = GroupNetworkLabError('same_port', str(exc))
                else:
                    self._startup_error = GroupNetworkLabError('port_unavailable', str(exc))
                self._ready.set()
                return
            if self.udp_echo is not None:
                self._set_reason('socket_error' if isinstance(exc, OSError) else 'echo_error')
                return
            raise
        finally:
            if self.listen_port is not None:
                self.counters.mark_stopped()
                with self._reason_lock:
                    if self._stop_reason is None:
                        self._stop_reason = 'stopped'
                summary = self._build_summary(include_stop_reason=True)
                with self._reason_lock:
                    self._summary = summary
                if self._on_finished is not None:
                    try:
                        self._on_finished(self, dict(summary))
                    except Exception:
                        pass

    def stop(self, reason='manual'):
        self._set_reason(reason)
        if self._stop_event is not None and not self._loop.is_closed():
            try:
                self._loop.call_soon_threadsafe(self._stop_event.set)
            except RuntimeError:
                pass
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=5)
        self.counters.mark_stopped()
        return self.summary()


class GroupNetworkLab:
    """Manage one integrated loopback bad-network lab over an in-process GroupPorts."""

    def __init__(self, group_ports_manager, *, max_clients=None, idle_seconds=None, udp_echo=None):
        if udp_echo is not None and not isinstance(udp_echo, UdpEchoLimits):
            raise GroupNetworkLabError('invalid_settings')
        self._udp_echo = udp_echo
        self._manager = group_ports_manager
        self._max_clients = max_clients
        self._idle_seconds = idle_seconds
        self._transition_lock = threading.Lock()
        self._udp_lock = threading.Lock()
        self._lock = threading.RLock()
        self._closed = False
        self._active = None
        self._active_port = None
        self._last_summary = None
        self._listeners = []
        self._manager.register_port_reservation(self._reserved_ports)
        self._manager.register_lifecycle_hook(self._on_group_lifecycle)

    def _reserved_ports(self):
        port = self._active_port
        return (port,) if type(port) is int and 1 <= port <= 65535 else ()

    def register_stop_listener(self, callback):
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def unregister_stop_listener(self, callback):
        with self._lock:
            self._listeners = [item for item in self._listeners if item is not callback]

    def _notify_stop_listeners(self, summary):
        with self._lock:
            callbacks = list(self._listeners)
        for callback in callbacks:
            try:
                callback(summary)
            except Exception:
                continue

    def _detect_stop_reason(self, binding):
        if self._manager._closed:
            return 'manager_closed'
        try:
            if group_ports._config_stamp(self._manager.path) != binding.config_stamp:
                return 'config_changed'
        except OSError:
            return 'config_changed'
        current = self._manager.get_listener_binding(binding.group_id)
        if current is None:
            return 'group_stopped'
        if current != binding:
            return 'binding_changed'
        return 'binding_changed'

    def _on_runner_finished(self, runner, summary):
        notify = False
        with self._lock:
            if self._active is runner:
                self._active = None
                self._active_port = None
                self._last_summary = summary
                notify = True
        if notify:
            self._notify_stop_listeners(summary)

    def _on_group_lifecycle(self, event, group_id):
        runner = None
        summary = None
        reason = None
        with self._lock:
            if self._active is None:
                return
            active_gid = self._active.binding.group_id
            if event == 'close':
                reason = 'manager_closed'
            elif group_id == active_gid:
                reason = {
                    'stop': 'group_stopped',
                    'delete': 'group_deleted',
                    'save': 'config_changed',
                }.get(event, 'binding_changed')
            else:
                return
            runner = self._active
            self._active = None
            self._active_port = None
        if runner is not None:
            summary = runner.stop(reason)
            with self._lock:
                self._last_summary = summary
            self._notify_stop_listeners(summary)

    def _reap_finished_locked(self):
        if self._active is not None and not self._active.is_alive():
            runner = self._active
            self._active = None
            self._active_port = None
            self._last_summary = runner.summary()

    def _ensure_open_locked(self):
        if self._closed or self._manager._closed:
            raise GroupNetworkLabError('closed', 'Group network lab is closed')

    def _group_catalog(self):
        try:
            status = self._manager.status()
        except group_ports.GroupPortError as exc:
            raise GroupNetworkLabError(exc.code, exc.code) from None
        items = []
        for row in status['groups']:
            if row['running']:
                selectable, reason = True, None
            elif row['available'] <= 0:
                selectable, reason = False, 'empty_group'
            elif row.get('budget') and row['budget'].get('exhausted'):
                selectable, reason = False, 'budget_exhausted'
            else:
                selectable, reason = True, 'group_stopped'
            items.append({
                'id': row['id'],
                'name': row['name'],
                'host': HOST,
                'port': row['port'],
                'running': bool(row['running']),
                'available': row['available'],
                'selectable': selectable,
                'reason': reason,
            })
        return items

    def _status_locked(self):
        self._reap_finished_locked()
        session = self._active.snapshot() if self._active is not None else None
        return {
            'schema': SCHEMA_VERSION,
            'running': session is not None,
            'transport_scope': UDP_SCOPE if self._udp_echo else TRANSPORT_SCOPE,
            'ip_packet_loss_emulated': False,
            'transport_note': 'Local UDP echo only, no forwarding.' if self._udp_echo else TRANSPORT_NOTE,
            'session': session,
            'last_summary': dict(self._last_summary) if self._last_summary is not None else None,
            'groups': self._group_catalog(),
            'profiles': form_schema()['profiles'],
            'form': form_schema(),
        }

    def status(self):
        with self._lock:
            self._ensure_open_locked()
            return self._status_locked()

    def _validate_start_args(self, group_id, *, profile, listen_port, expected_port,
                             expected_binding, start_group):
        if type(group_id) is not str or not _GROUP_ID_RE.fullmatch(group_id):
            raise GroupNetworkLabError('unknown_group', 'Invalid group identifier')
        if profile is not None and (type(profile) is not str
                                    or (profile not in GROUP_PROFILES and profile not in lab.SCENARIOS)):
            raise GroupNetworkLabError('invalid_settings', 'Unknown network profile')
        if type(listen_port) is not int or not 0 <= listen_port <= 65535:
            raise GroupNetworkLabError('invalid_settings', 'Invalid listen_port')
        if expected_port is not None and (type(expected_port) is not int or not 1 <= expected_port <= 65535):
            raise GroupNetworkLabError('port_mismatch', 'Invalid expected_port')
        if expected_binding is not None and (type(expected_binding) is not str
                                             or not _BINDING_RE.fullmatch(expected_binding)):
            raise GroupNetworkLabError('binding_mismatch', 'Invalid expected_binding')
        if type(start_group) is not bool:
            raise GroupNetworkLabError('invalid_request', 'start_group must be a boolean')

    def _resolve_target(self, group_id, *, expected_port):
        try:
            group = self._manager.resolve_group(group_id)
        except group_ports.GroupPortError as exc:
            raise GroupNetworkLabError(exc.code, exc.code) from None
        if expected_port is not None and group['port'] != expected_port:
            raise GroupNetworkLabError('port_mismatch', 'Group port does not match expected port')
        return group

    def _start_locked(self, group_id, *, profile=None, listen_port=0, expected_port=None,
                      expected_binding=None, start_group=False, overrides=None,
                      keep_owned_group=False):
        self._validate_start_args(
            group_id,
            profile=profile,
            listen_port=listen_port,
            expected_port=expected_port,
            expected_binding=expected_binding,
            start_group=start_group,
        )
        group = self._resolve_target(group_id, expected_port=expected_port)
        settings = build_settings(
            group['port'],
            profile=profile,
            listen_port=listen_port,
            overrides=overrides,
        )

        binding = self._manager.get_listener_binding(group_id)
        owns_group = keep_owned_group and binding is not None
        started_here = False
        if binding is None:
            if not start_group:
                raise GroupNetworkLabError('group_not_running', 'Target group port is not running')
            try:
                self._manager.action({'action': 'start', 'id': group_id})
            except group_ports.GroupPortError as exc:
                raise GroupNetworkLabError(exc.code, exc.code) from None
            owns_group = True
            started_here = True
            binding = self._manager.get_listener_binding(group_id)

        if binding is None or binding.host != HOST or binding.port != group['port']:
            if started_here:
                self._safe_stop_group(group_id)
            raise GroupNetworkLabError('port_mismatch', 'Live listener binding did not match configured port')
        if expected_port is not None and binding.port != expected_port:
            if started_here:
                self._safe_stop_group(group_id)
            raise GroupNetworkLabError('port_mismatch', 'Live listener port did not match expected port')
        if expected_binding is not None and binding.route_binding != expected_binding:
            if started_here:
                self._safe_stop_group(group_id)
            raise GroupNetworkLabError('binding_mismatch', 'Live route binding changed')

        try:
            runner = _BackgroundLab(
                settings,
                binding,
                profile=profile,
                owns_group_listener=owns_group,
                verify_target=lambda expected=binding: self._manager.verify_listener_binding(expected),
                detect_stop_reason=self._detect_stop_reason,
                on_finished=self._on_runner_finished,
                max_clients=self._max_clients,
                idle_seconds=self._idle_seconds,
                udp_echo=self._udp_echo,
            )
        except Exception:
            if started_here:
                self._safe_stop_group(group_id)
            raise

        self._active = runner
        self._active_port = runner.listen_port
        return self._status_locked()

    def _safe_stop_group(self, group_id):
        try:
            self._manager.action({'action': 'stop', 'id': group_id})
        except group_ports.GroupPortError:
            pass

    def _check_session(self, expected, port=None):
        if expected is not None and (
                self._active is None or expected != self._active.session_id
                or (port is not None and port != self._active.listen_port)):
            raise GroupNetworkLabError('binding_mismatch', 'The test session has changed')

    def _stop_active(self, reason='manual', *, expected_session=None, expected_port=None):
        with self._lock:
            self._reap_finished_locked()
            self._check_session(expected_session, expected_port)
            runner = self._active
            if runner is None:
                return None
            self._active = None
            self._active_port = None
        # Never hold self._lock while joining runner's thread; _on_runner_finished uses self._lock.
        summary = runner.stop(reason)
        with self._lock:
            self._last_summary = summary
        if runner.owns_group_listener:
            self._safe_stop_group(runner.binding.group_id)
        self._notify_stop_listeners(summary)
        return summary

    def start(self, group_id, *, profile=None, listen_port=0, expected_port=None,
              expected_binding=None, start_group=False, overrides=None):
        with self._transition_lock, self._lock:
            self._ensure_open_locked()
            self._reap_finished_locked()
            if self._active is not None:
                raise GroupNetworkLabError('already_running', 'Stop or switch the active network lab first')
            return self._start_locked(
                group_id,
                profile=profile,
                listen_port=listen_port,
                expected_port=expected_port,
                expected_binding=expected_binding,
                start_group=start_group,
                overrides=overrides,
            )

    def switch(self, group_id, *, profile=None, listen_port=0, expected_port=None,
               expected_binding=None, start_group=False, overrides=None, expected_session=None):
        with self._transition_lock:
            with self._lock:
                self._ensure_open_locked()
                self._reap_finished_locked()
                self._check_session(expected_session)
                self._validate_start_args(
                    group_id,
                    profile=profile,
                    listen_port=listen_port,
                    expected_port=expected_port,
                    expected_binding=expected_binding,
                    start_group=start_group,
                )
                group = self._resolve_target(group_id, expected_port=expected_port)
                build_settings(
                    group['port'],
                    profile=profile,
                    listen_port=listen_port,
                    overrides=overrides,
                )
                same_group_owned = (
                    self._active is not None
                    and self._active.binding.group_id == group_id
                    and self._active.owns_group_listener
                )
                if not start_group and not same_group_owned:
                    binding = self._manager.get_listener_binding(group_id)
                    if binding is None:
                        raise GroupNetworkLabError('group_not_running', 'Target group port is not running')
                    if expected_binding is not None and binding.route_binding != expected_binding:
                        raise GroupNetworkLabError('binding_mismatch', 'Live route binding changed')
                runner = self._active
                if runner is not None:
                    self._active = None
                    self._active_port = None
            if runner is not None:
                summary = runner.stop('group_switched')
                with self._lock:
                    self._last_summary = summary
                if runner.owns_group_listener and runner.binding.group_id != group_id:
                    self._safe_stop_group(runner.binding.group_id)
                self._notify_stop_listeners(summary)
            with self._lock:
                self._ensure_open_locked()
                return self._start_locked(
                    group_id,
                    profile=profile,
                    listen_port=listen_port,
                    expected_port=expected_port,
                    expected_binding=expected_binding,
                    start_group=start_group,
                    overrides=overrides,
                    keep_owned_group=same_group_owned,
                )

    def stop(self, reason='manual', *, expected_session=None, expected_port=None):
        with self._transition_lock:
            with self._lock:
                self._ensure_open_locked()
            self._stop_active(reason=reason, expected_session=expected_session, expected_port=expected_port)
            with self._lock:
                return self._status_locked()

    def _desktop_udp(self, token, port):
        """Reuse only the current loss pattern on the isolated UDP marker pair."""
        if not self._udp_lock.acquire(blocking=False):
            raise GroupNetworkLabError('busy', 'UDP check already running')
        try:
            with self._lock:
                self._ensure_open_locked()
                self._reap_finished_locked()
                self._check_session(token, port)
                percent = self._active.settings.loss_percent
            if not percent:
                raise GroupNetworkLabError('invalid_settings', 'Select a profile with loss first')
            # Use whole cycles, at least ten attempts and never more than 100.
            period = 100 // gcd(100, percent)
            count = period * ((10 + period - 1) // period)
            report = lab._udp_check(lab.Settings(1, loss_percent=percent), count, budget_seconds=8)
            with self._lock:
                self._ensure_open_locked()
                self._reap_finished_locked()
                self._check_session(token, port)
            return {key: report[key] for key in ('verdict', 'datagrams', 'planned_losses',
                                                  'intentional_losses', 'delivered', 'unexpected_failures')}
        finally:
            self._udp_lock.release()

    def desktop(self, payload):
        """Allow presets and bounded custom effects on pinned, already running groups."""
        action = payload.get('action') if type(payload) is dict else None
        fields = {'action'}
        if action in ('switch', 'stop', 'udp-check'):
            fields.add('expected_session')
            token = payload.get('expected_session')
            if type(token) is not str or not _BINDING_RE.fullmatch(token):
                raise GroupNetworkLabError('binding_mismatch', 'Missing test session')
        if action in ('start', 'switch', 'stop', 'udp-check'):
            fields.add('expected_port')
            port = payload.get('expected_port')
            if type(port) is not int or not 1 <= port <= 65535:
                raise GroupNetworkLabError('port_mismatch', 'Missing port')
        if action in ('start', 'switch'):
            fields.update(('expected_binding', 'group_id', 'profile'))
            if payload.get('profile') == 'custom':
                fields.add('settings')
                custom = payload.get('settings')
                if (type(custom) is not dict or set(custom) != _DESKTOP_CUSTOM
                        or any(type(n) is not int for n in custom.values())
                        or custom['disconnect_after_bytes'] > 2**53 - 1):
                    raise GroupNetworkLabError('invalid_settings', 'Invalid custom network profile')
            if (type(payload.get('expected_binding')) is not str or not _BINDING_RE.fullmatch(payload['expected_binding'])
                    or type(payload.get('profile')) is not str
                    or (payload['profile'] != 'custom' and payload['profile'] not in PROFILE_META)):
                raise GroupNetworkLabError('invalid_request', 'Missing binding or unsupported profile')
        if action not in ('status', 'start', 'switch', 'stop', 'udp-check') or set(payload) != fields:
            raise GroupNetworkLabError('invalid_request', 'Invalid test request')
        if action == 'udp-check':
            return self._desktop_udp(token, port)
        if action == 'stop':
            self.stop(expected_session=token, expected_port=port)
        elif action in ('start', 'switch'):
            options = {k: v for k, v in payload.items() if k != 'action'}
            if options['profile'] == 'custom':
                options['profile'] = None
                options['overrides'] = options.pop('settings')
            (self.start if action == 'start' else self.switch)(**options)

        with self._lock:
            self._ensure_open_locked()
            status = self._status_locked()
            if status['session'] is not None:
                status['session']['binding'] = self._active.session_id
            for entry in (status['session'], status['last_summary']):
                if entry is not None and entry['profile'] is None:
                    entry['profile'] = 'custom'
            for group in status['groups']:
                checked = self._manager.get_listener_binding(group['id']) if group['running'] else None
                selectable = bool(checked and checked.port == group['port'] and group['available'] > 0)
                group['binding'] = checked.route_binding if selectable else None
                group['selectable'] = selectable
            return status

    def action(self, payload):
        if not isinstance(payload, dict):
            raise GroupNetworkLabError('invalid_request', 'Expected JSON object payload')
        action = payload.get('action')
        if action == 'status':
            if set(payload) != {'action'}:
                raise GroupNetworkLabError('invalid_request', 'status takes no extra fields')
            return self.status()
        if action == 'stop':
            if set(payload) != {'action'}:
                raise GroupNetworkLabError('invalid_request', 'stop takes no extra fields')
            return self.stop(reason='manual')
        if action in ('start', 'switch'):
            unknown = set(payload) - _START_FIELDS
            if unknown or 'group_id' not in payload:
                raise GroupNetworkLabError('invalid_request', 'Invalid start/switch payload')
            overrides = {key: payload[key] for key in _SETTING_KEYS if key in payload}
            method = self.start if action == 'start' else self.switch
            return method(
                payload['group_id'],
                profile=payload.get('profile'),
                listen_port=payload.get('listen_port', 0),
                expected_port=payload.get('expected_port'),
                expected_binding=payload.get('expected_binding'),
                start_group=payload.get('start_group', False),
                overrides=overrides,
            )
        raise GroupNetworkLabError('invalid_request', 'Unsupported action')

    def close(self):
        with self._transition_lock:
            with self._lock:
                if self._closed:
                    return
                self._closed = True
            try:
                self._stop_active(reason='manager_closed')
            finally:
                self._manager.unregister_port_reservation(self._reserved_ports)
                self._manager.unregister_lifecycle_hook(self._on_group_lifecycle)


def _check_data_dir(data_dir):
    path = Path(data_dir)
    if path.is_symlink() or not path.is_dir():
        raise GroupNetworkLabError('data_unavailable', 'Workbench data directory is unavailable')
    lock_path = path / 'gui-instance.lock'
    if lock_path.is_symlink():
        raise GroupNetworkLabError('invalid_config', 'Invalid instance lock path')
    return path, lock_path


@contextmanager
def open_stopped_group_lab(data_dir, group_selector, *, profile='3g', listen_port=0,
                           expected_port=None, overrides=None, max_clients=None, idle_seconds=None,
                           udp_echo=None, on_stop=None):
    """Open a stopped Workbench data dir under gui-instance.lock and start one group + lab."""
    path, lock_path = _check_data_dir(data_dir)
    with ExitStack() as stack:
        try:
            stack.enter_context(maintenance.exclusive_lock(lock_path))
        except RuntimeError:
            raise GroupNetworkLabError('gui_busy', 'Workbench GUI or another group lab holds the data lock') from None
        except OSError:
            raise GroupNetworkLabError('data_unavailable', 'Unable to open data directory lock') from None

        manager = group_ports.GroupPorts(path)
        stack.callback(manager.close)
        if manager._damaged:
            raise GroupNetworkLabError('invalid_config', 'group-ports.json is damaged')
        try:
            group = manager.resolve_group(group_selector)
        except group_ports.GroupPortError as exc:
            raise GroupNetworkLabError(exc.code, exc.code) from None

        lab_manager = GroupNetworkLab(manager, max_clients=max_clients, idle_seconds=idle_seconds,
                                      udp_echo=udp_echo)
        stack.callback(lab_manager.close)
        if on_stop is not None:
            lab_manager.register_stop_listener(on_stop)
        state = lab_manager.start(
            group['id'],
            profile=profile,
            listen_port=listen_port,
            expected_port=expected_port,
            start_group=True,
            overrides=overrides,
        )
        yield lab_manager, state['session']


def _extract_overrides(args):
    overrides = {}
    for key in _INT_FIELDS:
        value = getattr(args, key, None)
        if value is not None:
            overrides[key] = value
    if getattr(args, 'outage_cycle', None) is not None:
        overrides['outage_cycle'] = args.outage_cycle
    return overrides


def _format_summary_line(summary):
    counters = summary['counters']
    if summary.get('transport_scope') == UDP_SCOPE:
        totals = ' '.join(f'{name}={value}' for name, value in counters.items())
        return f"Local UDP echo stopped ({summary['stop_reason']}) group={summary['group_id']} {totals}"
    recovery = ''
    if summary.get('settings', {}).get('loss_percent'):
        recovery = (f"tcp_recovery_pauses={counters['tcp_recovery_pauses']} "
                    f"tcp_recovery_ms={counters['tcp_recovery_ms']} ")
    return (
        f"Group network lab stopped ({summary.get('stop_reason', 'stopped')}): "
        f"group={summary['group_id']} port={HOST}:{summary['listen_port']}->{HOST}:{summary['group_port']} "
        f"accepted={counters['connections_accepted']} completed={counters['connections_completed']} "
        f"reset={counters['connections_reset_planned']} cut={counters['connections_cut_planned']} "
        f"rejected_binding={counters['connections_rejected_binding']} "
        f"upstream_failed={counters['connections_upstream_failed']} "
        f"bytes_up={counters['bytes_up']} bytes_down={counters['bytes_down']} "
        f"stream_stalls={counters['stream_stalls']} stream_stall_ms={counters['stream_stall_ms']} "
        f"stream_jitter_ms={counters['stream_jitter_ms']} "
        f"{recovery}duration={counters['duration_s']}s"
    )


def run_cli_group(args, parser):
    """Execute integrated `--group` mode for `network_lab` and `group_network_lab run`."""
    overrides = _extract_overrides(args)
    profile = args.profile
    if profile is None and not overrides:
        profile = '3g'
    listen_port = 0 if args.listen_port is None else args.listen_port
    expected_port = getattr(args, 'group_port', None)
    data_dir = paths.default_data() if args.data is None else args.data
    as_json = bool(getattr(args, 'json', False))
    udp_echo = None

    # Validate settings shape early before acquiring locks or touching data files.
    try:
        settings = build_settings(expected_port or (65535 if listen_port != 65535 else 65534),
                                  profile=profile, listen_port=listen_port, overrides=overrides)
        if getattr(args, 'udp_echo', False):
            if profile is not None and profile not in GROUP_PROFILES:
                parser.error('--udp-echo supports 3g, poor-wifi or custom UDP settings')
            if set(overrides) - {'delay_ms', 'jitter_ms', 'rate_kib_s', 'shared_rate_kib_s', 'loss_percent'}:
                parser.error('TCP-only overrides are unavailable with --udp-echo')
            if not any(settings.udp_settings().values()):
                parser.error('Select a UDP impairment')
            udp_echo = UdpEchoLimits(lab.MAX_DATAGRAMS if args.datagrams is None else args.datagrams,
                                     60 if args.udp_seconds is None else args.udp_seconds)
        elif getattr(args, 'datagrams', None) is not None or getattr(args, 'udp_seconds', None) is not None:
            parser.error('--datagrams and --udp-seconds require --udp-echo')
    except GroupNetworkLabError as exc:
        parser.error(str(exc) if getattr(args, 'udp_echo', False) else exc.code)

    scope = UDP_SCOPE if udp_echo else TRANSPORT_SCOPE
    done = threading.Event()
    auto_summary = []

    def on_auto_stop(summary):
        auto_summary.append(summary)
        done.set()

    prev_sigbreak = signal.getsignal(signal.SIGBREAK) if hasattr(signal, 'SIGBREAK') else None
    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM) if hasattr(signal, 'SIGTERM') else None

    def handle_signal(signum, frame):
        done.set()

    try:
        with open_stopped_group_lab(
            data_dir,
            args.group,
            profile=profile,
            listen_port=listen_port,
            expected_port=expected_port,
            overrides=overrides,
            udp_echo=udp_echo,
            on_stop=on_auto_stop,
        ) as (lab_manager, session):
            signal.signal(signal.SIGINT, handle_signal)
            if prev_sigbreak is not None:
                signal.signal(signal.SIGBREAK, handle_signal)
            if prev_sigterm is not None:
                signal.signal(signal.SIGTERM, handle_signal)
            if as_json:
                print(json.dumps({
                    'event': 'started',
                    'transport_scope': scope,
                    'ip_packet_loss_emulated': False,
                    'session': session,
                }, sort_keys=True), flush=True)
            elif udp_echo:
                effects = session['settings']
                print(f"Local UDP echo {HOST}:{session['listen_port']} group={session['group_id']} "
                      f"loss={effects['loss_percent']}% delay={effects['delay_ms']}ms "
                      f"jitter=0..{effects['jitter_ms']}ms rate={effects['rate_kib_s']}KiB/s "
                      f"max={udp_echo.datagrams} datagrams, {UDP_MAX_BYTES} bytes each, "
                      f"{udp_echo.seconds}s, one client, no forwarding", flush=True)
            else:
                desc = lab._describe(build_settings(
                    session['group_port'],
                    profile=profile,
                    listen_port=session['listen_port'],
                    overrides=overrides,
                ))
                print(
                    f"Group network lab {HOST}:{session['listen_port']} -> "
                    f"group {session['group_id']} ({session['group_name']}) "
                    f"{HOST}:{session['group_port']} ({desc}) [{TRANSPORT_SCOPE}]",
                    flush=True,
                )
            while not done.wait(0.2):
                pass
            if auto_summary:
                summary = auto_summary[-1]
            else:
                summary = lab_manager.stop('manual')['last_summary']
        if as_json:
            print(json.dumps({
                'event': 'stopped',
                'transport_scope': scope,
                'ip_packet_loss_emulated': False,
                'summary': summary,
            }, sort_keys=True), flush=True)
        else:
            print(_format_summary_line(summary), flush=True)
        reason = summary.get('stop_reason', 'manual')
        return 0 if reason in ('manual', 'stopped', 'datagram_limit') else 1
    except KeyboardInterrupt:
        return 0
    except GroupNetworkLabError as exc:
        if exc.code in ('invalid_settings', 'same_port', 'port_mismatch', 'unknown_group', 'ambiguous_group'):
            parser.error(exc.code)
        if as_json:
            print(json.dumps({'event': 'error', 'error': exc.code}, sort_keys=True), file=sys.stderr)
        else:
            print(f'Group network lab failed: {exc.code}', file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGINT, prev_sigint)
        if prev_sigbreak is not None:
            signal.signal(signal.SIGBREAK, prev_sigbreak)
        if prev_sigterm is not None:
            signal.signal(signal.SIGTERM, prev_sigterm)


def _add_impairment_args(parser):
    parser.add_argument('--listen-port', type=int, help='Lab port on 127.0.0.1 (default automatic)')
    parser.add_argument('--profile', choices=[*GROUP_PROFILES, *lab.SCENARIOS],
                        help='Preset or fault scenario (default: 3g when no custom impairment is set)')
    parser.add_argument('--delay-ms', type=int, help='One-way delay in milliseconds (0 disables)')
    parser.add_argument('--jitter-ms', type=int, help='Repeatable extra one-way delay per connection (ms)')
    lab._add_stream_options(parser)
    parser.add_argument('--rate-kib-s', type=int, help='KiB/s per connection in each direction (0 unlimited)')
    parser.add_argument('--shared-rate-kib-s', type=int,
                        help='Aggregate KiB/s across all active connections on the lab port (0 unlimited)')
    parser.add_argument('--disconnect-after-bytes', type=int,
                        help='Close when either direction has forwarded this many bytes (0 disables)')
    parser.add_argument('--disconnect-connections', type=int,
                        help='Apply the cutoff only to the first N forwarded connections (0 means all)')
    parser.add_argument('--fail-first-connections', type=int,
                        help=f'Reset the first N connections without contacting the group port (0..{lab.MAX_SCENARIO_CONNECTIONS})')
    parser.add_argument('--outage-cycle', type=lab._cycle, metavar='N:M',
                        help='Reset the last M of every N admitted connections (0:0 disables)')
    parser.add_argument('--json', action='store_true', help='Emit JSON status and counters summary lines')


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='command', required=True)

    run_p = sub.add_parser('run', help='Start a group port and attach a bad-network lab port on 127.0.0.1',
                           allow_abbrev=False)
    run_p.add_argument('--group', required=True, help='Configured group id or exact name')
    run_p.add_argument('--data', type=Path, help='Workbench data directory (default: standard data folder)')
    run_p.add_argument('--group-port', type=int, help='Confirm the configured loopback port for --group')
    run_p.add_argument('--udp-echo', action='store_true',
                       help='Use a local UDP echo lab for one client, without forwarding (3g or poor-wifi)')
    run_p.add_argument('--datagrams', type=int,
                       help=f'UDP echo receive limit, including rejects (1..{lab.MAX_DATAGRAMS}, default 100)')
    run_p.add_argument('--udp-seconds', type=int,
                       help=f'UDP echo lifetime in seconds (1..{UDP_MAX_SECONDS}, default 60)')
    _add_impairment_args(run_p)

    groups_p = sub.add_parser('groups', help='List configured group ports from a Workbench data directory',
                              allow_abbrev=False)
    groups_p.add_argument('--data', type=Path, help='Workbench data directory (default: standard data folder)')
    groups_p.add_argument('--json', action='store_true', help='Emit JSON list')

    profiles_p = sub.add_parser('profiles', help='Show integrated bad-network profiles and form schema',
                                allow_abbrev=False)
    profiles_p.add_argument('--json', action='store_true', help='Emit JSON schema')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == 'profiles':
        schema = form_schema()
        if args.json:
            print(json.dumps(schema, sort_keys=True))
        else:
            for item in schema['profiles']:
                print(f"{item['id']}: {item['summary']}")
            print(schema['transport_note'])
        return 0
    if args.command == 'groups':
        data_dir = paths.default_data() if args.data is None else args.data
        try:
            path, _ = _check_data_dir(data_dir)
            manager = group_ports.GroupPorts(path)
            try:
                if manager._damaged:
                    raise GroupNetworkLabError('invalid_config', 'group-ports.json is damaged')
                lab_mgr = GroupNetworkLab(manager)
                try:
                    catalog = lab_mgr.status()['groups']
                finally:
                    lab_mgr.close()
            finally:
                manager.close()
        except GroupNetworkLabError as exc:
            print(f'Group network lab failed: {exc.code}', file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({'groups': catalog}, sort_keys=True))
        else:
            for item in catalog:
                print(f"{item['id']} ({item['name']}): {HOST}:{item['port']} available={item['available']}")
        return 0
    return run_cli_group(args, parser)


if __name__ == '__main__':
    raise SystemExit(main())
