"""Offline ProxyBroker timing, queue compatibility and resume checks."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


class LocalTiming(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        config = dict(targets=[dict(url='https://service.invalid/PRIVATE')])
        store_profile(self.conn, 'owned@2', config, revision=2)
        self.now = int(time.time())
        rows = []
        for n, latency in enumerate((120.5, 30.25, 30.25, None, False, -1, '1', 1, 2, 3), 1):
            address = f'http://192.0.2.{n}:8080'
            endpoint = add_candidate(self.conn, address, collection_id=self.group,
                                     origin='public' if n == 9 else 'manual')
            country = 'NL' if n == 3 else 'DE'
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
            row = dict(endpoint_id=endpoint, proxy=address, country=country, checked_at=self.now - 10,
                       valid_until=self.now + 400 - n, min_target_reliability=1, check_passed=True,
                       samples=[dict(latency_ms=1, marker='PRIVATE' * 200)])
            if latency is not None:
                row['latency_ms'] = latency
            if n == 8:
                row['checked_at'] = self.now - 901
            for profile, revision, value in (('owned', 2, row), ('owned', 1, dict(row, latency_ms=5)),
                                             ('other', 2, dict(row, latency_ms=6))):
                store_result(self.conn, (profile, address, value), profile_revision=revision,
                             collection_id=self.group, network_id='other' if n == 10 else 'default')
            if n <= 4 or n == 8:
                rows.append(row)
        self.conn.commit()
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, 'owned', 2)
        self.options = ['--data', str(self.home), '--collection', self.group, '--collection-revision', '1',
                        '--profile', 'owned', '--profile-revision', '2', '--confirm-owner']
        self.file = self.home / 'PRIVATE-fresh.json'
        rows.append(dict(rows[0], latency_ms=100))  # later duplicate must not win by sorting
        self.file.write_text(exportsvc.render_current_results(rows, 'json'), encoding='utf-8')
        self.sources = (self.options, ['--file', str(self.file)])

    def cli(self, command, *args, error=None):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(['proxybroker', command, *args])
        self.assertNotIn('PRIVATE', out.getvalue() + err.getvalue())
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
        else:
            self.assertEqual(err.getvalue(), '')
            return json.loads(out.getvalue())

    def change_latency(self):
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',121)
                             WHERE profile_id='owned' AND profile_revision=2 AND proxy='http://192.0.2.1:8080'""")
        self.conn.commit()

    def test_scoped_projection_and_missing_timings(self):
        for key in (db.RESULTS_KEY, (*db.RESULTS_KEY, 'job_id')):
            with patch.object(db, 'primary_key', return_value=key):
                rows = self.cli('find', *self.options, '--json')
            self.assertEqual([r['avg_resp_time'] for r in rows], [.1205, .03025, .03025, None, None, None, None])
            self.assertEqual(set(rows[0]), {'host', 'scheme', 'port', 'country', 'avg_resp_time',
                                            'checked_at', 'valid_until'})
        for source in self.sources:
            rows = self.cli('grab', *source, '--sort', 'latency', '--json')
            self.assertEqual([r['host'] for r in rows[:3]], ['192.0.2.2', '192.0.2.3', '192.0.2.1'])
            self.assertEqual(rows[2]['avg_resp_time'], .1205)
            self.assertIsNone(rows[-1]['avg_resp_time'])
            rows = self.cli('find', *source, '--max-latency-ms', '120.5', '--sort', 'speed',
                            '-c', 'de', '-l', '1', '--json')
            self.assertEqual([r['avg_resp_time'] for r in rows], [.03025])
        self.assertEqual(self.cli('find', *self.options, '--max-latency', '30.24', '--json'), [])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_page_repeats_same_query_across_python_and_cli(self):
        async def collect():
            for source, kwargs in zip(self.sources, (dict(source=self.source, confirm_owner=True), dict(file=self.file))):
                queue = asyncio.Queue()
                broker = proxybroker.Broker(queue, **kwargs)
                token = await broker.find(max_latency_ms=150, sort='latency', page_size=1)
                self.assertEqual(queue.get_nowait().host, '192.0.2.2')
                self.assertIsNone(queue.get_nowait())
                opts = [*source, '--page-size', '2', '--cursor', token]
                last = self.cli('grab', *opts, '--sort', 'speed', '--max-latency', '150.0')
                self.assertEqual([r['host'] for r in last['items']], ['192.0.2.3', '192.0.2.1'])
                self.assertIsNone(last['next_cursor'])
                self.cli('grab', *opts, '--max-latency-ms', '150', error='invalid_cursor')
                self.cli('find', *opts, '--max-latency-ms', '151', '--sort', 'latency', error='invalid_cursor')
            page = self.cli('find', *self.options, '--sort', 'latency', '--page-size', '1')
            self.change_latency()
            self.cli('grab', *self.options, '--sort', 'latency', '--page-size', '1',
                     '--cursor', page['next_cursor'], error='invalid_cursor')
        asyncio.run(collect())

    def test_legacy_script_and_revalidation(self):
        script = self.home / 'consumer.py'
        script.write_text("""import asyncio
from proxybroker import Broker
async def main():
    q = asyncio.Queue()
    b = Broker(q)
    await b.find(['HTTP'], None, ['DE'], False, False, None, 1)
    first = q.get_nowait()
    assert q.get_nowait() is None
    await b.grab(['DE'], 5, max_latency_ms=500)
    print([first.avg_resp_time, q.get_nowait().avg_resp_time])
    assert q.get_nowait() is None
asyncio.run(main())
""", encoding='utf-8')
        for source in self.sources:
            args = source if source is self.options else [*source, '--confirm-owner']
            self.assertEqual(self.cli('run', *args, '--sort', 'latency', '--max-latency-ms', '30.25', str(script)),
                             [.03025, .03025])

        async def collect():
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True) as module:
                queue = asyncio.Queue()
                broker = module.Broker(queue)
                self.change_latency()
                await broker.grab(['DE'], 10, sort='latency', max_latency_ms=150)
                self.assertEqual(queue.get_nowait().avg_resp_time, .03025)
                self.assertIsNone(queue.get_nowait())
                with self.assertRaisesRegex(module.BrokerError, 'unsupported_mode'):
                    await broker.find(['HTTP'], 'PRIVATE')
                self.assertIsNone(queue.get_nowait())
        asyncio.run(collect())

    def test_invalid_options_signal_queue_and_refuse_launch(self):
        for bad in ('nan', 'inf', '-1', '0'):
            self.cli('run', *self.options, '--max-latency-ms', bad, 'never.py', error='invalid_max_latency')

        async def collect():
            queue = asyncio.Queue()
            broker = proxybroker.Broker(queue, source=self.source, confirm_owner=True)
            for args in (dict(max_latency_ms=True), dict(max_latency_ms='1'), dict(sort='PRIVATE')):
                with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_(max_latency|sort)$'):
                    await broker.grab(**args)
                self.assertIsNone(queue.get_nowait())
            self.assertTrue(queue.empty())
        asyncio.run(collect())
