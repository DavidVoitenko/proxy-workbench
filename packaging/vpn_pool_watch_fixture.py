"""Opt-in live provider observation with private, non-forwarding loopback fixtures."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection
import socket
from threading import Event
import time

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.controller import Peer
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.personal import MAX_AGE, PersonalPool
from vpn_relay_fixture import HOST, _auth


@contextmanager
def approved(data, relays):
    """Use only the two actual loopback responders and their temporary credentials."""
    with closing(personal.PersonalDesk(data, system_vault_factory=lambda: None)) as desk:
        fixture = Watch(desk, relays)
        try:
            yield fixture
        finally:
            fixture.pool.revoke()


class Watch:
    def __init__(self, desk, relays):
        # The file provider orders exits by ID. The first is selected at
        # startup. Both modes check that choice against the actual response.
        pairs = sorted(zip(relays.exits, (relays.first, relays.second), strict=True),
                       key=lambda pair: pair[0].id)
        self.live, self.other = (server for _, server in pairs)
        self.relays = relays
        self.desk = desk
        self.now = time.time()
        self.pool = PersonalPool(desk, clock=lambda: max(self.now, time.time()))
        text = '\n'.join(f'http://fixture:upstream-fixture@{HOST}:{s.server_port}'
                         for s in (self.live, self.other))
        ticket = desk.handle('preview', dict(text=text))['ticket']
        rows = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.live_id, = [item['id'] for item in rows if item['proxy'] == pairs[0][0].entry.endpoint.canonical]
        db = desk._db['session']
        with desk.lock, db:
            for item in rows:
                age = 0 if item['id'] == self.live_id else 120
                at = self.now - age
                if not personal_history.record(db, item['id'], item['revision'], 'https://service.invalid/ready',
                                               'passed', 10, at):
                    raise VpnError('fixture_not_recorded')
                db.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?",
                           (at, item['id']))
        selected = [{k: row[k] for k in ('id', 'revision', 'storage')} for row in rows]
        self.pool.approve(self.pool.rank(selected, limit=2), confirm=True)
        self.exits = sorted(self.pool.resolve(), key=lambda entry: entry.id)
        if self.exits != [entry for entry, _ in pairs]:
            raise VpnError('unexpected_initial_membership')

    def _request(self, conn, ports, owned):
        conn.connect()
        if not owned(Peer(conn.sock.getsockname()[1], ports.mixed_port)):
            raise VpnError('unverified_inbound')
        target = self.relays.target
        conn.request('GET', f'http://{target}/fixture', headers={
            'Host': target, 'Connection': 'close', 'Proxy-Authorization': _auth('workbench', ports.password)})
        return conn.getresponse()

    @staticmethod
    def _wait_for_update(watch, controller, expected):
        deadline = time.monotonic() + 10
        while watch.status()['updates'] == 0:
            if watch.status()['state'] != 'running' or time.monotonic() >= deadline:
                raise VpnError('automatic_refresh_failed')
            time.sleep(.04)
        if controller.provider_ids() != (expected.id,) or watch.status()['members'] != 1:
            raise VpnError('unexpected_final_membership')

    @contextmanager
    def _supervise(self, controller, stop, reason):
        from proxy_workbench.vpn.pool_update import PoolSupervisor

        stopped = Event()

        def stop_session():
            stop()
            stopped.set()

        watch = PoolSupervisor(self.pool, controller, stop_session=stop_session, interval=0.5)
        try:
            watch.start()
            yield watch, stopped
        finally:
            self.live.release.set()
            watch.close()

        status = watch.status()
        if (status['state'] != 'stopped' or status['reason'] != reason or not stopped.is_set()
                or status['members'] or status['updates'] != 1):
            raise VpnError('unexpected_supervisor_status')
        try:
            self.pool.resolve()
        except VpnError as exc:
            if exc.code != 'approval_required':
                raise
        else:
            raise VpnError('approval_not_revoked')

    def exercise(self, controller, ports, owned, stop):
        with self._supervise(controller, stop, 'pool_stop_required') as (watch, stopped):
            self.live.hold = True
            with closing(HTTPConnection(HOST, ports.mixed_port, timeout=15)) as conn:
                with self._request(conn, ports, owned) as stream:
                    if stream.status != 200 or stream.read(1) != self.live.marker[:1]:
                        raise VpnError('missing_live_response')
                    # Advance only the desk fixture clock. No refresh call or
                    # changed() notification: the timer must discover expiry.
                    with self.desk.lock:
                        self.now += MAX_AGE - 60
                    self._wait_for_update(watch, controller, self.exits[0])
                    self.live.hold = False
                    with closing(HTTPConnection(HOST, ports.mixed_port, timeout=5)) as new:
                        with self._request(new, ports, owned) as reply:
                            if reply.status != 200 or reply.read(512) != self.live.marker:
                                raise VpnError('second_delivery_failed')
                    self.live.release.set()
                    if stream.read(512) != self.live.marker[1:]:
                        raise VpnError('continued_delivery_failed')
            # Hold one last response across the stop. Even an established
            # connection must lose access when the final approval expires.
            self.live.hold = True
            self.live.release.clear()
            with closing(HTTPConnection(HOST, ports.mixed_port, timeout=5)) as last:
                with self._request(last, ports, owned) as stream:
                    if stream.status != 200 or stream.read(1) != self.live.marker[:1]:
                        raise VpnError('missing_live_response')
                    with self.desk.lock:
                        self.now += 60
                    watch.changed()
                    if not stopped.wait(10):
                        raise VpnError('expiry_not_enforced')
                    self.live.release.set()
                    try:
                        if stream.read(512):
                            raise VpnError('expired_stream_not_closed')
                    except ConnectionResetError:
                        pass
        if (self.live.invalid or self.live.seen != 1 or any(
                s.invalid or s.seen or s.tunnel for s in (self.other, self.relays.trap))):
            raise VpnError('unexpected_fixture_traffic')
        return dict(pool_watch=True, automatic_updates=1, approved_counts=[2, 1, 0],
                    continued=1, delivered_after_update=1, stopped_streams=1,
                    stop_on_expiry=True, approval_revoked=True, direct_requests=0)

    def _check_failed_exit(self):
        from unittest.mock import patch
        from proxy_workbench.proxies.own import check as personal_check

        # Production resolution rejects private proxy addresses. This lab-only
        # resolver accepts only the closed listener of the first responder.
        # The desk, HTTPX transport, TCP dial and outcome classifier stay real.
        async def local_only(endpoint, *, dual=False):
            if (endpoint.scheme, endpoint.host, endpoint.port) != ('http', HOST, self.live.server_port):
                raise ValueError('unexpected_endpoint')
            return HOST

        try:
            with patch.object(personal_check, 'resolve_address', local_only):
                self.desk.handle('check', dict(ids=[self.live_id], target='https://service.invalid/ready'))
                self.desk.worker.join(10)
            state = self.desk.handle('list', {})
        except personal.PersonalError:
            raise VpnError('fixture_check_failed') from None
        row, = [item for item in state['items'] if item['id'] == self.live_id]
        if (state['running'] or state['progress']['checked'] != 1 or row['status'] != 'failed'
                or not any(site['checked_at'] == row['checked_at'] and site['status'] == 'proxy_error'
                           for site in row['history']['sites'])):
            raise VpnError('missing_tcp_refusal')

    def failure(self, controller, ports, owned, stop):
        # Reserve the port again after the failed check and until shutdown.
        # On macOS an already bound socket can cause a timeout instead of refusal.
        with socket.socket() as reserved, self._supervise(controller, stop, 'closed') as (watch, _):
            with closing(HTTPConnection(HOST, ports.mixed_port, timeout=5)) as first:
                with self._request(first, ports, owned) as reply:
                    if reply.status != 200 or reply.read(512) != self.live.marker:
                        raise VpnError('first_delivery_failed')
            if self.live.seen != 1 or self.other.seen or self.other.tunnel:
                raise VpnError('unexpected_fixture_traffic')
            self.live.shutdown()
            self.live.server_close()
            before_check = time.monotonic()
            self._check_failed_exit()
            after_check = time.monotonic()
            reserved.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            reserved.bind((HOST, self.live.server_port))
            self._wait_for_update(watch, controller, self.exits[1])
            confirmed = time.monotonic()
            with closing(HTTPConnection(HOST, ports.mixed_port, timeout=5)) as second:
                with self._request(second, ports, owned) as reply:
                    if reply.status != 200 or reply.read(512) != self.other.marker:
                        raise VpnError('second_delivery_failed')
            delivered = time.monotonic()
        trap = self.relays.trap
        if (trap.seen or trap.invalid or trap.tunnel
                or any(s.invalid or s.seen != 1 for s in (self.live, self.other))):
            raise VpnError('unexpected_fixture_traffic')
        return dict(pool_failure=True, approved_counts=[2, 1, 0], automatic_updates=1,
                    observation='proxy_error', checks=1, delivered_before_failure=1,
                    check_ms=round((after_check - before_check) * 1000, 3),
                    update_confirmed_ms=round((confirmed - before_check) * 1000, 3),
                    next_delivery_ms=round((delivered - before_check) * 1000, 3),
                    delivered_after_update=1, direct_requests=0, approval_revoked=True)
