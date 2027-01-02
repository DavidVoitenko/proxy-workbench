"""Servers that an older version could not read, back in the list.

The versions before 4.6 do not know a list that is locked with the key store of the system. Whoever went back to one of them
found no servers: it took the locked file for a damaged one, put it aside as `nodes.damaged-....json` and began a new list.
After the next update the servers were still missing, although their file lay beside the list and its key was there.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
import json

from proxy_workbench.base.held import patiently
from .model import UnblockError


def take_back(store):
    """Join every locked list that was put aside with the present one. A file goes only after its servers are saved."""
    files = sorted(store.folder.glob('nodes.damaged-*.json'))
    if not files:
        return 0
    from proxy_workbench.base import vault
    came = 0
    for file in files:
        try:
            raw = patiently(file.read_bytes)
            if file.is_symlink() or not vault.is_sealed(raw):
                continue                        # Really damaged. What can be read in it is in the list already.
            earlier = store._decode(json.loads(store._profile_vault().unseal_bytes(raw, item='nodes')))
        except (vault.VaultError, UnblockError, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue                            # The key store is locked now, or its key is gone. The file waits.
        now = store._load()
        known = {item.url: item.id for item in now.subscriptions.values()}
        names = {item.id: known.get(item.url, item.id) for item in earlier.subscriptions.values()}
        for item in earlier.subscriptions.values():
            if item.url not in known:
                now.subscriptions[item.id] = item
        for key, record in earlier.nodes.items():
            owners = [names.get(owner, owner) for owner in record.owners]
            if key in now.nodes:
                mine = now.nodes[key]
                now.nodes[key] = replace(mine, owners=list(dict.fromkeys([*mine.owners, *owners])))
            elif key not in now.removed:
                now.nodes[key] = replace(record, owners=owners)
                came += 1
        now.unreadable += [row for row in earlier.unreadable if row not in now.unreadable]
        store._save(now)
        with suppress(OSError):
            patiently(file.unlink)
    return came
