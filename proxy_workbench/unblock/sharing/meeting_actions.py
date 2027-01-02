"""The meeting point for the way home and for sharing, and the question while the address is to stay hidden.

Nothing here is asked, saved or opened before the person has pressed a button. The answer to the question belongs to
one exit and is kept, because after a power cut nobody sits in front of this computer.
"""
from __future__ import annotations

from ..nodes.model import UnblockError
from ..service import wake
from ..service.jobs import action, blocking, job
from ..service.truth import ask_first
from . import meeting


#: Where the answer of the owner is kept: False means that he was never asked. An exit from before there was a question
#: has no answer at all. It goes on as it did, and its window asks.
ANSWER = 'homeexit_visible'


def conflict(service):
    """Whether an open door goes against a wish that is on now: "Always hide my address" or two servers."""
    return service.promise.hidden_wish()


def ask_open(service, agree):
    """Before a door is opened. The caller has not used anything up yet, so a yes can simply repeat the call."""
    if agree is not True and conflict(service):
        raise UnblockError('shows_address')


def keep_answer(service, agree):
    service.private.set(**{ANSWER: agree is True})


def stays_closed(service):
    """Whether the way home waits for an answer and not for the network, or will do so after the next start."""
    return conflict(service) and service.private.get(ANSWER) is False


def unanswered(service):
    """Whether the owner should be told that the door is open although he has chosen to hide his address since."""
    return conflict(service) and service.private.get(ANSWER) is not True


def protected(service):
    """A wish was switched on while a door is open. It stays open, and both the window and the list of events say so, once."""
    hidden, news = conflict(service), False
    for name in ('homeexit', 'sharing'):
        if (tool := service.tools.get(name)) is not None:
            news |= hidden and not (getattr(tool, 'told', False) or name == 'homeexit' and service.private.get(ANSWER) is True)
            tool.told = hidden
    if news:
        service.event('door_open')          # One line for both doors, and without a name of ours that nobody knows.
    if not hidden and service.private.get(ANSWER) is False:
        wake.nudge(service)                 # A way home that has waited for an answer opens now.


def saved(sharing):
    """The last choice for the form. The token of an own meeting point stays here."""
    point = sharing.point if sharing.meets or sharing.point is not None and sharing.point.own else None
    return dict(on=sharing.meets, own=point.place_text if point is not None and point.own else '')


def _directly(service):
    """Through a VPN of the whole computer every answer would be about the VPN and not about this network."""
    session = service.connection.view()
    if session.get('device') is True and session.get('phase') not in (None, 'stopped'):
        raise UnblockError('vpn_is_on')


async def _look(service, job, sharing, address, token, agree):
    ask_first(service, agree)                   # These questions go past the server, as the check of the home does.
    _directly(service)
    point = meeting.choose(address, token, sharing.point)
    job.answer = await blocking(meeting.look, point)
    return point


@job('homeexit.meeting', wait=True, key='homeexit.check', address=(str, ''), token=(str, ''), agree=(bool, False))
async def look_home(service, job, address, token, agree):
    """Whether this home can be met. Asks two STUN servers and the meeting point, and opens nothing."""
    await _look(service, job, service.home_exit(), address, token, agree)


@job('sharing.meeting', wait=True, key='sharing', address=(str, ''), token=(str, ''), agree=(bool, False))
async def look_sharing(service, job, address, token, agree):
    """The same for guests. When it can work, the next review of the form is about this way."""
    if 'sharing' in service.tools:
        raise UnblockError('already_running')
    point = await _look(service, job, service.friend(), address, token, agree)
    if job.answer['state'] == 'ready':
        service.friend().meet(point)


@action('sharing.router')
def by_router(service):
    """Back to a port of the router, which is always the first choice."""
    service.friend().meet(None)


@action('sharing.way')
def way(service):
    """What the window of sharing shows about the way in."""
    friend = service.friend()
    chosen = friend.next_point
    return dict(saved(friend), next=None if chosen is None else dict(host=chosen.place[0], own=chosen.own),
                open=conflict(service))


def _homes(service):
    return {public['id']: entry.node for entry, public in service.entries()
            if entry.enabled and entry.node.source == 'personal' and meeting.met(entry.node) is not None}


@action('family.homes')
def homes(service):
    """The saved homes that are found through a meeting point. Only their numbers, the page knows the names."""
    return dict(homes=list(_homes(service)))


@job('family.why', wait=True, key='family.why', id=str, agree=(bool, False))
async def why(service, job, id, agree):
    """Why a saved home does not answer: this network, the meeting point or the home itself. Connects to nothing."""
    node = _homes(service).get(id)
    if node is None:
        raise UnblockError('unknown_node')
    ask_first(service, agree)
    _directly(service)
    job.answer = await blocking(meeting.why, node)


@action('homeexit.answer', open=bool)
def answer(service, open):
    """The answer about an exit that is open, or that waits closed after a restart. "No" is the same as turning it off."""
    if not open:
        raise UnblockError('confirm_required')          # `homeexit.stop` does that, so there is one way to close it.
    keep_answer(service, True)
    wake.nudge(service)
