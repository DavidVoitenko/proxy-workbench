"""What every open list gives: each is read on its own, so that the summary can say which of them bring working servers.

Only counts are kept, next to the names of the lists, which are public anyway.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import public_nodes  # noqa: E402
from proxy_workbench.unblock.nodes.model import UnblockError  # noqa: E402

PARALLEL = 8
#: Of a list with at least so many servers of its own and hardly one that works, the robot asks these last.
MANY = 100
POOR = 0.03


@dataclass(frozen=True)
class Found:
    nodes: tuple                                        # all lists in turn, each server once
    named: dict[str, tuple[str, ...]] = field(default_factory=dict)     # node key -> the lists that name it
    lists: tuple[str, ...] = ()
    silent: tuple[str, ...] = ()                        # lists that did not arrive


async def collect(fetch, sources, *, timeout: float = 120.0) -> Found:
    """Read every list on its own and mix them as the application does: one server of each in turn."""
    gate, fetch = asyncio.Semaphore(PARALLEL), fetch or public_nodes.fetcher()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    async def one(source):
        async with gate:
            left = deadline - loop.time()
            if left <= 1:
                return ()
            try:
                found = await public_nodes.collect(fetch, consent=True, sources=(source,),
                                                   limit=public_nodes.MAX_LISTED, timeout=left)
            except UnblockError:
                return ()
            return found.nodes

    groups = await asyncio.gather(*(one(source) for source in sources))
    if not any(groups):
        raise UnblockError('public_sources_unavailable')
    # A list by country has looked where its servers come out. The title of the same server elsewhere is a guess.
    placed = {node.key: node for source, group in zip(sources, groups) if source.places for node in group}
    named: dict[str, list[str]] = {}
    for source, group in zip(sources, groups):
        for node in group:
            named.setdefault(node.key, []).append(source.id)
    nodes = public_nodes._merge([[placed.get(node.key, node) for node in group] for group in groups],
                                public_nodes.MAX_LISTED)
    return Found(nodes, {key: tuple(ids) for key, ids in named.items()}, tuple(source.id for source in sources),
                 tuple(source.id for source, group in zip(sources, groups) if not group))


def results(found: Found, asked: set[str], answered: set[str]) -> dict[str, dict[str, int]]:
    """list -> how many it named, how many of them were asked and answered, and how many of those nobody else named."""
    table = {name: dict(named=0, asked=0, answered=0, alone=0, alone_answered=0) for name in found.lists}
    for key, names in found.named.items():
        for name in names:
            row = table[name]
            row['named'] += 1
            row['asked'] += key in asked
            row['answered'] += key in answered
            if len(names) == 1:
                row['alone'] += key in asked
                row['alone_answered'] += key in answered
    return table


def poor(summary) -> frozenset[str]:
    """Lists whose own servers hardly ever worked in the last run, out of its summary."""
    table = summary.get('sources') if isinstance(summary, dict) else None
    if not isinstance(table, dict):
        return frozenset()
    bad = set()
    for name, row in table.items():
        if isinstance(name, str) and isinstance(row, dict):
            asked, good = row.get('alone'), row.get('alone_answered')
            if type(asked) is int and type(good) is int and asked >= MANY and 0 <= good < asked * POOR:
                bad.add(name)
    return frozenset(bad)


def last(nodes, found: Found, bad, known=frozenset()) -> list:
    """The same order, with the servers that only poor lists name at the end, except those that have answered lately."""
    if not bad:
        return list(nodes)

    def only_bad(node):
        names = found.named.get(node.key)
        return bool(names) and bad.issuperset(names) and node.key[:16] not in known
    return sorted(nodes, key=only_bad)
