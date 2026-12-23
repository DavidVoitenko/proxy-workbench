"""Public observations can pause an otherwise fresh, already published proxy."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.gateway import server as gateway, quarantine as gateway_quarantine, group_ports
from proxy_workbench.proxies.own import gateway as personal_gateway
from proxy_workbench.proxies.checks import engine as proxytool, reputation
from proxy_workbench.proxies.results import public_quarantine
from tests.gateway import test_group_ports as ports
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


A, B = 'http://192.0.2.1:8001', 'http://192.0.2.2:8002'
FAIL = dict(target=0, attempt=1, ok=False, error_code='TCP_REFUSED')
PASS = dict(target=0, attempt=1, ok=True, status=200)
PROFILE = ws.profile_id()


class GatewayQuarantine(unittest.TestCase):
    upstream = ports.GroupPortTests.upstream
    request = ports.GroupPortTests.request

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / db.DB_FILENAME
        self.now = time.time()
        self.tick = 0.0
        self.enterContext(patch.object(gateway_quarantine, 'time', SimpleNamespace(
            time=lambda: self.now, monotonic=lambda: self.tick)))
        self.pool = gateway.Pool(self.home)
        self.sequence = 0

    def database(self):
        self.conn = self.enterContext(closing(proxytool.open_db(self.path)))
        self.conn.execute('INSERT INTO profiles(id, config) VALUES(?, ?)', (PROFILE, json.dumps(ws.PROFILE_CONFIG)))

    def publish(self, *addresses, **scope):
        self.sequence += 1
        rows = [ws.measurement(proxy, now=self.now, age=120, valid_for=3600, country='DE')
                for proxy in addresses]
        return ws.publish_generation(self.home, rows, PROFILE, now=self.now,
                                     name=f'.generation-{self.sequence:08x}', extra=dict(scope, scope_digest='a' * 64))

    def save(self, proxy, ages=(30, 20, 10), sample=FAIL, **scope):
        with self.conn:
            endpoint = db.upsert_endpoint(self.conn, proxy)
            for age in ages:
                at = self.now - age
                row = ws.measurement(proxy, now=self.now, age=age, samples=[sample],
                                     history=dict(last_ok=at if sample['ok'] else None))
                row.update(scope, note='private-quarantine-canary')
                proxytool.record_observation(self.conn, row, job_id=None, endpoint_id=endpoint,
                                             access=proxytool.PUBLIC_ACCESS, profile=row['profile_id'],
                                             profile_revision=row['profile_revision'])

    def advance(self):
        self.tick += gateway_quarantine.REFRESH_SECONDS
        self.now += gateway_quarantine.REFRESH_SECONDS

    def test_strict_pin_filter_cache_and_resting_fallback_cannot_restore_an_address(self):
        self.database()
        self.publish(A, B)
        self.save(A, (30, 20))
        self.pool.refresh()
        self.pool.bind_session('sticky', A)
        country = dict(countries=('DE',))
        self.assertEqual(self.pool.matching(country), [A, B])
        self.save(A, (10,))
        self.advance()
        self.assertEqual(self.pool.refresh(), [B])
        self.assertEqual(self.pool.matching(country), [B])
        self.assertFalse(self.pool.allowed(A))
        self.assertIsNone(self.pool.row_for(A))
        self.assertIsNone(self.pool.reserve(session='sticky', sticky='strict'))
        self.assertEqual(self.pool.pick(session='sticky', sticky='failover'), B)
        self.pool.resting[A] = time.monotonic() + 60
        self.pool.set_denylist(reputation.Denylist(proxies=[B]))
        self.assertIsNone(self.pool.pick())
        self.assertEqual(self.pool.denied_proxies(), [B])
        self.assertEqual(self.pool.snapshot()['quarantined'], 1)
        self.save(A, (1,), PASS)
        self.advance()
        self.assertEqual(self.pool.refresh(), [A])
        self.assertEqual(self.pool.snapshot()['quarantined'], 0)
        self.assertEqual(self.pool.denied_proxies(), [B])

    def test_real_gateway_and_group_refuse_new_requests_then_resume_after_success(self):
        proxy = self.upstream(b'synthetic-response')
        self.database()
        self.publish(proxy)
        listener = self.enterContext(closing(gateway.Background(self.home, port=0)))
        manager = self.enterContext(closing(group_ports.GroupPorts(self.home)))
        group, = manager.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))['groups']
        manager.action(dict(action='start', id=group['id']))
        for port in (listener.port, group['port']):
            self.assertTrue(self.request(port).endswith(b'synthetic-response'))
        self.save(proxy)
        self.advance()
        for port in (listener.port, group['port']):
            reply = self.request(port, '/status')
            self.assertNotIn(b'private-quarantine-canary', reply)
            state = json.loads(reply.split(b'\r\n\r\n', 1)[1])
            self.assertEqual((state['quarantine_state'], state['quarantined'], state['available']),
                             ('checked', 1, 0))
            self.assertIn(b' 502 ', self.request(port))
        updated, = manager.status()['groups']
        self.assertEqual((updated['quarantined'], updated['available']), (1, 0))
        self.save(proxy, (1,), PASS)
        self.advance()
        for port in (listener.port, group['port']):
            self.request(port, '/status')
            self.assertTrue(self.request(port).endswith(b'synthetic-response'))

    def test_concurrent_refreshes_share_a_read_only_snapshot_without_blocking_selection(self):
        self.database()
        self.publish(A, B)
        self.save(A)
        pools = [gateway.Pool(self.home) for _ in range(6)]
        self.pool.refresh()
        self.save(B, (5,), PASS)
        self.advance()
        reads, entered, release = [], threading.Event(), threading.Event()
        original = public_quarantine.deferred_until

        def delayed(conn, **params):
            reads.append((conn.in_transaction, conn.execute('PRAGMA query_only').fetchone()[0]))
            entered.set()
            release.wait(5)
            return original(conn, **params)

        with patch.object(public_quarantine, 'deferred_until', delayed), ThreadPoolExecutor(8) as executor:
            refreshes = [executor.submit(pool.refresh) for pool in [self.pool, *pools]]
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(executor.submit(self.pool.pick).result(timeout=1), B)
            finally:
                release.set()
            self.assertEqual([task.result(timeout=3) for task in refreshes], [[B]] * 7)
        self.assertEqual(reads, [(True, 1)])
        with patch.object(sqlite3, 'connect', side_effect=AssertionError('unexpected SQL')):
            self.assertEqual(self.pool.pick(), B)
            self.assertEqual(self.pool.snapshot()['available'], 1)
            self.assertEqual(self.pool.refresh(), [B])

    def test_deadlines_expire_during_cache_lifetime_and_failed_reads_do_not_lift_a_pause(self):
        self.database()
        self.publish(A)
        self.save(A)
        self.assertEqual(self.pool.refresh(), [])
        checked = self.pool.snapshot()['quarantine_checked_at']
        self.save(B, (5,), PASS)
        self.advance()
        with patch.object(public_quarantine, 'deferred_until', side_effect=sqlite3.OperationalError('private-fault')):
            self.assertEqual(self.pool.refresh(), [])
        state = self.pool.snapshot()
        self.assertEqual((state['quarantine_state'], state['quarantine_checked_at']), ('unavailable', checked))
        self.assertNotIn('private-fault', json.dumps(state))
        self.now = checked - 10 + public_quarantine.INITIAL_DELAY
        self.assertEqual(self.pool.refresh(), [A])
        self.assertEqual(self.pool.snapshot()['quarantined'], 0)

    def test_an_unchanged_history_is_not_read_again_for_a_minute(self):
        self.database()
        self.publish(A, B)
        self.save(A)
        with patch.object(public_quarantine, 'deferred_until', wraps=public_quarantine.deferred_until) as read:
            for _ in range(10):
                self.assertEqual(self.pool.refresh(), [B])
                self.assertEqual((self.pool.snapshot()['quarantine_state'],
                                  self.pool.snapshot()['quarantine_checked_at']), ('checked', self.now))
                self.advance()
            self.assertEqual(read.call_count, 1)
            self.save(B)
            self.assertEqual(self.pool.refresh(), [])
            self.assertEqual(read.call_count, 2)
            self.tick += gateway_quarantine.FULL_SECONDS
            self.pool.refresh()
            self.assertEqual(read.call_count, 3)

    def test_a_pause_returns_after_a_failed_read_of_another_publication(self):
        self.database()
        self.publish(A, B)
        self.save(A)
        self.assertEqual(self.pool.refresh(), [B])
        cache = gateway_quarantine.for_folder(self.home)
        self.assertEqual(cache.snapshot(dict(self.pool.status, profile_revision=2))[:2],
                         (frozenset(), 'unavailable'))
        self.assertEqual(cache.snapshot(self.pool.status)[:2], ({A}, 'checked'))

    def test_a_pause_returns_when_the_clock_is_set_back(self):
        self.database()
        self.publish(A, B)
        self.save(A)
        self.assertEqual(self.pool.refresh(), [B])
        cache, before = gateway_quarantine.for_folder(self.home), self.now
        self.advance()
        self.now += public_quarantine.MAX_DELAY
        self.assertEqual(cache.snapshot(self.pool.status)[0], frozenset())
        self.advance()
        self.now = before
        self.assertEqual(cache.snapshot(self.pool.status)[0], {A})

    def test_generation_scope_separates_profiles_revisions_networks_and_collections(self):
        self.database()
        self.save(A)
        self.publish(A)
        self.assertEqual(self.pool.refresh(), [])
        for change in (dict(profile_revision=2), dict(profile_id='other', profile='other'),
                       dict(collection_id='other'), dict(network_id='other'),
                       dict(request_profile_digest='other', network_id='default')):
            with self.subTest(change=change):
                self.publish(A, **change)
                self.assertEqual(self.pool.refresh(), [A])
        self.publish(A)
        self.assertEqual(self.pool.refresh(), [])

    def test_exact_named_revision_and_nondefault_network_are_used(self):
        self.database()
        config = dict(ws.PROFILE_CONFIG, request_profile_digest='network-B')
        self.conn.execute('INSERT INTO profiles(id, revision, config) VALUES(?,2,?)',
                          (PROFILE + '@2', json.dumps(config)))
        self.save(A, profile_revision=2, network_id='network-B')
        self.save(B)  # same canonical publication, but observations concern revision 1
        self.publish(A, B, profile_revision=2, network_id='network-B', request_profile_digest='network-B')
        self.assertEqual(self.pool.refresh(), [B])
        self.assertEqual(self.pool.snapshot()['quarantined'], 1)

    def test_lifting_a_pause_cannot_revive_an_expired_result(self):
        self.database()
        self.publish(A)
        self.save(A)
        self.assertEqual(self.pool.refresh(), [])
        self.save(A, (1,), PASS)
        self.advance()
        with patch.object(api, 'time', SimpleNamespace(time=lambda: self.now + 4000)):
            self.assertEqual(self.pool.refresh(), [])
        self.assertIsNone(self.pool.pick())

    def test_standalone_exports_never_create_a_database_or_consult_private_history(self):
        self.publish(A)
        folder = set(self.home.iterdir())
        with patch.object(sqlite3, 'connect', side_effect=AssertionError('unexpected database open')):
            self.assertEqual(self.pool.refresh(), [A])
            self.assertEqual(self.pool.snapshot()['quarantine_state'], 'unavailable')
        self.assertEqual(set(self.home.iterdir()), folder)
        self.database()
        self.save(A)
        self.conn.close()
        folder = set(self.home.iterdir())
        self.advance()
        self.assertEqual(self.pool.refresh(), [])
        self.assertEqual(set(self.home.iterdir()), folder)
        private = personal_gateway._PrivatePool(self.home, SimpleNamespace(canonical=A))
        with patch.object(gateway_quarantine, '_read', side_effect=AssertionError('private lookup')):
            self.assertEqual(private.refresh(), [A])
            self.assertEqual(private.pick(), A)
            self.assertEqual(private.snapshot()['quarantine_state'], 'not_applicable')
