"""Bounded local readiness checks for one desktop-owned system proxy target."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from datetime import date
import socket
import threading
import time
import uuid

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core, secrets
from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import gateway as personal_gateway
from proxy_workbench.proxies.checks import engine as proxytool
from . import system_proxy


_HOST = '127.0.0.1'
_TIMEOUT = 0.75
_LOCK_WAIT = 0.15


def _require(ok):
    if not ok:
        raise system_proxy.ProxyError('gateway_unavailable')


@contextmanager
def _locked(lock):
    _require(lock.acquire(timeout=_LOCK_WAIT))
    try:
        yield
    finally:
        lock.release()


def _owner(app, personal):
    if personal:
        return app.personal, app.personal.lock
    return app, getattr(app, 'mutex', None) or app.lock


def _check_personal(desk, listener):
    """Use only the current account and metadata, never resolve credentials."""
    service = listener.gateway
    vault, access = service.vault, service.access
    _require(not desk.closed and not listener.revoked and listener.access_id == access.id
             and not vault.locked and not getattr(vault, 'expired', False)
             and (service.expires is None or service.expires >= date.today())
             and listener.slots.permits_cache() and listener.storage in desk._db)
    store = desk._store(listener.storage)
    _require(store.vault is vault and store.require(access.id) == access)
    # OS vault state() can fetch a password. Only inspect the in-memory flag.
    if isinstance(vault, secrets.MemoryVault):
        _require(store.usable(access))
    item, = (row for row in desk._items(access_ids=(access.id,)) if row['storage'] == listener.storage)
    stamp, history = item['checked_at'], item['history']
    _require(item['status'] == 'passed' and not item['over_limit']
             and item['proxy'] == service.endpoint.canonical
             and item['revision'] == access.access_revision == history['revision']
             and type(stamp) in (float, int) and 0 < stamp and 0 <= time.time() - stamp < core.DEFAULT_MAX_AGE_SECONDS
             and (access.rotated_at is None or stamp >= access.rotated_at)
             and not history['quarantined'] and history['last_ok'] == stamp
             and history['stability_7d']['last_check_at'] == stamp
             and history['sites'] and history['sites'][0]['status'] == 'passed'
             and history['sites'][0]['checked_at'] == stamp
             and (len(history['sites']) == 1 or history['sites'][1]['checked_at'] != stamp))
    rules = proxytool.load_local_denylist(desk.path.parent)
    _require(not rules.error and not rules.match(item['proxy']))


class _Selection:
    """Keep the original runner and server alive as identity witnesses, not just their port."""

    def __init__(self, app, personal, *, require_free_slot=True):
        self._app = app
        self.personal = personal
        self._require_free_slot = require_free_slot or not personal
        self._owner, self._lock = _owner(app, personal)
        with _locked(self._lock):
            runner = self._owner.listener if personal else self._owner.gateway
            _require(isinstance(runner, personal_gateway.PersonalListener) if personal
                     else type(runner) is gateway.Background)
            self._runner = runner
            self._server = runner.server
            self._service = runner.gateway
            self._guard = self._service._grant_guard if personal else None
            self.port = runner.port
            self._fd = self._server.sockets[0].fileno()
        self._instance = uuid.uuid4().hex

    def _live(self):
        runner, service = self._runner, self._service
        current = self._owner.listener if self.personal else self._owner.gateway
        _require(current is runner and _owner(self._app, self.personal)[0] is self._owner
                 and not getattr(self._app, '_gateway_closing', False)
                 and not getattr(runner, '_owner_stopping', False) and not runner._closed
                 and runner.server is self._server and runner.gateway is service
                 and self._server.is_serving() and not service.shutting_down
                 and runner.thread.is_alive() and not runner.lan and not service.bind.lan
                 and not runner.token and not service.token and runner.port == self.port
                 and runner.listen_host == _HOST and service.bind.listen_host == _HOST
                 and (not self._require_free_slot or len(service.tasks) < service.max_clients))
        sock, = self._server.sockets
        _require(sock.family == socket.AF_INET and sock.getsockname() == (_HOST, self.port)
                 and sock.fileno() == self._fd and self._fd >= 0)
        if self.personal:
            _require(service._grant_guard is self._guard and not runner.revoked)
            quality = getattr(service, '_broker_quality', None)
            _require(quality is None or not quality.stopped)

    def _availability(self):
        # No controller or listener loop waits for an unbounded desk lock.
        # Do not call runner.state(): it also inspects local network interfaces.
        service = self._service
        with _locked(self._lock):
            self._live()
            if self.personal:
                _check_personal(self._owner, self._runner)
        _require(service.traffic_budget is None or not service.traffic_budget.exhausted)
        _require(service.asset_cache is None or not service.asset_cache.replay_only)
        pool = service.pool
        with _locked(pool.lock):
            _require(not pool.denylist.error)
            ready = pool.available(binding=pool.default_binding)
            if self.personal:
                _require(ready == [service.endpoint.canonical])
                return 1
            now = time.time()
            return sum(api.time_state_of(pool.index[address], now)['state'] == core.TIME_OK for address in ready)

    async def _observe(self):
        # Reaching this coroutine is itself a heartbeat of the serving loop.
        self._live()
        count = await asyncio.to_thread(self._availability)
        _require(count > 0)
        if self._guard is not None:
            _require(await self._service._check_grant(fresh=True))
        self._live()
        return system_proxy.Gateway(self._instance, _HOST, self.port, count, self.personal, False)

    def probe(self, port):
        try:
            _require(type(port) is int and 1 <= port <= 65535 and port == self.port)
            _require(threading.current_thread() is not self._runner.thread)
            operation = self._observe()
            try:
                future = asyncio.run_coroutine_threadsafe(operation, self._runner.loop)
            except Exception:
                operation.close()
                raise
            try:
                return future.result(timeout=_TIMEOUT)
            except TimeoutError:
                future.cancel()
        except Exception:
            pass
        raise system_proxy.ProxyError('gateway_unavailable')


def select(app, *, allow_public=False):
    """Explicitly select the common pool or default to a personal listener. Never fall back."""
    try:
        _require(type(allow_public) is bool)
        choice = _Selection(app, not allow_public)
        _require(not choice.personal or getattr(choice._runner, '_udp_associate', None) is None)
        choice.probe(choice.port)
        return choice
    except Exception:
        pass
    raise system_proxy.ProxyError('gateway_unavailable')
