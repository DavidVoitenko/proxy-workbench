"""Offline protocol selection from one admitted measurement."""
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
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


class StrictTypes(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected client')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        self.config = dict(targets=[dict(url=f'{scheme}://service.invalid/PRIVATE', method='GET')
                                    for scheme in ('http', 'https')])
        store_profile(self.conn, 'owned@2', self.config, revision=2)
        self.now = int(time.time())
        self.options = ['--data', str(self.home), '--collection', self.group, '--collection-revision', '1',
                        '--profile', 'owned', '--profile-revision', '2', '--confirm-owner']
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, 'owned', 2)
        self.add(1)
        self.add(2, country='NL')
        self.add(3, tunnel=False)
        self.add(4, scheme='https')
        self.add(5, scheme='socks5')
        self.add(6, origin='public')
        self.add(7, network='other')
        self.add(8, scheme='socks5', tunnel=False)

    def add(self, n, *, scheme='http', country='DE', origin='manual', network='default', tunnel=True):
        uri = f'{scheme}://192.0.2.{n}:8080'
        endpoint = add_candidate(self.conn, uri, collection_id=self.group, origin=origin)
        self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (uri, country))
        samples = [dict(target=i, attempt=1, ok=True, status=200, ms=100-n, headers_sent=True,
                        method='GET', marker='PRIVATE'*150) for i in range(2)]
        if scheme == 'socks5':
            for sample in samples:
                sample['wire'] = dict(hello=[5, 1, 0], selection=[5, 0], command=[5, 1],
                                      reply=[5, 0 if tunnel else 1])
        else:
            samples[1]['wire'] = dict(connect=True, status=200)
        mode, _ = proxytool.probe_plan(self.config)
        row = proxytool.summarize(uri, samples, self.config)
        outcome = proxytool.plan_outcome_of(uri, self.config, mode, samples)
        proxytool._stamp_evidence(row, outcome)
        row.update(endpoint_id=endpoint, check_passed=True, checked_at=self.now-10, valid_until=self.now+500-n)
        if scheme == 'http' and not tunnel:
            store_result(self.conn, ('owned', uri, row), profile_revision=1, collection_id=self.group)
            del samples[1]['wire']
        store_result(self.conn, ('owned', uri, row), profile_revision=2, collection_id=self.group, network_id=network)
        self.conn.commit()

    def cli(self, command, *args, error=None):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(['proxybroker', command, *self.options, *args])
        self.assertNotIn('PRIVATE', out.getvalue() + err.getvalue())
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
        else:
            self.assertEqual(err.getvalue(), '')
            return out.getvalue()

    def test_require_every_requested_protocol_from_same_admitted_row(self):
        for key in (db.RESULTS_KEY, (*db.RESULTS_KEY, 'job_id')):
            with patch.object(db, 'primary_key', return_value=key):
                rows = json.loads(self.cli('find', '-s', '-p', 'https', 'HTTP', '--json', '--sort', 'speed'))
                self.assertEqual([r['host'] for r in rows], ['192.0.2.2', '192.0.2.1'])
                self.assertEqual(rows[0]['scheme'], 'http')
                self.assertEqual(rows[0]['types'], {'HTTP': None, 'HTTPS': None})
        self.assertEqual(self.cli('grab', '--strict', '-p', 'HTTP', '-c', 'DE', '--max-latency', '98'),
                         'http://192.0.2.3:8080\n')
        self.assertEqual(self.cli('find', '-s', '-p', 'SOCKS5'), 'socks5://192.0.2.5:8080\n')
        self.assertEqual(self.cli('find', '-s', '-p', 'SOCKS5', 'HTTP'), '')
        self.assertEqual(self.cli('find', '-p', 'HTTPS'), 'https://192.0.2.4:8080\n')

    def test_script_positional_find_and_unchanged_loose_mode(self):
        script = self.home / 'consumer.py'
        script.write_text("""import asyncio
from proxybroker import Broker
async def main():
    q = asyncio.Queue()
    b = Broker(q)
    await b.find(['HTTPS'], [('192.0.2.1', 8080)], ['DE'], False, True, None, 1)
    item = q.get_nowait()
    assert item.types == {'HTTPS': None} and q.get_nowait() is None
    print(item)
    await b.grab(types='HTTP', limit=1)
    assert 'types' not in q.get_nowait().as_json() and q.get_nowait() is None
asyncio.run(main())
""", encoding='utf-8')
        self.assertEqual(self.cli('run', str(script)), 'http://192.0.2.1:8080\n')

    def test_pin_and_recheck_evidence_and_access(self):
        async def collect():
            q = asyncio.Queue()
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True) as module:
                broker = module.Broker(q)
                self.conn.execute("UPDATE results SET payload=json_set(payload,'$.samples[1].wire.status',403) "
                                  "WHERE proxy='http://192.0.2.1:8080'")
                self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) "
                                  "VALUES ('restricted',?,'basic',1)", (db.endpoint_id('http://192.0.2.2:8080'),))
                self.add(9)
                await broker.grab(types=['HTTPS'], strict=True)
                self.assertIsNone(q.get_nowait())
                self.assertTrue(q.empty())
            await proxybroker.Broker(q, source=self.source, confirm_owner=True).find(types=['HTTPS'], strict=True)
            self.assertEqual(q.get_nowait().host, '192.0.2.9')
            self.assertIsNone(q.get_nowait())
        asyncio.run(collect())

    def test_cursor_tracks_evidence_and_strict_mode(self):
        args = ['-p', 'HTTPS', '--page-size', '1']
        first = json.loads(self.cli('find', '-s', *args))
        args.extend(('--cursor', first['next_cursor']))
        self.cli('find', *args, error='invalid_cursor')
        self.assertIsNone(json.loads(self.cli('grab', '--strict', *args))['next_cursor'])
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.samples[1].headers_sent') "
                          "WHERE proxy='http://192.0.2.2:8080'")
        self.conn.commit()
        self.cli('find', *args, '-s', error='invalid_cursor')

    def test_refuse_unsupported_or_incomplete_requests_with_one_marker(self):
        self.cli('find', '-s', error='unsupported_mode')
        self.cli('find', '-s', '-p', 'SOCKS5H', error='unsupported_mode')
        self.cli('find', '-s', '-p', 'HTTP', 'CONNECT:25', error='invalid_filter')

        async def collect():
            q = asyncio.Queue()
            file = self.home / 'fresh.json'
            file.write_text('[]')
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True) as module:
                for broker in (module.Broker(q), proxybroker.Broker(q, source=self.source, confirm_owner=True),
                               proxybroker.Broker(q, file=file)):
                    for types, strict in ((None, True), (['HTTP'], 1), ([('HTTP', 'High')], True),
                                          (['SOCKS5H'], True), (['HTTPS'], 'false')):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^(unsupported_mode|invalid_filter)$'):
                            await broker.find(types=types, strict=strict)
                        self.assertIsNone(q.get_nowait())
                        self.assertTrue(q.empty())
            with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                await proxybroker.Broker(q, file=file).find(types='HTTP', strict=True)
            self.assertIsNone(q.get_nowait())
            self.assertTrue(q.empty())
        asyncio.run(collect())
