"""Opt-in live provider observation with private, non-forwarding loopback fixtures."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection
from threading import Event
import time

from proxy_workbench import personal, personal_history
from proxy_workbench.vpn_controller import Peer
from proxy_workbench.vpn_exits import VpnError
from proxy_workbench.vpn_personal import MAX_AGE, PersonalPool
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
        # The file provider orders exits by ID. Keep the first selected exit
        # eligible while the unused one expires, then expire the last one.
        pairs = sorted(zip(relays.exits, (relays.first, relays.second), strict=True),
                       key=lambda pair: pair[0].id)
        self.live, self.other = (server for _, server in pairs)
        self.relays = relays
        self.desk = desk
        self.now = time.time()
        self.pool = PersonalPool(desk, clock=lambda: self.now)
        text = '\n'.join(f'http://fixture:upstream-fixture@{HOST}:{s.server_port}'
                         for s in (self.live, self.other))
        ticket = desk.handle('preview', dict(text=text))['ticket']
        rows = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        db = desk._db['session']
        with desk.lock, db:
            for item in rows:
                age = 0 if item['proxy'] == pairs[0][0].entry.endpoint.canonical else 120
                at = self.now - age
                if not personal_history.record(db, item['id'], item['revision'], 'https://service.invalid/ready',
                                               'passed', 10, at):
                    raise VpnError('fixture_not_recorded')
                db.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?",
                           (at, item['id']))
        self.pool.approve([{k: row[k] for k in ('id', 'revision', 'storage')} for row in rows], confirm=True)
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

    def exercise(self, controller, ports, owned, stop):
        from proxy_workbench.vpn_pool_update import PoolSupervisor

        stopped = Event()

        def stop_session():
            stop()
            stopped.set()

        watch = PoolSupervisor(self.pool, controller, stop_session=stop_session, interval=0.5)
        try:
            watch.start()
            self.live.hold = True
            with closing(HTTPConnection(HOST, ports.mixed_port, timeout=15)) as conn:
                with self._request(conn, ports, owned) as stream:
                    if stream.status != 200 or stream.read(1) != self.live.marker[:1]:
                        raise VpnError('missing_live_response')
                    # Advance only the desk fixture clock. No refresh call or
                    # changed() notification: the timer must discover expiry.
                    with self.desk.lock:
                        self.now += MAX_AGE - 60
                    deadline = time.monotonic() + 10
                    while watch.status()['updates'] == 0:
                        if stopped.is_set() or time.monotonic() >= deadline:
                            raise VpnError('automatic_refresh_failed')
                        time.sleep(.04)
                    if controller.provider_ids() != (self.exits[0].id,) or watch.status()['members'] != 1:
                        raise VpnError('unexpected_final_membership')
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
        finally:
            self.live.release.set()
            watch.close()

        status = watch.status()
        if (status['state'] != 'stopped' or status['reason'] != 'pool_stop_required'
                or status['members'] or status['updates'] != 1):
            raise VpnError('unexpected_supervisor_status')
        try:
            self.pool.resolve()
        except VpnError as exc:
            if exc.code != 'approval_required':
                raise
        else:
            raise VpnError('approval_not_revoked')
        if (self.live.invalid or self.live.seen != 1 or any(
                s.invalid or s.seen or s.tunnel for s in (self.other, self.relays.trap))):
            raise VpnError('unexpected_fixture_traffic')
        return dict(pool_watch=True, automatic_updates=1, approved_counts=[2, 1, 0],
                    continued=1, delivered_after_update=1, stopped_streams=1,
                    stop_on_expiry=True, approval_revoked=True, direct_requests=0)
