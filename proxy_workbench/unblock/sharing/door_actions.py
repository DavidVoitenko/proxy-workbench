"""Actions of "One port of this computer for one person": the owner's side (`door`) and the guest's side (`visit`).

Nothing here starts by itself. The page says above the button what will be opened and who sees what, so `agree` is the
answer to that. A wish of the person to stay hidden always wins: both sides show the address of this computer.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import threading

from proxy_workbench.vpn import peers
from ..nodes.model import UnblockError
from ..service.jobs import action, blocking, job
from ..service.tools import Tool, agreed
from . import door, door_guest, door_invite


#: Saved for "Open again" of the guest. It holds a personal key, like the rest of `service.json`.
_SAVED = 'visit'
_MAKING = threading.Lock()
_NOTHING = dict(running=False, phase='stopped', waiting=False, by_hand=False, only_ipv6=False, vpn=False, guests=[], connected=0, again=False)


def _door(service):
    """The one object of this service. Its lock file keeps a second process of the same folder out."""
    with _MAKING:
        found = getattr(service, '_home_door', None)
        if found is None:
            found = service._home_door = door.HomeDoor(service.data)
        return found


def _conflicts(service):
    from .homepc import _protection
    return list(peers.protection_conflicts(_protection(service), bypasses_vpn=True))


def _may(service):
    if _conflicts(service):
        raise UnblockError('blocked_by_protection')


def _own_vpn(service):
    session = service.connection.view()
    return session.get('device') is True and session.get('phase') not in (None, 'stopped')


# What the page shows ----------------------------------------------------------

def door_view(service):
    if getattr(service, '_home_door', None) is None and not door.kept(service.data):
        return dict(_NOTHING, stopped_by_protection=False)
    try:
        shown = _door(service).view()
        return dict(shown, vpn=shown['vpn'] or shown['running'] and _own_vpn(service),
                    stopped_by_protection=bool(getattr(service, '_door_stopped', False)))
    except UnblockError:
        return dict(_NOTHING, stopped_by_protection=False, storage_error=True)


def visit_view(service):
    tool = service.tools.get('visit')
    if tool is not None:
        return tool.visit.view()
    saved = service.private.get(_SAVED, {})
    with suppress(UnblockError):
        found = door_invite.read(saved.get('code'))
        return dict(running=False, again=True, stopped_by_protection=saved.get('stopped') is True, **found.public())
    return dict(running=False, again=False, stopped_by_protection=False)


def enforce(service):
    """Close both sides at once when the person wants to stay hidden. Safe from any thread."""
    names = [name for name in ('door', 'visit') if name in service.tools]
    if not names or not _conflicts(service):
        return False
    for name in names:
        tool = service.tools.pop(name, None)
        if tool is None:
            continue
        if name == 'door':
            service._door_stopped = True
        else:
            service.private.merge(_SAVED, stopped=True)
        service.event('past_stopped', name)
        threading.Thread(target=tool.end, name='unblock-door-end', daemon=True).start()
    return True


# This computer lets somebody in -----------------------------------------------

def _hold(service, home):
    def end():
        home.close()
        if not home.left_open:
            service.marks.forget('door')

    async def close():
        await blocking(end)                     # `door.stop` is the owner's no. The end of the application is not.

    def refresh():
        if not enforce(service) and not home.state()['running'] and service.tools.get('door') is tool:
            service.loop.submit(service.drop('door'))       # The time of the last guest is over.
    tool = Tool(home.view, close, refresh=refresh)
    tool.end = end
    return service.hold('door', tool)


async def _begin(service, home, run):
    """Open and keep the tool. A cancelled start closes what it had opened."""
    _may(service)
    if _own_vpn(service):
        raise UnblockError('vpn_is_on')         # Nobody finds this computer through its own VPN.
    await service.drop('door')                  # One that has closed itself must not close the new one later.
    service.marks.set(door=True)
    task = asyncio.ensure_future(blocking(run))

    def undone(done):
        if not done.cancelled() and done.exception() is None:
            threading.Thread(target=home.close, daemon=True).start()
    try:
        reply = await asyncio.shield(task)
        _may(service)                           # The wish can have come while the router was being asked.
    except asyncio.CancelledError:
        home.cancel()
        task.add_done_callback(undone)
        raise
    except BaseException:
        await blocking(home.close)
        if not home.left_open:
            service.marks.forget('door')
        raise
    service._door_stopped = False
    await _hold(service, home)
    service.marks.set(door=True)                # Right after a crash `recover` may have taken it off while this was opening.
    return reply


@job('door.find', wait=True)
async def find(service, job):
    """The ports of Minecraft worlds that are open to the local network on this computer. Only listens."""
    return dict(ports=await blocking(door_guest.worlds, stopped=job.stopped))


@job('door.open', wait=True, key='door', kind=str, port=(int, None), protocol=(str, 'tcp'), name=str, hours=int,
     forwarded=(bool, False), host=(str, None), agree=(bool, False))
async def open_door(service, job, kind, port, protocol, name, hours, forwarded, host, agree):
    agreed(agree)
    home, ports = _door(service), door.ports_of(kind, port, protocol)

    def run():
        return home.admit(name, kind, ports, hours * 3600, forwarded=forwarded, host=(host or '').strip() or None)
    if 'door' in service.tools and home.state()['running']:
        _may(service)
        made = await blocking(run)
    else:
        made = await _begin(service, home, run)
    job.answer = dict(invite=made)


@job('door.again', wait=True, key='door', agree=(bool, False))
async def open_again(service, job, agree):
    """One press after a restart. The invitations that are still good stay as they are."""
    agreed(agree)
    home = _door(service)
    await _begin(service, home, home.again)


@action('door.code', guest=str)
def show_code(service, guest):
    return dict(invite=_door(service).invite(guest))


@job('door.remove', wait=True, key='door', guest=str)
async def remove(service, job, guest):
    """The key of one person stops working at once and open lines end."""
    await blocking(_door(service).revoke, guest)


@action('door.stop')
def stop(service):
    """Off. The invitations wait for "Open again" until their time is over."""
    async def run():
        home = _door(service)
        await blocking(home.stop)
        await service.drop('door')
        service._door_stopped = False
        if service.marks.get('door'):
            with suppress(UnblockError):
                await blocking(home.recover)
            if not home.left_open:
                service.marks.forget('door')
    if getattr(service, '_home_door', None) is not None or door.kept(service.data):
        service.loop.soon(run(), 5)


def recover(service):
    """After a crash: take back the port that is still open on the router. Asked by `Service.close_ports`."""
    if 'door' not in service.tools:
        home = _door(service)
        home.recover()
        if not home.left_open and 'door' not in service.tools:
            service.marks.forget('door')


# This computer visits another one -----------------------------------------------

@action('visit.read', code=str)
def read(service, code):
    """What the invitation opens and until when. Nothing is contacted."""
    return door_invite.read(code).public()


@job('visit.open', wait=True, key='visit', code=(str, None), agree=(bool, False))
async def open_visit(service, job, code, agree):
    """Without `code` the last invitation is opened again."""
    agreed(agree)
    _may(service)
    if code is None:
        code = service.private.get(_SAVED, {}).get('code')
    visit = door_guest.Visit(service.data, code)
    await service.drop('visit')
    task = asyncio.ensure_future(blocking(visit.open))
    try:
        await asyncio.shield(task)
        _may(service)
    except BaseException:
        task.add_done_callback(lambda done: (done.cancelled() or done.exception(),
                                             threading.Thread(target=visit.close, daemon=True).start()))
        raise
    service.private.set(**{_SAVED: dict(code=code)})

    async def close():
        await blocking(visit.close)

    def refresh():
        if not enforce(service) and not visit.running and service.tools.get('visit') is tool:
            service.loop.submit(service.drop('visit'))
    tool = Tool(visit.view, close, refresh=refresh)
    tool.visit, tool.end = visit, visit.close
    await service.hold('visit', tool)
    return dict(visit.view())


@action('visit.stop', forget=(bool, False))
def leave(service, forget):
    service.loop.soon(service.drop('visit'), 5)
    if forget:
        service.private.set(**{_SAVED: None})


__all__ = ['door_view', 'enforce', 'recover', 'visit_view']
