"""The server that suits what the person does, and a faster one when a download stays slow.

`prefer` is told by `service.quality.purpose` which servers fit, the best first. One of them carries the traffic while it works,
and when it dies the next one of them is asked first.

`_watch_download` looks only at the traffic that passes anyway. When it has been slow for long, a thread of its own
loads a little through the server in use and through the best spare ones, one after the other and beside the connection.
What is slow for everybody is the line of the person or the site, and then nobody hears of it. Else the page shows one
line. Nothing changes by itself here.
"""
from __future__ import annotations

import threading
import time

from ..nodes.model import UnblockError


BUSY, SLOW = 32_000, 250_000        # Bytes in a second: less is no download, and more (2 Mbit/s) is not slow.
LONG = 20                           # So many slow seconds in a row are a slow download.
SPARES = 3                          # So many spare servers are compared with the one in use,
SAMPLE, PATIENCE = 512_000, 3.0     # with so many bytes and seconds each.
ENOUGH, TIMES = 2500, 2.0           # kbit/s that the other one has to reach, and how many times quicker it has to be.
PAUSE, LONGEST = 1800.0, 12 * 3600.0    # Seconds until the next comparison. The pause doubles while nothing better is found.
AFTER_TALK = 60.0                   # Seconds until the next look when somebody talked or played.
KEEP = 900.0                        # Seconds for which an offer is worth a press.
UNHURRIED = 86400.0                 # Seconds for what is open on a server that works: a download that is half done.


