"""A pause of the VPN for some minutes, and an end after an hour that the person has asked for now.

A bank or a shop refuses the address of a server, and so people disconnect and forget to connect again. A pause has an
end from the start. The words and the rules are those of the phone, see `PauseSheet.java` and `PauseTimer.java`:

* 5, 15 or 60 minutes. The clock of the computer counts, so a sleep and a restart are inside of it.
* Whoever has asked for a hidden address, a closed internet or a stronger protection is asked first: during the pause
  sites see his own address.
* A new press on "Connect" and the choice of a server end it. "Disconnect" ends it for good.

The session goes on. `promise.Promise.paused` says to it that sites go directly now, once a second and not once for all,
so a pause that is over cannot be missed: the same servers take over again. The whole computer needs no second password.
Without a session, after a restart of the application or when its core has gone, the end connects like any restart does.
"""
from __future__ import annotations

from contextlib import suppress
import threading
import time

from ...nodes.model import UnblockError
from ..jobs import action, blocking


MINUTES = 5, 15, 60
#: Further away than this the clock of the computer was changed, and an end that was wished for is forgotten.
MOST = 24 * 3600
#: A pause never has more than its own minutes left, and so many seconds for a clock that is set right meanwhile.
SLACK = 60
#: Seconds that the servers have to answer after a pause before a notice says that they do not.
SOON = 30.0
#: A choice of a server says that the person wants to go through it now. `start` and `auto.start` tell `Promise.press`.
_ENDS = frozenset(('select', 'countries.other', 'countries.pick', 'countries.back', 'shield.other'))


