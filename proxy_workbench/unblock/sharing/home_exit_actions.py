"""Actions of the panel "Exit through your home". Off until the owner confirms what will be opened."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from itertools import chain, repeat

from ..nodes.model import UnblockError
from ..service.jobs import action, blocking, job
from ..service.tools import Tool
from ..service.truth import ask_first
from . import home_exit, meeting_actions
from .meeting import choose


_AGAIN = (0, 5, 15, 30, 60, 120)        # seconds; after a power cut the router starts more slowly than the computer


def _invitation(home, ident):
    from . import share
    row = home.invite(ident)
    link = row['link']
    return dict(device=ident, name=row['name'], link=link, invite='\n'.join(row['links']),
                qr_svg=share.qr_svg(link) if share.qr_fits(link) else None)


def _own_vpn(service):
    session = service.connection.view()
    return session.get('device') is True and session.get('phase') not in (None, 'stopped')


def _tool(service, home):
    def view():
        shown = dict(home.view(), asks=meeting_actions.unanswered(service), closes=meeting_actions.stays_closed(service),
                     hidden=meeting_actions.conflict(service))
        return {**shown, 'vpn': True} if _own_vpn(service) else shown

    async def close():
        await blocking(home.close)          # `homeexit.stop` withdraws the consent, the end of the application does not.
        if not home.left_open:
            service.marks.forget('homeexit')
    return Tool(view, close)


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
    if reply is not None and home.state()['running']:
        await service.hold('homeexit', tool)
    elif not home.left_open:
        service.marks.forget('homeexit')
    return reply


async def come_back(service):
    """After a restart of this computer the way home opens again, if its owner has agreed to that."""
    from ..service import wake
    home = await blocking(service.home_exit)
    for pause in chain(_AGAIN, repeat(300)):
        await wake.wait(service, pause)
        if not home.wanted or 'homeexit' in service.tools:
            return
        if meeting_actions.stays_closed(service):
            continue                        # The window asks. The answer wakes this up, and so does another wish.
        try:
            await _begin(service, home, home.resume)
            return
        except UnblockError:
            continue


@job('homeexit.check', wait=True, key='homeexit.check', agree=(bool, False))
async def check(service, job, agree):
    """Whether this home can be reached from outside. Asks the router and one STUN server, opens nothing."""
    ask_first(service, agree)
    if _own_vpn(service):
        job.answer = dict(state='vpn', why=None, router=False, opens=False, ipv6=False,
                          address=None, computer=None, port=None)
        return
    home = service.home_exit()
    known = home.settings.port if home.settings and home.settings.forwarded else None
    job.answer = await blocking(home_exit.look, known=known)


@action('homeexit.saved')
def saved(service):
    """What the form shows: the devices that have a key already and the last choices."""
    home = service.home_exit()
    chosen = home.settings
    return dict(devices=[row['name'] for row in home.state()['guests']], forwarded=bool(chosen and chosen.forwarded),
                autostart=bool(chosen and chosen.autostart), host=chosen.public_host if chosen else None,
                meeting=meeting_actions.saved(home),
                asks=home.wanted and 'homeexit' not in service.tools and meeting_actions.stays_closed(service))


@action('homeexit.preview', name=str, title=(str, None), forwarded=(bool, False), autostart=(bool, False), host=(str, None),
        meeting=(bool, False), address=(str, ''), token=(str, ''))
def preview(service, name, title, forwarded, autostart, host, meeting, address, token):
    home = service.home_exit()
    shown = home.terms(name=name, title=title or home_exit.TITLE, forwarded=forwarded, autostart=autostart,
                       host=(host or '').strip(), point=choose(address, token, home.point) if meeting else None)

    def ports(where):
        return [f'{row["port"]}/{row["protocol"]}' for row in shown['ports'] if row['where'] == where and row['port']]
    return dict(router=ports('router'), computer=ports('this_computer'), devices=shown['guests'],
                meeting=home.next_point.place[0] if home.next_point else None, open=meeting_actions.conflict(service),
                confirm=service.confirm.issue('homeexit', shown['confirm']))


@job('homeexit.start', wait=True, key='homeexit', confirm=(str, None), agree=(bool, False))
async def start(service, job, confirm, agree):
    """`agree`: the owner knows that his home becomes visible although he has chosen to hide his address."""
    meeting_actions.ask_open(service, agree)
    offer, home = service.confirm.take('homeexit', confirm), service.home_exit()
    reply = await _begin(service, home, lambda: home.start(offer))
    meeting_actions.keep_answer(service, agree)
    new = reply['invites'][:1]
    job.answer = dict(code=_invitation(home, new[0]['guest']) if new else None)


@action('homeexit.stop')
def stop(service):
    """Off for good: it does not come back with the next start of the application."""
    async def run():
        home = service.home_exit()
        await blocking(home.stop)
        await service.drop('homeexit')
        if service.marks.get('homeexit'):
            with suppress(UnblockError):
                await blocking(home.recover)
            if not home.left_open:
                service.marks.forget('homeexit')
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
