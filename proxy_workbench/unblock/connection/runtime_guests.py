"""Measure other servers beside the running connection, in its own core.

A core of its own would do while the traffic of the computer goes its usual way. With a virtual network card for the
whole computer it runs inside of that connection, and when the server in use has died and everything is closed, only
the core that holds the card gets out at all. So a candidate comes into that core as a guest: no group knows it, no
program reaches it, and a random login leads the one question of the measurement through it.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
import secrets

from . import pins
from .controller import refused
from ..nodes.model import UnblockError

REJECT, OPEN = 'REJECT', 'Open'
#: Guests at once. The administrator's process takes 256 nodes in all, see `elevated_host.MAX_NODES`.
AT_ONCE = 24


class Guests:
    """The part of `runtime.Session` that has them."""

    @property
    def whole(self):
        """Whether the running core takes the traffic of the whole computer."""
        return self._captured()

    def beside(self, ways, ask, lines=None):
        """What `ask(rows)` finds, `rows` being (way, port, login, password) of those that the core has taken. Blocks.

        The login leads connections only. Who asks by datagrams brings `lines`: for the key of a server the socket, bound to
        127.0.0.1, that the datagrams to it leave from. Any other socket goes the ordinary way, whatever login it has used.

        `ways` are tuples of nodes, entry first. The connection keeps its server meanwhile, or stays closed. Whoever
        changes it during the question ends the visit: the next document knows no guests, and a login that it does not
        know goes the ordinary way. The answer would be that of the server in use, so there is none then, but None.
        """
        ways = [tuple(way) for way in ways][:AT_ONCE]
        good = {node.key for node in pins.look([node for way in ways for node in way], **pins.scope(self._options))}
        ways = [way for way in ways if all(node.key in good for node in way)]
        with self._op:
            self._running()
            core, builder = self._core, self._builder()
        if core is None or not ways:
            return ask([])
        # A core that only reads them says which ones it does not take. The running one must not stumble over them.
        rows = [node.outbound(f'{number}-{place}') for number, way in enumerate(ways) for place, node in enumerate(way)]
        bad = {rows[index]['name'].partition('-')[0] for index in refused(
            self._cores, rows, builder.encode, cancelled=self._stop.is_set)}
        guests = [(f'guest-{secrets.token_hex(12)}' + _line(lines, way), way)
                  for number, way in enumerate(ways) if str(number) not in bad]
        with self._op:
            self._running()
            if not guests or self._core is not core:
                return ask([])                      # Another core has begun meanwhile. The question can be repeated.
            live = self._live
            keys = {node.key for node in live}
            nodes = {node.key: node for _, way in guests for node in way if node.key not in keys}
            seats = tuple('>'.join([login, *(f'!{node.key}' if node.key in nodes else node.key for node in way)])
                          for login, way in guests)
            try:
                public = self._options.allow_public or any(node.source != 'personal' for node in nodes.values())
                self._put(core, (*live, *nodes.values()), replace(self._options, guests=seats, allow_public=public))
                mine = self._documents
            except UnblockError:
                self._put(core, live, self._options)    # What was refused must not stay half loaded.
                raise
        try:
            found = ask([(way, self.port, login, login) for login, way in guests])
            return found if self._documents == mine and self._core is core else None
        finally:
            with self._op, suppress(UnblockError):
                if self._core is core and not self._stop.is_set():
                    self._put(core, self._live, self._options)

    def _count_document(self):
        """Before a core gets another document: from here on an answer to a guest may not be its own."""
        with self._lock:
            self._documents += 1

    def _without_guests(self, options):
        return replace(options, guests=(), allow_public=self._options.allow_public) if getattr(options, 'guests', ()) else options

    def _put(self, core, nodes, options):
        """Another document for the running core. The route is the same before and after it."""
        strict, closes = self.strict(options, nodes), self.closes
        nodes, strict = self._document_nodes(nodes, options, strict)
        options = self._hosted(nodes, strict)
        with self._lock:
            self._epoch += 1                        # What was asked meanwhile may belong to either document.
        config = self._config(core, nodes, options)
        self._count_document()
        if hasattr(core, 'load'):                   # The administrator's process builds the same document itself.
            core.load(nodes, options, port=self.port, listen=self.port, password=self._password,
                      kill_switch=closes)
        else:
            core.controller.load(self._builder().encode(dict(config, **{'mixed-port': self.port})))
        self._keep_spare(core, config)
        self._restore_paths(core, config, options)
        present = {row['name'] for row in config['proxy-groups']}
        for group in self._site_exits.keys() - present:
            core.controller.close_connections(group)
        self._site_exits = {}
        with self._lock:
            # Without the visitors. Else the next look at the rule takes them for a change of a wish and sends them away.
            strict = self._without_guests(strict)
            self._loaded, self._locked = strict, closes
        core.listen(self.port)
        current = self._current if self._current and self._still(self._current, options) else None
        if current or self.closes:
            core.controller.select(OPEN, current or REJECT)
        if current and self._state == 'on':
            self._route_exits()


def _line(lines, way):
    line = (lines or {}).get(way[-1].key) if way else None
    return f'-u{line.getsockname()[1]}' if line is not None else ''
