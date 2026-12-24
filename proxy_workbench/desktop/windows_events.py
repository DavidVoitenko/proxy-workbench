"""Optional Windows power, Native Wi-Fi and IP Helper notifications, independent of the tray."""
from __future__ import annotations

from collections import deque
import contextlib
import ctypes as ct
import threading
import time

from proxy_workbench.network.trusted.networks_windows import invalidate_reading

_SYSTEM32 = 0x800
_DEVICE_NOTIFY_CALLBACK = 2
_SUSPEND = 4
_RESUME_SUSPEND = 7
_RESUME_AUTOMATIC = 18
_NETWORK_INTERVAL_S = .25
_HINT_INTERVAL_S = 5.
_SAMPLE_PAUSE_S = .05
_ACM, _MSM = 0x08, 0x10
# WLAN_NOTIFICATION_ACM: connection start/complete/failure, adapter
# arrival/removal and disconnecting/disconnected. Ignore scans and profiles.
_ACM_CHANGES = {9, 10, 11, 13, 14, 20, 21}
# WLAN_NOTIFICATION_MSM: roaming start/end. Ignore signal quality changes.
_MSM_ROAM = {5, 6}
# NL_NETWORK_CONNECTIVITY_LEVEL_HINT. Only ConstrainedInternetAccess
# indicates a portal. LocalAccess says nothing about a sign-in or Wi-Fi.
_LEVELS = {2: 'network_limited', 3: 'internet_access', 4: 'captive_portal'}
_DWORD = ct.c_uint32
_HANDLE = ct.c_void_p
_uncancelled = []


class _WlanHeader(ct.Structure):
    # Only the prefix of WLAN_NOTIFICATION_DATA. Do not copy the interface
    # GUID or follow the data pointer (which can include the SSID and BSSID).
    _fields_ = [('source', _DWORD), ('code', _DWORD)]


class _ConnectivityHint(ct.Structure):
    # NL_NETWORK_CONNECTIVITY_HINT is passed by value to the callback.
    _fields_ = [('ConnectivityLevel', ct.c_int), ('ConnectivityCost', ct.c_int),
                ('ApproachingDataLimit', ct.c_ubyte), ('OverDataLimit', ct.c_ubyte),
                ('Roaming', ct.c_ubyte)]


def _reader():
    with contextlib.suppress(AttributeError, OSError):
        read = ct.WinDLL('iphlpapi.dll', winmode=_SYSTEM32).GetNetworkConnectivityHint
        read.argtypes = [ct.POINTER(_ConnectivityHint)]
        read.restype = _DWORD
        return read


def _cancel(unregister, handle, recipient):
    # ctypes must keep the callback alive until the OS releases it. Never
    # cancel from the callback or while holding the callback's condition.
    with contextlib.suppress(OSError):
        if unregister(handle) == 0:
            return
    _uncancelled.append(recipient)


def _subscribe(stack, name, callback):
    """Add one independent registration, pinning its recipient until cancellation."""
    handle = _HANDLE()
    if name == 'power':
        dll = ct.WinDLL('powrprof.dll', winmode=_SYSTEM32)
        register = dll.PowerRegisterSuspendResumeNotification
        unregister = dll.PowerUnregisterSuspendResumeNotification
        routine = ct.WINFUNCTYPE(_DWORD, ct.c_void_p, _DWORD, ct.c_void_p)

        class Parameters(ct.Structure):
            _fields_ = [('Callback', routine), ('Context', ct.c_void_p)]

        recipient = Parameters(routine(callback), None)
        register.argtypes = [_DWORD, ct.POINTER(Parameters), ct.POINTER(_HANDLE)]
        args = (_DEVICE_NOTIFY_CALLBACK, ct.byref(recipient))
    else:
        dll = ct.WinDLL('iphlpapi.dll', winmode=_SYSTEM32)
        register = getattr(dll, name)
        unregister = dll.CancelMibChangeNotify2
        if name == 'NotifyNetworkConnectivityHintChange':
            routine = ct.WINFUNCTYPE(None, ct.c_void_p, _ConnectivityHint)
            recipient = routine(callback)
            register.argtypes = [routine, ct.c_void_p, ct.c_ubyte, ct.POINTER(_HANDLE)]
            args = (recipient, None, False)
        else:
            routine = ct.WINFUNCTYPE(None, ct.c_void_p, ct.c_void_p, ct.c_int)
            recipient = routine(callback)
            register.argtypes = [ct.c_uint16, routine, ct.c_void_p, ct.c_ubyte, ct.POINTER(_HANDLE)]
            # AF_UNSPEC covers IPv4 and IPv6. No initial notification.
            args = (0, recipient, None, False)
    register.restype = unregister.restype = _DWORD
    unregister.argtypes = [_HANDLE]
    if register(*args, ct.byref(handle)) or not handle:
        return False
    stack.callback(_cancel, unregister, handle, recipient)
    return True


