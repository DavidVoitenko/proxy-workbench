"""Another server takes over before a person notices that the one in use has gone.

Three signs come from the core itself: a connection that cannot be opened, bytes that leave while nothing comes back, and
the usual request that gets no answer. The server in doubt is asked at once, and when it hesitates the others are asked
beside it, the best spare one first. That one is asked once a minute while somebody uses the connection, so it is known
to live. It never carries anything before it takes over.

Nothing is opened for that: until the change the traffic goes to the server in use or nowhere, and only a server that the
rule of `service_promise` permits can take over.
"""
from __future__ import annotations

import threading
import time

from .controller import UNVERIFIED_PENALTY_MS, Result, expected_status, reason
from ..nodes.model import UnblockError
from ..nodes.profile import AUTO, OPEN, SPARE, proven


FIRST = 3                           # Spare servers that are asked before all the others.
UNUSED = 600.0                      # Seconds without a byte after which nobody needs a spare server.
HINT = 10.0                         # Between two questions because of a first sign, which is often none.
RECENT = 60.0                       # A second change within this time says more about the line here than about the servers.

# Passive slow-download watcher ('There is a faster server'). Never interrupts active downloads.
FASTER_ACTIVE_BPS = 32_000          # ~256 kbps: ongoing download, ignores idle browsing.
FASTER_SLOW_BPS = 250_000           # ~2 Mbps: slow download threshold.
FASTER_HOLD = 20                    # Consecutive slow seconds before checking spares.
FASTER_COOLDOWN = 600.0             # Minimum seconds between two passive checks.
FASTER_SPARES = 3                   # Number of spare servers compared.
FASTER_SAMPLE_BYTES = 512_000       # Hard traffic cap per spare (512 KB).
FASTER_SAMPLE_WAIT = 3.0            # Max seconds per spare measurement.
FASTER_MIN_KBPS = 2500              # Spare must reach at least 2.5 Mbps.
FASTER_RATIO = 2.0                  # Spare must be at least 2x current download speed.
FASTER_MIN_GAIN_KBPS = 1000         # Spare must beat current by >= 1 Mbps (no offer on slow own internet).


class Question:
    """One control request on the way the traffic takes. Whoever waits for its answer can do something else meanwhile."""

    def __init__(self, core, url, timeout, told):
        self.began, self.over = time.monotonic(), threading.Event()
        self.delay = self.error = None
        threading.Thread(target=self._ask, args=(core, url, timeout, told), name='unblock-question', daemon=True).start()

    def _ask(self, core, url, timeout, told):
        try:
            self.delay = core.controller.delay(OPEN, url, timeout, expected_status(url))
        except UnblockError as exc:
            self.error = exc
        except Exception:                   # Whatever it was, somebody waits for the end.
            self.error = UnblockError('unknown')
        finally:
            self.over.set()
            told.set()

    def wait(self, limit):
        """Whether the answer or a failure is there `limit` seconds after the question."""
        return self.over.wait(max(0.0, self.began + limit - time.monotonic()))

    def answer(self):
        """Milliseconds, or None. A core that does not answer itself raises."""
        if self.error is not None and self.error.code == 'controller_unavailable':
            raise self.error
        return self.delay


