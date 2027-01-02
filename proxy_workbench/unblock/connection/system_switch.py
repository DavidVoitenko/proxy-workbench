"""The operating system pointed at a running session: a separate, explicit and reversible step."""
from __future__ import annotations

from contextlib import suppress
import threading
import time
from types import SimpleNamespace

from proxy_workbench.network import system_proxy, system_proxy_runtime
from .local_ports import LOOPBACK
from ..nodes.model import UnblockError


class _Manager(system_proxy_runtime.Manager):
    """The desktop's own switch with its journal and recovery, for a given port."""

    owner = 'open_internet'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settled = threading.Event()

    def open(self, choice):
        with self._lock:
            self._ready()
            self._settled.clear()
            return self._launch(choice)

    def _active(self):
        super()._active()
        self._settled.set()

    def _work(self, choice, reviewed):
        try:
            super()._work(choice, reviewed)
        finally:
            self._settled.set()

    def stop(self):
        try:
            return super().stop()
        finally:
            self._settled.set()

    def wait_started(self, timeout):
        deadline = time.monotonic() + max(0.0, timeout)
        while (status := self.status())['state'] == 'starting':
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self._settled.wait(remaining)
        return status

    def join(self, timeout):
        if (thread := self._thread) is not None:
            thread.join(timeout)


def _native():
    """The switch of this system, also for a connection through servers of strangers.

    On GNOME the gateway page offers only its personal listener. Here the person has agreed to free servers for this very
    connection, and with that rule no GNOME desktop would ever have followed it.
    """
    adapter, operations = system_proxy_runtime.native()
    if getattr(operations, 'personal_only', False):
        operations.personal_only = False
    return adapter, operations


class SystemProxy:
    """Points the operating system at the session. Only explicit calls change settings.

    The previous settings are journalled by `system_proxy.Switch` before the
    first write and come back on `disable`, `Session.stop` or after a crash.
    """

    def __init__(self, session, manager=None):
        self.session = session
        self._promised = False              # Only personal nodes were promised to the owner.
        self._manager = manager or _Manager(None, system_proxy_runtime.default_dir(), *_native())

    def status(self):
        return self._manager.status()

    @property
    def personal(self):
        """Whether the system may still point at the port on the promise of personal nodes only."""
        return self._promised and self.status()['state'] not in ('off', 'error')

    def agree(self):
        """The person has said yes to strangers since. The settings stay as they are: to give them back for a moment and take
        them again would open the direct way for that moment.
        """
        self._promised = False

    def choices(self, running=False):
        """Say whose choices count after a power cut, see `desktop.return_proxy`. The saved ones are read then.

        A wish for this connection alone is saved nowhere, so with one there is no way back at the next sign-in. `running`:
        the settings are in use already, and the person has pressed again.
        """
        with suppress(AttributeError):          # Not every system has such a way back.
            switch = self._manager.switch
            before, switch.operations.data = switch.operations.closes, self.session.data
            switch.operations.closes = closes = self.session.unsaved
            if running and closes != before and switch.journal.exists():
                switch._tell('record_gone' if closes else 'record_kept')

    def probe(self, port, personal=False):
        """Called by the switch every second. An exception returns the previous settings."""
        session = self.session
        if port != session.port or not session.serving():
            raise system_proxy.ProxyError('gateway_unavailable')
        return system_proxy.Gateway(session._instance, LOOPBACK, port, 1, personal, not session.open_port)

    def enable(self, *, confirmed=False, allow_public=False, timeout=15.0):
        if confirmed is not True:
            raise UnblockError('confirmation_required')
        with self.session._op:              # A reload must not change the nodes between the check and the promise.
            if not self.session.serving():
                raise UnblockError('not_running')
            if not self.session.open_port:
                raise UnblockError('system_proxy_needs_open_port')
            # With the consent nothing is promised: strangers may take over later, and the settings stay as they are.
            personal = self.session.personal and allow_public is not True
            if not personal and allow_public is not True:
                raise UnblockError('public_nodes_need_consent')
            self.choices()
            try:
                self._manager.open(SimpleNamespace(port=self.session.port, personal=personal,
                                                   probe=lambda port: self.probe(port, personal)))
            except system_proxy.ProxyError as exc:
                raise UnblockError(str(exc)) from None
            self._promised = personal       # Only now: a refused second call must not touch a running switch.
        if hasattr(self._manager, 'wait_started'):
            status = self._manager.wait_started(timeout)
        else:
            deadline = time.monotonic() + timeout
            while (status := self.status())['state'] == 'starting' and time.monotonic() < deadline:
                time.sleep(.05)
        if status['state'] not in ('active', 'starting'):
            raise UnblockError(status['code'] or 'switch_failed')
        return status

    def disable(self, timeout=15.0):
        """Return the previous settings. A failure stays visible in the returned status."""
        self._manager.stop()
        self._manager.join(timeout)
        return self.status()

    def recover(self, *, confirmed=False, timeout=15.0):
        """Finish a restore that a crash interrupted."""
        if confirmed is not True:
            raise UnblockError('confirmation_required')
        try:
            self._manager.action({'action': 'recover', 'confirm': True})
        except system_proxy.ProxyError as exc:
            raise UnblockError(str(exc)) from None
        self._manager.join(timeout)
        return self.status()
