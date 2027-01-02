"""Keep one local port open through the best working node.

`Session` runs one core and supervises it: a crashed core comes back, a node
that stopped answering is replaced, and a new network or a wake-up starts a new
test. `SystemProxy` is a separate explicit step on top of a running session.
Lists of any length are measured by `check`.
"""
from __future__ import annotations

from collections import deque
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
import ipaddress
import secrets
import socket
import sys
import threading
import time

from proxy_workbench.base import local_network
from proxy_workbench.network.dns import guard_check
from .controller import (LOOPBACK, TEST_URL, UNVERIFIED_PENALTY_MS, Barrier, Closer, Core, Cores, Result, Traffic,
                         _wg_key, check, expected_status, measure, rank, refused)
from . import device_dns, pins
from ..nodes import dns_guard
from ..nodes.model import UnblockError, port as _port, unique
from ..nodes.profile import DIRECT as _DIRECT, LOOPBACK_NETWORKS, TUN_NETWORKS, TUNNELS, captured, proven, sealed as _sealed, site_rules
from .runtime_guests import Guests
from .runtime_apart import SPARE, SPARE_PLAIN, Apart
from .runtime_spare import Spare
from .runtime_wake import Wake
from ..service.promise import CLOSED
from .system_switch import SystemProxy, _Manager        # noqa: F401  (`_Manager` is a part of this module for its users)


OPEN, AUTO, REJECT = 'Open', 'Auto', 'REJECT'
LIVE_MAX = 200                      # More nodes than this are filtered before a session starts.
WANT = 30                           # Working nodes a session keeps from a longer list.
#: Outbounds and groups of the core and of `profile`. A node must not be mistaken for one of them.
_RESERVED = _DIRECT | {OPEN, AUTO, REJECT, SPARE, SPARE_PLAIN, 'Desync', 'REJECT-DROP', 'PASS-RULE', 'GLOBAL'}


@dataclass(frozen=True)
class Timing:
    """Seconds. Tests shorten them, users do not need to."""
    tick: float = 1.0
    probe: float = 20.0             # Control request through the current node.
    retry: float = 1.0              # The same request after a failure.
    timeout: float = 5.0
    failures: int = 3               # Failures in a row that condemn the current node.
    hush: int = 2                   # Seconds without a byte from the servers, after some have come, before somebody asks.
    # What a server in doubt gets to answer, or three times its usual delay. A lost first packet is repeated after one
    # second, so with less than that a line that loses one packet in a while would change the server and the address.
    hesitate: float = 1.5
    spare: float = 60.0             # Between two questions to the server that would take over.
    rescan: tuple = (5, 10, 20, 40, 60)
    restart: tuple = (.5, 1, 2, 4, 8, 15, 30)
    stable: float = 60.0            # A core that lived this long starts the pauses over.
    wake: float = 15.0              # A wall clock jump between two ticks means sleep.
    finish: float = 8.0             # Open connections may end on a server that still works after the traffic has left it.

    def for_link(self, weak):
        if not weak:
            return self
        return replace(self, probe=max(self.probe, 90), timeout=max(self.timeout, 12), spare=max(self.spare, 300),
                       hesitate=max(self.hesitate, 3))


# -- session ---------------------------------------------------------------

def _privileged():
    from . import elevated
    return elevated.administrator()


def _device(data, cancelled):
    from . import elevated
    return elevated.Device(data, cancelled=cancelled)


def _served(port):
    with socket.socket() as probe:
        probe.settimeout(.5)
        return probe.connect_ex((LOOPBACK, port)) == 0


def _past_the_adapter(on):
    """The local bypass leaves the adapter aside while there is one, or its own connections would return to it."""
    from ..ways import desync_strategy
    if on:
        from .elevated import outside
    desync_strategy.outside = outside if on else None


def _near_dns():
    """The resolvers that this network gave out. One on this computer would only ask the adapter again."""
    from ..ways.dns_tunnel import system_resolvers
    ours = [ipaddress.ip_network(item) for item in (*LOOPBACK_NETWORKS, *TUN_NETWORKS)]
    found = [item.endpoint for item in system_resolvers()]
    return tuple(host for host, number in found
                 if number == 53 and not any(ipaddress.ip_address(host) in item for item in ours))


class Ruled:
    """What a session may let through, by the rule of `service_promise`. The session asks it, nobody tells the session.

    Without a rule a session is a tool of its own, and then `kill_switch` alone decides.
    """

    kill_switch, rule, forsaken = False, None, False

    @property
    def paused(self):
        """Whether the person has asked for some minutes without the VPN. The servers stay, see `service.pause`."""
        return getattr(self.rule, 'paused', False) is True

    @property
    def closes(self):
        """Whether nothing may go past the port while no server works."""
        return not self.paused and (self.kill_switch or self.rule is not None and not self.rule.back())

    @property
    def unsaved(self):
        """Whether it closes by a wish that is saved nowhere, see `SystemProxy.choices`."""
        return self.kill_switch or self.rule is not None and self.rule.unsaved()

    @property
    def unsaved(self):
        """Whether it closes by a wish that is saved nowhere, see `SystemProxy.choices`."""
        return self.kill_switch or self.rule is not None and self.rule.unsaved()

    def permitted(self, node, options):
        """Whether this server may carry the traffic. While a pair is being proved nobody but the question gets in."""
        return self.rule is None or bool(getattr(options, 'proving', '')) or self.rule.server(node, _route(options), bool(
            getattr(options, 'pairs', ())))

    def strict(self, options, nodes=None):
        """The options without anything that goes past the servers, while the address is to stay hidden. In a pause it is
        the other way round, and also without any server when nobody has asked for a closed internet.
        """
        if (self.paused or self.forsaken) and hasattr(options, 'paused') and not (options.gateway or options.lan):
            return replace(options, paused=True, proving='', dns_guard=False)
        if self.rule is None or self.rule.past():
            return options
        if getattr(options, 'two_paths', False):
            options = replace(options, two_paths=False, site_paths=())
        if getattr(options, 'first_login', '') or getattr(options, 'first_direct', ()) or getattr(options, 'first_vpn', ()):
            options = replace(options, first_login='', first_direct=(), first_vpn=())
        if getattr(options, 'sign_in_login', ''):
            options = replace(options, sign_in_login='')
        if getattr(options, 'site_countries', None) or getattr(options, 'country_exits', ()):
            options = replace(options, site_countries={}, country_exits=())
        if getattr(options, 'site_pins', None):
            if callable(opts_fn := getattr(self.rule, 'options', None)) and opts_fn().get('shield', 'one') != 'one':
                options = replace(options, site_pins={}, pin_exits=())
            elif options.pin_exits:
                # A pinned selector bypasses Open. Keep its refusal until the new network proves the exit.
                if nodes is None:
                    nodes = getattr(self, '_live', getattr(self, 'nodes', ()))
                wanted = _pin_exit_keys(options)
                proved = {node.key for node in nodes if node.key in wanted and self.permitted(node, options)}
                options = replace(options, pin_exits=tuple(item for item in options.pin_exits
                                                           if item.partition('>')[2].lstrip('!') in proved))
        return replace(options, mode='all', apps=(), direct_apps=()) if getattr(options, 'mode', None) in (
            'blocked', 'except') or getattr(options, 'apps', ()) or getattr(options, 'direct_apps', ()) else options


def _pool(nodes):
    """Distinct nodes whose labels are also their names inside the configuration."""
    return tuple(unique(replace(node, name=node.name + ' (node)') if node.name in _RESERVED else node
                        for node in nodes))


def _country_exit_keys(options):
    return {item.partition('>')[2].lstrip('!') for item in getattr(options, 'country_exits', ())}


def _pin_exit_keys(options):
    return {item.partition('>')[2].lstrip('!') for item in getattr(options, 'pin_exits', ())}


def _site_only(options):
    return {key[1:] for field in ('country_exits', 'pin_exits') for item in getattr(options, field, ())
            if (key := item.partition('>')[2]).startswith('!')}


def _route(options):
    """The ids of a chain or of pairs. Such a configuration is complete, or it is another route."""
    return getattr(options, 'chain', ()) or tuple(
        ident for pair in getattr(options, 'pairs', ()) for ident in pair.split(':'))