class Faster:
    """The part of `runtime.Session` that knows which servers suit and which one is quicker."""

    def _forget_speed(self):
        self._places = {}                       # id of a server -> its place among those that suit, from 1
        self._crawl = [0, 0]                     # Slow seconds in a row, and their bytes.
        self._comparing, self._compare_at, self._pause = False, 0.0, PAUSE
        self._offer, self._offered = None, set()    # Each server hears only once that there is a faster one.
        self._unhurried = None                  # See `runtime._leave`. Only during a change to a better server.

    # -- who suits

    def prefer(self, places):
        """Servers that suit, {id: place}. The best one takes over now, and with `{}` the choice is automatic again."""
        with self._op:
            self._running()
            self._places = dict(places)
            best = self._suits({node.name: node for node in self._named.values()
                                if (row := self._health.get(node.key)) is None or row.ok}, keep=False)
            if (best is None or self._state != 'on' or self._chosen or self._core is None
                    or getattr(self._options, 'game_mode', False)):
                return False
            before = self._current
            if best != self._target:            # Also from the group in which the core changes the server by itself.
                self._unhurried = UNHURRIED     # The old server works, so nothing that is open has to be cut.
                try:
                    self._route_to(best)
                finally:
                    self._unhurried = None
            return self._current != before

    def _suits(self, names, keep=True):
        """The name of the server that suits best among `names`, or None. With `keep` the one in use stays while it suits."""
        members, found = {*self._members()}, {}
        for name in names:
            node = self._node(name)
            if node is not None and name in members and (place := self._places.get(node.key[:16])) and self.permitted(
                    node, self._options):
                found[name] = place
        if keep and self._current in found:
            return self._current
        return min(found, key=found.get, default=None)

    def _fits(self, node):
        return node is not None and node.key[:16] in self._places

    def _place(self, node):
        """For the order of the spare servers: those that suit come first."""
        return self._places.get(node.key[:16], len(self._places) + 1) if self._places else 0

    # -- a slow download

    def _may_compare(self):
        """Never with a server that the person has fixed, where several have to work together, and where every megabyte costs."""
        options = self._options
        return (self._state == 'on' and not self._chosen and not self._manual() and self._metered is not True
                and not any(getattr(options, name, None) for name in ('game_mode', 'two_paths', 'chain', 'pairs', 'proving'))
                and not self._sealed_keys())

    def _watch_download(self, core, down):
        """Once a second, with the bytes of this second."""
        if not BUSY <= down < SLOW or self._comparing or time.monotonic() < self._compare_at:
            self._crawl = [0, 0]
            return
        self._crawl = [self._crawl[0] + 1, self._crawl[1] + down]
        seconds, total = self._crawl
        if seconds < LONG:
            return
        self._crawl = [0, 0]
        node = self._node(self._current)
        if node is not None and node.key not in self._offered and core is self._core and self._may_compare():
            self._comparing = True
            threading.Thread(target=self._compare, args=(core, node, total * 8 // seconds // 1000), name='unblock-faster',
                             daemon=True).start()

    def _compare(self, core, node, kbps):
        try:
            # The bytes may belong to what goes past the server, and a talk is not to be disturbed.
            loads, talks = self._passing(core, node)
            if talks or not loads:
                self._compare_at = time.monotonic() + AFTER_TALK
                return
            self._compare_at, self._pause = time.monotonic() + self._pause, min(2 * self._pause, LONGEST)
            # Who has said what the VPN is for gets no offer of a server that does not suit that.
            spares = [other for other in self._others(node.name).values() if other.key != node.key and self.permitted(
                other, self._options) and (not self._places or self._fits(other))][:SPARES]
            found = self._samples([node, *spares]) if spares else None
            if not found or self._current != node.name or not self._may_compare():
                return
            # While the download goes on the server in use shows only what is left of it, so the better number counts. Who
            # has much left is not what slows the download down: that is the site, and another server would change nothing.
            here = max(kbps, found.pop(node.key, 0))
            if here >= TIMES * kbps:
                return
            best = max((other for other in spares if found.get(other.key)), key=lambda other: found[other.key], default=None)
            if best is None or found[best.key] < max(ENOUGH, TIMES * here) or self._passing(core, node)[1]:
                return
            with self._lock:
                self._offered.add(node.key)
                self._offer = dict(id=best.key[:16], name=best.name, current_kbps=here, spare_kbps=found[best.key],
                                   instead=node.key, until=time.monotonic() + KEEP)
        except UnblockError:
            pass                                # The connection was changed, and the next slow download is another chance.
        finally:
            self._comparing = False

    def _passing(self, core, node):
        """(whether a download passes this server, whether somebody talks or plays), seen for one second."""
        before = core.controller.flows()
        if self._stop.wait(1):
            return False, True
        after = core.controller.flows()
        loads, talks = 0, False
        for ident, (kind, chain, up, down) in after.items():
            _, _, old_up, old_down = before.get(ident, (kind, chain, 0, 0))
            if node.name in chain:
                loads += down - old_down
            talks = talks or kind == 'udp' and ident in before and up - old_up > 2000 and down - old_down > 2000
        return loads >= BUSY / 2, talks

    def _samples(self, nodes):
        """{key: kbit/s} of a short download through each of them, one after the other, or None."""
        from ..service.quality.purpose import measure_video, proxy_url

        def ask(rows):
            found = {}
            for way, port, user, password in rows:
                if self._stop.is_set():
                    break
                found[way[0].key] = measure_video(proxy_url(port, user, password), limit_bytes=SAMPLE, timeout=PATIENCE)
            return found
        return self.beside([(node,) for node in nodes], ask)

    # -- the offer

    def faster_offer(self):
        """dict(id, name, current_kbps, spare_kbps) while it is worth something, or None."""
        with self._lock:
            offer, node = self._offer, self._node(self._current)
            if offer is None or node is None or node.key != offer['instead'] or time.monotonic() > offer['until'] or (
                    not self._may_compare()):
                return None
            return {name: offer[name] for name in ('id', 'name', 'current_kbps', 'spare_kbps')}

    def dismiss_faster(self):
        with self._lock:
            self._offer = None

    def take_faster(self, ident):
        """The offered one takes over and stays, as one that suits. What is open ends on the old one."""
        with self._op:
            if (self.faster_offer() or {}).get('id') != ident:
                return False
            self.dismiss_faster()
            before = self._places
            moved = self.prefer({ident: 1, **{other: place + 1 for other, place in before.items() if other != ident}})
            if not moved:
                self._places = before
            return moved
