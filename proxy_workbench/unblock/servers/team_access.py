"""Owner-assigned device grants and guest API keys. Names in other stores can change."""
from __future__ import annotations

import re
import sqlite3

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.grants import GrantStore
from ..nodes.model import UnblockError
from . import portmap


_NAME = re.compile('[a-z][a-z0-9-]{0,15}')
_GRANT = re.compile('grt_[0-9a-f]{24}')
_API = re.compile('[0-9a-f]{16}')
MAX_ACCESS = 64


def name(value):
    if type(value) is not str or not _NAME.fullmatch(value):
        raise UnblockError('invalid_name')
    return value


def _kind(ident):
    if type(ident) is str:
        if _GRANT.fullmatch(ident):
            return 'grant'
        if _API.fullmatch(ident):
            return 'api'
    raise UnblockError('invalid_access')


def _guest_api():
    from proxy_workbench.web.api import team_access
    return team_access


class Bindings:
    """Only public identifiers, never subscription URLs or API credentials."""

    def __init__(self, data):
        self.data = data
        self.path = data / 'team' / 'access.json'
        saved = portmap.load_private(self.path, {})
        if type(saved) is not dict or len(saved) > MAX_ACCESS:
            raise UnblockError('invalid_access')
        for ident, member in saved.items():
            _kind(ident)
            name(member)
        self.owners = saved

    def for_member(self, member):
        return {ident: _kind(ident) for ident, owner in self.owners.items() if owner == member}

    def bind(self, member, ident):
        kind = _kind(ident)
        if ident in self.owners:
            raise UnblockError('already_bound')
        if len(self.owners) >= MAX_ACCESS:
            raise UnblockError('too_many_accesses')
        if kind == 'grant':
            rows = GrantStore(self.data, read_only=True).status()['grants']
        else:
            api = _guest_api()
            try:
                rows = api.list_guests(self.data, state='active', limit=500)['items']
            except api.TeamAccessError:
                raise UnblockError('api_unavailable') from None
        if not any(row['id'] == ident and row['state'] == 'active' for row in rows):
            raise UnblockError('access_not_active')
        portmap.save_private(self.path, {**self.owners, ident: name(member)})

    def revoke(self, member, closed, failed):
        for ident, kind in self.for_member(member).items():
            try:
                if kind == 'grant':
                    GrantStore(self.data, existing_only=True).revoke(ident)
                else:
                    api = _guest_api()
                    try:
                        api.revoke(self.data, key_id=ident)
                    except api.TeamAccessError:
                        raise UnblockError('api_unavailable') from None
            except (UnblockError, VpnError, OSError, sqlite3.Error):
                failed[kind].append(ident)
            else:
                closed[kind].append(ident)
                del self.owners[ident]
        if closed['grant'] or closed['api']:
            portmap.save_private(self.path, self.owners)
