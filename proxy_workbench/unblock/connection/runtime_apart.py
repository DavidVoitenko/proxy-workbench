"""Devices of the home gateway that may go directly while no server works, and who has gone which way.

Everything else stays closed then, so two places have to agree. The core sends the connections of these devices through
the group `profile.SPARE`, which leads to the servers, or directly. It has one resolver for everybody, though, and does
not know who asks: as long as `SPARE` is direct, a question for a name goes directly too, whoever has asked it. The wall
of the gateway does know. So it closes for all the others first (`gate(False)`), a little later the group turns, and on
the way back the group turns first and the wall opens last. A new document or a new core always begins with the servers.
"""
from __future__ import annotations

import ipaddress
import time

from ..nodes.model import UnblockError
from ..nodes.profile import LOOPBACK_NETWORKS, OPEN, SPARE, SPARE_PLAIN, TUN_NETWORKS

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

    @staticmethod
    def _turn_spare(core, groups, direct):
        for name, usual in ((SPARE, OPEN), (SPARE_PLAIN, 'REJECT')):
            if name in groups:
                core.controller.select(name, 'DIRECT' if direct else usual)

    def _keep_spare(self, core, config):
        """A new document has turned the groups back. While no server works these devices go on as before."""
        if self._spared:
            self._turn_spare(core, {group['name'] for group in config.get('proxy-groups') or ()}, True)

    def _begin_spare(self, core):
        """No server works. Asked again after every look for one."""
        if SPARE in self._groups and self.gate is not None and not self._spared:
            self._spare_at = time.monotonic() + self.gate(False)
            self._tend_spare(core)

    def _tend_spare(self, core):
        if self._state == 'on':
            if SPARE in self._groups and self.gate is not None:
                self.gate(True)                 # Only does something when the wall has refused before.
        elif self._spare_at is not None and time.monotonic() >= self._spare_at:
            with self._op:                      # A new document must not come between the two lines.
                self._spare_at = None
                self._turn_spare(core, self._groups, True)
                self._spared = True

    def _end_spare(self, core):
        """A server works. Whoever went directly goes through it from now on, also with what is open."""
        if SPARE not in self._groups:
            return
        self._spare_at = None
        self._turn_spare(core, self._groups, False)
        if self._spared:
            self._spared = False
            core.controller.close_rows([visit.id for visit in self.visits() if SPARE in visit.chain
                                        and OPEN not in visit.chain and not ours(visit.source)])
        if self.gate is not None:
            self.gate(True)