def _subscribe_wlan(stack, source, callback):
    dll = ct.WinDLL('wlanapi.dll', winmode=_SYSTEM32)
    open_handle, close, register = dll.WlanOpenHandle, dll.WlanCloseHandle, dll.WlanRegisterNotification
    routine = ct.WINFUNCTYPE(None, ct.POINTER(_WlanHeader), ct.c_void_p)
    open_handle.argtypes = [_DWORD, ct.c_void_p, ct.POINTER(_DWORD), ct.POINTER(_HANDLE)]
    close.argtypes = [_HANDLE, ct.c_void_p]
    register.argtypes = [_HANDLE, _DWORD, ct.c_int, routine, ct.c_void_p, ct.c_void_p, ct.POINTER(_DWORD)]
    open_handle.restype = close.restype = register.restype = _DWORD
    recipient = routine(callback)
    version, handle = _DWORD(), _HANDLE()
    if open_handle(2, None, ct.byref(version), ct.byref(handle)) or not handle:
        return False
    # Closing a WLAN client unregisters its callback. Keep it alive until
    # close returns, including on registration failure or shutdown.
    with contextlib.ExitStack() as pending:
        pending.callback(_cancel, lambda h: close(h, None), handle, recipient)
        previous = _DWORD()
        if version.value != 2 or register(handle, source, False, recipient, None, None, ct.byref(previous)):
            return False
        stack.enter_context(pending.pop_all())
    return True


