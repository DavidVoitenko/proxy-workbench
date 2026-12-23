"""Private, synthetic collections behind the real Workbench and compatibility handlers."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import shutil
import sqlite3
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.integrations import proxy_pool
from tests.support import web_support as web, workbench_support as work
from tests.gateway.rotation import test_pool_redis138 as local


class PoolCase(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manager = api.key_manager(self.home)
        self.addCleanup(self.manager.conn.close)
        self.conn = self.manager.conn
        self.admin = self.manager.bootstrap_admin(local_trusted=True, name='test-reader-manager')
        self.reader = self.issue('mine')
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_POOL_KEY=self.reader.secret))
        self.now = time.time()
        self.cid = db.create_collection(self.conn, 'Local', collection_id='mine', now=self.now - 80)
        work.store_profile(
            self.conn,
            'checked',
            {'targets': [{'url': 'https://owner.invalid/a'}, {'url': 'http://owner.invalid/b'}]},
            revision=1,
        )
        self.rows = [self.add(i) for i in range(1, 4)]
        self.publish()
        self.pool = proxy_pool.Pool(self.home, self.cid, 'checked', 1)
        self.addCleanup(self.pool.close)
        self.server = proxy_pool.BoundedLocalHTTPServer(('127.0.0.1', 0), proxy_pool.Handler)
        self.server.pool = self.pool
        t = threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=0.03), daemon=True)
        t.start()
        self.addCleanup(t.join, 3)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = self.enterContext(
            httpx.Client(
                base_url='http://127.0.0.1:' + str(self.server.server_port), trust_env=False, timeout=8
            )
        )

    def issue(self, *ids):
        return self.manager.create(
            actor=self.admin.key_id,
            name='local-reader',
            purpose='local-pool',
            permissions=['read.results', 'collections.read'],
            scope=dict(collections=ids),
        )

    def add(self, i):
        address = f'http://192.0.2.{i}:8080'
        endpoint = db.upsert_endpoint(self.conn, address)
        db.add_member(self.conn, self.cid, endpoint, now=self.now - 65)
        body = web.measurement(
            address, country='DE', now=self.now, age=20, samples=[dict(target=i % 2, ok=True, status=200)]
        )
        body.update(
            profile_id='checked',
            profile_revision=1,
            endpoint_id=endpoint,
            admission_reason='OK',
            collection_id='mine',
            provider='PRIVATE-CANARY',
            source_keys=['PRIVATE-CANARY'],
        )
        return work.store_result(self.conn, ('checked', address, body), collection_id='mine')

    def publish(self):
        root = self.home / 'exports'
        scope = exportsvc.ExportScope(identity=core.Scope('mine', 'checked', 1))
        snap = exportsvc.write_snapshot(root, self.rows, scope=scope, now=self.now)
        exportsvc.publish(snap, root, confirm=True)

    def test_scoped_live_view_and_legacy_paths(self):
        count = self.pool.request('count', {})
        self.assertEqual(count, dict(http_type=dict(https=1, http=2), source={'workbench': 3}, count=3))
        self.assertEqual(self.client.get('/get/?type=https').json()['proxy'], '192.0.2.2:8080')
        found = self.client.get('/all')
        self.assertNotIn('PRIVATE-CANARY', found.text)
        self.assertIn('no-store', found.headers['cache-control'])
        self.assertEqual(
            {r['proxy'] for r in found.json()}, set(self.client.get('/random?count=3').text.splitlines())
        )
        self.assertEqual(self.client.get('/delete/?proxy=192.0.2.2%3A8080').json(), dict(code=0, src=1))
        self.assertEqual(self.client.get('/get?type=https').json(), dict(code=0, src='no proxy'))
        self.assertEqual(self.client.get('/count/').json()['count'], 2)
        self.assertEqual(
            self.conn.execute(
                'SELECT count(*) FROM membership WHERE collection_id=?', (self.cid,)
            ).fetchone()[0],
            3,
        )

    def test_no_duplicate_pop_or_permanent_deletion(self):
        with ThreadPoolExecutor(4) as threads:
            results = list(threads.map(lambda _: self.client.get('/pop').json(), range(4)))
        addresses = [r['proxy'] for r in results if 'proxy' in r]
        self.assertEqual(len(addresses), 3)
        self.assertEqual(len(set(addresses)), 3)
        self.assertEqual(self.client.get('/random').status_code, 404)
        self.now = time.time()
        self.publish()
        self.assertEqual(self.client.get('/count').json()['count'], 3)

    def test_removed_changed_or_revoked_and_no_default_fallback(self):
        first, second, third = self.rows
        db.remove_member(self.conn, self.cid, first['endpoint_id'])
        self.conn.execute(
            'UPDATE results SET error_code=? WHERE endpoint_id=?', ('changed', second['endpoint_id'])
        )
        self.assertEqual([x['proxy'] for x in self.client.get('/all').json()], ['192.0.2.3:8080'])
        db.add_member(self.conn, self.cid, first['endpoint_id'])
        self.conn.execute(
            "UPDATE endpoints SET canonical='http://192.0.2.199:3128' WHERE id=?", (third['endpoint_id'],)
        )
        self.assertEqual(self.client.get('/all').json(), [])
        self.manager.revoke(self.reader.key_id, actor=self.admin.key_id)
        self.assertEqual(self.client.get('/count').status_code, 503)

    def test_approval_scope_time_and_host_validation(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_POOL_KEY=self.issue('mine', 'different').secret):
            self.assertEqual(self.client.get('/all').status_code, 503)
        self.assertEqual(self.client.get('/count', headers={'Host': 'localhost'}).status_code, 403)
        self.assertEqual(
            self.client.get('/pop', headers={'Origin': 'https://untrusted.invalid'}).status_code, 403
        )
        for url in (
            '/delete?proxy=127.0.0.1:8080&proxy=192.0.2.1:8080',
            '/all?type=ftp',
            '/random?count=0',
            '/get?key=OTHER',
            '/delete?proxy=usr:secret@192.0.2.1:8080',
        ):
            self.assertEqual(self.client.get(url).status_code, 400, url)
        with patch.object(time, 'time', return_value=self.now + 910):
            self.assertFalse(self.client.get('/all').json())
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='checked'")
        self.assertEqual(self.client.get('/all').status_code, 503)

    def test_cli_requires_explicit_access_and_no_network_with_invalid_request(self):
        argv = [
            'proxy-pool',
            '--data',
            str(self.home),
            '--collection',
            'mine',
            '--profile',
            'checked',
            '--revision',
            '1',
        ]
        with (
            redirect_stderr(io.StringIO()),
            patch.object(proxy_pool, 'Pool', side_effect=AssertionError) as ctor,
        ):
            self.assertEqual(__main__.main(argv), 2)
            ctor.assert_not_called()

        def visit(server):
            self.assertEqual(server.server_address[0], '127.0.0.1')
            self.assertEqual(server.pool.request('count', {})['count'], 3)

        output = io.StringIO()
        with patch.object(proxy_pool.BoundedLocalHTTPServer, 'serve_forever', visit), redirect_stdout(output):
            self.assertEqual(__main__.main([*argv, '--confirm-local-access']), 0)
        self.assertGreater(json.loads(output.getvalue())['port'], 0)

    def test_changed_request_profile_rejects_an_old_publication(self):
        self.conn.execute(
            'UPDATE profiles SET config=? WHERE id=?',
            (json.dumps(dict(request_profile_digest='changed')), 'checked'),
        )
        self.assertEqual(self.client.get('/get').status_code, 503)

    def test_source_data_is_not_changed_by_a_pop(self):
        before = list(map(tuple, self.conn.execute('SELECT * FROM results')))
        self.assertIn('proxy', self.client.get('/pop/').json())
        self.assertEqual(before, list(map(tuple, self.conn.execute('SELECT * FROM results'))))

    @unittest.skipUnless(os.name == 'posix' and local.BIN, 'needs disposable local Redis')
    def test_scheduled_snapshot_and_once_cli_use_the_same_verified_results(self):
        redis = local.RedisSnapshot()
        self.addCleanup(redis.doCleanups)
        redis.setUp()
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(
                __main__.main(
                    [
                        'proxy-pool',
                        '--data',
                        str(self.home),
                        '--collection',
                        'mine',
                        '--profile',
                        'checked',
                        '--revision',
                        '1',
                        '--redis-socket',
                        str(redis.path),
                        '--redis-name',
                        local.KEY,
                        '--redis-once',
                    ]
                ),
                0,
            )
        self.assertEqual(json.loads(output.getvalue()), {'records': 3})
        self.assertEqual(redis.cli('HLEN', local.KEY), '3')
        args = proxy_pool._parser().parse_args(
            [
                '--data',
                str(self.home),
                '--collection',
                'mine',
                '--profile',
                'checked',
                '--revision',
                '1',
                '--redis-socket',
                str(redis.path),
                '--redis-name',
                local.KEY,
                '--redis-every',
                '5',
            ]
        )
        stop = threading.Event()
        sizes = []

        def advance(period):
            self.assertEqual(period, 5)
            sizes.append(int(redis.cli('HLEN', local.KEY)))
            self.assertTrue(0 < int(redis.cli('PTTL', local.KEY)) <= 10000)
            if len(sizes) == 1:
                self.assertIn('proxy', self.pool.request('pop', {}))
            else:
                stop.set()

        with patch.object(stop, 'wait', side_effect=advance):
            proxy_pool._schedule(self.pool, args, stop)
        self.assertEqual(sizes, [3, 2])
        self.manager.revoke(self.reader.key_id, actor=self.admin.key_id)
        with self.assertRaises(proxy_pool.Refused):
            self.pool.sync(redis.path, local.KEY, 5)
        self.assertEqual(redis.cli('EXISTS', local.KEY), '0')


class FromWorkbench(unittest.TestCase):
    def test_api_run_to_private_publication_to_unmodified_local_consumer(self):
        from tests.proxies.checks import test_api_combined_run as fixture
        from contextlib import closing

        with tempfile.TemporaryDirectory() as shared:
            home = Path(shared)
            # Use the normal job runner and the existing synthetic target and list.
            c = fixture.CombinedRun()
            try:
                c.setUp()
                c.submit()
                c.execute('succeeded')
                with closing(sqlite3.connect(home / 'proxies.sqlite3')) as dest:
                    c.conn.backup(dest)
                shutil.copytree(c.home / 'exports', home / 'exports')
                cid = c.group
            finally:
                c.doCleanups()
            keys = api.key_manager(home)
            with closing(keys.conn):
                admin = keys.bootstrap_admin(local_trusted=True, name='fixture-operator')
                reader = keys.create(
                    actor=admin.key_id,
                    name='local-reader',
                    purpose='local-pool',
                    permissions=['read.results', 'collections.read'],
                    scope=dict(collections=[cid]),
                )
            with (
                patch.dict(os.environ, PROXY_WORKBENCH_POOL_KEY=reader.secret),
                closing(proxy_pool.Pool(home, cid, 'fixture', 1)) as pool,
                proxy_pool.BoundedLocalHTTPServer(('127.0.0.1', 0), proxy_pool.Handler) as server,
            ):
                server.pool = pool
                thread = threading.Thread(
                    target=server.serve_forever, kwargs=dict(poll_interval=0.03), daemon=True
                )
                thread.start()
                try:
                    with httpx.Client(
                        base_url='http://127.0.0.1:' + str(server.server_port), trust_env=False
                    ) as client:
                        response = client.get('/all/')
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(
                            {item['proxy'] for item in response.json()},
                            {a.removeprefix('http://') for a in (fixture.A, fixture.B)},
                        )
                        self.assertTrue(client.get('/get/?type=https').json()['https'])
                finally:
                    server.shutdown()
                    thread.join(3)
