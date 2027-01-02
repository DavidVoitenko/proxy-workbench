"""Two short answers for the first page when nothing is connected.

`ended` in the state: how long the last connection was, through which country and how much came and went. It lives in memory, is
written nowhere and ends with the program, with the next connection or with a press of the person.

`lists.robots`: whether the servers themselves are all right. A search that has found nothing leaves a person with the
question "is it me or them?". The robots of the project go through the lists every few hours and sign what answered, so
the copy on this computer can say it without asking the network once more.
"""
from __future__ import annotations

from contextlib import suppress
import time

from ..jobs import action, blocking, job

#: Shorter than this nobody has used it, and the line would only be in the way.
WORTH = 60
#: After an hour it is no news any more.
NEWS = 3600
#: The robots come every three hours. A copy that is older than this was not renewed here.
RECENT = 12 * 3600


def keep(service):
    """Called at the press of "Disconnect", while the connection still knows its numbers. Nothing here may stand in its way."""
    service.last_session = None
    with suppress(Exception):
        service.last_session = _summary(service, time.time())


def _summary(service, now):
    view = service.connection.view()
    seconds = int(now - view['since']) if view['since'] else 0
    if not WORTH <= seconds < 366 * 86400:
        return None
    auto, current, country = service.auto, view['current'] or {}, None
    if current and view['way'] not in ('double', 'sealed', 'chain'):        # Two servers, two countries: one name would be half of the truth.
        country = (auto._country if auto._exit[0] == current['id'] else None) or service.private.get('seen', {}).get(current['id'])
    return dict(seconds=seconds, bytes=int(view['up'] + view['down']), country=country, at=int(now))


def view(service):
    """A part of the state, so the page needs no question of its own."""
    found = getattr(service, 'last_session', None)
    if found and (service.connection.session is not None or not 0 <= time.time() - found['at'] < NEWS):
        found = service.last_session = None
    return found


@action('session.forget')
def forget(service):
    service.last_session = None


@job('lists.robots', wait=True, key='lists.robots')
async def robots(service, job):
    """Reads the signed short list from the disk. Nothing is asked from the network."""
    from ...nodes import opens, reliable
    snapshot = await blocking(reliable.current, service.folder)
    at = opens.parse_utc(snapshot.stamp) if snapshot else None
    if at is None:
        return dict(at=None, count=0, recent=False)
    return dict(at=int(at), count=len(snapshot.nodes), recent=time.time() - at < RECENT)
