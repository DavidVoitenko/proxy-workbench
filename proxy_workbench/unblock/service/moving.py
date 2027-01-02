"""Actions of "Move to another computer": what goes along, the sealed file, and taking it on the new computer."""
from __future__ import annotations

import base64
from contextlib import suppress
import json
import os
import time

from proxy_workbench.base.held import patiently
from ..sharing import moving
from ..sharing.moving import ways_in
from ..nodes.model import MAX_NAME, UnblockError
from ..servers.portmap import save_private
from .jobs import blocking, job, report


_SIDE = ('gui-views.json', 'gui-annotations.json', 'denylist.txt')     # of the proxy part, taken only by an empty one
_MAX_SIDE = 4 << 20
_AT_ONCE = 1000                     # as many rows as "My proxies" takes in one go, `personal.MAX_ROWS`


# "My proxies" -----------------------------------------------------------------

def _has_accounts(service):
    from proxy_workbench.base import paths
    return any((service.data / name).exists() for name in (paths.PRIVATE_DB, paths.PRIVATE_VAULT))


def _accounts(service, secret):
    """`(number, groups)` of "My proxies", where the rows of a group share their provider, note, end date and limit.

    The password store of the system is opened only with `secret`.
    """
    from .proxies import _desk
    if not _has_accounts(service):              # Looking must not create an empty database.
        return 0, []
    with _desk(service) as desk:
        rows = [row for row in desk.listing()['items'] if row['status'] not in ('expired', 'delete_pending')]
        if not rows or not secret:
            return len(rows), []
        together = {}
        for row in rows[:moving.MAX_ACCOUNTS]:
            together.setdefault(tuple(row.get(name) or None for name in moving.ABOUT), []).append(row['id'])
        groups = []
        for about, ids in together.items():
            reply = desk.handle('export', dict(ids=ids, format='txt', include_credentials=True, confirm=True))
            groups.append(dict(lines=reply['content'].splitlines(),
                               about={name: value for name, value in zip(moving.ABOUT, about) if value is not None}))
        return len(rows), groups


def _take_accounts(service, groups):
    """Put the rows into "My proxies". What the password store of the system does not take joins the list of servers."""
    from ..nodes import links
    from .proxies import _desk
    parts = [(group['lines'][at:at + _AT_ONCE], group.get('about')) for group in groups
             for at in range(0, len(group['lines']), _AT_ONCE)]
    added = 0
    try:
        if parts:
            with _desk(service) as desk:
                while parts and desk.listing()['system_available']:
                    lines, about = parts[0]
                    about = {name: about[name] for name in moving.ABOUT if name in about} if type(about) is dict else {}
                    shown = desk.handle('preview', dict(text='\n'.join(lines)))
                    if shown.get('ticket'):
                        added += desk.handle('import', dict(about, ticket=shown['ticket'], storage='system'))['added']
                    del parts[0]
    except Exception as exc:                    # A locked or a failing store must not lose the other rows.
        report(exc, 'moving.proxies')
    nodes = []
    for lines, _ in parts:
        for line in lines:
            with suppress(UnblockError):
                nodes.append(links.parse_link(line))
    return dict(proxies=added, proxies_in_list=len(service.save_nodes(nodes)) if nodes else 0)


# Making the file --------------------------------------------------------------

def _text(path, limit):
    try:
        with open(path, 'rb') as stream:
            raw = stream.read(limit + 1)
        return raw.decode('utf-8') if len(raw) <= limit else None
    except (OSError, UnicodeError):
        return None


def _left(service):
    """What this computer really has and the file does not take, so that nobody misses it later."""
    found = ['results']
    if service.cloud_keys():
        found.append('access_keys')
    if (service.folder / 'friend.json').exists():
        found.append('guests')
    if (service.folder / 'home-exit' / 'unblock' / 'friend.json').exists():
        found.append('home_exit')
    found += ways_in(service.data)
    if service.private.get('programs', {}) or service.private.get('tor'):
        found.append('programs')
    if service.private.get('server'):
        found.append('ssh_key')
    return found


def _part(service, accounts):
    private = {name: value for name in moving.CHOICES if (value := service.private.get(name)) is not None}
    files = {name: text for name in moving.FILES if (text := _text(service.folder / name, moving.FILE_LIMIT))}
    side = {name: text for name in ('gui-settings.json', *_SIDE) if (text := _text(service.data / name, _MAX_SIDE))}
    return dict(store=moving.give_store(service.store), private=private, files=files, accounts=accounts, side=side)


@job('moving.look', wait=True)
async def moving_look(service, job):
    """What would go into the file and what would not. Opens no password store."""
    def look():
        count, code = 0, None
        try:
            count, _ = _accounts(service, False)
        except UnblockError as exc:
            code = exc.code
        part = moving.summary(_part(service, []))
        return dict(part, proxies=count, proxies_locked=code is not None, left=_left(service))
    return await blocking(look)


