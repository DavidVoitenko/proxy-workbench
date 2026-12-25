"""Devices of the home gateway that may go directly while no server works, and who has gone which way.

Everything else stays closed then, so two places have to agree. The core sends the connections of these devices through
the group `profile.SPARE`, which leads to the servers, or directly. It has one resolver for everybody, though, and does
not know who asks: as long as `SPARE` is direct, a question for a name goes directly too, whoever has asked it. The wall
of the gateway does know. So it closes for all the others first (`gate(False)`), a little later the group turns, and on
the way back the group turns first and the wall opens last. A new document or a new core always begins with the servers.

The resolver also keeps a connection open and sends everybody's later questions there (DNS over HTTPS), wherever the group
leads by then. One that it opened directly must not outlive that time. To close it is not enough: another may be on its way
at that moment. So before a server is used the core gets the same document again, and with it a new resolver.
"""
from __future__ import annotations

import ipaddress
import math
import time

from ..nodes.model import UnblockError
from ..nodes.profile import LOOPBACK_NETWORKS, OPEN, SPARE, SPARE_PLAIN, TUN_NETWORKS

#: Seconds after a direct time in which connections that were still being opened are closed as well. A dial takes up to five.
TIDY = 10.0
_WAYS = frozenset({OPEN, SPARE, SPARE_PLAIN})
_OURS = tuple(ipaddress.ip_network(item) for item in (*LOOPBACK_NETWORKS, *TUN_NETWORKS))


def ours(source):
    """Whether the gateway itself has opened a connection, and no device of the home."""
    try:
        return any(ipaddress.ip_address(source) in network for network in _OURS)
    except ValueError:
        return True


class Apart:
    """The part of `runtime.Session` for them."""

    #: `gate(wide)` lets everybody in, or only who goes directly now. It returns the seconds until nothing of the others is
    #: on its way any more, or infinity when the wall did not close. Without a gate nobody ever goes directly.
    gate = None
    #: Called with each new connection, see `Controller.arrivals`, from a thread of its own.
    seen = None

    @property
    def spared(self):
        """Whether these devices go directly now."""
        return self._spared

    def visits(self):
        """Who has a connection now, see `Controller.visits`."""
        core = self._core
        return core.controller.visits() if core is not None else []

    def _register(self, core, closer):
        for visit in core.controller.arrivals(closer):
            self.seen(visit)

    def _turn_spare(self, core, groups, direct):
        if direct:                              # Known before it happens: a half done step counts as well.
            self._direct_names, self._tidy = True, math.inf
        for name, usual in ((SPARE, OPEN), (SPARE_PLAIN, 'REJECT')):
            if name in groups:
                core.controller.select(name, 'DIRECT' if direct else usual)

    def _keep_spare(self, core, config):
        """A new document has turned the groups back, and brought a new resolver. While no server works these devices go on
        as before."""
        self._direct_names = False
        if self._spared:
            self._turn_spare(core, {group['name'] for group in config.get('proxy-groups') or ()}, True)

    def _begin_spare(self, core):
        """No server works. Asked again after every look for one."""
        if self._fail_open():                   # Then everybody goes directly, and that ends in the same way.
            self._tidy = math.inf
        if SPARE in self._groups and self.gate is not None and not self._spared:
            self._spare_at = time.monotonic() + self.gate(False)
            self._tend_spare(core)

    def _tend_spare(self, core):
        if self._state == 'on':
            if self._tidy:
                core.controller.close_direct(_WAYS)
                self._tidy = 0.0 if time.monotonic() >= self._tidy else self._tidy
            if SPARE in self._groups and self.gate is not None and not self._direct_names:
                self.gate(True)                 # Only does something when the wall has refused before.
        elif self._spare_at is not None and time.monotonic() >= self._spare_at:
            with self._op:                      # A new document must not come between the two lines.
                self._spare_at = None
                self._turn_spare(core, self._groups, True)
                self._spared = True

    def _new_names(self):
        """Whether the resolver has asked directly. Then the core gets its document again, with everything closed, and the
        servers are asked once more: the document has forgotten their answers too."""
        if not self._direct_names:
            return False
        self._spared = False
        self._apply(self._pool, self._live, self._options)
        self._kick.set()
        return True

    def _end_spare(self, core):
        """A server works. Whoever went directly goes through it from now on, also with what is open. Raises when something
        stays open, and the wall stays closed: the next look for a server comes here again."""
        self._spare_at = None
        if SPARE in self._groups:
            self._turn_spare(core, self._groups, False)
            self._spared = False
        if self._tidy:
            core.controller.close_direct(_WAYS)
            self._tidy = time.monotonic() + TIDY
        if SPARE in self._groups and self.gate is not None and not self._direct_names:
            self.gate(True)
