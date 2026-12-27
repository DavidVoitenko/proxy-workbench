"""The robot's short list for a first connection. Only complete, signed updates replace the local copy."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
import time

from . import opens, public_nodes, seed, signed_list
from .model import Node, UnblockError
from .options import BROKEN

NAME = 'reliable.txt'
MAX_BYTES = 512 * 1024
MAX_NODES = 100
WAVE = 12


@dataclass(frozen=True)
class Snapshot:
    stamp: str
    nodes: tuple[Node, ...]
    raw: bytes = field(default=b'', repr=False)
    # A release can have just a few licensed matches, all using the same protocol.
    alternates: tuple[Node, ...] = field(default=(), repr=False)


def fresh(stamp, now=None):
    made = opens.parse_utc(stamp)
    return made is not None and -opens.FUTURE_SKEW_SECONDS <= (time.time() if now is None else now) - made < signed_list.FRESH


def verified(raw, *, now=None):
    """Check the signature even at the origin and again on disk. A proved prefix is insufficient here."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > MAX_BYTES or getattr(raw, 'cut', False):
        return None
    raw = bytes(raw)
    # The publisher puts a signed renewal comment before the first link.
    if raw.count(b'\n') > MAX_NODES + 2:
        return None
    body = signed_list.proved(NAME, raw, signed_list.KEYS)
    if not body or body != raw.partition(b'\n')[2] or not signed_list.whole(raw, body, now):
        return None
    stamp = raw.split(b' ', 5)[4].decode('ascii')
    if body.startswith(b'#profile-update-interval: '):
        body = body.partition(b'\n')[2]
    if not fresh(stamp, now) or len(body.splitlines()) > MAX_NODES:
        return None
    try:
        nodes, _ = public_nodes._usable(body, False)
        safe = tuple(node for node in nodes if seed.checks_tls(node))
    except (UnblockError, *BROKEN):
        return None
    return Snapshot(stamp, safe, raw) if 0 < len(safe) <= MAX_NODES else None


async def download(fetch, *, after='', permitted=lambda: True):
    """Use the same branch and mirrors as the public lists. Never wait for them on the button's path."""
    with suppress(TimeoutError):
        async with asyncio.timeout(12):
            for url in opens._urls_for(NAME):
                if not permitted():
                    return None
                try:
                    async with asyncio.timeout(public_nodes.NEXT_MIRROR):
                        raw = await public_nodes.download(fetch, url)
                    found = await asyncio.to_thread(verified, raw)
                except (UnblockError, OSError):
                    continue
                if found and found.stamp >= after:
                    return found
    return None


def current(folder):
    """Use the newest valid snapshot, including the one frozen in the release."""
    packed = seed.shortlist()
    path = folder / NAME
    with suppress(OSError):
        if path.is_file() and not path.is_symlink():
            with path.open('rb') as stream:
                cached = verified(stream.read(MAX_BYTES + 1))
            if cached and (not packed or cached.stamp >= packed.stamp):
                return cached
    return packed


async def refresh(folder, fetch, permitted):
    from proxy_workbench.base.vault import atomic_write_private
    if not permitted():
        return
    old = await asyncio.to_thread(current, folder)
    found = await download(fetch, after=old.stamp if old else '', permitted=permitted)
    if found and permitted() and (not old or found.stamp > old.stamp or not old.raw):
        await asyncio.to_thread(atomic_write_private, folder / NAME, found.raw)


def first(nodes, home, device, *, preferred=()):
    """Prefer nearby exits among similarly ranked servers, spreading requests across devices."""
    from proxy_workbench.proxies.checks.geography.exit_regions import describe
    from ..service.countries import from_title
    from ..service.shield import owners, signs
    from . import spread

    def region(code):
        return (describe(code)['exit_timezone'] or '').partition('/')[0]

    here = region(home)

    def rank(row):
        at, node = row
        code = from_title(node.name)
        near = 0 if home and code == home else 1 if here and region(code) == here else 2
        return node.key not in preferred, at // 8, near, spread.hash_key(device, node.key)

    # A failed owner or transport should not cost the entire first round.
    pool = [(node, owners(signs(node))) for _, node in sorted(enumerate(nodes), key=rank)]
    chosen, used, kinds, routes = [], set(), set(), set()

    def repeats(i):
        node, marks = pool[i]
        return (not used.isdisjoint(marks), node.kind in kinds, (node.transport, node.security) in routes)

    while pool and len(chosen) < WAVE:
        at = min(range(len(pool)), key=repeats)
        node, marks = pool.pop(at)
        chosen.append(node)
        used.update(marks)
        kinds.add(node.kind)
        routes.add((node.transport, node.security))
    return chosen
