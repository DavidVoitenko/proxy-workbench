"""Optional Windows power and IP Helper notifications, independent of the tray."""
from __future__ import annotations

from collections import deque
import contextlib
import ctypes as ct
import threading
import time

_SYSTEM32 = 0x800
_DEVICE_NOTIFY_CALLBACK = 2
_SUSPEND = 4
_RESUME_SUSPEND = 7
_RESUME_AUTOMATIC = 18
_NETWORK_INTERVAL_S = .25
_HINT_INTERVAL_S = 5.
# NL_NETWORK_CONNECTIVITY_LEVEL_HINT. Only ConstrainedInternetAccess
# indicates a portal. LocalAccess says nothing about a sign-in or Wi-Fi.
_LEVELS = {2: 'network_limited', 3: 'internet_access', 4: 'captive_portal'}
_DWORD = ct.c_uint32
_HANDLE = ct.c_void_p
_uncancelled = []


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
        self._read = None
        self._reported = None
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
            self._changed.notify()
        if self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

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
            self._changed.notify()
        return 0

    def _network(self, context, row, kind):
        # Parameter change, add or delete. Ignore MibInitialNotification.
        # Do not dereference or retain Windows' temporary row or identifiers.
        if kind in (0, 1, 2):
            with self._changed:
                if not self._stopped and not self._path_pending:
                    self._path_pending = True
                    self._changed.notify()

    def _hint(self, context, hint):
        with self._changed:
            if self._stopped:
                return
            # A brief restriction must survive a burst. Full access is only
            # a prompt to re-read the current aggregate on the worker.
            if hint.ConnectivityLevel != 3:
                self._restriction = _LEVELS.get(hint.ConnectivityLevel, 'network_unsettled')
            else:
                self._next_hint = 0.
            self._changed.notify()

    def _report(self, status):
        with self._changed:
            if self._stopped or status == self._reported:
                return
            # A newer callback takes priority over an in-flight full read.
            if status == 'internet_access' and self._restriction is not None:
                return
        if self._reported is None and status != 'internet_access':
            # The first system report is a baseline. Install the hold even
            # there, then interrupt links issued before observer startup.
            self.notify('network', {'status': status})
        self.notify('network', {'status': status})
        self._reported = status

    def _sample(self):
        hint = _ConnectivityHint()
        status = 'network_unsettled'
        with contextlib.suppress(OSError):
            if self._read(ct.byref(hint)) == 0:
                status = _LEVELS.get(hint.ConnectivityLevel, status)
        return status

    def _next(self):
        with self._changed:
            while not self._stopped:
                if self._restriction is not None:
                    status, self._restriction = self._restriction, None
                    return 'restriction', status
                if self._power_events:
                    return self._power_events.popleft()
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
                        elif self._read is not None and name in ('path', 'wake'):
                            # Install restrictions before wake or a route return.
                            # Only release after the path observer has updated
                            # the independent address hold.
                            status = self._sample()
                            if status == 'internet_access':
                                self.notify(name, details)
                                self._report(status)
                            else:
                                try:
                                    self._report(status)
                                finally:
                                    self.notify(name, details)
                        else:
                            self.notify(name, details)
            self.notify = None
