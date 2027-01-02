"""One notice of the system when the connection is lost, because after connecting people close the page.

`tick` looks once a second at what the page would show. A notice says one of a few fixed sentences and never names a
country, an address, a site or a server. Only the desktop application shows them: its page and its menu are where a
person switches this off.
"""
from __future__ import annotations

import time

from .jobs import blocking


DIP = 10                            # seconds: a shorter loss is over before anybody could read about it
SETTLE = 30                         # after a wake-up, another network or a command of the person
AGAIN = 300                         # the same sentence at most once in this time
_WATCHED = 6                        # a visible page asks for the state every two seconds
_GAP = 15                           # no look for so long: the computer slept
#: What a person has done by himself is no loss.
_OWN_WISH = ('public_nodes_need_consent',)


class Notices:
    """What the person was told last. `show(title, text)` belongs to a thread of its own, see `_show`."""

    def __init__(self, service, *, clock=time.monotonic, wall=time.time):
        self._service, self._clock, self._wall = service, clock, wall
        self._quiet, self._page, self._looked, self._network = 0.0, None, wall(), None
        self._sent = {}                     # sentence -> when it was shown
        self._forget()

    def _forget(self):
        self._on = self._hid = self._captured = self._shown = False
        self._since = self._told = None

    @property
    def pending(self):
        """Whether a loss is still waiting to be told after the connection has ended by itself."""
        return self._since is not None and self._told is None

    def asked(self, action):
        """A request of the person or of the page. A page that asks for the state is open and says everything itself."""
        if action == 'state':
            self._page = self._clock()
        else:
            self._quiet = max(self._quiet, self._clock() + SETTLE)

    def watched(self):
        """Whether the page is open. It says everything itself."""
        return self._page is not None and self._clock() - self._page < _WATCHED

    async def tick(self):
        service, now, wall = self._service, self._clock(), self._wall()
        if service.application is None or not service.options()['tell_lost']:
            return self._forget()
        network = await blocking(service.network)
        if wall - self._looked > _GAP or network != self._network and self._network is not None:
            self._quiet = max(self._quiet, now + SETTLE)
        self._looked, self._network = wall, network
        view = service.connection.view()
        if view['stopping'] or view['phase'] == 'stopped' and view['code'] in (None, *_OWN_WISH):
            return self._forget()               # The person has pressed "Disconnect".
        if view['phase'] == 'paused':
            self._since = None                  # He knows. A server that does not answer after the pause is a loss again.
            return
        if view['phase'] == 'connected':
            return self._connected(view, now)
        session = service.connection.session
        if not network or session is not None and session.state()['state'] == 'offline':
            self._since = None                  # There is no internet at all, and another server would not help.
            return
        if not self._on:
            return                              # It is the first attempt, or it has never worked.
        self._since = now if self._since is None else self._since
        # The end of the session is no dip: nothing comes back by itself.
        if view['phase'] == 'stopped' or now - self._since >= DIP:
            kind = 'noticeLost' if not self._captured else 'noticeClosed' if view['sites'] == 'closed' else 'noticeOpen'
            if self._told != kind and self._told != 'noticeOpen':
                self._tell(kind, now)

    def _connected(self, view, now):
        hidden, told = view['address_hidden'], self._told
        self._on, self._captured, self._since = True, view['sites'] == 'connection', None
        if self._hid and hidden is False:
            if self._tell('noticeSeen', now):
                self._hid, self._told = False, None
        elif told is not None and (not self._shown or self._tell('noticeBack', now)):
            self._told, self._shown = None, False
        if hidden:
            self._hid = True

    def _tell(self, kind, now):
        """Show it now. False while it has to wait. What the page has shown counts as told."""
        if now < self._quiet:
            return False
        self._told = kind
        if self.watched() or now - self._sent.get(kind, -AGAIN) < AGAIN:
            return True
        self._sent[kind], self._shown = now, True
        from proxy_workbench.desktop.tray_texts import words
        self._service.loop.submit(blocking(self._show, words(self._service.language())(kind)))
        return True

    @staticmethod
    def _show(text):
        """Without a program for notices, or when the system refuses them, nothing happens."""
        from proxy_workbench.gateway.rotation import native_alerts
        if program := native_alerts.executable():
            native_alerts.show(program, native_alerts.APP_NAME, text)
