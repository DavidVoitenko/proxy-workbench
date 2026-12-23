"""API check submissions select existing endpoint IDs in canonical order."""
from pathlib import Path
import json
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


class QueueSelectionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.wb = self.enterContext(proxytool.Workbench(self.home))
        conn = self.wb.conn
        self.small = db.create_collection(conn, 'Small', kind='private')
        self.empty = db.create_collection(conn, 'Empty', kind='private')
        self.addresses = [f'http://192.0.2.1:{10000+i}' for i in range(1200)]
        self.sparse = [self.addresses[i] for i in (0, 3, 900, 1011, 1198)]
        with conn:
            conn.execute('BEGIN')
            store_profile(conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
            for proxy in reversed(self.addresses):
                endpoint = add_candidate(conn, proxy)
                if proxy in self.sparse:
                    db.add_member(conn, self.small, endpoint)
        service = api.WorkbenchService(self.home)
        original = service.workbench
        self.steps = []
        self.writes = []

        def observe():
            wb = original()
            wb.conn.set_progress_handler(lambda: self.steps.append(1) or 0, 1000)
            wb.conn.set_trace_callback(lambda sql: self.writes.append(sql)
                                       if 'INTO ENDPOINTS' in sql.upper() else None)
            return wb

        self.enterContext(patch.object(service, 'workbench', side_effect=observe))
        principals = [apiv1.Principal('fixture', permissions=frozenset(apiv1.PERMISSIONS)),
                      apiv1.Principal('scoped', permissions=frozenset(apiv1.PERMISSIONS),
                                      collections=(self.small,))]
        self.client = apiv1.ApiV1(service, FakeKeys(principals))

    def submit(self, op, key, *, group=db.PUBLIC_COLLECTION_ID, principal='fixture', **fields):
        self.steps.clear()
        return self.client.handle(apiv1.Request(
            'POST', '/v1/checks/' + op,
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + principal,
                     'Content-Type': 'application/json', 'Idempotency-Key': key},
            body=json.dumps(dict(profile_id='fixture', collection_id=group, **fields)).encode()))

    def assert_queue(self, response, wanted):
        self.assertEqual(response.status_code, 202, response.json())
        job = response.json()
        self.assertEqual(job['items'], len(wanted))
        queued = self.wb.conn.execute('SELECT item_id,endpoint_id,access_id,access_revision FROM job_item '
                                      'WHERE job_id=? ORDER BY rowid', (job['job_id'],))
        self.assertEqual([tuple(r) for r in queued], [
            (db.endpoint_id(p), db.endpoint_id(p), proxytool.PUBLIC_ACCESS_ID, 1) for p in wanted])
        self.assertFalse(self.writes)
        return job['job_id']

    def test_quick_check_is_indexed_and_a_replay_does_not_queue_another_item(self):
        address = self.addresses[-1]
        answer = self.submit('quick-test', 'one', endpoint=address)
        identifier = self.assert_queue(answer, [address])
        self.assertLess(len(self.steps), 8)
        replay = self.submit('quick-test', 'one', endpoint=address)
        self.assertEqual(self.assert_queue(replay, [address]), identifier)
        self.assertEqual(self.submit('quick-test', 'one', endpoint=self.addresses[0]).status_code, 409)
        self.assertEqual(self.wb.conn.execute('SELECT COUNT(*) FROM job_item').fetchone()[0], 1)

    def test_no_scope_widening_or_creation_for_nonmembers(self):
        for i, (group, endpoint) in enumerate(((self.small, self.addresses[-1]),
                                                (self.small, 'http://node.invalid:9000'),
                                                (db.PUBLIC_COLLECTION_ID, self.sparse[0]))):
            response = self.submit('quick-test', f'no-{i}', group=group, principal='scoped', endpoint=endpoint)
            self.assertEqual(response.status_code, 404, response.json())
        self.assertEqual(self.wb.conn.execute('SELECT COUNT(*) FROM job').fetchone()[0], 0)
        self.assertFalse(self.writes)

    def test_budget_is_applied_after_membership_and_canonical_order(self):
        cases = [(db.PUBLIC_COLLECTION_ID, 3, self.addresses[:3]),
                 (self.small, 2, self.sparse[:2]), (self.small, 4, self.sparse[:4]),
                 (self.small, 9, self.sparse), (self.empty, 4, [])]
        for op in ('check', 'recheck'):
            for index, (collection, limit, wanted) in enumerate(cases):
                with self.subTest(op=op, index=index):
                    reply = self.submit(op, f'{op}-{index}', group=collection, budget={'max_items': limit})
                    self.assert_queue(reply, wanted)
                    self.assertLess(len(self.steps), 8)
        self.assert_queue(self.submit('recheck', 'all'), self.addresses)

    def test_protocol_limit_seeks_past_other_schemes_and_preserves_the_frozen_queue(self):
        matching = ['socks5://b.invalid:9000', 'socks5h://a.invalid:1080', 'socks5h://b.invalid:1080']
        for proxy in reversed(matching):
            add_candidate(self.wb.conn, proxy)
        add_candidate(self.wb.conn, 'socks5://a.invalid:8000', collection_id=self.small)
        self.wb.conn.commit()
        with patch.object(proxytool, 'CANDIDATE_PAGE', 8):
            options = dict(protocol='socks5', budget={'max_items': 2})
            first = self.assert_queue(self.submit('check', 'socks', **options), matching[:2])
            self.assertLess(len(self.steps), 8)
            add_candidate(self.wb.conn, 'socks5://earlier.invalid:8000')
            self.wb.conn.commit()
            self.assertEqual(self.assert_queue(self.submit('check', 'socks', **options), matching[:2]), first)
            self.assertEqual(self.submit('check', 'socks', protocol='https').status_code, 409)
            self.assert_queue(self.submit('recheck', 'missing', protocol='https'), [])
            self.assertLess(len(self.steps), 8)
            self.assert_queue(self.submit('recheck', 'private', group=self.small, principal='scoped', **options),
                              ['socks5://a.invalid:8000'])

    def test_pool_recheck_uses_only_the_pools_stored_members(self):
        def post(path, key, body):
            return self.client.handle(apiv1.Request(
                'POST', path, headers={'Host': '127.0.0.1', 'Authorization': 'Bearer fixture',
                                       'Content-Type': 'application/json', 'Idempotency-Key': key},
                body=json.dumps(body).encode()))

        created = post('/v1/pools', 'create', dict(name='demo', collection_id=self.small,
                                                   desired=2, profile_id='fixture'))
        self.assertEqual(created.status_code, 200, created.json())
        pool = created.json()['id']
        with patch.object(proxytool, 'run_pool_recheck',
                          side_effect=lambda wb, pid, **kw: {'job_id': kw['job_id'], 'pool_id': pid}):
            self.assert_queue(post(f'/v1/pools/{pool}/recheck', 'pool', {}), self.sparse)
        app = gui.App(self.home)
        self.addCleanup(app.close)
        with patch.object(db, 'upsert_endpoint', side_effect=AssertionError('unexpected endpoint write')):
            result = app.pool_action({'action': 'recheck', 'id': pool})
        items = self.wb.jobs().items(result['job_id'])
        self.assertCountEqual([row.endpoint_id for row in items], [db.endpoint_id(p) for p in self.sparse])

    def test_old_publication_without_ids_resolves_observations_read_only(self):
        known, missing = self.addresses[0], 'http://192.0.2.2:5555'
        endpoint = db.endpoint_id(known)
        conn = self.wb.conn
        conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('plain',?,'none',1)",
                     (endpoint,))
        conn.execute("INSERT INTO observations(id,endpoint_id,access_id,access_revision,profile_id,"
                     "profile_revision,verdict) VALUES ('obs',?,'plain',1,'fixture',1,'{}')", (endpoint,))
        conn.commit()
        web_support.publish_generation(self.home, [web_support.measurement(p) for p in (known, missing)],
                                       'fixture', extra={'schema_version': 1})
        for address, expected in ((known, ['obs']), (missing, [])):
            path = '/v1/results/' + address.split('://')[1] + '/observations'
            response = self.client.handle(apiv1.Request(
                'GET', path, headers={'Host': '127.0.0.1', 'Authorization': 'Bearer fixture'}))
            self.assertEqual(response.status_code, 200, response.json())
            self.assertEqual([o['id'] for o in response.json()['items']], expected)
        self.assertIsNone(conn.execute('SELECT id FROM endpoints WHERE canonical=?', (missing,)).fetchone())