class Session(Guests, Apart, Spare, Ruled, Wake):
    """One local port that leads through the best working node.

    `port` 0 or a busy port selects a free one. Without `password` the port is
    local only, because browsers and the system proxy cannot send one. With
    `kill_switch` the port refuses connections while no node works; otherwise
    they fail at the node and a system proxy is handed back to the owner's
    previous settings, unless `waits` says that another way is being looked for.

    With `tun` in the options the core takes the traffic of the whole computer.
    It then belongs to an administrator's process, for which the system asks the
    person once per start, see `elevated`. The kill switch covers a core that
    crashed as well. When that process is gone the session ends with 'device_lost'.
    """

    def __init__(self, data, *, port=0, password=None, kill_switch=True, on_event=None, timing=None,
                 cores=None, profile=None, route=local_network.route_addresses, device=None,
                 warm=None, transferable=None):
        from . import handover as connection_handover
        self.data, self.kill_switch, self.port = data, kill_switch, _port(port) if port else 0
        self.timing = self._normal = timing or Timing()
        self._password, self._on_event, self._route = password, on_event, route
        self._warm = warm
        self._transferable = (connection_handover.is_enabled_for_data(data)
                              if transferable is None else bool(transferable))
        self._make_cores, self._profile = cores or (
            (lambda: Cores(data, transferable=True)) if self._transferable else (lambda: Cores(data))
        ), profile
        # Tests bring cores of their own. Those need no administrator's process unless the test brings that too.
        self._make_device = None if device is False else (device or (None if cores else _device))
        self.rule = None                    # See `Ruled`. Asked at every opening and once a second.
        self._op = threading.RLock()        # Starts, reloads, choices and the end. Never held during a test.
        self._lock = threading.RLock()      # Short state updates.
        self._stop, self._kick, self._first = threading.Event(), threading.Event(), threading.Event()
        self._declined = threading.Event()  # Another wish of the person has made the open question useless.
        self._events = deque(maxlen=200)
        self._system = None
        #: Whether the port stays with the system while nothing answers: a search for another server is under way.
        self.waits = lambda: False
        #: Whether nobody sits in front of the computer, so no window of the system may open.
        self.quiet = lambda: False
        self._reset()

    def _reset(self):
        self._state, self._code = 'off', None
        self._slow = None
        self._split = {}                        # Site selectors in use, each pointing at one approved node.
        self._thread = self._core = self._barrier = self._cores = self._stack = self._device = None
        self._asking, self._metered = False, None
        self._pool, self._live, self._named, self._health, self._refused = (), (), {}, {}, {}
        self._options = self._current = self._started = None
        self._groups, self._chosen, self._epoch, self._dns = {}, None, 0, None
        self._game_locked = None
        self._device_range, self._dns_pending, self._dns_deadline = None, False, None
        self._reloads = 0                   # Raised only by reload(), see `_sweep`.
        self._documents = 0                 # How many the cores of this session were given, see `runtime_guests`.
        self._traffic, self._base, self._closer = Traffic(), Traffic(), None
        self._failed = self._restarts = self._crashes = self._scans = self._mute = 0
        self._next, self._signal, self._sweep_now, self._seek = 0.0, None, False, False
        self._ear = threading.Event()   # Something for the supervisor while it waits for an answer.
        self._forget_doubts()
        self._reset_wake_state()
        self._leaving = []              # (time, core, connections) that may still end on a server we have left
        self._cut = False               # There is no network, while the port is held without a core.
        self._target = None             # What the main group was pointed at last: a server, or the automatic group.
        self._locked = False            # What the process of the administrator was told about the lock.
        self._walled = False            # The port is held without a core: nothing gets in, whatever happens to a core.
        self._loaded = None             # The options as the running document has them, see `Ruled.strict`.
        self._spared, self._spare_at = False, None      # See `runtime_apart`, also for the next two.
        self._direct_names, self._tidy = False, 0.0
        self._country_probe_at = 0.0
        self._handed_over, self._adopted = False, False
        self._site_exits = {}
        self._instance = secrets.token_hex(16)

    # -- public ------------------------------------------------------------

    def start(self, nodes, options=None):
        """Open the port and wait until a node works or every node failed. Returns `state()`."""
        with self._op:
            if self._thread is not None:
                raise UnblockError('already_running')
            if self._stop.is_set() and self._started is None:
                raise UnblockError('interrupted')
            self._reset()
            for event in (self._stop, self._kick, self._first):
                event.clear()
            try:
                options = self._accept(options)
                self._state, self._started = 'starting', time.time()
                self._barrier = self._hold(options)
                self._stack = ExitStack()
                if self._shuts(nodes, options):
                    self._wall(options)
                else:
                    self._open_cores()
                    pool = self._checked(_pool(nodes), options)
                    live = self._pick(pool, options)
                    if self._stop.is_set():
                        raise UnblockError('interrupted')
                    self._device = self._question(options)      # The last step before the first change.
                    try:
                        self._launch(pool, live, options)
                    except UnblockError as exc:
                        if exc.code != 'port_unavailable':
                            raise
                        self._barrier = self._barrier or self._hold()   # Someone took the port in the short gap.
                        self._launch(pool, live, options)
            except BaseException:
                self._shutdown()
                raise
            self._event('started')
            self._thread = threading.Thread(target=self._watch, name='unblock-session', daemon=True)
            self._thread.start()
        self._first.wait()
        return self._answer()

    def _answer(self):
        """The state for whoever has waited for the first server.

        Our own card is a new network for Windows, and its message can come in the same moment as that server. The names are
        asked for anew then, and until they are the session is starting. "No server works" would be wrong, and it ended
        connections that worked.
        """
        end = time.monotonic() + 2 * self.timing.timeout
        while (found := self.state())['state'] == 'starting' and not self._stop.is_set() and time.monotonic() < end:
            self._stop.wait(.05)
        return found

    def handover_eligibility(self, *, platform=None):
        """Report whether this live session can be handed over to an updated process."""
        from proxy_workbench.delivery import handover as delivery_handover
        from ..nodes.profile import is_local
        with self._op:
            if (self._thread is None or self._stop.is_set() or self._core is None
                    or not self._core.alive() or self._walled):
                return dict(supported=False, code='not_running', reason='')
            if self.paused or getattr(self._loaded, 'paused', False):
                # The next process would take this document for the usual one, and its sites would go on directly after the pause.
                return dict(supported=False, code='paused', reason='')
            elevated = self._device is not None or bool(getattr(self._options, 'tun', False))
            local_helper = (getattr(self._options, 'desync_port', None) is not None
                            or any(is_local(node.server) for node in self._live))
            sys_active = (self._system is not None
                          and self._system.status()['state'] in ('active', 'starting'))
            closes = self.closes
            status = delivery_handover.support_status(
                platform, elevated=elevated, system_proxy=sys_active,
                kill_switch=closes, local_helper=local_helper,
            )
            if not status['supported']:
                return status
            if not getattr(self._core, 'transferable', False):
                return dict(supported=False, code='core_not_transferable', reason='')
            return status

    def prepare_handover(self, *, update_token=''):
        """Detach supervision without stopping the core or dropping kill switch, returning a HandoverLease."""
        from proxy_workbench.delivery.handover import HandoverError
        from . import handover as connection_handover
        with self._op:
            elig = self.handover_eligibility()
            if not elig['supported']:
                raise HandoverError(elig['code'], elig.get('reason', ''))
            self._stop.set()
            self._kick.set()
            if self._closer is not None:
                self._closer.set()
            thread, self._thread = self._thread, None
        # Release _op before joining so _watch() can exit any in-flight step cleanly.
        self._join(thread)
        with self._op:
            if self._core is None or not self._core.alive():
                raise HandoverError('core_unverified')
            core = self._core
            keepalive_fd = core.detach()
            if self._cores is not None and hasattr(self._cores, 'detach'):
                self._cores.detach()
            snapshot = connection_handover.serialize_session(self, update_token=update_token)
            self._handed_over = True
            return connection_handover.HandoverLease(snapshot=snapshot, keepalive_fd=keepalive_fd, core=core)

    def _reclaim_handover(self, core):
        """Resume supervising `core` after an aborted handover without dropping the connection."""
        with self._op:
            self._handed_over = False
            self._adopted = True
            guard_check.track(self)
            self._core = core
            self._stop.clear()
            self._kick.clear()
            self._closer = Closer()
            threading.Thread(target=self._meter, args=(core, self._closer), name='unblock-traffic', daemon=True).start()
            threading.Thread(target=self._overhear, args=(core, self._closer), name='unblock-doubts', daemon=True).start()
            if self.seen is not None:
                threading.Thread(target=self._register, args=(core, self._closer), name='unblock-visits', daemon=True).start()
            self._thread = threading.Thread(target=self._watch, name='unblock-session', daemon=True)
            self._first.set()
            self._thread.start()

    def adopt(self, adoption):
        """Adopt a verified running core from a previous process without disrupting traffic."""
        with self._op:
            if self._thread is not None:
                raise UnblockError('already_running')
            self._reset()
            for event in (self._stop, self._kick, self._first):
                event.clear()
            self._stack = ExitStack()
            self._core = adoption.core
            self.port = adoption.port
            self._password = adoption.password
            self.kill_switch = adoption.kill_switch
            self._pool = adoption.pool
            self._live = adoption.live
            self._options = adoption.options
            if getattr(adoption.options, 'dns_guard', False):
                self._dns = dns_guard.Bootstrap(adoption.options.dns, adoption.options.ipv6)
            self._loaded = adoption.options
            self._groups = adoption.groups
            self._named = {node.name: node for node in adoption.live}
            # The next loss or wake must also close selectors opened by the previous process.
            for name, group in adoption.groups.items():
                if (name.startswith(('From-', 'Pin-')) and group.members and group.now == group.members[-1]
                        and (node := self._node(group.now))):
                    self._site_exits[name] = node.key
            self._current = adoption.current
            self._last_good = adoption.current
            if adoption.options.game_mode:
                current = self._node(self._current)
                self._game_locked = getattr(adoption, 'game_locked', None) or (current and current.key)
            if adoption.options.site_paths:
                self._split = {name: group.now for name, group in adoption.groups.items()
                               if name.startswith('Site-') and group.now in self._named
                               and group.members == (OPEN, group.now)}
            self._chosen = adoption.chosen
            self._target = adoption.target
            self._state = adoption.state
            self._started = adoption.started_at or time.time()
            self._instance = adoption.instance or secrets.token_hex(16)
            self._locked = adoption.closes
            self._adopted = True
            guard_check.track(self)
            self._set_timing(adoption.options)
            self._closer = Closer()
            threading.Thread(target=self._meter, args=(adoption.core, self._closer), name='unblock-traffic', daemon=True).start()
            threading.Thread(target=self._overhear, args=(adoption.core, self._closer), name='unblock-doubts', daemon=True).start()
            if self.seen is not None:
                threading.Thread(target=self._register, args=(adoption.core, self._closer), name='unblock-visits', daemon=True).start()
            self._first.set()
            self._thread = threading.Thread(target=self._watch, name='unblock-session', daemon=True)
            self._thread.start()
            self._event('adopted')
            return self.state()

    def stop(self):
        """Give back the system proxy first, then stop the core and close the port."""
        if self._system is not None:
            # Also when the core goes on in the next program: only this process can return these settings, and the next
            # one asks for them again, see `Connection.take_over`.
            self._system.disable()
        self._stop.set()
        self._kick.set()
        core, thread = self._core, self._thread
        if core is not None and not self._handed_over:
            core.close()                    # Calls in progress fail now instead of at their timeout.
        self._join(thread)
        with self._op:
            thread = self._thread           # A start that was still in progress above.
            if self._state != 'off':
                self._shutdown()
                self._event('stopped')
        self._join(thread)
        return self.state()

    @staticmethod
    def _join(thread):
        if thread is not None and thread is not threading.current_thread():
            thread.join(30)

    def reload(self, nodes, options=None, *, finish=False):
        """Replace nodes and options on the same port. A failed reload keeps the old ones.

        With `finish` open connections have some seconds to end, also on a server that is not in the new list.
        """
        self._running()
        options = self._accept(options if options is not None else self._options)
        pool = _pool(nodes)
        self._consent(pool)                 # Before anybody is asked where the name of a stranger leads.
        if self._shuts(pool, options):
            with self._op:
                self._running()
                self._reloads += 1
                self._wall(options)
            self._event('reloaded')
            return self.state()
        self._open_cores()
        pool = self._checked(pool, options)
        live = self._pick(pool, options)
        device = self._question(options) if self._device is None else None
        with self._op:
            try:
                self._running()
                self._consent(pool)             # The search above takes long enough to turn the proxy on.
                if self._walled:
                    self._leave_wall(pool, live, options, device)
                elif self._make_device and getattr(options, 'tun', False) != getattr(self._options, 'tun', False):
                    self._exchange(pool, live, options, device)
                else:
                    self._apply(pool, live, options, finish)
            except UnblockError:
                if device is not None and device is not self._device:
                    device.close()
                with self._lock:
                    self._forget()              # What was refused belongs to the new list only.
                raise
            self._reloads += 1
            self._first.clear()
            self._event('reloaded')
            self._sweep_now = True
            self._kick.set()
        self._first.wait()
        return self._answer()

    def adjust(self, **changes):
        """Change options of the running configuration. Its nodes, the choice and open connections stay."""
        with self._op:
            self._running()
            self._apply(self._pool, self._live, replace(self._options, **changes), True)
            self._dns_deadline = None  # The running session has no pending connection attempt.

    def change(self, **options):
        """Other options for the nodes that run. Nothing is searched or tested again, and the way stays."""
        with self._op:
            self._running()
            wanted = self._accept(replace(self._options, **options))
            retired = _site_only(self._options) - _site_only(wanted)
            pool, live = self._pool, self._live
            if retired:
                # Removing a pin does not grant its private exit the rest of the traffic.
                pool = tuple(node for node in pool if node.key not in retired)
                live = tuple(node for node in live if node.key not in retired)
            self._apply(pool, live, wanted)
            self._dns_deadline = None
            self._kick.set()
        return self.state()

    def decline(self):
        """Take back the question of the system, if one is open. Whatever waits for it fails with 'interrupted'."""
        self._declined.set()

    def release_game_lock(self):
        """Release the server pinned by game mode so another suitable server can be chosen."""
        with self._op:
            self._game_locked = None
            self._failed = 0
            self._sweep_now = True
            self._kick.set()

    def select(self, name=None):
        """Pin a node by its name or id. None or 'auto' returns to automatic choice."""
        with self._op:
            self._running()
            node = None if name in (None, 'auto', AUTO) else self._find(name)
            if node and self._core is not None and node.name not in self._members():
                raise UnblockError('unknown_node')      # An inner link of a chain is not an exit.
            if node and not self.permitted(node, self._options):
                raise UnblockError('address_unknown')
            self._chosen = node and node.key
            self._game_locked = None
            if self._state == 'on' and self._core is not None and self._core.alive():
                if node:
                    self._route_to(node.name)
                elif getattr(self._options, 'two_paths', False) or self._places or not all(
                        self.permitted(other, self._options) for other in self._named.values()):
                    # The core can pick any group member before the supervisor's next check.
                    self._choose([row for other in self._live if (row := self._health.get(other.key))],
                                 self._epoch, complete=True)
                elif AUTO in self._groups:
                    inner = self._core.controller.current(AUTO)
                    target = (AUTO if not self._ordered() or (inner is not None and self._may_auto(inner))
                              else (inner if inner in self._members() else self._best()))
                    self._route_to(target)
                else:
                    self._route_to(self._best())
            self._event('selected', node)
            self._next, self._failed = 0.0, 0
            self._sweep_now = self._sweep_now or self._state != 'on'
            self._kick.set()
        return self.state()

    def test(self, names=None):
        """Measure the nodes of the session again. Returns a `Result` per node."""
        self._running()
        core, nodes = self._core, self._live if names is None else tuple(map(self._find, names))
        if getattr(self._options, 'pairs', ()):     # A first server is never asked on its own.
            nodes = tuple(node for node in nodes if node.name in self._named)
        if core is None or not nodes:
            raise UnblockError('not_running')
        rows = {}
        self._test(core, {node.name: node for node in nodes}, lambda row: rows.__setitem__(row.node.key, row))
        unclear = [row.node for row in rows.values() if row.code == 'unknown']
        if unclear and not _route(self._options) and not self._captured():
            # The running core cannot tell why. Temporary cores can, unless the node needs its chain.
            rows.update((row.node.key, row) for row in check(
                self.data, unclear, url=self._url, timeout=self.timing.timeout, dns=self._dns,
                cancelled=self._stop.is_set, cores=self._cores))
        self._remember(rows.values())
        self._kick.set()
        return [rows.get(node.key) or Result(node, code='not_checked') for node in nodes]

    def look(self):
        """Something that the rule depends on has changed. The session asks it now and not at its next turn."""
        self._kick.set()

    def notify(self, reason):
        """A native signal of the desktop: 'network' or 'wake'. Starts a new test."""
        if reason not in ('network', 'wake'):
            raise UnblockError('invalid_event')
        if self._handed_over:
            return
        self._signal = reason
        self._kick.set()

    def live(self):
        """The servers of the running configuration, under the names that it gives them."""
        return self._live

    def live_main(self):
        extra = _site_only(self._options)
        return tuple(node for node in self._live if node.key not in extra)

    @property
    def options(self):
        return self._options

    @property
    def loaded(self):
        """The effective options of the running document, including site-only exits."""
        return self._loaded

    def site_paths(self):
        """Private. The site checks must be attributed to the servers that carried them."""
        paths = getattr(self._loaded, 'site_paths', ())
        active = {group.rstrip('+') for group in self._split}
        return {name: ident for name, ident in (item.split('>') for item in paths) if 'Site-' + ident in active}

    def country_exits(self):
        """Active country exits whose node is loaded and not known to have failed."""
        with self._lock:
            exits = getattr(self._loaded, 'country_exits', ())
            if not exits or self._state != 'on':
                return {}
            active = {key for group, key in self._site_exits.items() if group.startswith('From-')}
            result = {}
            for item in exits:
                code, _, raw_key = item.partition('>')
                key = raw_key.lstrip('!')
                if key in active:
                    result[code] = key[:16]
            return result

    def pin_exits(self):
        with self._lock:
            return {key[:16] for group, key in self._site_exits.items() if group.startswith('Pin-')}

    def routes(self):
        """Private: `Controller.routes` of the running core."""
        self._running()
        if self._core is None:
            raise UnblockError('not_running')
        return self._core.controller.routes()

    def credentials(self):
        """Private. The login of the local port, or None when it has no password."""
        return None if self._password is None else ('workbench', self._password)

    def state(self):
        """Everything the interface shows. No account data and no visited addresses."""
        with self._lock:
            current = self._node(self._current)
            chosen = next((node for node in self._live if node.key == self._chosen), None)
            state = 'starting' if self._state == 'on' and self._waiting_dns() else self._state
            return dict(
                state=state,
                code=self._code, host=LOOPBACK, port=self.port,
                # The question to the server in use is unanswered, and nothing else comes back either.
                silent=state == 'on' and self._failed > 0 and time.monotonic() - self._heard > self.timing.hush,
                direct=bool(getattr(self._loaded, 'paused', False)),    # The card is there, and everybody goes past the servers.
                password=self._password is not None, kill_switch=self.kill_switch,
                selected=chosen.key[:16] if chosen else 'auto',
                two_paths=bool(state == 'on' and getattr(self._loaded, 'two_paths', False) and not chosen
                               and len(self._live) == 2 and all((row := self._health.get(node.key)) and row.ok
                               and self.permitted(node, self._loaded) for node in self._live)),
                current=self._row(current) if current else None,
                nodes=[self._row(node) for node in (*self._live, *self._refused.values())], total=len(self._pool),
                traffic=dict(up=self._traffic.up, down=self._traffic.down,
                             up_total=self._base.up_total + self._traffic.up_total,
                             down_total=self._base.down_total + self._traffic.down_total),
                restarts=self._restarts, started_at=self._started,
                core=getattr(self._cores, 'version', None), events=list(self._events),
                device='asking' if self._asking else 'on' if self._device is not None or self._captured() else None,
                metered=self._metered,
                system_proxy=self._system.status() if self._system else None)

    @property
    def personal(self):
        """Whether every node of the session, spare ones included, is the owner's."""
        return all(node.source == 'personal' for node in self._pool)

    @property
    def open_port(self):
        """Whether programs of this computer need no password. With `lan` only other devices need it."""
        return self._password is None or getattr(self._options, 'lan', False)

    def system_proxy(self, manager=None):
        """The separate switch of the operating system. Creating it changes nothing."""
        if self._system is None:
            self._system = SystemProxy(self, manager)
        return self._system

    @property
    def forsaken(self):
        """Whether the card of the whole computer has no server left and nobody has asked for a closed internet.

        A browser gets its old settings back then. A card cannot go: its return would need another question of the system.
        So it stays, and everything goes directly through it until a server answers.
        """
        options = self._options
        return (self._state == 'no_node' and self._code == 'no_working_node' and self._captured() and not (
            self.closes or getattr(options, 'dns_guard', False) or site_rules(options) or self.waits()))

    def serving(self):
        """Whether a system proxy may keep pointing at the port."""
        if self._stop.is_set() or self._state == 'off':
            return False
        loaded = self._loaded
        # Returning the system settings would bypass even the country rules that explicitly refuse a site.
        return (self.closes or getattr(self._options, 'dns_guard', False)
                or getattr(loaded, 'paused', False) and self._core is not None     # Whoever asks our port goes directly.
                or self._state == 'on' or self._state == 'restarting' and self._crashes <= 1
                or bool(site_rules(loaded))
                or bool(self.waits()))

    def datagrams(self):
        """Bytes of each open flow of datagrams, see `Controller.datagrams`."""
        core = self._core
        return core.controller.datagrams() if core is not None else {}

    def open_pages(self):
        """Private: the sites that programs have open now, see `Controller.pages`."""
        core = self._core
        return core.controller.pages() if core is not None else {}

    # -- helpers -----------------------------------------------------------

    def _running(self):
        if self._thread is None or self._stop.is_set():
            raise UnblockError('not_running')

    def _consent(self, pool):
        if self._system is not None and self._system.personal and any(node.source != 'personal' for node in pool):
            raise UnblockError('public_nodes_need_consent')

    def _event(self, name, node=None, **extra):
        row = dict(at=time.time(), event=name, node=node.key[:16] if node else None,
                   name=node.name if node else None, **extra)
        with self._lock:
            self._events.append(row)
        if self._on_event:
            with suppress(Exception):
                self._on_event(dict(row))

    def _captured(self):
        """Whether this core takes the traffic of the whole computer, the tests of a second core included."""
        return self._core is not None and getattr(self._options, 'tun', False)

    def _enter(self, state, code=None):
        with self._lock:
            self._state, self._code = state, code

    def _node(self, name):
        return self._named.get(name)

    def _members(self):
        return [name for name in self._groups[OPEN].members if name != REJECT]

    def _find(self, name):
        for node in self._live:
            if name in (node.name, node.key, node.key[:16]):
                return node
        known = any(name in (node.name, node.key, node.key[:16]) for node in self._refused.values())
        raise UnblockError('invalid_node' if known else 'unknown_node')

    def _row(self, node):
        result = self._health.get(node.key) or Result(node, code='not_checked')
        return dict(node.public(), delay=result.delay, code=result.code)

    def _best(self):
        members = self._members()
        rows = rank(row for node in self._live if (row := self._health.get(node.key)))
        return next((row.node.name for row in rows if row.node.name in members), members[0])

    def _remember(self, rows):
        with self._lock:
            now, rows = time.monotonic(), tuple(rows)
            self._health.update((row.node.key, row) for row in rows)
            self._told.update((row.node.key, now) for row in rows if row.ok)
            if self._split and any(not row.ok for row in rows):
                self._kick.set()

    def _refuse(self, nodes, silent=False):
        """Mark nodes the core does not take. The session goes on without them and does not try them again."""
        with self._lock:
            self._refused = {**self._refused, **{node.key: node for node in nodes}}
        self._remember([Result(node, code='invalid') for node in nodes])
        for node in () if silent else nodes:
            self._event('node_rejected', node, code='invalid')

    def _forget(self):
        keys = {node.key for node in self._pool}
        self._health = {key: row for key, row in self._health.items() if key in keys}
        self._told = {key: at for key, at in self._told.items() if key in keys}
        self._refused = {key: node for key, node in self._refused.items() if key in keys}

    @property
    def _url(self):
        return getattr(self._options, 'test_url', None) or TEST_URL

    def _builder(self):
        if self._profile is None:
            from ..nodes import profile
            self._profile = profile
        return self._profile

    def _accept(self, options):
        options = self._builder().Options() if options is None else options
        options = dns_guard.apply_saved(self.data, options)
        if getattr(options, 'lan', False) and self._password is None:
            raise UnblockError('lan_needs_password')
        if getattr(options, 'tun', False):
            if self._make_device is None and not _privileged():
                raise UnblockError('administrator_required')
            if self._make_device and getattr(options, 'geoip', False):
                raise UnblockError('device_without_geoip')      # No file of the person reaches that process.
            if getattr(options, 'platform', '') is None:
                options = replace(options, platform={'darwin': 'macos', 'win32': 'windows'}.get(sys.platform, 'linux'))
            if hasattr(options, 'near_dns') and not getattr(options, 'dns_guard', False):
                options = replace(options, near_dns=_near_dns())
        return options

    def _question(self, options):
        """The administrator's process for a TUN. The system asks the person, and nothing has changed until then."""
        if self._make_device is None or not getattr(options, 'tun', False):
            return None
        if self._stop.is_set():
            raise UnblockError('interrupted')
        self._declined.clear()
        self._asking = True
        self._event('device_asked')
        try:
            device = self._make_device(self.data, lambda: self._stop.is_set() or self._declined.is_set())
            device.quiet = self.quiet()
            if self._stop.is_set() or self._declined.is_set():
                raise UnblockError('interrupted')
            device.__enter__()
        finally:
            self._asking = False
        device.told = self._kick.set            # Its end is seen now and not at the next look, a second later.
        self._event('device_allowed')
        if sys.platform == 'win32':
            from . import elevated
            self._metered = elevated.metered()      # Asked before the adapter hides it.
        return device

    def _hold(self, options=None):
        """The port for this session. None is a port that this process cannot have and the next core can.

        macOS keeps a port that a core of the administrator has used for half a minute, for him alone. The next core of a
        card is his again, and the programs that know the port find it where it was.
        """
        try:
            barrier = Barrier(self.port)
        except UnblockError:
            if not self.port:
                raise
            if self._make_device is not None and getattr(options, 'tun', False) and not _served(self.port):
                return None
            barrier = Barrier()
            self._event('port_changed', port=barrier.port)
        self.port = barrier.port
        return barrier

    def _pick(self, pool, options):
        """A long list becomes the working nodes found first. A short one stays whole."""
        chain = _route(options)
        if chain:
            return tuple(node for node in pool if node.key in chain or node.key[:16] in chain)
        pair = getattr(options, 'two_paths', False)
        if pair and (len(pool) <= LIVE_MAX or options.site_paths or self._captured()):
            # Keep approved site winners even when the list has gained a faster candidate.
            winners = {item.partition('>')[2] for item in options.site_paths}
            current = self._node(self._current)
            if winners or current in pool:
                return tuple(sorted(pool, key=lambda node: (node.key[:16] not in winners, node != current))[:2])
            return pool[:2]
        if len(pool) <= LIVE_MAX:           # Empty is valid for a local bypass without any server.
            return pool
        country_keys = _country_exit_keys(options) | _pin_exit_keys(options)
        if self._captured():
            keep = [node for node in pool if node.key in country_keys]
            head = [node for node in pool if node.key not in country_keys][:LIVE_MAX - len(keep)]
            return tuple((*head, *keep))     # The supervisor goes through the rest, see `_refill`.
        rows = check(self.data, pool, url=getattr(options, 'test_url', None) or TEST_URL, want=2 if pair else WANT,
                     timeout=self._normal.for_link(getattr(options, 'weak_link', False)).timeout,
                     cancelled=self._stop.is_set, cores=self._cores, dns=self._resolver(self._builder().build(
                         pool, options, mixed_port=self.port, control_port=9, secret='-', password=self._password)))
        if self._stop.is_set():
            raise UnblockError('interrupted')
        working = rank(rows)
        if not working:
            raise UnblockError('no_working_node')
        self._remember(rows)
        self._refuse([row.node for row in rows if row.code == 'invalid'], silent=True)
        picked = [row.node for row in (working[:2] if pair else working)]
        if country_keys and not pair:
            have = {node.key for node in picked}
            picked.extend(node for node in pool if node.key in country_keys and node.key not in have)
        return tuple(picked)

    @staticmethod
    def _resolver(config):
        """The part of the profile DNS that finds node servers. It does not depend on a node."""
        dns = config.get('dns') or {}
        servers = dns.get('proxy-server-nameserver')
        if not dns.get('enable') or not servers or any('#' in item.removesuffix('#h3=true') for item in servers):
            return None
        if ['rcode://name_error'] in dns.get('nameserver-policy', {}).values():
            return dns_guard.Bootstrap.from_core(servers, bool(dns.get('ipv6')))
        return {'enable': True, 'ipv6': bool(dns.get('ipv6')), 'use-system-hosts': True, 'nameserver': servers,
                'proxy-server-nameserver': servers, 'default-nameserver': dns.get('default-nameserver') or servers}

    # -- closed ------------------------------------------------------------

    def _open_cores(self):
        if self._cores is None:
            self._cores = self._stack.enter_context(self._make_cores())

    def _shuts(self, nodes, options):
        """Whether this session has to let nothing through: it was asked for that, or its only way is the direct one."""
        nodes = tuple(nodes)
        if getattr(options, 'tun', False):      # The card stays, and its core refuses.
            return False
        return [node.key for node in nodes] == [CLOSED.key] or not nodes and self._no_way_back()

    def _no_way_back(self):
        return self.rule is not None and not self.rule.back()

    def _wall(self, options):
        """Hold the port without any core. It cannot fail with a component that is gone, and nothing gets past it."""
        device, self._device = self._device, None
        try:
            self._drop_core(moves=device is not None)
        finally:                            # Or his process would go on and keep the whole computer closed.
            if device is not None:
                device.close()
        with self._lock:
            self._walled, self._current, self._epoch = True, None, self._epoch + 1
            self._pool = self._live = (CLOSED,)
            self._named, self._groups, self._options, self._leaving = {}, {}, options, []
        self._enter('no_node', 'no_working_node')
        self._first.set()

    def _leave_wall(self, pool, live, options, device):
        old, self._device = self._device, device
        try:
            for left in (2, 1, 0):
                try:
                    self._launch(pool, live, options)
                    break
                except UnblockError as exc:     # Somebody took the port in the short gap, or connections are still closing.
                    if exc.code != 'port_unavailable' or not left or self._stop.wait(.3):
                        raise
                    self._keep_port()
                    if self._barrier is None:
                        raise
        except BaseException:
            self._device = old                  # The wall is still there.
            raise
        self._walled, self._seek, self._crashes, self._scans = False, True, 0, 0

    # -- configuration -----------------------------------------------------

    def _config(self, core, nodes, options):
        config = dict(self._builder().build(nodes, options, mixed_port=self.port,
                                            control_port=core.controller.port, secret=core.secret,
                                            password=self._password))
        config.update({'external-controller': f'{LOOPBACK}:{core.controller.port}', 'secret': core.secret,
                       'profile': dict(config.get('profile') or {}, **{'store-selected': False})})
        if not getattr(options, 'lan', False):
            config.update({'allow-lan': False, 'bind-address': LOOPBACK})
        if getattr(options, 'gateway', False):
            from . import elevated_host
            return _sealed(captured(config, ipv6=elevated_host.has_ipv6()),
                           allow_direct=bool(getattr(options, 'fail_open', False)))
        return _sealed(captured(config), hold=getattr(options, 'dns_guard', False))

    @staticmethod
    def _checked(pool, options):
        """Without the servers of strangers whose name leads into a private network or nowhere, see `pins`."""
        good, chain = {node.key for node in pins.look(pool, **pins.scope(options))}, _route(options)
        lost = [node for node in pool if node.key not in good]
        if chain and any(node.key in chain or node.key[:16] in chain for node in lost) or lost and not good:
            raise UnblockError('no_working_node')
        return tuple(node for node in pool if node.key in good)

    @staticmethod
    def _hosted(nodes, options):
        """The options with the addresses of these names, also for the process of the administrator."""
        if not hasattr(options, 'hosts'):
            return options
        known = pins.table(nodes, **pins.scope(options))
        return replace(options, hosts=tuple(f'{name}={",".join(found)}' for name, found in known.items()))

    def _document_nodes(self, nodes, options, strict):
        """A paused site-only server must never join Open or Auto, even for a temporary reload."""
        paused = _site_only(options) - _site_only(strict)
        if not paused:
            return nodes, strict
        if getattr(strict, 'guests', ()):
            from ..nodes.profile import visitors
            seats = tuple('>'.join('!' + key if key in paused else key for key in seat.split('>'))
                          for seat in strict.guests)
            strict = replace(strict, guests=seats)
            paused -= visitors(strict)
        return tuple(node for node in nodes if node.key not in paused), strict

    def _load(self, core, nodes, options, *, port):
        """Load the configuration without the nodes that the core itself refuses.

        The rule is asked once for each document, and what was asked is what is remembered. A wish that comes while the
        core is still loading differs from it, so the next turn loads again.
        """
        known = pins.table(nodes, **pins.scope(options))
        nodes = tuple(node for node in nodes if all(name in known for name in pins.names(node)))
        chain = _route(options)
        if not chain:                       # A chain is complete or it is another route.
            nodes = tuple(node for node in nodes if node.key not in self._refused) or nodes
        active, strict = self._document_nodes(nodes, options, self.strict(options, nodes))
        options = self._hosted(active, strict)
        bypass = getattr(options, 'desync_port', None) is not None and getattr(options, 'mode', None) == 'blocked'
        if getattr(options, 'geoip', False):
            core.provide_geoip(self.data)
        while True:
            config, closes = self._config(core, active, options), self.closes
            self._count_document()
            try:
                if hasattr(core, 'load'):   # The administrator's process builds the same document itself.
                    pending, self._dns_pending = self._dns_pending, True
                    self._close_home_guests(options)
                    try:
                        core.load(active, options, port=self.port, listen=port, password=self._password,
                                  kill_switch=closes)
                    except UnblockError:
                        self._dns_pending = pending     # The previous document is still in use.
                        raise
                else:
                    core.controller.load(self._builder().encode(dict(config, **{'mixed-port': port})))
                self._keep_spare(core, config)
                self._restore_paths(core, config, options)
                self._site_exits = {}
                used = {proxy.get('name') for proxy in config.get('proxies') or ()}
                if getattr(options, 'pairs', ()):       # Tests and the choice are about the second servers.
                    used -= {proxy.get('dialer-proxy') for proxy in config['proxies']}
                named = {node.name: node for node in nodes if node.name in used}
                resolver = self._resolver(config)
                with self._lock:
                    self._loaded, self._locked = strict, closes
                    self._device_range = config['dns']['fake-ip-range'] if self._device is not None else None
                return nodes, named, resolver
            except UnblockError as exc:
                bad, silent = self._culprits(exc, config, active), exc.code == 'controller_unavailable'
                if not bad:
                    if exc.code == 'invalid_node':
                        raise UnblockError('invalid_core_config') from None
                    raise
            self._refuse(bad)
            nodes = tuple(node for node in nodes if node not in bad)
            active = tuple(node for node in active if node not in bad)
            if chain or not active and not bypass:
                raise UnblockError('invalid_node')
            if silent:
                try:
                    core.controller.version()
                except UnblockError:
                    raise UnblockError('core_crashed') from None

    def _close_home_guests(self, options):
        """A TV or a console behind this computer was promised the VPN. Before everything goes directly its way closes, and
        `vpn.home.manager` opens it again with the servers."""
        from . import elevated_home
        if self._device is not None and elevated_home.past(options):
            with suppress(UnblockError):        # No way was open, or the administrator's process has ended.
                self._device.request('home.close')

    def _culprits(self, error, config, nodes):
        """The nodes behind a refused configuration. Empty when the trouble is somewhere else."""
        proxies = config.get('proxies') or ()
        if error.code == 'invalid_node':
            found = [error.detail] if error.detail < len(proxies) else ()
        elif error.code in ('invalid_core_config', 'controller_failed', 'controller_unavailable') and (
                nodes and not self._stop.is_set()):
            found = refused(self._cores, proxies, self._builder().encode, cancelled=self._stop.is_set)
        else:
            return ()
        names = {proxies[index].get('name') for index in found}
        return [node for node in nodes if node.name in names]

    def _set_timing(self, options):
        timing = self._normal.for_link(getattr(options, 'weak_link', False))
        if timing.spare != self.timing.spare:
            self._warm_at = 0.0                 # The next sweep sets the deadline using the new interval.
            self._country_probe_at = 0.0
        self.timing = timing

    def _launch(self, pool, live, options):
        """A new core behind the barrier. The port moves to it only when it is ready."""
        self._split = {}
        core = self._new_core(options)
        try:
            try:
                live, named, dns = self._load(core, live, options, port=0)
            except UnblockError as exc:
                if exc.code != 'core_crashed':
                    raise
                core.close()                # The node that took it down is known now.
                core = self._new_core(options)
                live, named, dns = self._load(core, live, options, port=0)
            groups = self._confirm(core, options)
            members = groups[OPEN].members
            known = self._current if self._current in members and self._still(self._current, options) else None
            if known or self.closes:
                core.controller.select(OPEN, known or REJECT)
            if self._barrier is not None:
                self._barrier.close()
            try:
                core.listen(self.port)
            except UnblockError:
                self._keep_port()
                raise
        except BaseException:
            core.close()
            raise
        with self._lock:
            self._core, self._pool, self._live, self._options = core, pool, live, options
            self._set_timing(options)
            if not getattr(options, 'game_mode', False):
                self._game_locked = None
            self._groups, self._named, self._dns = groups, named, dns
            self._epoch += 1
            guard_check.track(self)
            self._forget()
        self._closer = Closer()
        threading.Thread(target=self._meter, args=(core, self._closer), name='unblock-traffic', daemon=True).start()
        threading.Thread(target=self._overhear, args=(core, self._closer), name='unblock-doubts', daemon=True).start()
        if self.seen is not None:
            threading.Thread(target=self._register, args=(core, self._closer), name='unblock-visits', daemon=True).start()

    def _new_core(self, options):
        captures = getattr(options, 'tun', False)
        _past_the_adapter(captures)
        if self._device is not None and captures:
            return self._device.core()
        if not captures and not self._transferable and self._warm is not None:
            claimed = self._warm.claim(wait=True, refill=False)
            if claimed is not None:
                return claimed
        return Core(self._cores)

    def _exchange(self, pool, live, options, device):
        """Between a core of the person and one of the administrator. The port waits closed for the moment between."""
        before = self._options
        with self._lock:
            self._epoch += 1
        self._drop_core(moves=self._device is not None)
        old, self._device = self._device, device
        try:
            self._launch(pool, live, options)
        except UnblockError:
            self._device = old
            with suppress(UnblockError):        # Otherwise the supervisor goes on trying with the old settings.
                self._keep_port()
                self._launch(self._pool, self._live, before)
            raise
        with self._lock:
            self._seek = True
        if old is not None:
            old.close()

    def part_port(self):
        """Before the card goes and the browser is sent to our port: on a Mac that has to be another one from the start, see
        `_hold`. Nobody answers there but us, and nothing gets through until the next core is ready.
        """
        with self._op:
            if sys.platform == 'darwin' and self._device is not None and self._core is not None:
                self._barrier = Barrier()
                self.port = self._barrier.port
                self._event('port_changed', port=self.port)

    def _drop_core(self, moves=False):
        if self._closer is not None:
            self._closer.set()
        core, self._core = self._core, None
        self._split = {}
        if core is not None:
            core.close()
            with self._lock:
                base, last, self._traffic = self._base, self._traffic, Traffic()
                self._base = Traffic(0, 0, base.up_total + last.up_total, base.down_total + last.down_total)
        self._keep_port()
        if self._barrier is None and moves:
            self._barrier = self._hold()
        if self._barrier is None:
            raise UnblockError('port_unavailable')

    def _apply(self, pool, live, options, finish=False):
        """The same for a running core. The port stays open and unrelated connections survive."""
        try:
            self._turn(pool, live, options, finish)
        except UnblockError:
            with self._lock:
                self._epoch += 1            # What was asked during the attempt may have met the refused servers.
            raise

    def _turn(self, pool, live, options, finish):
        core, before_mode = self._core, getattr(self._loaded, 'mode', None)
        before_pause = getattr(self._loaded, 'paused', False)
        before_sites = site_rules(self._loaded)
        before_first = {*getattr(self._loaded, 'first_direct', ()), *getattr(self._loaded, 'first_vpn', ())}
        old_groups = self._groups
        some = before_mode in ('blocked', 'except')
        with self._lock:
            self._epoch += 1                # From here on an answer may belong to either configuration.
        try:
            if core is None:
                raise UnblockError('core_crashed')
            live, named, dns = self._load(core, live, options, port=self.port)
        except UnblockError as exc:
            if exc.code != 'core_crashed':
                raise
            with self._lock:                # Between two cores. The next one starts with these nodes.
                live = tuple(node for node in live if node.key not in self._refused)
                self._pool, self._live, self._options, self._epoch = pool, live, options, self._epoch + 1
            return
        try:
            groups = self._confirm(core, options)
            core.listen(self.port)          # The listener moves when the local network is allowed or refused.
            before, past = self._node(self._current), {*getattr(self._options, 'direct_apps', ())}
            tunnelled = {*getattr(self._options, 'apps', ())}
            keep = self._current if before is not None and named.get(self._current) == before and self.permitted(before, options) else None
            keep = keep if keep in groups[OPEN].members else None       # Now it may be only a link of a chain.
            stay_direct = (keep is None and self._state == 'no_node' and self._fail_open(options)
                           and 'DIRECT' in groups[OPEN].members)
            if keep or self.closes:
                core.controller.select(OPEN, keep or REJECT)
            elif stay_direct:
                core.controller.select(OPEN, 'DIRECT')
        except UnblockError:
            self._return(core)
            raise
        if before_pause != getattr(self._loaded, 'paused', False):
            core.controller.close_all()     # Every open page begins anew, at the start of a pause and at its end.
        if past - {*getattr(options, 'direct_apps', ())}:
            core.controller.close_rule('direct-apps')   # Or a program would go on past the connection for hours.
        if tunnelled - {*getattr(options, 'apps', ())}:
            core.controller.close_rule('tunnel-apps')   # Removed programs leave the VPN at once.
        if ({*getattr(options, 'apps', ())} - tunnelled) or (some and getattr(self._loaded, 'mode', None) == 'all'):
            core.controller.close_past(OPEN)            # The same for every page that went directly until now.
        if before_mode == 'all' and getattr(self._loaded, 'mode', None) == 'blocked' and getattr(options, 'apps', ()):
            core.controller.close_connections(OPEN)     # Unlisted programs leave the VPN when switching to apps-only.
        after_sites = site_rules(self._loaded)
        changed = {site for site, route in after_sites.items() if before_sites.get(site) != route}
        if changed:
            core.controller.close_sites(changed)
        after_first = {*getattr(self._loaded, 'first_direct', ()), *getattr(self._loaded, 'first_vpn', ())}
        if back := before_first - after_first:
            core.controller.close_sites(back, exact=True)   # They belong to the server again, also the pages that are open.
        for name, group in old_groups.items():
            if name.startswith(('From-', 'Pin-')) and (
                    before_sites != after_sites or name not in groups or groups[name].members != group.members
                    or self._named.get(group.members[-1]) != named.get(group.members[-1])):
                core.controller.close_connections(name)
        # Who has left the list may have left it because nobody may use him any more.
        welcome = before is not None and (finish or before.key in {node.key for node in pool})
        self._leave(core, 'DIRECT' if stay_direct else keep, welcome and self._state == 'on' and not self._failed)
        with self._lock:
            self._pool, self._live, self._options = pool, live, options
            self._set_timing(options)
            self._groups, self._named, self._dns, self._current = groups, named, dns, keep
            if self._last_good not in named:
                self._last_good = None
            if keep or self.closes or stay_direct:
                self._target = keep or (REJECT if self.closes else 'DIRECT')
            # Without the old node the first answer must open the way, not the end of the whole test.
            self._seek = self._seek or keep is None
            if keep is None:
                self._sweep_now = True
            self._forget()
            if not getattr(options, 'game_mode', False):
                self._game_locked = None
            if self._chosen not in {node.key for node in live}:
                self._chosen = None
            self._epoch += 1
            guard_check.track(self)
        if keep and self._state == 'on':
            self._route_exits()
        else:
            for name in groups:
                if name.startswith(('From-', 'Pin-')):
                    core.controller.close_connections(name)

    def _leave(self, core, keep, finish):
        """Close what does not go through `keep`. With `finish` it has some seconds to end by itself."""
        if not finish or getattr(self._loaded, 'dns_guard', False):
            self._leaving = []
            core.controller.close_connections(OPEN, keep=keep)
        elif left := core.controller.others(OPEN, keep):
            self._leaving.append((time.monotonic() + (self._unhurried or self.timing.finish), core, left))

    def _see_off(self, core):
        now, waiting = time.monotonic(), []
        for row in self._leaving:
            if row[1] is core and row[0] <= now:
                core.controller.close_rows(row[2])
            elif row[1] is core:
                waiting.append(row)
        self._leaving = waiting

    def _return(self, core):
        # The core already runs the useless new configuration.
        try:
            self._load(core, self._live, self._options, port=self.port)
            self._confirm_dns()
            self._dns_deadline = None
            core.listen(self.port)
            if self._current or self.closes:
                core.controller.select(OPEN, self._current or REJECT)
        except UnblockError as exc:
            if self._device is not None:
                self._enter('restarting', exc.code)
            core.close()                    # The supervisor starts another one with the same nodes.
        with self._lock:
            self._epoch += 1                # What was asked meanwhile says nothing about the old nodes.

    def _waiting_dns(self):
        # A network signal can arrive while the supervisor is still testing the first server.
        return self._device is not None and (self._dns_pending or self._signal is not None)

    def _confirm_dns(self):
        self._dns_deadline = None
        if self._device_range is not None:
            # DNS readiness and the first server probes share one connection timeout.
            timing = self._normal.for_link(getattr(self._loaded, 'weak_link', False))
            deadline = time.monotonic() + timing.timeout
            device_dns.confirm(self._device_range, self._stop, deadline=deadline)
            self._dns_deadline = deadline
        self._dns_pending = False

    def _probe_timeout(self, deadline):
        if deadline is None:
            return self.timing.timeout
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise UnblockError('timeout')
        return min(self.timing.timeout, remaining)

    def _confirm(self, core, options):
        """The groups of a loaded configuration. A failed adapter is only a log line for the core."""
        if getattr(options, 'tun', False):
            tun = core.controller.settings().get('tun')
            if type(tun) is not dict or tun.get('enable') is not True:
                raise UnblockError('tun_failed')
            self._confirm_dns()
        else:
            self._dns_deadline = None
        groups = core.controller.groups()
        if OPEN not in groups:
            raise UnblockError('invalid_core_config')
        return groups

    def _shutdown(self):
        guard_check.forget(self)
        if self._closer is not None:
            self._closer.set()
        if not self._handed_over:
            if self._core is not None:
                self._core.close()
            if self._device is not None:
                self._device.close()            # Returns when the network is as it was.
            _past_the_adapter(False)
            if self._barrier is not None:
                self._barrier.close()
        elif self._core is not None:
            # The next process has its own controller, but still needs this core.
            self._core.controller.close()
        if self._stack is not None:
            self._stack.close()
        with self._lock:
            self._core = self._barrier = self._stack = self._cores = self._thread = self._current = None
            self._device = None
            self._live, self._pool, self._named, self._refused = (), (), {}, {}
            self._split = {}
            self._site_exits = {}
            self._game_locked = None
            self._state, self._code = 'off', None
        self._first.set()

    # -- supervision -------------------------------------------------------

    def _network(self):
        """Local addresses of the routes. Systems rotate temporary IPv6 addresses inside one /64."""
        found = {ipaddress.ip_address(item) for item in self._route()}
        return frozenset(ipaddress.ip_network((item, 64 if item.version == 6 else 32), strict=False) for item in found)

    def _moved(self, network, seen):
        """The confirmed network after a new observation. One odd observation changes nothing."""
        now = self._network()
        if now == network or now != seen:
            return network, now
        self._slow = None
        if network - now:                   # An added protocol does not break existing connections.
            self._signal = self._signal or 'network'
        return now, now

    def _watch(self):
        self._sweep_now = not (self._adopted and self._state == 'on' and self._current is not None)
        if not self._sweep_now:
            self._next = time.monotonic() + self.timing.probe
        network, me = None, threading.current_thread()
        while not self._stop.is_set() and self._thread is me:       # After `_fall` a new session may start at once.
            epoch = self._epoch
            try:
                if network is None:
                    network = seen = self._network()
                network, seen = self._moved(network, seen)
                self._step(bool(network))
            except Exception as exc:        # Never leave a session without supervision.
                code = getattr(exc, 'code', type(exc).__name__)
                # Else the servers were replaced during the question.
                if code != 'unknown_node' or epoch == self._epoch:
                    self._trouble(code)
            before = time.time()
            self._kick.wait(self.timing.tick)
            self._kick.clear()
            if time.time() - before > self.timing.tick + self.timing.wake:
                self._signal = 'wake'
        if self._thread is me:
            self._first.set()

    def _trouble(self, code):
        """A core that runs but does not answer is replaced like a crashed one. The next step notices a crash."""
        core = self._core
        if self._stop.is_set():
            return
        if self._waiting_dns() and self._state != 'restarting':
            self._enter('offline', code)   # Retry even when flushing the old resolver failed.
        if code != 'controller_unavailable':
            self._event('supervisor_error', code=code)
            self._first.set()               # A caller must not wait for something that may never succeed.
        elif core is not None:
            self._mute += 1
            if self._mute >= self.timing.failures:
                self._mute = 0
                core.close()

    def _still(self, name, options):
        node = self._node(name)
        return node is None or self.permitted(node, options)

    def _obey(self, core):
        """The rule once more: a wish, a proof or the network may have changed. True when there was something to do."""
        options = self._options
        if not self._named and self._no_way_back():     # Only the direct way, and that is no longer allowed.
            with self._op:
                if core is self._core and not self._stop.is_set():
                    self._wall(options)
            return True
        def differs():
            return self.strict(self._options) != self._loaded or self._captured() and self.closes != self._locked
        if differs():
            with self._op:                      # Also for the process of the administrator, which holds a lock of its own.
                # In the middle of a change the two differ for a moment. Its old options must not come back after it.
                if core is self._core and not self._stop.is_set() and differs():
                    self._apply(self._pool, self._live, self._options)
            self._sweep_now = True
            return True
        if self._state == 'on' and self._named:
            if not all(self.permitted(node, options) for node in self._carriers()):
                self._choose([row for node in self._live if (row := self._health.get(node.key))], self._epoch,
                             complete=True)
        elif self._code == 'exit_unproven' and any(self.permitted(node, options) for node in self._named.values()):
            self._sweep_now = True              # Somebody has asked meanwhile.
        return False

    def _watch_wall(self, online):
        """Nothing gets through, but another network has to be told all the same."""
        with self._op:
            if self._walled:
                self._first.set()
        if not online:
            if not self._cut:
                self._cut = True
                self._event('offline')
        elif self._cut or self._signal:
            reason, self._signal, self._cut = self._signal, None, False
            self._event({'wake': 'woke', 'network': 'network_changed'}.get(reason, 'online'))
        return None

    def _carriers(self):
        """Everybody whom the core may send the traffic to by itself now."""
        if self._split:
            return self._live
        names = self._groups[AUTO].members if AUTO in self._groups and self._target == AUTO else [self._current]
        return [node for name in names if (node := self._node(name)) is not None]

    def _step(self, online):
        if self._walled:
            return self._watch_wall(online)
        core = self._core
        if core is None or not core.alive():
            return self._restart(core)
        if time.monotonic() - core.started > self.timing.stable:
            self._crashes = 0
        if self._leaving:
            self._see_off(core)
        self._tend_spare(core)
        if self.rule is not None and self._obey(core):
            return None
        if not online:
            if self._state != 'offline':
                with self._op:
                    self._route_exits(closed=True)
                self._enter('offline', 'offline')
                self._event('offline')
            self._first.set()               # Also for a reload that came while there was no network.
            return None
        if self._signal or self._state == 'offline':
            self._dns_pending = self._device is not None
            reason, self._signal = self._signal, None
            try:
                return self._on_signal(core, reason)
            finally:
                self._dns_deadline = None
        if self._sweep_now or self._state != 'on' and time.monotonic() >= self._next:
            self._sweep_now = False
            return self._sweep()
        if self._state == 'on' and self._hurry:
            return self._race(core)
        if self._state == 'on':
            if self._site_exits:
                with self._op:
                    self._route_exits()
            # A spare can carry named sites. Its failed probe must not wait for the next site check.
            if self._split:
                with self._op:
                    rows = [row for node in self._live if (row := self._health.get(node.key))]
                    if core is self._core and self._split and any(not row.ok for row in rows):
                        self._choose(rows, self._epoch, complete=True)
                        return
            home, self._home = self._home, None
            if home is not None:
                self._return_home(*home)
            self._look_home(core)
            self._keep_warm(core)
            self._probe_country_exits(core)
            if time.monotonic() >= self._next:
                self._probe(core)
        return None

    def _forget_site_exits(self, core):
        # A DNS reload must not reopen an exit on the previous network's evidence.
        with self._op:
            if core is not self._core or self._stop.is_set():
                return
            self._route_exits(closed=True)
            with self._lock:
                if getattr(self._options, 'dns_guard', False):
                    # An in-flight resolver check belongs to the previous network, even on the same server.
                    self._epoch += 1
                for key in _country_exit_keys(self._loaded) | _pin_exit_keys(self._loaded):
                    self._health.pop(key, None)

    def _site_probe_keys(self):
        keys = _country_exit_keys(self._loaded) | _pin_exit_keys(self._loaded)
        # A failed pin still needs a fresh result while its site is blocked.
        if pins := getattr(self._loaded, 'site_pins', None):
            waiting = set(pins.values())
            keys.update(node.key for node in self._named.values() if node.key[:16] in waiting
                        and (row := self._health.get(node.key)) and not row.ok and self.permitted(node, self._options))
        return keys

    def _probe_country_exits(self, core):
        """Check country and pinned exits in bounded batches on the spare cadence."""
        now = time.monotonic()
        if now < self._country_probe_at or not (keys := self._site_probe_keys()) or self._sealed_keys():
            return
        targets = {name: node for name, node in self._named.items()
                   if node.key in keys and (name != self._current or node.key not in self._health)}
        self._country_probe_at = now + self.timing.spare
        if not targets:
            return
        epoch = self._epoch

        def stopped():
            return self._stop.is_set() or core is not self._core or epoch != self._epoch or bool(self._signal)

        def found(row):
            with self._op:
                if not stopped():
                    self._remember([row])
                    self._route_exits(closed=self._state != 'on')

        self._test(core, targets, found, stopped, parallel=4)

    def _renew_dns(self, core):
        """Another network has other resolvers, and the core of a TUN was given those of the old one."""
        with self._op:
            if self._stop.is_set() or core is not self._core or not (
                    self._captured() or getattr(self._options, 'dns_guard', False)):
                return
            options = self._accept(self._options)
            if options != self._options:
                self._apply(self._pool, self._live, options)
            else:
                # The same router after sleep does not imply the resolver has switched back.
                self._confirm_dns()

    def _answers(self, core):
        with suppress(UnblockError):
            core.controller.delay(OPEN, self._url, self._probe_timeout(self._dns_deadline), expected_status(self._url))
            return True
        return False

    def _fall(self, code):
        """The session is over without a request. Only the person can start another one with a new question."""
        with self._op:
            if self._stop.is_set():
                return
            self._stop.set()
            self._shutdown()
            self._enter('off', code)
            self._event(code)

    def _restart(self, seen):
        if self._device is not None and self._device.lost:
            return self._fall('device_lost')
        self._crashes += 1
        if self._crashes > 1:
            self._first.set()               # `start` reports the trouble instead of waiting for its end.
        with self._op:
            if self._stop.is_set() or self._walled:     # Nobody has crashed: the wall has no core.
                return
            if self._core is not seen:      # A reload put another one in its place while this thread waited here.
                self._crashes -= 1
                return
            self._enter('restarting', 'core_stopped')
            if self._closer is not None:
                self._closer.set()
            core, self._core = self._core, None
            if core is not None:
                self._event('core_stopped')
                core.close()
                with self._lock:
                    base, last, self._traffic = self._base, self._traffic, Traffic()
                    self._base = Traffic(0, 0, base.up_total + last.up_total, base.down_total + last.down_total)
            self._keep_port()
        pauses = self.timing.restart
        if self._wait_restart(pauses[min(self._crashes, len(pauses)) - 1]):
            return
        epoch, live = self._epoch, self._live
        if self._crashes % 3 == 0 and len(live) > 1 and not _route(self._options):
            live = self._harmless(live)
        with self._op:
            if self._stop.is_set() or self._walled:
                return
            self._keep_port()               # Windows can refuse it while connections of the old core are closing.
            try:
                # On macOS a port that a core of the administrator has left is his for half a minute, and the next core of the
                # card is his as well. Waiting here would leave the whole computer without internet for that time.
                if self._barrier is None and self._device is None:
                    raise UnblockError('port_unavailable')
                self._launch(self._pool, live if epoch == self._epoch else self._live, self._options)
            except UnblockError as exc:
                self._enter('restarting', exc.code)
                self._event('restart_failed', code=exc.code)
                self._first.set()
                return
            self._restarts += 1
            self._event('core_restarted')
        self._sweep()

    def _harmless(self, nodes):
        """The core keeps crashing, maybe because of one node. Test them apart from the session."""
        with suppress(UnblockError):
            rows = check(self.data, nodes, url=self._url, timeout=self.timing.timeout, dns=self._dns,
                         cancelled=self._stop.is_set, cores=self._cores)
            self._remember(rows)
            nodes = tuple(row.node for row in rows if row.ok) or nodes
        return nodes

    def _keep_port(self):
        """Applications know this port, so a restart never moves to another one."""
        if self._barrier is None or self._barrier._tcp.fileno() < 0:
            self._barrier = None
            with suppress(UnblockError):
                self._barrier = Barrier(self.port, ours=True)

    def _sealed_keys(self, named=None):
        """Whether tests of `named` must stay strictly one at a time for WireGuard key safety."""
        rows = list((self._named if named is None else named).values())
        wg_keys = [_wg_key(node) for node in rows if node.kind in TUNNELS]
        if getattr(self._options, 'pairs', ()) and wg_keys:
            return True
        non_empty = [key for key in wg_keys if key]
        return len(non_empty) != len(set(non_empty))

    def _test(self, core, named, found, stopped=None, *, parallel=64, hold=None, deadline=None):
        """`hold` waits before the question to a node, or raises InterruptedError when there is no need for it any more."""
        expected = expected_status(self._url)

        def work(name):
            if hold is not None:
                hold(name)
            try:
                delay = core.controller.delay(name, self._url, self._probe_timeout(deadline), expected)
                return Result(named[name], delay)
            except UnblockError as exc:
                if exc.code == 'controller_unavailable':
                    raise
                return Result(named[name], code='timeout' if exc.code == 'timeout' else 'unknown')

        measure(list(named), work, parallel=parallel, stopped=stopped or self._stop.is_set, found=found,
                serial_key=lambda name: _wg_key(named[name]))

    def _sweep(self):
        """Test every node of the core. The first answer already opens the way."""
        core, epoch, reloads = self._core, self._epoch, self._reloads
        deadline, self._dns_deadline = self._dns_deadline, None
        keep = self._current if self._state == 'on' and not self._seek else None
        rows, named = [], dict(self._named)
        if not named and self._no_way_back():
            return self._obey(core) and None
        if not named:                       # Only the local bypass, there is nothing to choose from.
            with self._op:
                if self._stop.is_set() or epoch != self._epoch or self._waiting_dns():
                    return
                core.controller.select(OPEN, self._members()[0])
                if self._waiting_dns():
                    return
                self._enter('on')
                self._next = float('inf')
                if reloads == self._reloads:
                    self._first.set()
            return

        sealed = self._sealed_keys(named)
        early_stop = threading.Event()
        if sealed:
            def _order_key(item):
                name, node = item
                health = self._health.get(node.key)
                if node.key == self._chosen:
                    return 0
                if name == self._current and not self._seek and (health is None or health.ok):
                    return 0
                if health is not None and health.ok and not (self._seek and name == self._current):
                    return 1
                if health is None:
                    return 2
                return 3

            named = dict(sorted(named.items(), key=_order_key))

        def found(row):
            rows.append(row)
            self._remember([row])
            if row.ok and sealed:
                early_stop.set()
            if row.ok and (self._state != 'on' or self._seek):
                self._choose(rows, epoch)

        self._test(core, named, found, lambda: self._stop.is_set() or epoch != self._epoch or early_stop.is_set(),
                   parallel=1 if sealed else 64, deadline=deadline)
        self._choose(rows, epoch, complete=True, keep=keep)
        if self._stop.is_set() or epoch != self._epoch or self._waiting_dns():
            self._sweep_now = True
            return
        self._seek = False
        if self._state != 'on' and len(self._pool) > len(self._live) and not _route(self._options):
            self._refill()
            if getattr(self._options, 'two_paths', False) and self._sweep_now and self._scans == 1:
                # Let the first replacement answer before start() reports that the entire list is dead.
                self._kick.set()
                return
        with self._op:
            if reloads == self._reloads:
                self._first.set()

    def _choose(self, rows, epoch, *, complete=False, keep=None):
        """Point the traffic at the chosen node, the automatic group or the best node."""
        with self._op:
            if self._stop.is_set() or self._core is None or epoch != self._epoch or self._waiting_dns():
                return                      # A reload may have finished while this thread waited here.
            members = self._members()
            answered = {row.node.name: row for row in rank(rows) if row.node.name in members}
            working = {name: row for name, row in answered.items() if self.permitted(row.node, self._options)}
            chosen = next((node for node in self._live if node.key == self._chosen), None)
            game_mode = getattr(self._options, 'game_mode', False)
            locked = (next((node for node in self._live if node.key == self._game_locked), None)
                      if game_mode and self._game_locked else None)
            if locked and locked.name not in working:
                if not complete and len(rows) < len(self._named):
                    return
                return self._lost('no_working_node')
            if chosen and chosen.name not in working:
                if not complete and len(rows) < len(self._named):
                    return                  # Its own answer may still come.
                if getattr(self._options, 'strategy', 'auto') == 'manual':
                    return self._lost()
                self._chosen = chosen = None
            if not working:
                # A chain can report a working entry before its exit.
                return self._lost('exit_unproven' if answered else 'no_working_node') if (
                    complete or len(rows) >= len(self._named)) else None
            if (getattr(self._loaded, 'site_paths', ()) or getattr(self._loaded, 'country_exits', ())
                    or getattr(self._loaded, 'pin_exits', ())) and (
                    not complete and len(rows) < len(self._named)):
                return                          # A named site may already have won on the other path.
            if self._new_names():
                return                          # The look that follows comes here again.
            target = chosen.name if chosen else locked.name if locked else next(iter(working))
            # The core changes the server by itself inside the automatic group, so everybody there has to be allowed.
            if not chosen and not locked and getattr(self._options, 'two_paths', False):
                # url-test may change its decision after a later answer. Keep the first one while it still works.
                target = self._current if self._current in working else next(
                    row.node.name for row in rows if row.ok and row.node.name in working)
            elif not chosen and not locked and (suits := self._suits(working)):
                target = suits                  # It fits what the person does, see `runtime_faster`.
            elif (not chosen and not locked and self._ordered() and keep == self._current and keep in working
                    and not self._may_auto(keep)):
                # Adding spares must not undo a failover. _look_home checks preferred servers separately.
                target = self._current
            elif not chosen and not locked and AUTO in self._groups and all(
                    self.permitted(node, self._options) for node in self._named.values()):
                self._core.controller.release(AUTO)
                inner = self._core.controller.current(AUTO)
                # Keep a checked server when the core's raw-delay group picked an unchecked one within 300 ms.
                raw_better = (getattr(self._options, 'strategy', 'auto') == 'auto' and inner in working
                              and proven(working[target].node) and not proven(working[inner].node)
                              and (working[target].delay or 0) <= (working[inner].delay or 0) + UNVERIFIED_PENALTY_MS)
                if not raw_better and (inner is None or inner in working):
                    if self._may_auto(inner or target):
                        target = AUTO
                    elif self._ordered() and inner in working:
                        target = inner
            self._route_to(target, broken=self._named.keys() - working.keys(), working=working)
            if self._waiting_dns():
                return
            self._failed, self._scans, self._mute, self._seek = 0, 0, 0, False
            self._next = time.monotonic() + self.timing.probe
            self._warm_at = max(self._warm_at, time.monotonic() + self.timing.spare)    # They were all asked just now.
            self._country_probe_at = max(self._country_probe_at, time.monotonic() + self.timing.spare)
            if self._state != 'on':
                self._enter('on')
                self._event('node_found', self._node(self._current))
                if getattr(self._loaded, 'paused', False):
                    self._kick.set()            # Everybody goes directly still, and the next step ends that.
            self._first.set()

    def _restore_paths(self, core, config, options):
        """A new document resets each selector. Close connections that no longer have an allowed route."""
        if not self._split:
            return
        groups = {row['name']: row['proxies'] for row in config['proxy-groups']}
        kept = {}
        for group, name in self._split.items():
            if (groups.get(group) == [OPEN, name] and self._still(name, options)
                    and options.site_paths == self._loaded.site_paths):
                core.controller.select(group, name)
                kept[group] = name
            else:
                core.controller.close_connections(group)
        self._split = kept

    def _route_exits(self, *, closed=False):
        """These groups bypass Open, so its refusal alone cannot close them."""
        if not (getattr(self._loaded, 'country_exits', ()) or getattr(self._loaded, 'pin_exits', ())):
            return
        controller, selected = self._core.controller, {}
        if not closed and not self._chosen:
            for group, info in self._groups.items():
                if group.startswith('From-') and self.rule is not None and not self.rule.past():
                    continue
                if group.startswith(('From-', 'Pin-')) and (node := self._node(info.members[-1])):
                    # Adoption carries the verified selection, but no measurement history.
                    row = self._health.get(node.key)
                    alive = row.ok if row else self._adopted and self._site_exits.get(group) == node.key
                    if alive and self.permitted(node, self._loaded):
                        selected[group] = node.key
        for group in self._site_exits.keys() - selected.keys():
            controller.select(group, REJECT)
            controller.close_connections(group)
        for group in selected.keys() - self._site_exits.keys():
            controller.select(group, self._groups[group].members[-1])
        self._site_exits = selected

    def _route_sites(self, working=()):
        """A pin, a failed check or a stronger wish puts every site back under the main selector."""
        selected = {}
        if len(working) == 2 and not self._chosen and getattr(self._loaded, 'site_paths', ()):
            for group, info in self._groups.items():
                if group.startswith('Site-') and len(info.members) == 2 and info.members[0] == OPEN:
                    name = info.members[1]
                    if name in working and group.rstrip('+') == 'Site-' + working[name].node.key[:16]:
                        selected[group] = name
        controller = self._core.controller
        for group in self._split.keys() - selected.keys():
            controller.select(group, OPEN)
            controller.close_connections(group)
        for group, name in selected.items():
            controller.select(group, name)
        self._split = selected

    def _route_to(self, target, broken=(), working=()):
        """Switch the main group and close what still uses the previous node."""
        controller = self._core.controller
        controller.select(OPEN, target)
        self._route_sites(working)
        self._route_exits()
        self._end_spare(self._core)
        self._target = target
        before, after = self._current, controller.current(OPEN)
        if target == AUTO and after is not None and not self._may_auto(after):
            controller.select(OPEN, after)
            self._target = target = after
        with self._lock:
            self._current = after
            if getattr(self._options, 'game_mode', False) and after is not None:
                current_node = self._named.get(after)
                if current_node is not None:
                    self._game_locked = current_node.key
            if after is not None:
                self._last_good = after
        if after is not None and before != after:
            if getattr(self._options, 'dns_guard', False):
                self._leave(self._core, after, False)
                controller.flush_dns()
            elif before is None and self._leaving:        # A reload has given them their time already.
                going = {ident for _, _, rows in self._leaving for ident in rows}
                controller.close_rows([row for row in controller.others(OPEN, after) if row not in going])
            else:
                self._leave(self._core, after, before is not None and before not in broken and not self._failed)
            if before is not None:
                self._event('switched', self._node(after))
        elif after is None and broken:
            controller.close_connections(OPEN, only=frozenset(broken))

    def _fail_open(self, options=None):
        options = self._options if options is None else options
        return not self.closes and bool(getattr(options, 'gateway', False) and getattr(options, 'fail_open', False))

    def _lost(self, code='no_working_node'):
        """No node answers, or none of those may be used. With the kill switch the core refuses instead of trying."""
        self._route_exits(closed=True)
        guarded = getattr(self._options, 'dns_guard', False)
        if guarded or self.closes or getattr(self._options, 'two_paths', False) or getattr(self._options, 'game_mode', False):
            self._core.controller.select(OPEN, REJECT)
            self._route_sites()
            self._core.controller.close_connections(OPEN)
            if guarded:
                self._core.controller.flush_dns()
        elif self._fail_open():
            self._core.controller.select(OPEN, 'DIRECT')
            self._core.controller.close_connections(OPEN, keep='DIRECT')
        else:
            self._core.controller.close_connections(OPEN)
        pauses = self.timing.rescan
        self._next = time.monotonic() + pauses[min(self._scans, len(pauses) - 1)]
        self._scans += 1
        if self._state != 'no_node' and code == 'no_working_node':
            self._event('no_node')
        with self._lock:
            self._current = None
        self._enter('no_node', code)
        self._begin_spare(self._core)

    def _refill(self):
        """Every kept node died. Look for working ones in the rest of the long list."""
        if self._game_locked or self._manual():
            return
        epoch, core, live = self._epoch, self._core, {node.key for node in self._live}
        # Fixed exits stay in every batch. Only the rotating part determines where to resume.
        fixed = _country_exit_keys(self._options) | _pin_exit_keys(self._options)
        pool = tuple(node for node in self._pool if node.key not in fixed) if fixed else self._pool
        keep = tuple(node for node in self._pool if node.key in fixed and node.key not in self._refused) if fixed else ()
        last = max((index for index, node in enumerate(pool) if node.key in live), default=-1)
        rest = [node for node in (*pool[last + 1:], *pool[:last + 1])
                if node.key not in live and node.key not in self._refused]
        if not rest:
            return
        if self._captured():
            # The tests of a second core would enter the adapter of this one, so the next part moves in here.
            working, chosen = (), tuple(rest[:LIVE_MAX - len(keep)])
            again = last + 1 < len(pool)      # After a full round the usual pause applies.
        else:
            goal = 2 if getattr(self._options, 'two_paths', False) else WANT
            working = rank(check(
                self.data, rest, url=self._url, timeout=self.timing.timeout, want=goal, dns=self._dns,
                cancelled=lambda: self._stop.is_set() or epoch != self._epoch or self._signal or not core.alive(),
                cores=self._cores))
            chosen, again = tuple(row.node for row in working), True
            self._event('refilled', count=len(working))
        if getattr(self._options, 'two_paths', False):
            chosen = chosen[:2]
        elif chosen:
            chosen += keep
        with self._op:
            if chosen and epoch == self._epoch and core is self._core and not self._stop.is_set():
                self._apply(self._pool, chosen, self._options)
                self._remember(working)
                self._sweep_now = again

    def measured(self, delay):
        """A brief spike or two answers separated by sleep say nothing about a persistent problem."""
        now, previous = time.monotonic(), self._slow
        since = previous[0] if previous and now - previous[1] <= 60 else now
        self._slow = (since, now) if type(delay) is int and delay >= 1000 else None

    def weak_line(self):
        slow = self._slow
        return bool(slow and slow[1] - slow[0] >= 120 and time.monotonic() - slow[1] <= 60)

    def _passed(self, core, delay):
        self.measured(delay)
        after = core.controller.current(OPEN)
        self._failed = self._mute = 0
        self._next = time.monotonic() + self.timing.probe
        node = self._node(after)
        if self._target == AUTO and node and not self._may_auto(after):
            core.controller.select(OPEN, after)
            self._target = after
        with self._lock:
            before, self._current = self._current, after
            if after is not None:
                self._last_good = after
        if node:
            self._remember([Result(node, delay)])
            self._route_exits()
        if after != before and node:
            # The automatic group moved by itself between two requests.
            if getattr(self._options, 'dns_guard', False):
                self._leave(core, after, False)
                core.controller.flush_dns()
            self._event('switched', node)
            if before and core.controller.proxy(before).get('alive') is False:
                if dead := self._node(before):
                    self._remember([Result(dead, code='timeout')])      # Its last good result is out of date.
                core.controller.close_connections(OPEN, only=frozenset({before}))
