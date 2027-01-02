"""Optional system-bus notifications for the Linux Desktop observer."""
from __future__ import annotations

import contextlib
import threading
import time

from proxy_workbench.vpn.linux.host_vpn import _ACTIVE, _NM, _ROOT, _SESSION

_DEVICE = _NM + '.Device'
_WIRELESS = _DEVICE + '.Wireless'
_IP_CONNECTIVITY = frozenset({'Ip4Connectivity', 'Ip6Connectivity'})
_PRIMARY_PROPERTIES = frozenset({'Devices', 'Default', 'Default6', 'Ip4Config', 'Ip6Config', 'State'})
_LOGIN = 'org.freedesktop.login1'
_MANAGER = _LOGIN + '.Manager'
_LOGIN_PATH = '/org/freedesktop/login1'
_RETRY_S = 5.0
_NETWORK_INTERVAL_S = 0.25
# NMConnectivityState, read from the cache only.
_PORTAL = {2: 'captive_portal', 3: 'network_limited'}


def _bindings():
    from gi.repository import Gio, GLib
    return Gio, GLib


def _property(proxy, name, signature):
    value = proxy.get_cached_property(name)
    if value is not None and value.get_type_string() == signature:
        return value.unpack()


class LinuxEvents:
    """One private GLib context. Never start a daemon or use the tray's loop."""

    def __init__(self, notify):
        self.notify = notify
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='desktop-linux-events', daemon=True)
        self._cancel = None
        self._owners = {}
        self._lost = set()
        self._path = None
        self._status = 'unknown'
        self._pending = False
        self._baseline = False
        self._awaiting_full = False
        self._seen_full = False
        self._reported_online = False
        self._next_report = 0.
        self._sleeping = False
        self._recheck = None
        self._next_check = 0.

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._cancel is not None and not self._cancel.is_cancelled():
            self._cancel.cancel()
        if self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def _emit(self, name, **details):
        if not self._stop.is_set():
            # A failed runtime stop leaves DeliveryGuard closed. Keep listening
            # for the next event and do not print raw data from a bus callback.
            with contextlib.suppress(Exception):
                self.notify(name, details)

    def _network(self, *, urgent=False):
        self._recheck = None
        self._pending = True
        self._flush(urgent=urgent or (self._reported_online and self._status != 'satisfied'))
        if self._pending and self._reported_online:
            # Even a second change inside the rate limit invalidates the
            # first reading. Coalesce the recovery, never a new pause.
            self._reported_online = False
            self._emit('network', status='network_unsettled')

    def _flush(self, *, urgent=False):
        if not self._pending:
            return
        now = time.monotonic()
        if urgent or now >= self._next_report:
            self._pending = False
            if self._baseline:
                self._next_report = now + _NETWORK_INTERVAL_S
            elif self._lost or self._awaiting_full:
                # The host consumes one baseline. A delayed first portal
                # report must also revoke links issued during bus startup.
                self._emit('network', status='unknown')
            self._baseline = True
            status = 'requires_connection' if self._lost else self._status
            if self._awaiting_full:
                # Zero is normal on installations without connectivity checks,
                # but cannot prove recovery. Release only on a delivered FULL
                # report with a valid primary and all monitored services back.
                if status == 'satisfied' and self._path and self._path[1] == 4:
                    self._awaiting_full = False
                elif status not in _PORTAL.values():
                    status = 'network_unsettled'
            self._reported_online = status == 'satisfied'
            self._emit('network', status=status)

    def _lost_owner(self, service):
        if self._owners.pop(service, None) is not None:
            self._lost.add(service)
            if len(self._lost) == 1:
                self._network(urgent=True)

    def _owner(self, proxy, *_):
        service = proxy.get_name()
        owner = proxy.get_name_owner()
        if owner == self._owners.get(service):
            return
        self._lost_owner(service)
        if not owner:
            return
        self._owners[service] = owner
        restored = service in self._lost
        self._lost.discard(service)
        if service == _LOGIN:
            asleep = _property(proxy, 'PreparingForSleep', 'b')
            if asleep is not None and asleep != self._sleeping:
                self._power(asleep)
            if restored:
                if self._status == 'unknown' and _NM not in self._owners:
                    # No path provider. Release just the lost-service hold.
                    self._status = 'satisfied'
                self._network()
        else:
            self._read_path(proxy, force=True)

    def _power(self, asleep):
        if asleep and self._sleeping:
            return
        self._recheck = None
        self._sleeping = asleep
        self._emit('sleep' if asleep else 'wake')

    def _signal(self, proxy, sender, name, params):
        if (sender and sender == self._owners.get(_LOGIN)
                and sender == proxy.get_name_owner() and params.get_type_string() == '(b)'):
            value = params.unpack()[0]
            if name == 'PrepareForSleep':
                self._power(value)
            elif name == 'PrepareForShutdown' and value:
                # Return desktop proxy settings before systemd ends the session.
                from proxy_workbench.network import system_proxy_runtime
                with contextlib.suppress(Exception):
                    system_proxy_runtime.leave()

    def _read_path(self, proxy, *, force=False):
        # The primary activation changes even if the new interface acquired
        # exactly the previous address. Never forward the D-Bus path.
        primary = _property(proxy, 'PrimaryConnection', 'o')
        connectivity = _property(proxy, 'Connectivity', 'u')
        if connectivity == 4 and _property(proxy, 'ConnectivityCheckEnabled', 'b') is False:
            # An old FULL result cannot clear a portal while checks are off.
            connectivity = 0
        entering_hold = connectivity in _PORTAL and self._status not in _PORTAL.values()
        if self._seen_full and connectivity == 0:
            # Disabled checks at startup are supported, but a downgrade
            # from a working connectivity source cannot authorize a return.
            self._awaiting_full = True
        if connectivity in _PORTAL:
            self._awaiting_full = True
            status = _PORTAL[connectivity]
        elif primary == '/' or connectivity == 1:
            status = 'offline'
        elif not primary or not _SESSION.fullmatch(primary) or connectivity not in (0, 4):
            status = 'requires_connection'
        else:
            status = 'satisfied'
            if connectivity == 4:
                self._seen_full = True
        path = (primary, connectivity)
        if force or path != self._path:
            self._path, self._status = path, status
            # A burst must never hide a short portal behind a later sample.
            self._network(urgent=entering_hold)

    def _properties(self, proxy, changed, invalidated):
        if self._owners.get(_NM) and proxy.get_name_owner() == self._owners[_NM]:
            self._recheck = None
            self._read_path(proxy)

    def _check_recovery(self, Gio, GLib, proxy):
        # A PropertiesChanged notification can be missed across suspend.
        # Read only cached NM properties. Never wait for the bus in the
        # sleep handler or replace the opt-in watcher's association check.
        owner = self._owners.get(_NM)
        now = time.monotonic()
        if (not self._awaiting_full or self._sleeping or self._lost or not owner
                or self._pending or self._recheck or now < self._next_check
                or not self._path or not _SESSION.fullmatch(self._path[0] or '')):
            return
        self._next_check = now + _RETRY_S
        primary = self._path[0]
        token = self._recheck = object()
        readings = {}
        fields = iter((('ConnectivityCheckEnabled', 'b', True),
                       ('PrimaryConnection', 'o', primary), ('Connectivity', 'u', 4)))

        def read_next():
            field, signature, expected = next(fields)

            def received(source, result, *_):
                if self._recheck is not token:
                    return
                try:
                    value = source.call_finish(result).get_child_value(0).get_variant()
                    if (self._stop.is_set() or source.get_name_owner() != owner
                            or value.get_type_string() != signature or value.unpack() != expected):
                        self._recheck = None
                        return
                    readings[field] = value
                    if field != 'Connectivity':
                        read_next()
                        return
                    # Update the local proxy cache so an unrelated property
                    # change cannot replay the old portal reading.
                    self._recheck = None
                    for key, entry in readings.items():
                        source.set_cached_property(key, entry)
                    self._read_path(source)
                except Exception:
                    # An unavailable or malformed property leaves the hold.
                    self._recheck = None

            proxy.call('org.freedesktop.DBus.Properties.Get', GLib.Variant('(ss)', (_NM, field)),
                       Gio.DBusCallFlags.NO_AUTO_START, 1000, self._cancel, received)

        try:
            read_next()
        except Exception:
            self._recheck = None

    def _devices(self, bus, sender, path, interface, name, params, *_):
        if (not self._path or not sender or sender != self._owners.get(_NM)
                or params.get_type_string() != '(sa{sv}as)'):
            return
        kind, changes, invalidated = params.unpack()
        keys = changes.keys() | set(invalidated)
        # Roaming can keep the primary activation, interface and addresses.
        # Treat any radio's association change as an interruption. Only the
        # opt-in watcher determines the actual primary network afterwards.
        if ((kind == _ACTIVE and path == self._path[0] and keys & _PRIMARY_PROPERTIES)
                or (kind == _WIRELESS and path.startswith(_ROOT + '/Devices/') and 'ActiveAccessPoint' in keys)
                # The aggregate can stay FULL while one default family
                # encounters or clears a portal. Signal change only. The
                # watcher reads both default families on the primary device.
                or (kind == _DEVICE and path.startswith(_ROOT + '/Devices/') and keys & _IP_CONNECTIVITY)):
            self._network()

    def _observe(self, Gio, GLib, context, bus):
        with contextlib.ExitStack() as stack:
            for kind in (_WIRELESS, _ACTIVE, _DEVICE):
                watch = bus.signal_subscribe(_NM, 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
                                             None, kind, Gio.DBusSignalFlags.NONE, self._devices)
                stack.callback(bus.signal_unsubscribe, watch)
            for service, path, interface, signal, callback in (
                (_LOGIN, _LOGIN_PATH, _MANAGER, 'g-signal', self._signal),
                (_NM, _ROOT, _NM, 'g-properties-changed', self._properties),
            ):
                if self._stop.is_set():
                    return
                proxy = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                                              None, service, path, interface, self._cancel)
                for name, handler in (('notify::g-name-owner', self._owner), (signal, callback)):
                    stack.callback(proxy.disconnect, proxy.connect(name, handler))
                self._owner(proxy)
                if service == _NM:
                    manager = proxy
            # Establish the network baseline even on logind-only systems.
            # Otherwise a later service loss would be consumed as a baseline.
            if not self._baseline:
                self._network(urgent=True)
            while not self._stop.is_set() and not bus.is_closed():
                context.iteration(True)
                self._flush()
                self._check_recovery(Gio, GLib, manager)

    def _run(self):
        try:
            Gio, GLib = _bindings()
            self._cancel = Gio.Cancellable.new()
            context = GLib.MainContext.new()
        except (ImportError, ValueError, AttributeError):
            return
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        # A blocking iteration can receive PrepareForSleep immediately. The
        # timer bounds shutdown and also drains the trailing network report.
        timer = GLib.timeout_source_new(int(_NETWORK_INTERVAL_S * 1000))
        timer.set_callback(lambda *_: True)
        timer.attach(context)
        context.push_thread_default()
        try:
            while not self._stop.is_set():
                try:
                    bus = Gio.DBusConnection.new_for_address_sync(
                        'unix:path=/run/dbus/system_bus_socket', flags, None, self._cancel)
                    try:
                        bus.set_exit_on_close(False)
                        self._observe(Gio, GLib, context, bus)
                    finally:
                        if not bus.is_closed():
                            bus.close_sync(None)
                except Exception:
                    # Optional transport. The address and clock poll continues.
                    pass
                for service in tuple(self._owners):
                    self._lost_owner(service)
                self._stop.wait(_RETRY_S)
        finally:
            timer.destroy()
            context.pop_thread_default()
