"""What passes in this network: kinds of servers, their ports, whose network they stand in, the forms of the first bytes,
a Tor bridge.

A filter recognises a kind of traffic, not a single server. So the first test takes a few servers of every kind at
once, and after that most of the time goes to the kinds that came through. What was learned stays on this computer
under a salted hash of the network, and the next search begins with it.

Nothing here leaves a server out: all of this is only an order. Public servers die by themselves too, therefore a
kind is judged by the share of its servers that answered and only in comparison with the others.
"""
from __future__ import annotations

from collections import Counter
from contextlib import suppress
import time

from ..nodes import hosting
from ..nodes.model import UnblockError


#: What a kind is worth before anybody has looked: kinds that look like an ordinary site first.
KINDS = dict(reality=.30, tls=.28, web=.26, quic=.24, amnezia=.20, ss2022=.19, other=.16, ss=.14, vmess=.12, wireguard=.10)
#: Filters know these by their shape: random bytes from the first one on, or a plain handshake.
BARE = ('ss2022', 'ss', 'vmess', 'wireguard')
#: Major kinds kept represented in the first wave even when history strongly favours one kind.
_DIVERSE = ('reality', 'quic', 'tls', 'web', 'ss2022')
_RESERVE_EACH = 3
#: Servers of one kind in the first look, and all of them together.
EACH, FIRST, NEXT = 9, 64, 96
_WEIGHT, _FULL = 4, 60                  # how many tests the first guess counts for, and when old tests fade
_AGE, _NETWORKS = 14 * 86400, 20
STEALTH_AGE = 6 * 3600


def kind(node):
    """How the connection to a server looks from outside."""
    options = node.options
    if node.kind == 'wireguard':
        return 'amnezia' if options.get('amnezia-wg-option') else 'wireguard'
    if node.kind in ('openvpn', 'sudoku'):
        return 'other'
    if node.over_udp:
        return 'quic'
    if node.security == 'reality':
        return 'reality'
    if node.kind == 'ss':
        mode = (options.get('plugin-opts') or {}).get('mode')
        dressed = options.get('plugin') in ('shadow-tls', 'restls') or mode in ('tls', 'websocket')
        if dressed:
            return 'tls'
        cipher = str(options.get('cipher') or '').lower()
        return 'ss2022' if cipher.startswith('2022-blake3-') else 'ss'
    if node.security == 'tls':
        return 'web' if node.transport in ('ws', 'grpc', 'h2', 'http', 'xhttp') else 'tls'
    return 'vmess' if node.kind == 'vmess' and node.transport == 'tcp' else 'other'


def _port(node):
    return '443' if node.port == 443 else 'other'


def _rows(value):
    """Counts [good, all] by name. A damaged file is an empty one."""
    return {name: [good, total] for name, (good, total) in value.items()
            if type(good) is int and type(total) is int and 0 <= good <= total} if type(value) is dict else {}


def judged(results, cut, opened):
    """(company, outcome) of the servers of a look that say something. `cut` and `opened` are keys.

    An answer is no page. A filter that stops a connection after the first kilobytes lets the answer through, so a server
    that answered and was not looked at any further is left out.
    """
    rows = []
    for row in results:
        if getattr(row, 'code', None) in ('not_checked', 'invalid') or row.node.source != 'public':
            continue
        outcome = (hosting.SILENT if not row.ok else hosting.FROZEN if row.node.key in cut
                   else hosting.OPENED if row.node.key in opened else None)
        if outcome is not None:
            rows.append((hosting.number(row.node.name), outcome))
    return rows


