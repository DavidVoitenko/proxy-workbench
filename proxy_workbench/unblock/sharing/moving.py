"""The whole of "Internet" in one sealed file for another computer of the same person.

`handoff` gives servers to somebody. This module adds the rest that only the owner needs: the names, the
addresses of subscriptions, the choices, the keys of a rented server and the rows of "My proxies". It travels
as one more file inside a `.pwopen` file, encrypted with the same password, so an older version and the phone
still read the servers and see here only a file that they do not know.

What belongs to one computer or one network stays behind, and the interface names it before the file is made:
results of checks, access keys in the password store of the system, invitations, devices that may come into this
computer (`ways_in`) and programs. Nothing here opens a connection.
"""
from __future__ import annotations

from contextlib import suppress
import json
from pathlib import Path
import re

from ..nodes import public_nodes
from .handoff import SETTINGS, _pairs, _seal, _unseal
from ..nodes.model import MAX_NAME, UnblockError, unique
from ..nodes.store import MANUAL, OWN, _interval, _label


VERSION = 1
MAX_PART = 32 << 20
MAX_ACCOUNTS = 5000
#: Values of `service.json` that mean the same on another computer. Paths to programs, results and access keys do not.
CHOICES = ('options', 'names', 'promised', 'selected', 'desync', 'mobile', 'bridges', 'without_server',
           'phone_public', 'server')
#: Private files of the folder `unblock`: a rented server and an entry server. Without them it could not be managed.
FILES = ('server.json', 'entry.json')
#: What "My proxies" keeps beside a proxy and its login.
ABOUT = ('provider', 'note', 'expires', 'limit_mb')
_IDENT = re.compile('[0-9a-f]{16}')
FILE_LIMIT = 1 << 20


def give_store(store):
    """Own servers and subscriptions of the list, with the subscriptions each server came from."""
    with store._mutex:
        state = store._load()
        order = {ident: index for index, ident in enumerate(state.subscriptions)}
        rows = []
        for record in state.nodes.values():
            groups = [owner for owner in record.owners if owner in (MANUAL, OWN)]
            subscriptions = [order[owner] for owner in record.owners if owner in order]
            if groups or subscriptions:         # Servers of strangers are found again, and fresh ones are better.
                rows.append(dict(name=record.node.name, options=record.node.options, enabled=record.enabled,
                                 groups=groups, subscriptions=subscriptions))
        return dict(nodes=rows, subscriptions=[dict(url=item.url, name=item.name, interval=item.interval)
                                               for item in state.subscriptions.values()])


def own_nodes(store):
    """The same servers for the ordinary part of the file, which every version and the phone can read."""
    return unique(entry.node for entry in store.entries(source='personal'))


def take_store(store, part):
    """Add them to this list. What is already here stays as it is. Returns `(servers, subscriptions)` that are new."""
    from ..nodes import links

    nodes = []
    for row in part['nodes']:
        with suppress(UnblockError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
            options = {key: value for key, value in row['options'].items() if key != 'name'}
            nodes.append((links.make(options, _label(row['name'], MAX_NAME), 'personal'), row))
    with store._edit() as state:
        known, had, idents = set(state.nodes), set(state.subscriptions), []
        for row in part['subscriptions']:
            ident = None
            with suppress(UnblockError, KeyError, TypeError, ValueError):
                ident = store._subscribe(state, public_nodes.clean_url(row['url']), _label(row['name']),
                                         _interval(row['interval']))
            idents.append(ident)
        owners = {MANUAL: [], OWN: [], **{ident: [] for ident in idents if ident}}
        for node, row in nodes:
            groups, lists = (rows if type(rows := row.get(name)) is list else () for name in ('groups', 'subscriptions'))
            places = [group for group in groups if group in (MANUAL, OWN)]
            places += [idents[index] for index in lists
                       if type(index) is int and 0 <= index < len(idents) and idents[index]]
            for owner in places or [MANUAL]:
                owners[owner].append(node)
        for owner, found in owners.items():
            store._own(state, found, owner)
        for node, row in nodes:
            if node.key not in known and node.key in state.nodes and row.get('enabled') is False:
                state.nodes[node.key].enabled = False
        return len(set(state.nodes) - known), len(set(state.subscriptions) - had)


def ways_in(data):
    """Who may come into this computer. An invitation leads to its address and its router, so another computer cannot use it."""
    from proxy_workbench.vpn.exits import VpnError
    from proxy_workbench.vpn.peers import PeerStore
    from . import door

    found = ['home_door'] if door.invited(data) else []
    if (Path(data) / 'vpn-peers' / 'peers.json').exists():
        with suppress(VpnError):
            if any(row['state'] in ('pending', 'active') for row in PeerStore(data).status()['peers']):
                found.append('home_devices')
    return found


def pack(part, password):
    raw = json.dumps(dict(part, moving=VERSION), ensure_ascii=False, separators=(',', ':')).encode()
    if len(raw) > MAX_PART:
        raise UnblockError('keys_too_large')
    return _seal(raw, password)


def unpack(content, password):
    """The part as it was packed, or None when a newer version made it. Its values are checked where they are used."""
    raw = _unseal(content, password, MAX_PART)
    try:
        part = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs)
        version = part['moving']
        if type(version) is not int or version < 1:
            raise ValueError
        if version > VERSION:
            return None
        store, private = part['store'], part['private']
        if not (type(store['nodes']) is type(store['subscriptions']) is list and type(private) is dict
                and type(part['files']) is dict and type(part['accounts']) is list
                and all(type(group) is dict and type(group.get('lines')) is list
                        and all(type(line) is str for line in group['lines']) for group in part['accounts'])):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise UnblockError('keys_damaged') from None
    return part


def summary(part):
    """What the question "Is this your old computer?" shows. No names, addresses or keys."""
    return dict(servers=len(part['store']['nodes']), subscriptions=len(part['store']['subscriptions']),
                proxies=sum(len(group['lines']) for group in part['accounts']), rented='server' in part['private'])


def given_ids(value, check):
    """A saved object `{id of a server: value}` without rows of another form."""
    return {ident: item for ident, item in value.items() if type(ident) is str and _IDENT.fullmatch(ident) and check(item)}


__all__ = ['ABOUT', 'CHOICES', 'FILES', 'SETTINGS', 'give_store', 'given_ids', 'own_nodes', 'pack', 'summary',
           'take_store', 'unpack', 'ways_in']
