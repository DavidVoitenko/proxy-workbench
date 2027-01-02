"""The way out through one's own home while travelling.

The door is the one of `friend`: personal keys, the pinned core and a port on the router. It is only kept apart from
the friends, in a folder of its own, so that neither changes the limits of the other or ends with it. Two things are
new here: a look at the home network that opens nothing, and a port that the owner has opened on the router by hand.
Where no port can be opened, the home can wait for its devices at a meeting point, see `meeting`.
"""
from __future__ import annotations

from pathlib import Path

from ..nodes.model import UnblockError
from ..servers import portmap
from . import friend
from .friend import Limits, Settings


TITLE = 'Home'
#: The owner's own phone needs no quota. Two addresses at a time are enough for it, and an invitation that has
#: leaked does not serve a crowd.
OWN = Limits(mb_per_day=None, mbit=None, days=None, devices=2)
BY_HAND = portmap._ORDINARY             # Ports above 1024: the same number on the router and on this computer.


def verdict(found):
    """`(state, why)` of `PortMap.look`.

    `ready`: the router opens the port itself. `by_hand`: it does not, and only its owner can say whether the
    address is the home's own. `ipv6`: the way in exists for networks with IPv6 only. `no`: nobody gets in.
    """
    kind, seen = found['kind'], found['seen']
    if found['tunnel']:
        return 'vpn', None                  # Every answer from outside would be about the VPN and not about the home.
    if not found['router'] and not seen and not found['ipv6']:
        return 'offline', None
    if kind == 'public' and seen in (None, found['address']):
        return 'ready', None
    if not found['router']:
        return ('ipv6', 'none') if found['ipv6'] else ('no', 'none')
    if kind is None and seen:
        # A router that opens ports may name its address only together with a rule. Then the switch finds out the rest.
        return 'ready' if found['method'] else 'by_hand', None
    if kind is None and not found['ipv6']:
        return 'offline', None
    why = 'translated' if kind == 'public' else kind or 'none'
    if why == 'none' and seen:
        why = 'behind'                      # Many routers do not name an address that is not public, and IPv4 works.
    return 'ipv6' if found['ipv6'] else 'no', why


def by_hand_port(known=None):
    """A port of this computer that is free for TCP and UDP, the known one first."""
    for number in filter(None, (known, *BY_HAND)):
        if portmap.is_free('tcp', number) and portmap.is_free('udp', number):
            return number
    raise UnblockError('port_busy')


def _folder(data):
    return Path(data) / 'unblock' / 'home-exit'


def wanted(data):
    """Whether it has to come back with the application. Reads one small file and starts nothing."""
    try:
        saved = portmap.load_private(_folder(data) / 'unblock' / 'friend.json', {})
        return saved.get('enabled') is True and (saved.get('settings') or {}).get('autostart') is True
    except (UnblockError, AttributeError):
        return False


class Forwarded(portmap.PortMap):
    """The owner has made the rule on the router. Nothing is asked of it, only the outside address is looked up."""

    def __init__(self, stun=friend.STUN, **more):
        super().__init__(stun=stun, **more)

    def _place(self):
        gateway = (portmap.default_gateways() if self.gateways is None else self.gateways).get(4)
        return portmap.local_address(gateway) if gateway else None

    def open(self, wanted):
        with self._lock:
            self._cancelled.clear()
            if any(internal != external for _, internal, external in wanted):
                raise UnblockError('port_busy')     # The rule on the router leads to this very number.
            local = self._place()
            if local is None:
                raise UnblockError('no_router')
            if portmap.tunnelled(local):
                raise UnblockError('vpn_is_on')
            address = portmap.stun_address(self.stun)
            if address is None or portmap.address_kind(address) != 'public':
                raise UnblockError('no_public_address')
            self.mappings = [portmap.Mapping(p, i, e, address, 'direct', confirmed=False, handle=dict(local=local))
                             for p, i, e in wanted]
            return portmap.Opened(address, tuple(self.mappings))

    def moved(self):
        if not self.mappings:
            return True
        rule, local = self.mappings[0], self._place()
        if local is None or portmap.tunnelled(local):
            return False                    # Offline, or behind a VPN: there is nothing better to open yet.
        return local != rule.handle['local'] or portmap.stun_address(self.stun) not in (None, rule.address)


class HomeExit(friend.Sharing):
    """`friend.Sharing` for the devices of the owner."""

    def __init__(self, data, *, by_hand=None, **more):
        more.setdefault('core', lambda _: friend._start_core(Path(data)))
        super().__init__(_folder(data), **more)
        self._by_hand = by_hand or Forwarded()

    def _start(self):
        self.ports = self._router           # It also takes back a rule that a crash has left.
        return super()._start()

    def _open(self):
        if self.settings.forwarded and not self.meets:
            self.ports = self._by_hand
            self._outside = self.settings.port
            if self._core is None:
                self.internal = dict(tcp=self.settings.port, udp=self.settings.port)
        else:
            self.ports = self._router
        super()._open()

    def recover(self):
        """Take back a rule that a crash has left on the router."""
        return self._router.recover()

    def terms(self, *, name, title=TITLE, forwarded=False, autostart=False, host=None, point=None):
        """`preview` for one device. Devices from an earlier time keep their keys. `point`: a `meeting.Point`."""
        with self._lock:
            self.meet(point)
            forwarded = forwarded and point is None
            known = self.settings.port if self.settings and self.settings.forwarded else None
            port = by_hand_port(known) if forwarded else 443
            before = dict(self.internal)
            if forwarded:
                self.internal = dict(tcp=port, udp=port)
            try:
                return self.preview(Settings(title=title, guests=(name,), limits=OWN, port=port, forwarded=forwarded,
                                             autostart=autostart, public_host=host or None))
            except BaseException:
                self.internal = before
                raise

    @property
    def wanted(self):
        """Whether the owner has asked for it to come back by itself."""
        return bool(self.enabled and self.settings and self.settings.autostart)

    @property
    def left_open(self):
        """Whether the router has not confirmed that a port of ours is closed."""
        return bool(getattr(self._router, '_stale', ()))

    def view(self):
        """For the state of the service. No address, key or link."""
        found, rule = self.state(), next(iter(self.ports.mappings), None)
        return dict(
            phase=found['phase'], online=found['online'], used=sum(row['used_total'] for row in found['guests']),
            only_ipv6=bool(rule and ':' in rule.address),
            by_hand=bool(self.settings and self.settings.forwarded and not self.meets),
            meeting=found['meeting'],
            autostart=bool(self.settings and self.settings.autostart),
            vpn=bool(rule and portmap.tunnelled(rule.handle.get('local') or (rule.address if ':' not in rule.address else None))),
            away=any(row['away'] for row in found['guests']),
            devices=[dict(id=row['id'], name=row['name'], online=bool(row['devices']), used=row['used_total'],
                          seen=row['seen'], away=bool(row['away']), outdated=row['invite_outdated'])
                     for row in found['guests']])


def look(ports=None, *, known=None):
    """The check of the window: the verdict, what it rests on, and the numbers for a rule made by hand."""
    found = (ports or portmap.PortMap(stun=friend.STUN)).look()
    state, why = verdict(found)
    try:
        port = by_hand_port(known)
    except UnblockError:
        port = None
    return dict(state=state, why=why, router=found['router'], opens=found['method'] is not None, ipv6=found['ipv6'],
                address=found['seen'] or (found['address'] if found['kind'] == 'public' else None),
                computer=found['local'], port=port)
