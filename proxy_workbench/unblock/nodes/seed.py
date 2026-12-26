"""Public servers that came inside the package, for a first press in a network where no list can be downloaded.

They are strangers' servers like all the others of the lists: used only after the consent, marked `source='public'`
and replaced by the first complete download. `packaging/seed_servers.py` puts them in shortly before a release.
Such servers live for days or weeks, so an old package may bring none that still answers.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re

from .model import Node, UnblockError


PATH = Path(__file__).parents[1].joinpath('seed_servers.json')
MAX_SERVERS = 400
MAX_BYTES = 400_000


@lru_cache(maxsize=1)
def _data():
    """Keep the original schema. The optional ranking only refers to rows in this package."""
    from ..connection.pins import dial_hosts
    from . import options
    from .public_nodes import _download, plain, public_host
    try:
        if not PATH.is_file():
            return (), {}
        with PATH.open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
        body = json.loads(data) if len(data) <= MAX_BYTES else {}
        if (type(body) is not dict or type(body.get('schema')) is not int or body['schema'] != 1
                or type(body.get('nodes')) is not list or len(body['nodes']) > MAX_SERVERS):
            return (), {}
    except (OSError, ValueError, TypeError, RecursionError):
        return (), {}
    found = {}
    for row in body['nodes']:
        if type(row) is not dict or type(row.get('name')) is not str or type(row.get('options')) is not dict:
            continue
        try:
            raw = Node.build(row['options'], row['name'], 'public')
            node = options.make(raw.options, raw.name, 'public')
            if (all(map(public_host, dial_hosts(node))) and not plain(node)
                    and not node.options.get('skip-cert-verify') and not _download(node).get('skip-cert-verify')):
                found.setdefault(node.key, (node, row.get('limited') is True))
        except (UnblockError, KeyError, TypeError, ValueError, AttributeError, RecursionError):
            continue
    return tuple(found.values()), body.get('reliable')


def nodes(limited=False):
    """In the order to try them. With `limited` those made for networks with an approved list come first."""
    rows, _ = _data()
    return [node for node, _ in (sorted(rows, key=lambda row: not row[1]) if limited else rows)]


def general():
    """Unranked fallback for an older release. Leave the special networks to the reserve."""
    rows, _ = _data()
    special = {node.key for node, limited in rows if limited}
    return [node for node in nodes() if node.key not in special]


def shortlist():
    """The release's verified selection expires on the robot's clock, even across a long session."""
    from . import reliable
    from .public_nodes import _flag
    _, meta = _data()
    if type(meta) is not dict or not reliable.fresh(meta.get('checked_at')):
        return None
    order = meta.get('servers')
    if type(order) is not dict or len(order) > reliable.MAX_NODES:
        return None
    packed = {node.key[:16]: node for node in general()}
    chosen = []
    for ident, code in order.items():
        if ident in packed and type(code) is str and re.fullmatch('[A-Z]{2}|', code):
            node = packed[ident]
            chosen.append(node.replace(name=f'{_flag(code)} {node.server}') if code else node)
    return reliable.Snapshot(meta['checked_at'], tuple(chosen)) if chosen else None
