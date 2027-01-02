"""Two short answers for the first page when nothing is connected.

`session.last`: how long the last connection was, through which country and how much came and went. It lives in memory, is
written nowhere and ends with the program, with the next connection or with a press of the person.

`lists.robots`: whether the servers themselves are all right. A search that has found nothing leaves a person with the
question "is it me or them?". The robots of the project go through the lists every few hours and sign what answered, so
the copy on this computer can say it without asking the network once more.
"""
from __future__ import annotations

import time

from .jobs import action, blocking, job

#: Shorter than this nobody has used it, and the line would only be in the way.
WORTH = 60
#: After an hour it is no news any more.
NEWS = 3600
#: The robots come every three hours. A copy that is older than this was not renewed here.
RECENT = 12 * 3600


def keep(service, now=None):
    """Called at the press of "Disconnect", while the connection still knows its numbers."""
    service.last_session = None
    now, view = time.time() if now is None else now, service.connection.view()
    seconds = int(now - view['since']) if view['since'] else 0
    if not WORTH <= seconds < 366 * 86400:
        return
    current = view['current'] or {}
    auto = service.auto
    country = (auto._country if current and auto._exit[0] == current['id'] else None) or service.private.get('seen', {}).get(current.get('id'))
    if view['way'] in ('double', 'sealed', 'chain'):
        country = None                          # Two servers, two countries. One name would be half of the truth.
    service.last_session = dict(seconds=seconds, bytes=int(view['up'] + view['down']), country=country, at=int(now))


@action('session.last', forget=(bool, False))
def last(service, forget):
    found = getattr(service, 'last_session', None)
    if forget or found and (service.connection.session is not None or not 0 <= time.time() - found['at'] < NEWS):
        found = service.last_session = None
    return dict(last=found)


@job('lists.robots', wait=True, key='lists.robots')
async def robots(service, job):
    """Reads the signed short list from the disk. Nothing is asked from the network."""
    from ..nodes import opens, reliable
    snapshot = await blocking(reliable.current, service.folder)
    at = opens.parse_utc(snapshot.stamp) if snapshot else None
    if at is None:
        return dict(at=None, count=0, recent=False)
    return dict(at=int(at), count=len(snapshot.nodes), recent=time.time() - at < RECENT)
