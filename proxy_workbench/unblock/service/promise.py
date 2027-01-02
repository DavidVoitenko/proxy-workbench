"""The one rule about what may leave this computer past a server, and through which one.

"Always hide my address", "stay offline" and the levels with two servers and with Tor are promises. They are kept in one
place only: in the saved options, together with the wish of one connection of the terminal. Whoever is about to open
something or to give it back asks `may_be_open` at that moment and again once a second: the session for its port, its
servers and the system settings, and the connection before it ends. So there is no copy of a wish that could be old. A
changed wish is saved, and then the same question is asked again.

What a server shows is known from one place too: `service_exit.Exits`, for this server in this network.
"""
from __future__ import annotations

from contextlib import suppress
from contextvars import ContextVar

from .jobs import blocking
from ..nodes.model import CLOSED, UnblockError      # noqa: F401  (`CLOSED` is used by others from here)

#: What sites see on a way: this computer itself, an unknown address, the person's own one behind a server, another one,
#: and the way that a level asks for, proved as such.
DIRECT, UNKNOWN, OWN, OTHER, LEVEL = 'direct', 'unknown', 'own', 'other', 'level'


def hidden(options):
    """Whether these options promise that no site sees the address."""
    return bool(options['hide_address']) or options.get('shield', 'one') != 'one'


#: Local proxies that lead past every server, see `service_truth.ask_first`.
PAST = 'desync', 'telegram'


def may_be_open(options, exit, disconnected):
    """The rule. `options` are read now, `exit` is one of the words above, `disconnected`: by the person himself."""
    if disconnected:
        return True
    if exit == DIRECT:
        return not (hidden(options) or options['kill_switch'])
    if options.get('shield', 'one') != 'one':
        return exit == LEVEL
    return not options['hide_address'] or exit in (OTHER, LEVEL)


#: What the rule reads, and what it is without a word of the person.
WISHES = dict(hide_address=False, kill_switch=False, shield='one')


#: Set while the application itself presses "Connect" to the press counter observed when it began, see `Promise.alone`.
_ITSELF = ContextVar('by_itself', default=None)


def background_press():
    """The manual press counter tied to this automatic launch, or None for a direct manual press."""
    return _ITSELF.get()


async def by_itself(service, request, *, presses=None):
    """A press that nobody has made: after a restart, or in an unfamiliar network. See `Promise.alone`."""
    token = _ITSELF.set(service._presses if presses is None else presses)
    try:
        return await blocking(service.act, request)
    finally:
        _ITSELF.reset(token)


class Promise:
    """The rule for one service. `runtime.Session.rule` is one of these."""

    def __init__(self, service):
        self._service = service
        self._once = {}                         # The wishes of a connection that is not saved. They only add something.
        self._wanted = self._before = None      # Whether the person wants to be connected, and did before his last press.
        #: Whether the last press was one of the application. What follows from it may open no window of the system, also
        #: when it goes on for an hour: perhaps nobody sits there, and a question out of nowhere teaches to confirm anything.
        self.alone = False

    # What the person has said

    @property
    def disconnected(self):
        """The person has pressed "Disconnect", or has never connected. A restart or a fault is no such word."""
        if self._wanted is None:
            self._wanted = bool(self._service.private.get('wanted'))
        return not self._wanted

    @property
    def paused(self):
        """For some minutes the person wants no VPN, and he has agreed to what that shows. See `service.pause`."""
        return self._service.pause.active

    def _note(self, wanted):
        if self.disconnected == wanted:
            self._wanted = wanted
            with suppress(UnblockError):        # A full disk must not keep anybody connected.
                # Who has disconnected, or has given up his press, does not want to come back after a restart either.
                self._service.private.set(wanted=wanted, **({} if wanted else dict(resume=None)))

    def press(self, changes, once=False):
        """He connects. `changes` are the choices of this press, which are not saved when it is for one time."""
        self._before, self.alone = not self.disconnected, _ITSELF.get() is not None
        self._once = {name: changes[name] for name in WISHES if changes.get(name)} if once else {}
        self._service.connection._refused = False       # What he refused before belonged to the press before.
        self._service.pause.pressed()
        self._note(True)
        self._service.wake()                    # Whatever becomes of this press, the rule is asked once a second from here on.

    def disconnect(self):
        self._once = {}
        self._service.pause.disconnected()
        self._note(False)

    def take_back(self):
        """The press is given up. What was connected or closed before it stays so."""
        if self._before is False:
            self.disconnect()

    def options(self):
        """The three wishes as they are saved now, and what this one connection was asked for on top.

        The whole computer brings "stay offline" along without a word of the person, see `service_guard.completed`. That
        belongs to the card and ends with it, so it is no promise.
        """
        saved = self._service.private.get('options', {})
        now = {name: saved.get(name, value) if type(saved.get(name, value)) is type(value) else value for name, value in WISHES.items()}
        for name, value in self._once.items():
            if name != 'shield' or now['shield'] == 'one':
                now[name] = value
        return now

    def changed(self):
        """A wish was saved. Nothing is told to anybody: whoever has something open asks again, now."""
        service = self._service
        if self.hidden_wish():                  # These programs of ours go past every server.
            for name in PAST:
                if (tool := service.tools.get(name)) is not None and not getattr(tool, 'agreed', False):
                    service.event('past_stopped', name)
                    service.loop.submit(service.drop(name))
        if {'homepc', 'door', 'visit'} & set(service.tools):
            from ..sharing import homepc as service_homepc
            service_homepc.enforce_protection(service)
        service.pause.wished()
        from ..sharing import meeting_actions
        meeting_actions.protected(service)      # An open way home stays, but its owner is told.
        connection = service.connection
        connection.look()
        if connection.session is not None or connection.starting or not self.disconnected:
            service.loop.submit(connection.obey())

    def hidden_wish(self):
        """The wish itself, also while nothing is connected."""
        return hidden(self.options())

    def closed_wish(self):
        """Any of the three wishes, also while nothing is connected. Repairs of the network wait for the person then."""
        return not may_be_open(self.options(), DIRECT, False)

    def unsaved(self):
        """Whether this one connection was asked for a wish that no file knows. After a power cut nobody could read it."""
        return any(value != WISHES[name] for name, value in self._once.items())

    # The questions

    def back(self):
        """Whether the direct way may be given back, or stay open. The protection can wait for an answer of the person."""
        return (self.disconnected or self.paused
                or not self._service.guard.holds
                and not self._service.game.holds
                and may_be_open(self.options(), DIRECT, False))

    def past(self):
        """Whether single sites and programs may go past the server, as the person has listed them."""
        return self.disconnected or not hidden(self.options())

    def hidden(self):
        return not self.past()

    def server(self, node, route=(), pairs=False):
        """Whether this server may carry the traffic now. `route` and `pairs` are what the session itself runs: the ids of
        a chain, or of the servers of its pairs.
        """
        options, disconnected = self.options(), self.disconnected
        if disconnected or not hidden(options):
            return True                         # Nobody has to be asked.
        return may_be_open(options, self._service.exits.seen_behind(node, options, route, pairs), disconnected)
