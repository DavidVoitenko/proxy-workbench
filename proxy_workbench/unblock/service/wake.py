"""Reset retry pauses and wake blocked loops on OS sleep/wake and network events."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import time

from proxy_workbench.base.offers import built

_HOLD_STATUSES = frozenset({
    'offline', 'captive_portal', 'network_limited', 'requires_connection', 'network_unsettled',
})


async def wait(service, seconds):
    """Sleep up to `seconds`, returning True early when `nudge(service)` fires."""
    if seconds <= 0:
        return False
    loop = asyncio.get_running_loop()
    event = asyncio.Event()
    waiters = getattr(service, '_wake_waiters', None)
    if waiters is None:
        waiters = set()
        service._wake_waiters = waiters
    entry = (loop, event)
    waiters.add(entry)
    try:
        async with asyncio.timeout(seconds):
            await event.wait()
        return True
    except TimeoutError:
        return False
    finally:
        waiters.discard(entry)


def nudge(service):
    """Wake every pending `wait(service, ...)` coroutine without touching poll intervals."""
    waiters = getattr(service, '_wake_waiters', None)
    if not waiters:
        return
    for loop, event in tuple(waiters):
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(event.set)


def reset_pauses(service, *, reason='network', status='', wake_strange=True):
    """Clear accumulated retry/backoff timers across service components."""
    service._network = (float('-inf'), '')
    service.finding = None
    now = time.monotonic()

    connection = service.connection
    connection._later = 0.0
    connection._retry = 0.0
    connection._ask_again = 0.0

    service.exits.moved()

    if service._shield is not None:
        service._shield.invalidate()
    if service._lists is not None:
        service._lists._found.clear()
    if service._guard is not None:
        service._guard.seen.pop('address', None)
        if service._guard._due > now and service.promise.hidden():
            service._guard._due = now

    if service._auto is not None:
        auto = service._auto
        auto._direct = None
        auto.unmeasured()
        auto._failures = 0
        auto._dead = 0.0
        place = service.network()
        if auto._again:
            auto._stuck = place
            auto._again = now
        if auto._vain is not None:
            auto._vain.probes = 0
            auto._vain.probe = now
            auto._vain.ask = now
            if place and place != auto._vain.place:
                auto._vain.new = (place, now)

    strange = getattr(service, 'strange', None)
    if wake_strange and strange is not None and strange._running:
        strange._due = 0.0
        strange._after = 0.0
        strange._tries = 0
        strange._name = None

    nudge(service)


def on_session_event(service, event):
    """Fallback when `Session` detects wake or network change without DesktopHost."""
    reset_pauses(service, reason='wake' if event == 'woke' else 'network', wake_strange=False)


def on_platform_event(service, kind, *, status='', source='system', online=None, slept_s=0.0):
    """Handle a desktop wake or network event without ever weakening protection."""
    if service is None or getattr(service, '_closed', False):
        return False
    session = service.connection.session
    if session is not None and getattr(session, '_handed_over', False):
        return True
    service._network = (float('-inf'), '')

    if kind == 'network' and (online is False or status in _HOLD_STATUSES):
        # Never drop protection while offline or behind a portal/unsettled link.
        if online is False or status == 'offline':
            if service._shield is not None:
                service._shield.invalidate()
            if session is not None:
                session._kick.set()
            return True
        if status == 'captive_portal':
            strange = getattr(service, 'strange', None)
            if strange is not None and strange._running:
                strange._due = 0.0
                nudge(service)
            if session is not None and session.state()['state'] == 'on':
                session.notify('network')
            return True
        if session is not None:
            session._kick.set()
        return True

    if kind == 'wake' or (
        kind == 'network'
        and (source == 'path' or status in ('', 'satisfied', 'internet_access', 'online', 'connected'))
    ):
        reset_pauses(service, reason='wake' if kind == 'wake' else 'network', status=status)
        if session is not None:
            session.notify('wake' if kind == 'wake' else 'network')
        return True
    return False


def on_desktop_event(app, kind, **details):
    """Forward a `DesktopHost` power or network event to the running unblock service."""
    panel = built(app, '_unblock')      # A start that has not come to the connection yet has nothing to tell it.
    service = getattr(panel, 'service', None)
    if panel is None or getattr(panel, 'closed', False) or service is None:
        return False
    return on_platform_event(service, kind, **details)
