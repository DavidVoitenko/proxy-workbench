"""Health checks for the desktop's own gateway thread. No network probes."""
import asyncio
from contextlib import nullcontext
import errno
import json
import threading
import time


CHECK_INTERVAL = 2
COALESCE_SECONDS = 5
LAN_GAP_SECONDS = 8
REBIND_SECONDS = 2
REBIND_STEP = .1


def lan_current(runner):
    """Block new admissions on resume, before the next health tick can run."""
    now = time.time()
    return (not getattr(runner, '_owner_stopping', False)
            and 0 <= now - getattr(runner, '_lan_tick', now) < LAN_GAP_SECONDS)


def review_current(preview, now=None):
    """Reject expired reviews even when monotonic time paused during sleep."""
    now = time.monotonic() if now is None else now
    wall_age = time.time() - preview.created
    elapsed = (now + 60) - preview.deadline
    return (now < preview.deadline and 0 <= elapsed < 60 and 0 <= wall_age < 60 and abs(wall_age - elapsed) < 2
            and preview.epoch == getattr(preview.runner, '_lan_epoch', 0)
            and 0 <= time.time() - getattr(preview.runner, '_lan_tick', preview.created) < LAN_GAP_SECONDS)


def recover_current(app, expected, callback):
    """A delayed desktop signal must not replace a newer local listener."""
    if callback is None:
        return
    # Check and dispatch under the same reentrant lock as GUI start/stop.
    # Always revoke sharing, including a LAN bind still opening at the signal.
    with getattr(app, 'mutex', nullcontext()):
        current = getattr(app, 'gateway', None)
        if current is expected or getattr(current, 'lan', False):
            callback()


def port_busy(error):
    return (getattr(error, 'errno', None) in (errno.EADDRINUSE, 10048)
            or getattr(error, 'winerror', None) == 10048)


def local_profile(port, kind) -> str:
    """Describe only the live IPv4 loopback endpoint selected by the caller."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid_port')
    if type(kind) is not str or kind not in ('pac', 'clash'):
        raise ValueError('invalid_kind')
    host = '127.0.0.1'
    if kind == 'pac':
        return ('function FindProxyForURL(url, host) {\n'
                f'  return "PROXY {host}:{port}";\n'
                '}\n')
    # JSON is a YAML subset. No inbound listener, controller or health URL.
    proxy = dict(name='Workbench', type='http', server=host, port=port)
    return json.dumps({'mode': 'rule', 'allow-lan': False, 'proxies': [proxy],
                       'rules': ['NETWORK,UDP,REJECT', 'MATCH,' + proxy['name']]}, indent=2) + '\n'


class Heartbeat:
    """At most one callback in the gateway loop, even if it is blocked."""

    def __init__(self):
        self.reply = threading.Event()
        self.reply.set()
        self.misses = 0
        self.last_tick = time.time()

    def check(self, runner):
        # A standalone GUI may receive no OS wake notification. A long
        # interruption of the watcher invalidates even an unchanged IP.
        now = time.time()
        gap = not 0 <= now - self.last_tick < LAN_GAP_SECONDS
        self.last_tick = now
        review = getattr(runner, '_lan_review', None)
        if review and time.monotonic() < review[0]:
            try:
                gap = gap or review[1] != review[2]()
            except (OSError, ValueError):
                gap = True
        if gap:
            runner._lan_epoch = getattr(runner, '_lan_epoch', 0) + 1
            if getattr(runner, 'lan', False):
                return 'failure'
        runner._lan_tick = now
        if not runner.thread.is_alive():
            return 'failure'
        if not self.reply.is_set():
            self.misses += 1
            return 'stalled' if self.misses >= 2 else None
        # A late reply permits an orderly close. Never try to steal a port
        # or abandon active clients while the old loop cannot run shutdown.
        if (self.misses >= 2 or getattr(runner, '_owner_stopping', False)
                or not getattr(runner.server, 'is_serving', lambda: True)()):
            return 'failure'
        self.misses = 0
        self.reply.clear()
        try:
            runner.loop.call_soon_threadsafe(self.reply.set)
        except RuntimeError:
            return 'failure'
        return None


def close_runner(runner):
    """The normal close posts to the worker. A dead worker cannot process it."""
    thread = getattr(runner, 'thread', None)
    if thread is not None and getattr(runner, 'lan', False):
        runner.gateway.lan_active = lambda: False
    if thread is None or thread.is_alive() or getattr(runner, '_closed', False):
        runner.close()
        if getattr(runner, '_closed', True) is not False:
            return
        # The worker may have exited during the bounded wait in close().
        # Finish the stop under the owner's lock before a wake can restart it.
        if thread is None or thread.is_alive():
            raise RuntimeError('gateway is still stopping')
    # The thread has exited, so its event loop is no longer owned elsewhere.
    runner.server.close()
    if not runner.loop.is_closed():
        if getattr(runner, 'shutdown_report', None) is None:
            runner.shutdown_report = runner.loop.run_until_complete(runner.gateway.shutdown())
        # A stop posted after the last loop tick can still be queued. Retire
        # remaining tasks on this private loop only after the gateway drains.
        pending = asyncio.all_tasks(runner.loop)
        if pending:
            for task in pending:
                task.cancel()
            _, unfinished = runner.loop.run_until_complete(asyncio.wait(pending, timeout=1))
            if unfinished:
                raise RuntimeError('gateway is still stopping')
        runner.loop.close()
    runner._closed = True
