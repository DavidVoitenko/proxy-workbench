"""Actions of the panel "Exit through your home". Off until the owner confirms what will be opened."""
from __future__ import annotations

import asyncio
from itertools import chain, repeat

from ..nodes.model import UnblockError
from ..service.jobs import action, blocking, job
from ..service.tools import Tool
from . import home_exit


_AGAIN = (0, 5, 15, 30, 60, 120)        # seconds; after a power cut the router starts more slowly than the computer


def _invitation(home, ident):
    from . import share
    row = home.invite(ident)
    link = row['link']
    return dict(device=ident, name=row['name'], link=link, invite='\n'.join(row['links']),
                qr_svg=share.qr_svg(link) if share.qr_fits(link) else None)


def _tool(service, home):
    async def close():
        await blocking(home.close)          # `homeexit.stop` withdraws the consent, the end of the application does not.
        if not home.left_open:
            service.marks.forget('homeexit')
    return Tool(home.view, close)


async def _begin(service, home, run):
    """Run `start` or `resume` and keep the tool. A cancelled start closes what it had opened."""
    service.marks.set(homeexit=True)
    task, tool = asyncio.ensure_future(blocking(run)), _tool(service, home)
    try:
        reply = await asyncio.shield(task)
    except asyncio.CancelledError:
        home.cancel()                       # The router may keep the thread busy for some seconds more.
        task.add_done_callback(lambda done: done.cancelled() or done.exception() or asyncio.ensure_future(tool.close()))
        raise
    except BaseException:
        if not home.left_open:
            service.marks.forget('homeexit')
        raise
    if reply is not None:
        await service.hold('homeexit', tool)
    return reply


async def come_back(service):
    """After a restart of this computer the way home opens again, if its owner has agreed to that."""
    from ..service import wake
    home = await blocking(service.home_exit)
    for pause in chain(_AGAIN, repeat(300)):
        await wake.wait(service, pause)
        if not home.wanted or 'homeexit' in service.tools:
            return
        try:
            await _begin(service, home, home.resume)
            return
        except UnblockError:
            continue


@job('homeexit.check', wait=True, key='homeexit.check')
async def check(service, job):
    """Whether this home can be reached from outside. Asks the router and one STUN server, opens nothing."""
    job.answer = await blocking(home_exit.look)


@action('homeexit.saved')
def saved(service):
    """What the form shows: the devices that have a key already and the last choices."""
    home = service.home_exit()
    chosen = home.settings
    return dict(devices=[row['name'] for row in home.state()['guests']], forwarded=bool(chosen and chosen.forwarded),
                autostart=bool(chosen and chosen.autostart), host=chosen.public_host if chosen else None)


@action('homeexit.preview', name=str, title=(str, None), forwarded=(bool, False), autostart=(bool, False), host=(str, None))
def preview(service, name, title, forwarded, autostart, host):
    home = service.home_exit()
    shown = home.terms(name=name, title=title or home_exit.TITLE, forwarded=forwarded, autostart=autostart,
                       host=(host or '').strip())

    def ports(where):
        return [f'{row["port"]}/{row["protocol"]}' for row in shown['ports'] if row['where'] == where and row['port']]
    return dict(router=ports('router'), computer=ports('this_computer'), devices=shown['guests'],
                confirm=service.confirm.issue('homeexit', shown['confirm']))


@job('homeexit.start', wait=True, key='homeexit', confirm=(str, None))
async def start(service, job, confirm):
    offer, home = service.confirm.take('homeexit', confirm), service.home_exit()
    reply = await _begin(service, home, lambda: home.start(offer))
    new = reply['invites'][:1]
    job.answer = dict(code=_invitation(home, new[0]['guest']) if new else None)


@action('homeexit.stop')
def stop(service):
    """Off for good: it does not come back with the next start of the application."""
    async def run():
        await blocking(service.home_exit().stop)
        await service.drop('homeexit')
    service.loop.soon(run(), 5)


def _running(service):
    if 'homeexit' not in service.tools:
        raise UnblockError('not_running')
    return service.home_exit()


@job('homeexit.add', wait=True, key='homeexit', name=str)
async def add(service, job, name):
    home = _running(service)
    job.answer = await blocking(lambda: _invitation(home, home.add_guest(name)))


@action('homeexit.code', device=str)
def code(service, device):
    return _invitation(_running(service), device)


@job('homeexit.remove', wait=True, key='homeexit', device=str)
async def remove(service, job, device):
    """The key of a lost phone stops working at once."""
    await blocking(service.home_exit().revoke, device)
