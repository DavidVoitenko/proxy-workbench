"""The owner's saved proxies with their logins, for features that run on this computer.

Rows leave this module only in memory. A caller that shows them uses `item`,
which has no login, and never `url`.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import sqlite3

from . import desk as personal
from ..checks import engine as proxytool
from proxy_workbench.base import secrets as vaults
from proxy_workbench.unblock.nodes.model import UnblockError


#: A finished check may have failed for a reason that is gone by now, but a wrong login or an ended term is not.
UNUSABLE = ('expired', 'delete_pending', 'unavailable', 'auth_failed', 'auth_required')
#: The store of passwords may wait for its owner. Nobody else should wait with it.
LOCK_SECONDS = 5


@dataclass(frozen=True)
class OwnExit:
    item: dict
    endpoint: object
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)

    @property
    def url(self):
        return self.endpoint.url(self if self.username else None)


@contextmanager
def _locked(desk):
    if not desk.lock.acquire(timeout=LOCK_SECONDS):
        raise UnblockError('own_busy')
    try:
        yield
    finally:
        desk.lock.release()


def listing(desk, ids=None):
    """Public records of the open stores, in their usual order. `ids` keeps only the chosen ones."""
    with _locked(desk):
        try:
            items = list(desk._items())
        except (personal.PersonalError, vaults.SecretError, sqlite3.Error):
            raise UnblockError('own_locked') from None
    if ids is None:
        return items
    if type(ids) is not list or not ids or any(type(item) is not str for item in ids) or len(set(ids)) != len(ids):
        raise UnblockError('invalid_request')
    known = {item['id']: item for item in items}
    if any(name not in known for name in ids):
        raise UnblockError('own_changed')
    return [known[name] for name in ids]


def resolve(desk, items):
    """`OwnExit` for each record whose login can be read now, and the records that cannot be used."""
    found, refused = [], []
    with _locked(desk):
        for item in items:
            if item['status'] in UNUSABLE:
                refused.append(item)
                continue
            try:
                endpoint = vaults.parse_endpoint(item['proxy'], normalizer=proxytool.normalize_custom)
                if not item['auth']:
                    found.append(OwnExit(item, endpoint))
                    continue
                store = desk._store(item['storage'])
                access = desk._access(store, item)
                with store.resolve(access.id, access_revision=access.access_revision) as login:
                    found.append(OwnExit(item, endpoint, login.username, login.password))
            except (personal.PersonalError, vaults.SecretError, sqlite3.Error):
                refused.append(item)
    return found, refused