class Pause:
    """The one timer of a service: a pause, or an end that comes later. `wall` is the clock of the computer."""

    def __init__(self, service, *, wall=time.time):
        self._service, self._wall, self._lock = service, wall, threading.RLock()
        self._saved = None                      # Read once: only this process writes it.
        self._left = False                      # The person has gone on himself, so nothing comes back by itself.
        self._back = None                       # Until when the return has to be seen, else a notice says that it failed.
        self._waited = False                    # `Service._come_back` waits for the end, and connects then.

    # What is asked for

    @property
    def _record(self):
        with self._lock:
            if self._saved is None:
                found = self._service.private.get('pause', {})
                right = found.get('kind') in ('pause', 'off') and type(found.get('until')) in (int, float)
                self._saved = found if right else {}
            return self._saved

    def _keep(self, record):
        with self._lock:
            self._saved = record
        with suppress(UnblockError):            # On a full disk the pause works, only a restart does not know about it.
            self._service.private.set(pause=record or None)

    def _ahead(self, record):
        """Whether its end is still to come. Whose clock goes back by hours must not stay without the VPN for hours."""
        most = record.get('minutes', MINUTES[-1]) * 60 + SLACK if record['kind'] == 'pause' else MOST
        return 0 < record['until'] - self._wall() <= most

    @property
    def active(self):
        """Whether sites go directly now. Asked by everybody who may close something, so it is never late."""
        record = self._record
        return record.get('kind') == 'pause' and self._ahead(record)

    @property
    def kind(self):
        return self._record.get('kind')

    # What the person does

    def possible(self):
        """Whether there is a connection to pause. One that serves other devices is not only his."""
        connection, service = self._service.connection, self._service
        if self.shared():
            return False
        if self.active:
            return True
        return (connection.session is not None and not connection.holding and not service.auto.running
                and connection.view()['phase'] == 'connected')

    def shared(self):
        """Whether other devices are inside of this connection. The hotspot of Windows would end with the first second."""
        service = self._service
        return bool(service.extra.get('gateway') or service.connection.settings.get('listen') or 'winhot' in service.tools)

    def start(self, minutes, agree=False):
        if minutes not in MINUTES:
            raise UnblockError('invalid_minutes')
        if not self.possible():
            raise UnblockError('not_running')
        if self._service.promise.closed_wish() and not agree:
            raise UnblockError('shows_address')
        self._left, self._back = False, None
        before, until = self._record, self._wall() + minutes * 60
        off = before['until'] if before.get('kind') == 'off' else before.get('off')
        self._keep(dict(kind='pause', until=until, minutes=minutes, agreed=self._wishes(),
                        # A pause of a pause: the core may have ended meanwhile, and then only the first one knows the way.
                        way=before.get('way') or self._service.private.get('resume') or dict(action='start'),
                        **(dict(off=off) if off and off > until else {})))      # "Turn off in an hour" goes on behind it.
        self._service.event('paused')
        self._look()

    def later(self, minutes=60):
        """The connection ends by itself then. Until that moment nothing changes."""
        if minutes not in MINUTES:
            raise UnblockError('invalid_minutes')
        if self.active or not self.possible():
            raise UnblockError('not_running')
        self._keep(dict(kind='off', until=self._wall() + minutes * 60))
        self._service.wake()

    def resume(self):
        """The VPN is wanted now and not at the end of the pause."""
        if self.kind == 'pause':
            self._over()

    def cancel(self):
        """No end after an hour. A pause is ended by `resume`."""
        if self.kind == 'off':
            self._keep({})

    # What others tell

    def asked(self, name):
        if name in _ENDS and self.active:
            self._over(quiet=True)

    def pressed(self):
        """The person connects."""
        if self.kind == 'pause':
            self._left, self._back = True, None
            self._keep(self._behind())
        elif self._record and not self._ahead(self._record):
            self._keep({})                      # An hour of a connection that has ended by itself. This one is another.

    def disconnected(self):
        self._left, self._back = True, None
        if self._record:
            self._keep({})

    def _behind(self):
        """What is left when a pause is over: the end of the connection that he had asked for before it."""
        return dict(kind='off', until=self._record['off']) if self._record.get('off') else {}

    def _wishes(self):
        """The promises that are wanted now, as short words."""
        return [name if value is True else f'{name}:{value}'
                for name, value in self._service.promise.options().items() if value not in (False, 'one')]

    def wished(self):
        """The choices were saved. A protection that was not there when he agreed counts from now on, not after the pause."""
        if self.active and {*self._wishes()} - {*(self._record.get('agreed') or ())}:
            self._over()

    # Time

    async def tick(self):
        """Once a second. True as long as nothing is to be measured or searched for, because sites go directly."""
        if self.active:
            return True
        if self.kind == 'pause':
            self._over()
        elif self.kind == 'off' and not self._ahead(self._record):
            due = self._record['until'] <= self._wall()
            self._keep({})
            if due:
                await self._off()
        self._watch_return()
        return False

    async def over(self):
        """After a start of the application: wait for the end of a pause that was on. False when nothing is to come back."""
        from .. import wake as service_wake
        service = self._service
        if self.kind == 'pause':
            self._left, self._waited = False, True
            try:
                while self.active and not service._closed:
                    await service_wake.wait(service, 1.0)
                if self.kind == 'pause' and not service._closed:
                    self._over()
            finally:
                self._waited = False
            if self._left or service._closed or service.promise.disconnected:
                return False
        if self.kind == 'off' and self._record['until'] <= self._wall():
            self._keep({})                      # The hour has ended while the application was closed.
            await self._off(told=False)
            return False
        return True

    async def _off(self, told=True):
        from ..actions import _stopped
        service = self._service
        on = service.connection.view()['phase'] != 'stopped'
        service.strange.asked('stop')           # It is his word too: an unfamiliar network does not turn the VPN on again.
        await _stopped(service)
        if on or not told:                      # Else it has ended by itself before, and that was told then.
            service.event('turned_off')
        if on and told:
            self._tell('noticeTurnedOff')

    def _over(self, quiet=False):
        """The pause is over. The session takes its servers again, and one that is gone begins anew."""
        service, connection = self._service, self._service.connection
        with self._lock:                        # A press and the clock may come at the same moment.
            if self.kind != 'pause':
                return
            way = self._record.get('way')
            self._keep(self._behind())
        self._left, self._back = False, None if quiet else time.monotonic() + SOON
        service.truth.forget()                  # What sites see is measured anew. Whoever hides waits for that behind a closed door.
        service.auto.unmeasured()
        service.exits.moved()
        service.event('pause_over')
        self._look()
        if connection.session is None and not (connection.starting or service.auto.running):
            with suppress(UnblockError):        # Its core may have ended during the pause, and nobody keeps the way then.
                service.private.set(resume=way or dict(action='start'))
            if not self._waited:
                service.loop.submit(service._come_back())

    def _look(self):
        self._service.connection.look()
        self._service.wake()                    # Somebody has to see the end, also without a session.
        from .. import wake as service_wake
        service_wake.nudge(self._service)

    def _watch_return(self):
        """The page may be closed, so a notice says whether the VPN is back."""
        if self._back is None:
            return
        view = self._service.connection.view()
        if view['phase'] == 'connected':
            self._back = None
            self._tell('noticePauseOver')
        elif time.monotonic() >= self._back and view['phase'] not in ('starting', 'checking'):
            self._back = None
            self._tell('noticePauseFailed')

    @property
    def pending(self):
        """Whether the watch has to go on although there is no session."""
        return bool(self._record) or self._back is not None

    def _tell(self, kind):
        service = self._service
        if service.application is None or service.notices.watched():
            return                              # The open page says it.
        from ..truth import _notice
        service.loop.submit(blocking(_notice, kind, service.language()))

    # For the page and the menu

    def view(self):
        """`can`: whether a pause is possible now. `asks`: whether the person has to agree first. `shared`: why it is not."""
        record = self._record
        live = bool(record) and self._ahead(record)
        return dict(kind=record['kind'] if live else None, until=int(record['until']) if live else None,
                    can=self.possible(), asks=self._service.promise.closed_wish(), shared=self.shared())


@action('pause.start', minutes=int, agree=(bool, False))
def pause_start(service, minutes, agree):
    service.pause.start(minutes, agree)
    return dict(pause=service.pause.view())


@action('pause.resume')
def pause_resume(service):
    service.pause.resume()


@action('pause.later', minutes=(int, 60))
def pause_later(service, minutes):
    service.pause.later(minutes)
    return dict(pause=service.pause.view())


@action('pause.cancel')
def pause_cancel(service):
    service.pause.cancel()