class Spare:
    """The part of `runtime.Session` that notices a dead server and has another one ready."""

    def _forget_doubts(self):
        self._hurry, self._sure = False, True           # A question that cannot wait, and how good the reason for it is.
        self._heard = 0.0                               # When the last bytes came back.
        self._vain, self._vains, self._hinted = float('-inf'), 0, float('-inf')     # See `_doubt`.
        self._told = {}                                 # Node key -> when that server answered last.
        self._warming, self._warm_at = False, 0.0
        self._turned_away = float('-inf')               # When a machine has refused a connection: the network works then.
        self._changed = float('-inf')                   # The last quick change.
        self._home = None                               # (epoch, node): the first server of an order, which answers again.
        self._homing, self._home_at, self._away, self._came_home = False, 0.0, 0.0, float('-inf')     # See `_look_home`.
        self._slow_ticks, self._slow_bps_sum = 0, 0
        self._faster_checking, self._faster_at = False, 0.0
        self._faster_offer, self._faster_seen_for, self._faster_dismissed = None, set(), set()
        self._purpose_ranks = {}

    # Signs

    def _meter(self, core, closer):
        quiet, busy, last = 0, False, None
        for row in core.controller.traffic(closer):
            with self._lock:
                if core is self._core:
                    self._traffic = row
            # The totals are those of this moment. `up` and `down` describe a second that may have ended a second ago.
            up, down = (row.up, row.down) if last is None else (
                row.up_total - last.up_total, row.down_total - last.down_total)
            last = row
            # Nothing comes back all of a sudden. Either everybody has what they wanted, or they all wait for a server that
            # has fallen silent. One small question tells, and it is asked once for each silence, or again when bytes leave.
            quiet = 0 if down else quiet + 1 if up or quiet or busy else 0
            busy = bool(down)
            if down:
                self._heard, self._vains = time.monotonic(), 0
            if quiet == self.timing.hush or quiet > self.timing.hush and up:
                self._doubt(core)
            elif quiet == 1 and up:             # Somebody has asked for something in this second.
                self._doubt(core, sure=False)
            self._watch_download(core, down)

    def _faster_allowed(self, core=None):
        """Whether passive faster-server checking/offering is allowed right now."""
        if core is not None and core is not self._core:
            return False
        if self._state != 'on':
            return False
        if getattr(self._options, 'game_mode', False):
            return False
        if self._manual() or self._chosen:
            return False
        if self._metered is True:
            return False
        if getattr(self._options, 'chain', ()) or getattr(self._options, 'pairs', ()):
            return False
        if getattr(self._options, 'proving', '') or self._sealed_keys():
            return False
        return True

    def _udp_busy(self, core):
        """True if bidirectional UDP traffic is active (call or game)."""
        controller = getattr(core, 'controller', None)
        if controller is None or not hasattr(controller, 'datagrams'):
            return False
        try:
            before = controller.datagrams()
            if not before:
                return False
            time.sleep(1.0)
            after = controller.datagrams()
        except Exception:
            return False
        return any(up - before[ident][0] > 2000 and down - before[ident][1] > 2000
                   for ident, (up, down) in after.items() if ident in before)

    def _watch_download(self, core, down):
        """Watch only downloads already running; never start traffic unless slow for long."""
        if not self._faster_allowed(core):
            with self._lock:
                self._slow_ticks, self._slow_bps_sum = 0, 0
            return
        spawn = None
        with self._lock:
            node = self._node(self._current)
            if node is None:
                self._slow_ticks, self._slow_bps_sum = 0, 0
                return
            # Key by node.key (not self._epoch) because beside() increments _epoch on every guest load.
            marker = node.key
            if (self._faster_checking or time.monotonic() < self._faster_at
                    or marker in self._faster_seen_for or marker in self._faster_dismissed):
                self._slow_ticks, self._slow_bps_sum = 0, 0
                return
            if FASTER_ACTIVE_BPS <= down < FASTER_SLOW_BPS:
                self._slow_ticks += 1
                self._slow_bps_sum += down
                if self._slow_ticks >= FASTER_HOLD:
                    avg_kbps = int((self._slow_bps_sum / self._slow_ticks) * 8 / 1000)
                    self._slow_ticks, self._slow_bps_sum = 0, 0
                    self._faster_checking = True
                    self._faster_at = time.monotonic() + FASTER_COOLDOWN
                    self._faster_seen_for.add(marker)
                    spawn = (core, getattr(self, '_reloads', 0), node, avg_kbps)
            else:
                self._slow_ticks, self._slow_bps_sum = 0, 0
        if spawn is not None:
            threading.Thread(
                target=self._check_faster_spares,
                args=spawn,
                name='unblock-faster',
                daemon=True,
            ).start()

    def _measure_faster_spares(self, spares):
        """Measure spare servers through session.beside without interrupting the active download."""
        from concurrent.futures import ThreadPoolExecutor
        from ..service import purpose as service_purpose
        if not hasattr(self, 'beside'):
            return {}

        def ask(rows):
            if not rows:
                return {}

            def probe_one(item):
                way, port, user, password = item
                node = way[0]
                url = service_purpose._proxy_url(port, user, password)
                rate = service_purpose.measure_video(
                    url,
                    limit_bytes=FASTER_SAMPLE_BYTES,
                    timeout=FASTER_SAMPLE_WAIT,
                )
                return node.key, rate

            with ThreadPoolExecutor(max_workers=len(rows)) as pool:
                return dict(pool.map(probe_one, rows))

        res = self.beside([(node,) for node in spares], ask)
        return res if isinstance(res, dict) else {}

    def _check_faster_spares(self, core, reloads, current, current_kbps):
        """Compare 2-3 spare servers with a short capped download and store one offer."""
        try:
            if not self._faster_allowed(core) or reloads != getattr(self, '_reloads', 0):
                return
            if self._udp_busy(core):
                # Do not burn the one-time offer while a call/game is active; retry after a short pause.
                with self._lock:
                    self._faster_seen_for.discard(current.key)
                    self._faster_at = min(self._faster_at, time.monotonic() + 60.0)
                return
            others = [node for node in self._others(current.name).values() if self.permitted(node, self._options)]
            spares = others[:FASTER_SPARES]
            if not spares:
                return
            measured = self._measure_faster_spares(spares)
            # Check core and _reloads (NOT _epoch, which self.beside() bumps twice per measurement!).
            if (not self._faster_allowed(core) or reloads != getattr(self, '_reloads', 0)
                    or self._current != current.name):
                return
            if self._udp_busy(core):
                with self._lock:
                    self._faster_seen_for.discard(current.key)
                    self._faster_at = min(self._faster_at, time.monotonic() + 60.0)
                return
            best = None
            for node in spares:
                raw_kbps = int(measured.get(node.key) or 0)
                if raw_kbps <= 0:
                    continue
                eff_kbps = (raw_kbps * 85) // 100 if not proven(node) else raw_kbps
                if (eff_kbps >= FASTER_MIN_KBPS
                        and eff_kbps >= current_kbps * FASTER_RATIO
                        and eff_kbps - current_kbps >= FASTER_MIN_GAIN_KBPS):
                    if best is None or eff_kbps > best[0]:
                        best = (eff_kbps, raw_kbps, node)
            if best is not None:
                _, raw_kbps, node = best
                with self._lock:
                    self._faster_offer = dict(
                        id=node.key[:16],
                        key=node.key,
                        name=node.name,
                        current_kbps=current_kbps,
                        spare_kbps=raw_kbps,
                        for_id=current.key[:16],
                        at=time.time(),
                    )
        except Exception:
            pass
        finally:
            with self._lock:
                self._faster_checking = False

    def faster_offer(self):
        """Current faster-server suggestion dict (without internal key), or None."""
        with self._lock:
            offer = self._faster_offer
            if offer is None:
                return None
            node = self._node(self._current)
            if node is None or node.key[:16] != offer.get('for_id') or not self._faster_allowed():
                return None
            if node.key in self._faster_dismissed:
                return None
            return dict(
                id=offer['id'],
                name=offer['name'],
                current_kbps=offer['current_kbps'],
                spare_kbps=offer['spare_kbps'],
                for_id=offer['for_id'],
                at=offer['at'],
            )

    def dismiss_faster(self):
        """Hide the faster-server suggestion for the current server."""
        with self._lock:
            node = self._node(self._current)
            if node is not None:
                self._faster_dismissed.add(node.key)
            self._faster_offer = None

    def clear_faster(self):
        with self._lock:
            self._faster_offer = None

    def _overhear(self, core, closer):
        """Connections that cannot be opened. The text names sites, so only its beginning and its end are looked at."""
        previous = float('-inf')
        for text in core.controller.warnings(closer):
            # `SPARE` is the way of some devices of a home gateway, to the servers as well unless they go directly now.
            if not (text.startswith(f'[TCP] dial {OPEN} ') or text.startswith(f'[TCP] dial {SPARE} ') and not self._spared):
                continue
            now = time.monotonic()
            repeated, previous = now - previous < 5, now
            if reason(text.rpartition(' error: ')[2]) == 'refused':
                self._turned_away = now
            # While others get their bytes it is most likely the site. The core repeats such a connection for five seconds,
            # so whoever takes over in that time opens it, and the program does not notice anything.
            self._doubt(core, sure=now - self._heard > 1 and (
                repeated or text.endswith(('timeout', 'deadline exceeded'))))

    def _doubt(self, core, sure=True):
        """Ask at once instead of at the next usual time. A dead site looks like a dead server, so the questions become rare
        while the server answers them. A first sign is a reason to ask only now and then, and it never delays a better one.
        """
        now = time.monotonic()
        ready = now - self._vain > min(4 * 2 ** min(max(self._vains - 1, 0), 7), 300) if sure else (
            now - max(self._vain, self._hinted) > HINT)
        if core is self._core and self._state == 'on' and not self._hurry and ready:
            self._sure, self._hurry = sure, True
            self._ear.set()
            self._kick.set()

    # Who could take over

    def _others(self, name):
        """{name: node} of the exits beside this one, the best first: who may take over, who has answered, who stands on
        another machine, who is quick. Where strangers only help out, the servers of the person come before them.
        """
        here, options, exits, helped = self._node(name), self._options, self._groups[OPEN].members, self._ordered()
        ranks = getattr(self, '_purpose_ranks', None) or {}

        def purpose_slot(node):
            if not ranks:
                return 0
            val = ranks.get(node.key[:16], 0)
            return val if val > 0 else len(ranks) + 1

        def order(item):
            row, node = self._health.get(item[1].key), item[1]
            return (not self.permitted(node, options), 1 if row is None or row.code == 'not_checked' else 0 if row.ok else 2,
                    purpose_slot(node),
                    helped and node.source != 'personal', here is not None and node.server == here.server,
                    (row and row.delay or 0) + (0 if proven(node) else UNVERIFIED_PENALTY_MS))
        return dict(sorted(((key, node) for key, node in self._named.items() if key != name and key in exits), key=order))

    def _manual(self):
        """Whether the person wants this one server and no other."""
        return getattr(self._options, 'strategy', 'auto') == 'manual' and any(
            node.key == self._chosen for node in self._live)

    def _ordered(self):
        """Whether the first servers of the list carry the traffic whenever they work: "the first working one, in order", and
        the servers of the person before the strangers who only help out.
        """
        return getattr(self._options, 'strategy', 'auto') == 'fallback'

    @staticmethod
    def prefers(node):
        """Whether this server gets the traffic back from another one that works as well. The owner of the session knows."""
        return True

    def _may_auto(self, name):
        """Whether the core's ordered group may carry traffic from `name` without jumping back to an unpreferred server."""
        if getattr(self._options, 'game_mode', False):
            return False
        if not self._ordered():
            return True
        if AUTO not in self._groups:
            return False
        order = self._groups[AUTO].members
        if name not in order:
            return False
        return all((node := self._node(other)) is not None and self.prefers(node)
                   for other in order[:order.index(name)])

    def _look_home(self, core):
        """Back to the order after a quick change, or after a new document. `OPEN` names one server then and not the group,
        so the core cannot go back by itself, and a stranger would keep what he was given for a moment.

        The first one has to give a new answer before. One that is left again soon after its return waits longer each time.
        """
        now = time.monotonic()
        if getattr(self._options, 'game_mode', False):
            return
        if self._homing or now < self._home_at or not self._ordered() or AUTO not in self._groups or (
                any(node.key == self._chosen for node in self._live) or self._sealed_keys()):
            return
        if core.controller.proxy(OPEN).get('now') == AUTO:
            self._home_at = now + self.timing.spare
            return
        order, current, epoch = self._groups[AUTO].members, self._current, self._epoch
        if current not in order:
            self._home_at = now + self.timing.spare
            return
        ahead = order[:order.index(current)]
        wanted = [(name, node) for name in ahead
                  if (node := self._node(name)) is not None and self.prefers(node) and self.permitted(node, self._options)]
        if not wanted:
            self._home_at = now + self.timing.spare
            if self._may_auto(current):
                core.controller.release(AUTO)
                if core.controller.current(AUTO) == current and (node := self._node(current)) is not None:
                    self._return_home(epoch, node)
            return

        def ask():
            try:
                for name, node in wanted:
                    if self._current != current:
                        return
                    answer = self._ask_one(core, name, node, epoch)
                    if answer is True:
                        self._home = epoch, node
                        self._kick.set()
                        return
                    if answer is None:
                        return
                if epoch == self._epoch and self._current == current and self._may_auto(current):
                    core.controller.release(AUTO)
                    if core.controller.current(AUTO) == current and (node := self._node(current)) is not None:
                        self._home = epoch, node
                        self._kick.set()
            except UnblockError:                # The core has gone meanwhile.
                pass
            finally:
                self._homing = False
        self._homing = True
        self._home_at = now + self.timing.spare
        threading.Thread(target=ask, name='unblock-home', daemon=True).start()

    def _return_home(self, epoch, node):
        """The order counts again. Open connections have some seconds to end, because the server that is left works."""
        with self._op:
            if self._stop.is_set() or epoch != self._epoch or self._state != 'on' or not self.permitted(node, self._options):
                return
            # The person may have pinned a server or removed a favourite during the probe.
            if self._chosen or node.name != self._current and not self.prefers(node):
                return
            if AUTO in self._groups:
                order = self._groups[AUTO].members
                if self._current in order and node.name in order and order.index(node.name) > order.index(self._current):
                    return
            # Inside the group the core changes by itself, so everybody there has to be allowed.
            whole = all(self.permitted(other, self._options) for other in self._named.values())
            moved = node.name != self._current
            if whole and self._may_auto(node.name):
                self._core.controller.release(AUTO)
                target = AUTO if self._core.controller.current(AUTO) == node.name else node.name
            else:
                target = node.name
            self._route_to(target)
            if moved:
                self._came_home = time.monotonic()

    def _ask_one(self, core, name, node, epoch):
        """Whether this server answers now. An answer about other servers than those of now is none."""
        code = delay = None
        try:
            delay = core.controller.delay(name, self._url, self.timing.timeout, expected_status(self._url))
        except UnblockError as exc:
            code = 'timeout' if exc.code == 'timeout' else 'unknown'
        if epoch != self._epoch or self._stop.is_set() or not core.alive():
            return None
        self._remember([Result(node, delay, code)])
        return code is None

    def _keep_warm(self, core):
        """Ask the best spare server now and then, beside everything else. It costs a few kilobytes, and nothing while nobody
        uses the connection. Servers that share a WireGuard key are left alone: the question would take the answers away
        from the one in use.
        """
        now = time.monotonic()
        if getattr(self._options, 'game_mode', False):
            return
        if self._warming or now < self._warm_at or now - self._heard > UNUSED:
            return
        self._warm_at = now + self._turn_of_the_spare()
        epoch, rows = self._epoch, [(name, node) for name, node in self._others(self._current).items()
                                    if self.permitted(node, self._options)][:FIRST]
        if not rows or self._manual() or self._sealed_keys():
            return

        def ask():
            try:
                for name, node in rows:
                    if self._ask_one(core, name, node, epoch) is not False:
                        return
            finally:
                self._warming = False
        self._warming = True
        threading.Thread(target=ask, name='unblock-spare', daemon=True).start()

    def _turn_of_the_spare(self):
        return self.timing.spare * (5 if self._metered else 1)      # Slower where every megabyte is paid for.

    def _fresh(self, others):
        """The result of the best of them, when it is new enough to go there without another question."""
        since = time.monotonic() - 2 * self._turn_of_the_spare()
        node = next(iter(others.values()), None)
        row = node and self.permitted(node, self._options) and self._health.get(node.key)
        return row if row and row.ok and self._told.get(node.key, float('-inf')) > since else None

    # The change

    def _race(self, core, mine=None):
        """Programs may be waiting for a dead server. It gets a short time to answer, then the others are asked, and the
        first of them takes over. When nobody answers it is the network, and the usual probe goes on from here.

        `mine` is a question to the server in use that is still open.
        """
        sure, self._hurry, epoch, name = self._sure, False, self._epoch, self._current
        node = self._node(name)
        if node is None:
            return
        usual, sealed = self._health.get(node.key), self._sealed_keys()
        usual = (usual.delay or 0) / 1000 if usual else 0
        pinned = any(row.key == self._chosen for row in self._live)
        # Who has just been taken without a question is no loss, so he gets less.
        floor = self.timing.hesitate * (.5 if sure is None else 2 if time.monotonic() - self._changed < RECENT else 1)
        patience = min(max(3 * usual, floor), self.timing.timeout)
        others = {} if self._manual() or getattr(self._options, 'game_mode', False) else self._others(name)
        alone = others and not sealed           # Nobody else is asked beside a server whose key he has as well.
        mine = mine or Question(core, self._url, self.timing.timeout if alone else patience, self._ear)
        lead = 0 if sure is None else min(max(1.5 * usual, self.timing.hesitate / 2), patience)
        if mine.wait(lead if alone else self.timing.timeout + 5):
            if mine.answer() is not None:
                return self._calm(core, mine.delay, sure, epoch)
            if pinned and others:               # It may be starting again at this moment.
                self._stop.wait(self.timing.retry)
                mine = Question(core, self._url, patience, self._ear)
                mine.wait(patience + 5)
                if mine.answer() is not None:
                    return self._calm(core, mine.delay, sure, epoch)
            # Only who is told "no" by the machine itself knows that the network is fine. Else the spare one is asked first,
            # or every hole in the Wi-Fi would cost the connections and the address.
            if alone and mine.began - self._turned_away < 2 and (row := self._fresh(others)) is not None:
                return self._take_over([Result(node, code='timeout'), row], epoch)
        if others:
            rows, over, go = [Result(node, code='timeout')], threading.Event(), threading.Event()
            # The best ones are enough most of the time. While servers of the person are among them, no stranger is.
            best = next(iter(others.values())).source
            first, unproven = [key for key, row in others.items() if not self._ordered() or row.source == best][:FIRST], []

            def hold(name):
                if name not in first:
                    go.wait(self.timing.hesitate)
                    if over.is_set() or self._stop.is_set() or epoch != self._epoch or mine.delay is not None:
                        raise InterruptedError

            def found(row):
                rows.append(row)
                self._remember([row])
                if row.ok and not over.is_set():
                    # On a slow line everybody is slow, so the server in use has twice the time of the other one.
                    mine.wait(max(patience, 2 * (row.delay or 0) / 1000))
                    if mine.delay is None and self.permitted(row.node, self._options):
                        over.set()
                        self._take_over(rows, epoch, asked=True)
                    elif mine.delay is None:
                        unproven.append(row)
                if len(rows) > len(first):
                    go.set()

            self._test(core, others, found, lambda: (
                self._stop.is_set() or epoch != self._epoch or over.is_set() or mine.delay is not None),
                parallel=1 if sealed else 64, hold=None if sealed else hold)
            go.set()
            if over.is_set():
                return
            # The others may all have refused in no time. The one in use still has its time then.
            if mine.wait(patience) and mine.answer() is not None:
                return self._calm(core, mine.delay, sure, epoch)
            if unproven and epoch == self._epoch and not self._stop.is_set():
                # The network is fine and this server is not, but the others have yet to show that they keep a promise.
                # Nothing goes out until one has, and the owner of the session sees to that.
                self._event('node_failed', node)
                self._remember(rows[:1])
                self._failed, self._seek, self._sweep_now = 0, True, True
                return self._kick.set()
        self._note_vain(sure is not False)
        self._next = min(self._next, time.monotonic())

    def _note_vain(self, sure):
        if sure:
            self._vain, self._vains = time.monotonic(), self._vains + 1
        else:
            self._hinted = time.monotonic()

    def _calm(self, core, delay, sure, epoch):
        """The server in doubt answers. It was the site, or nobody has asked for anything."""
        self._hurry = False                     # What was noticed meanwhile is answered as well.
        if sure is not None:                    # Else it has just taken over, and nobody was in doubt.
            self._note_vain(sure)
        with self._op:
            if not self._stop.is_set() and epoch == self._epoch:
                self._passed(core, delay)

    def _take_over(self, rows, epoch, asked=False):
        """The traffic goes to the one that is left of `rows`. The first of them is the server that has failed."""
        self._remember(rows[:1])
        self._event('node_failed', rows[0].node)
        self._changed = now = time.monotonic()
        self._away = min(2 * self._away, 30 * self.timing.spare) if now - self._came_home < 10 * self.timing.spare else (
            self.timing.spare)
        self._home_at = now + self._away
        self._choose(rows, epoch, complete=True)
        self._vains, self._warm_at = 0, 0.0     # Another spare one is needed now.
        if not asked:                           # Its last answer is some seconds old, so it has to give a new one at once.
            self._sure, self._hurry = None, True
            self._kick.set()

    def _probe(self, core):
        """One control request on the way the traffic takes. A sign of trouble meanwhile does not wait for its end."""
        if self._current is None:
            return
        epoch, mine = self._epoch, Question(core, self._url, self.timing.timeout, self._ear)
        while not mine.over.is_set():
            self._ear.wait()
            self._ear.clear()
            if self._hurry and not mine.over.is_set():
                return self._race(core, mine)
        delay = mine.answer()
        with self._op:                      # A reload holds it as long as the core runs an undecided configuration.
            if self._stop.is_set() or epoch != self._epoch or self._current is None:
                return
            if delay is not None:
                return self._passed(core, delay)
            self._failed += 1
            self._next = time.monotonic() + self.timing.retry
            if self._failed == 1:           # The owner of the session can look at the network meanwhile.
                self._event('probe_failed', self._node(self._current))
            if self._failed < self.timing.failures:
                return
            self._event('node_failed', self._node(self._current))
            if dead := self._node(self._current):
                self._remember([Result(dead, code='timeout')])
            if getattr(self._options, 'game_mode', False):
                self._failed = 0
                return self._lost('no_working_node')
            self._failed, self._seek = 0, True          # The first other node that answers takes over.
        self._sweep()