class Passing:
    """The memory of one service for the network in which the computer is now."""

    def __init__(self, service):
        self._service = service

    def _networks(self):
        rows = self._service.private.get('passing', {})
        return rows if type(rows) is dict else {}

    @staticmethod
    def _fresh(row, age):
        return (type(row) is dict and type(row.get('at')) in (int, float)
                and time.time() - age < row['at'] <= time.time())

    def _saved(self):
        found = self._networks().get(self._service.place())
        return found if self._fresh(found, _AGE) else {}

    def _counts(self, name):
        with suppress(TypeError, ValueError):
            return _rows(self._saved().get(name))
        return {}

    def note(self, **changes):
        """Remember something about this network. None forgets it."""
        rows = {name: row for name, row in self._networks().items() if self._fresh(row, _AGE)}
        place = self._service.place()
        row = {**rows.get(place, {}), **changes, 'at': int(time.time())}
        rows[place] = {name: value for name, value in row.items() if value is not None}
        keep = sorted(rows, key=lambda name: rows[name]['at'])
        with suppress(UnblockError):            # A full disk must not end a search.
            self._service.private.set(passing={name: rows[name] for name in keep[-_NETWORKS:]})

    def known(self, name):
        """What `note` has kept, or None."""
        return self._saved().get(name)

    def stealth(self):
        """A hint, never a configuration. Learning other things must not extend its life."""
        if not self._service.network():
            return None
        row = self.known('stealth')
        if (self._fresh(row, STEALTH_AGE) and type(row.get('method')) is str and 0 < len(row['method']) <= 16
                and type(row.get('id')) is str and len(row['id']) == 16
                and all(char in '0123456789abcdef' for char in row['id'])):
            return row['id'], row['method']
        return None

    def passed(self, node, method):
        if self._service.network():
            self.note(stealth=dict(at=int(time.time()), id=node.key[:16], method=method))

    # Counting

    def learn(self, results):
        """Take the results of tests: `node` and `ok`. What was not tested or is no server at all says nothing."""
        kinds, ports = self._counts('kinds'), self._counts('ports')
        seen = False
        for row in results:
            if getattr(row, 'code', None) in ('not_checked', 'invalid') or row.node.source != 'public':
                continue
            seen = True
            for table, name in ((kinds, kind(row.node)), (ports, _port(row.node))):
                good, total = table.get(name, (0, 0))
                table[name] = [good + bool(row.ok), total + 1]
        if not seen:
            return
        for table in (kinds, ports):
            for name, (good, total) in table.items():
                if total > _FULL:               # The last days count more than the last month.
                    table[name] = [round(good / 2), max(round(good / 2), total // 2)]
        self.note(kinds=kinds, ports=ports)

    def _hosted(self):
        with suppress(TypeError, ValueError, OverflowError):
            return hosting.clean(self._saved().get('hosts'), time.time())
        return {}

    def companies(self):
        """Where a search begins, and what is known there about hosting companies. `hosted` wants it back."""
        return self._service.place(), self._hosted()

    def hosted(self, looked, before):
        """A search so far by the company behind each server, counted again from its beginning. `looked` comes from `judged`."""
        place, known = before
        if place != self._service.place() or not any(network is not None for network, _ in looked):
            return
        if (found := hosting.learn(known, looked, time.time())) != self._hosted():
            self.note(hosts={str(network): row for network, row in found.items()})

    def passes(self, nodes):
        """Keys of those whose company passes here."""
        known, now = self._hosted(), time.time()
        return {node.key for node in nodes if known and hosting.worth(known, hosting.number(node.name), now) >= hosting.PASSES}

    def recognised(self):
        """Whether servers without a disguise are recognised here: True, False, or None when nobody can tell yet."""
        kinds = self._counts('kinds')

        def share(names):
            rows = [kinds.get(name, (0, 0)) for name in names]
            return sum(good for good, _ in rows), sum(total for _, total in rows)
        (bare, tried), (dressed, others) = share(BARE), share(set(KINDS) - set(BARE))
        if tried < 4 or dressed < 2:
            return False if bare else None
        # Lists of such servers are older on average, so a few that answer less are not a filter yet.
        return bare / tried * 6 < dressed / others

    # Order

    def _worth(self):
        """A function: how likely a server passes here, by its kind and port."""
        kinds, ports, udp = self._counts('kinds'), self._counts('ports'), getattr(self._service.recent(), 'udp', None)
        good, total = map(sum, zip(*ports.values(), strict=True)) if ports else (0, 0)
        middle = (good + 1) / (total + 5)

        def worth(node):
            name = kind(node)
            good, total = kinds.get(name, (0, 0))
            value = (good + _WEIGHT * KINDS[name]) / (total + _WEIGHT)
            good, total = ports.get(_port(node), (0, 0))
            value *= min(2.0, max(.5, (good + _WEIGHT * middle) / (total + _WEIGHT) / middle))
            return value * (.1 if udp in ('closed', 'filtered') and node.over_udp else 1)
        return worth

    def order(self, nodes):
        """Servers of the better kinds more often and earlier, but never one kind alone: its servers may be dead.

        Within one kind the given order stays, but servers of a company that is closed here come later. Where the shape
        gives servers away, those without a disguise go last.
        """
        nodes = hosting.order(nodes, lambda node: hosting.number(node.name), self._hosted(), time.time())
        worth, last, place, turn = self._worth(), self.recognised() is True, Counter(), []
        for number, node in enumerate(nodes):
            group = kind(node), _port(node)
            place[group] += 1
            turn.append((last and group[0] in BARE, place[group] / worth(node) ** 2, number, node))
        return [row[-1] for row in sorted(turn, key=lambda row: row[:3])]

    def first(self, nodes, chosen=()):
        """The servers of the first look: a few of every kind, or mostly those that have passed here before.

        `chosen` by the person is among them, whatever its kind is. After this look `order` follows what was learned.
        """
        nodes = [*chosen, *hosting.front([node for node in self.order(nodes) if node not in chosen],
                                         lambda node: hosting.number(node.name), self._hosted(), time.time(), FIRST // 4)]
        if sum(good for good, _ in self._counts('kinds').values()) >= 3:
            head = list(nodes[:FIRST])
            if len(nodes) > FIRST:
                present = Counter(kind(node) for node in head)
                seen = {node.key for node in head}
                extras = []
                for name in _DIVERSE:
                    need = max(0, _RESERVE_EACH - present[name])
                    if not need:
                        continue
                    for node in nodes[FIRST:]:
                        if kind(node) == name and node.key not in seen:
                            extras.append(node)
                            seen.add(node.key)
                            present[name] += 1
                            need -= 1
                            if not need:
                                break
                if extras:
                    keep_count = FIRST - len(extras)
                    if keep_count >= len(chosen):
                        head = head[:keep_count] + extras
                    else:
                        head = (head[:max(len(chosen), keep_count)] + extras)[:FIRST]
            return head
        count, chosen = Counter(), []
        for node in nodes:
            count[kind(node)] += 1
            if count[kind(node)] <= EACH:
                chosen.append(node)
        return chosen[:FIRST]
