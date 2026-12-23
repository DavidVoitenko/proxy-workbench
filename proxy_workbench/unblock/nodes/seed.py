"""Public servers that came inside the package, for a first press in a network where no list can be downloaded.

They are strangers' servers like all the others of the lists: used only after the consent, marked `source='public'`
and replaced by the first complete download. `packaging/seed_servers.py` puts them in shortly before a release.
Such servers live for days or weeks, so an old package may bring none that still answers.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path

from .model import Node, UnblockError


PATH = Path(__file__).parents[1].joinpath('seed_servers.json')
MAX_SERVERS = 400


@lru_cache(maxsize=1)
def _data():
    """((node, made for networks with an approved list), ...). A damaged file is an empty one."""
    from .public_nodes import plain, public_host
    try:
        rows = json.loads(PATH.read_text('utf-8'))['nodes'][:MAX_SERVERS]
    except (OSError, ValueError, KeyError, TypeError):
        return ()
    found = {}
    for row in rows:
        try:
            node = Node.build(row['options'], row['name'], 'public')
        except (UnblockError, KeyError, TypeError):
            continue
        if public_host(node.server) and not plain(node):    # The rule for every list of strangers.
            found.setdefault(node.key, (node, row.get('limited') is True))
    return tuple(found.values())


def nodes(limited=False):
    """In the order to try them. With `limited` those made for networks with an approved list come first."""
    rows = _data()
    return [node for node, _ in (sorted(rows, key=lambda row: not row[1]) if limited else rows)]