@job('moving.create', wait=True, key='handoff')
async def moving_create(service, job):
    """One sealed file with everything that another computer of the same person can use. The password is only here."""
    from ..sharing import handoff, share
    from ..nodes.profile import is_local
    password = handoff.new_password()

    def make():
        locked, groups, count = False, [], 0
        try:
            count, groups = _accounts(service, True)
        except UnblockError:
            locked = True                       # A locked vault: the rest goes along, and the page says so.
        part = _part(service, groups)
        sent = moving.summary(part)['proxies']
        nodes = [node for node in moving.own_nodes(service.store) if not is_local(node.server)][:handoff.MAX_NODES]
        extra = share.File(handoff.SETTINGS, handoff.MIME, moving.pack(part, password))
        data = handoff.bundle(nodes, [extra], password=password)
        return data, dict(moving.summary(part), size=len(data), proxies_locked=locked or count > sent,
                          left=_left(service))
    data, result = await blocking(make)
    # Not into the data folder: whoever removes everything here next would remove this file too.
    job.answer = dict(password=password, file=dict(
        name=f'workbench-{time.strftime("%Y-%m-%d")}{handoff.SUFFIX}', encoding='base64',
        content=base64.b64encode(data).decode('ascii')))
    return result


# Taking it --------------------------------------------------------------------

def _name(value):
    return type(value) is str and 0 < len(value) <= MAX_NAME and value.isprintable()


def _country(value):
    return type(value) is str and len(value) == 2 and value.isalpha() and value.isascii()


def _take_private(service, private):
    """Every value is checked as if somebody had just typed it. One that does not fit is left out."""
    from ..ways.desync import Strategy
    from .connection import OPTIONS
    from .network import _rotator
    options = private.get('options')
    options = {name: options[name] for name, value in OPTIONS.items()
               if type(options) is dict and type(options.get(name)) is type(value)}
    before = service.options()
    # A file never takes a protection of this computer away: that could open the internet at once. Only a press does it.
    options |= {name: True for name in ('hide_address', 'kill_switch', 'checked_only', 'strict_network') if before[name]}
    if before['shield'] != 'one':               # Two servers, Tor and the sealed way hide different things: the one of here stays.
        options['shield'] = before['shield']
    if before['device'] and (before['hide_address'] or before['kill_switch'] or before['shield'] != 'one'):
        options['device'] = True
    try:
        service.save_options(options)
    except Exception:                           # One setting of another system must not take the others along.
        for name, value in options.items():
            with suppress(Exception):
                service.save_options({name: value})
    from .actions import tell
    tell(service, before)
    for name, check in (('names', _name), ('promised', _country)):
        value = private.get(name)
        if type(value) is dict:
            service.private.set(**{name: {**moving.given_ids(value, check), **service.private.get(name, {})} or None})
    known = {node.key[:16] for node in service.store.nodes(enabled=None)}
    if type(private.get('selected')) is str and private['selected'] in known:
        service.private.set(selected=private['selected'])
    with suppress(Exception):
        service.private.set(desync=Strategy.from_dict(private['desync']).to_dict())
    if type(private.get('mobile')) is dict and service.private.get('mobile') is None:
        with suppress(Exception):
            _rotator(service, private['mobile'])
            service.private.set(mobile=private['mobile'])
    bridges = private.get('bridges')
    if type(bridges) is list and all(type(line) is str and len(line) < 4096 for line in bridges[:50]):
        service.private.set(bridges=bridges[:50])
    alone = private.get('without_server')
    if type(alone) is dict and type(alone.get('domains')) is list and all(type(item) is str for item in alone['domains']):
        service.private.set(without_server=dict(domains=alone['domains'][:5000]))
    if private.get('phone_public') is True:
        service.private.set(phone_public=True)


def _take_rented(service, part):
    """The keys of a rented server and of an entry. A server that this computer already manages is never replaced."""
    from ..servers import server
    from .servers import _access
    kept, saved = [], part['private'].get('server')
    for name, text in part['files'].items():
        path = service.folder / name
        if name not in moving.FILES or type(text) is not str:
            continue
        if path.exists():
            kept.append(name)
            continue
        with suppress(Exception):
            document = json.loads(text)
            if type(document) is not dict:
                continue
            save_private(path, document)
            if name == 'server.json':
                try:
                    server.load_plan(path)
                    _access(saved)
                    service.private.set(server=saved)
                except Exception:
                    patiently(lambda: path.unlink(missing_ok=True))
                    raise
    return kept


def _take_side(service, side):
    """Settings of the proxy part: only where this computer has none yet, and through their own check."""
    if type(side) is not dict:
        return False
    taken = False
    from proxy_workbench.web import app as gui
    from proxy_workbench.web.settings import save_settings
    path = service.data / 'gui-settings.json'
    if type(side.get('gui-settings.json')) is str and not path.exists():
        with suppress(Exception):
            save_settings(service.data, json.loads(side['gui-settings.json']))
            taken = True
    for name in _SIDE:
        text, path = side.get(name), service.data / name
        if type(text) is str and len(text) <= _MAX_SIDE and not path.exists():
            with suppress(Exception):
                if name.endswith('.json') and type(json.loads(text)) not in (dict, list):
                    continue
                gui.core.atomic(path, text.replace('\r\n', '\n'))      # Written as text, so Windows adds its own.
                if os.name == 'posix':
                    path.chmod(0o600)
                taken = True
    return taken


def take(service, part):
    """Everything of the old computer into this one. Called only after the person said that it is his own."""
    servers, subscriptions = moving.take_store(service.store, part['store'])
    result = dict(servers=servers, subscriptions=subscriptions)
    result['kept'] = _take_rented(service, part)
    try:
        _take_private(service, part['private'])
    except UnblockError as exc:
        report(exc, 'moving.take')
    result.update(_take_accounts(service, part['accounts']))
    result['proxy_settings'] = _take_side(service, part.get('side'))
    result['rented'] = 'server' in part['private']
    service.connection.renew()
    return result