class WindowsEvents:
    """Keep OS callbacks short. A single worker handles potentially slow stops."""

    def __init__(self, notify):
        self.notify = notify
        self._changed = threading.Condition()
        self._stopped = False
        self._power_events = deque()
        self._asleep_at = None
        self._path_pending = False
        self._next_path = 0.
        self._wifi_pending = False
        self._roaming = self._last_roaming_request = False
        self._awaiting_hint = False
        self._read = None
        self._reported = None
        self.internet_token = None
        self._restriction = None
        self._next_hint = 0.
        self._thread = threading.Thread(target=self._run, name='desktop-windows-events', daemon=True)

    def start(self):
        # Establish the current hold before Desktop starts accepting requests.
        self._read = _reader()
        if self._read is not None:
            self._report(self._sample())
        self._thread.start()

    def stop(self):
        with self._changed:
            self._stopped = True
            self.internet_token = None
            self._changed.notify()
        if self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def _invalidate(self):
        invalidate_reading()
        self.internet_token = None

    def confirm_internet(self):
        """Re-read NCSI for one live port, outside the delivery and listener locks."""
        token = self.internet_token
        if token is None:
            return None
        status = self._sample()
        with self._changed:
            if self._stopped:
                return None
            if status == 'internet_access':
                return token if token is self.internet_token else None
            # A restriction found here must reach the normal Desktop worker
            # even if the notification API missed it.
            self._restrict(status)

    def _restrict(self, status):
        self._invalidate()
        if self._restriction != 'captive_portal':
            self._restriction = status
        self._changed.notify()

    def _power(self, context, kind, setting):
        with self._changed:
            if self._stopped:
                return 0
            if kind == _SUSPEND and self._asleep_at is None:
                self._asleep_at = time.monotonic()
                self._power_events.append(('sleep', {}))
            elif kind == _RESUME_AUTOMATIC or (kind == _RESUME_SUSPEND and self._asleep_at is not None):
                # Automatic resume also covers a missed suspend. Windows can
                # follow it with a user-present resume for the same wake.
                elapsed = 0. if self._asleep_at is None else time.monotonic() - self._asleep_at
                self._asleep_at = None
                self._power_events.append(('wake', {'slept_s': max(0., elapsed)}))
            else:
                return 0
            self._invalidate()
            self._changed.notify()
        return 0

    def watch_roaming(self, enabled):
        with self._changed:
            if not self._stopped and enabled != self._roaming:
                self._roaming = enabled
                self._changed.notify()

    def _wifi(self, data, context):
        if not data:
            return
        header = data.contents
        with self._changed:
            if self._stopped:
                return
            if ((header.source == _ACM and header.code in _ACM_CHANGES)
                    or (self._roaming and header.source == _MSM and header.code in _MSM_ROAM)):
                self._invalidate()
                self._wifi_pending = True
                self._changed.notify()

    def _network(self, context, row, kind):
        # Parameter change, add or delete. Ignore MibInitialNotification.
        # Do not dereference or retain Windows' temporary row or identifiers.
        if kind in (0, 1, 2):
            with self._changed:
                if not self._stopped:
                    self._invalidate()
                    if not self._path_pending:
                        self._path_pending = True
                        self._changed.notify()

    def _hint(self, context, hint):
        with self._changed:
            if self._stopped:
                return
            # A brief restriction must survive a burst. Full access is only
            # a prompt to re-read the current aggregate on the worker.
            if hint.ConnectivityLevel != 3:
                self._restrict(_LEVELS.get(hint.ConnectivityLevel, 'network_unsettled'))
            else:
                self._next_hint = 0.
                self._changed.notify()

    def _report(self, status):
        with self._changed:
            if self._stopped:
                return
            # A newer callback takes priority over an in-flight full read.
            if status == 'internet_access' and (self._restriction is not None or self._awaiting_hint
                                                or self._wifi_pending or self._path_pending
                                                or self._asleep_at is not None or self._power_events):
                return
            if status != 'internet_access':
                self.internet_token = None
            elif self.internet_token is None:
                self.internet_token = object()
            if status == self._reported:
                return
        if self._reported is None and status != 'internet_access':
            # The first system report is a baseline. Install the hold even
            # there, then interrupt links issued before observer startup.
            self.notify('network', {'status': status})
        self.notify('network', {'status': status})
        self._reported = status

    def _sample(self):
        hint = _ConnectivityHint()
        for attempt in range(3):
            with contextlib.suppress(OSError):
                if self._read(ct.byref(hint)) == 0:
                    return _LEVELS.get(hint.ConnectivityLevel, 'network_unsettled')
            if attempt < 2 and not self._stopped:
                time.sleep(_SAMPLE_PAUSE_S)
        return 'network_unsettled'

    def _transition(self, name, details):
        # The first full hint on resume or reassociation may still describe
        # the previous link. Wait for a later notification or periodic read.
        changed = name in ('wake', 'wifi')
        if name == 'wifi':
            name = 'path'
        if self._read is None:
            self.notify(name, details)
            return
        status = self._sample()
        if changed and status == 'internet_access':
            with self._changed:
                self._awaiting_hint = True
                self._next_hint = time.monotonic() + _HINT_INTERVAL_S
            status = self._reported
            if status in (None, 'internet_access'):
                status = 'network_unsettled'
        if status == 'internet_access':
            # Update the independent address hold before releasing.
            self.notify(name, details)
            self._report(status)
        else:
            try:
                self._report(status)
            finally:
                self.notify(name, details)

    def _next(self):
        with self._changed:
            while not self._stopped:
                if self._restriction is not None:
                    status, self._restriction = self._restriction, None
                    return 'restriction', status
                if self._power_events:
                    return self._power_events.popleft()
                if self._wifi_pending:
                    self._wifi_pending = False
                    return 'wifi', {}
                if self._roaming != self._last_roaming_request:
                    self._last_roaming_request = self._roaming
                    return 'roaming', self._roaming
                now = time.monotonic()
                delay = None
                if self._path_pending:
                    delay = self._next_path - now
                    if delay <= 0:
                        self._path_pending = False
                        self._next_path = now + _NETWORK_INTERVAL_S
                        return 'path', {}
                if self._read is not None:
                    until_hint = self._next_hint - now
                    if until_hint <= 0:
                        self._next_hint = now + _HINT_INTERVAL_S
                        self._awaiting_hint = False
                        return 'sample', {}
                    delay = until_hint if delay is None else min(delay, until_hint)
                self._changed.wait(delay)

    def _run(self):
        with contextlib.ExitStack() as stack:
            active = False
            for name, callback in (('power', self._power),
                                   ('NotifyRouteChange2', self._network),
                                   ('NotifyIpInterfaceChange', self._network)):
                # Older hosts may provide only some of these APIs. Keep
                # successful registrations and the independent address poll.
                with contextlib.suppress(AttributeError, OSError):
                    if _subscribe(stack, name, callback):
                        active = True
            if self._read is not None:
                # The next sample closes the gap between startup and
                # registration. Periodic reads also cover a failed subscription.
                with contextlib.suppress(AttributeError, OSError):
                    _subscribe(stack, 'NotifyNetworkConnectivityHintChange', self._hint)
                active = True
            with contextlib.suppress(AttributeError, OSError):
                if _subscribe_wlan(stack, _ACM, self._wifi):
                    active = True
            roaming = stack.enter_context(contextlib.ExitStack())
            if active:
                while event := self._next():
                    # A failed runtime stop leaves delivery guarded. Continue
                    # listening for wake and subsequent network transitions.
                    with contextlib.suppress(Exception):
                        name, details = event
                        if name == 'restriction':
                            self._report(details)
                        elif name == 'sample':
                            self._report(self._sample())
                        elif name == 'roaming':
                            roaming.close()
                            if details:
                                _subscribe_wlan(roaming, _MSM, self._wifi)
                        elif name in ('path', 'wake', 'wifi'):
                            self._transition(name, details)
                        else:
                            self.notify(name, details)
            self.notify = None
