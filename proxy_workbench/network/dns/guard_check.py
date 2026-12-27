"""Use the active VPN's resolver for the existing connection check."""
from __future__ import annotations

import asyncio
import re
import threading
from weakref import WeakValueDictionary


# The check only receives the local proxy URL. Never share a resolver across sessions.
_sessions = WeakValueDictionary()
_lock = threading.Lock()
QUERY = r'/dns/query\?name=[A-Za-z0-9.-]{1,253}&type=(?:A|TXT)'


def track(session):
    if not getattr(session._options, 'dns_guard', False):
        return forget(session)
    with _lock:
        _sessions[f'http://127.0.0.1:{session.port}'] = session


def forget(session):
    with _lock:
        url = f'http://127.0.0.1:{session.port}'
        if _sessions.get(url) is session:
            del _sessions[url]


def for_proxy(url):
    with _lock:
        session = _sessions.get(url)
    return _Check(session) if session is not None else None


class _Check:
    def __init__(self, session):
        self.session = session
        self.epoch, self.instance, self.node = session._epoch, session._instance, session._current

    def current(self):
        session = self.session
        if (session._epoch != self.epoch or session._instance != self.instance or session._current != self.node
                or session._stop.is_set() or session._state != 'on' or session._waiting_dns()
                or not getattr(session._options, 'dns_guard', False) or session._core is None):
            raise OSError('connection changed')
        return session._core.controller

    def captured(self):
        self.current()
        return self.session.whole and self.session._device is not None and not self.session._device.lost

    async def __call__(self, name, kind):
        path = f'/dns/query?name={name}&type={kind}'
        if not re.fullmatch(QUERY, path):
            raise ValueError
        controller = self.current()
        async with asyncio.timeout(6):
            reply = await asyncio.to_thread(controller._object, path)
        if controller is not self.current():
            raise OSError('connection changed')
        if type(reply) is not dict or type(reply.get('Status')) is not int or reply.get('TC'):
            raise ValueError
        return reply
