"""Use a legacy address list only to narrow offline, owner-approved results."""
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


class AddressSelection(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.file = self.home / 'fresh.json'
        self.selection = self.home / 'addresses.txt'
        self.selection.write_bytes(b'192.0.2.2:8080\r\n192.0.2.1:8080\r\n192.0.2.3:8080\r\n')
        now = int(time.time())
        row = dict(country='DE', checked_at=now - 10, valid_until=now + 300,
                   latency_ms=125, min_target_reliability=1)
        self.rows = [dict(row, proxy='http://192.0.2.1:8080'),
                     dict(row, proxy='https://192.0.2.1:8080', latency_ms=75),
                     dict(row, proxy='http://192.0.2.2:8080', country='NL', latency_ms=50),
                     dict(row, proxy='http://192.0.2.3:8080', valid_until=now - 1),
                     dict(row, proxy='socks5h://[2001:db8::1]:1080', latency_ms=1)]
        self.file.write_text(exportsvc.render_current_results(self.rows, 'json'), encoding='utf-8')

    def cli(self, *args, error=None):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(['proxybroker', *map(str, args)])
        self.assertNotIn('PRIVATE', out.getvalue() + err.getvalue())
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
        else:
            self.assertEqual(err.getvalue(), '')
            return out.getvalue()

    def test_intersect_before_sort_limit_and_deduplication(self):
        args = ['--file', self.file, '-i', self.selection]
        self.assertEqual(self.cli('find', *args).splitlines(), [row['proxy'] for row in self.rows[:3]])
        self.assertEqual(self.cli('grab', *args, '--sort', 'speed', '-l', '1'), 'http://192.0.2.2:8080\n')
        self.selection.write_text('https://192.0.2.1:8080\nhttps://192.0.2.1:8080\nmissing.invalid:80')
        self.assertEqual(self.cli('find', *args), 'https://192.0.2.1:8080\n')
        self.assertEqual(self.cli('grab', *args, '-p', 'HTTP'), '')
        self.selection.write_bytes(b'')
        self.assertEqual(self.cli('find', *args, '--json'), '[]\n')

    def test_resume_matches_pairs_and_text_but_requires_same_addresses(self):
        async def first_page():
            queue = asyncio.Queue()
            broker = proxybroker.Broker(queue, file=self.file)
            data = [('192.0.2.1', '8080'), ('192.0.2.2', 8080), '192.0.2.3:8080\n']
            cursor = await broker.find(data=data, page_size=1)
            self.assertEqual(str(queue.get_nowait()), self.rows[0]['proxy'])
            self.assertIsNone(queue.get_nowait())
            await broker.grab(data=[('2001:db8::1', 1080)])
            self.assertEqual(str(queue.get_nowait()), self.rows[4]['proxy'])
            self.assertIsNone(queue.get_nowait())
            return cursor

        args = ['grab', '--file', self.file, '--cursor', asyncio.run(first_page()), '--page-size', '10']
        self.cli(*args, error='invalid_cursor')
        page = json.loads(self.cli(*args, '--input-file', self.selection))
        self.assertEqual([r['scheme'] for r in page['items']], ['https', 'http'])
        self.assertIsNone(page['next_cursor'])
        self.selection.write_text('192.0.2.1:8080\n192.0.2.2:8080')
        self.cli(*args, '-i', self.selection, error='invalid_cursor')

    def test_existing_script_cannot_expand_launch_filter(self):
        script = self.home / 'consumer.py'
        script.write_text("""import asyncio
from proxybroker import Broker
async def main():
    q = asyncio.Queue()
    b = Broker(q)
    await b.find(['HTTP'], ['192.0.2.2:8080', '192.0.2.1:8080'], ['DE'])
    print(q.get_nowait())
    assert q.get_nowait() is None
    await b.grab(data=['[2001:db8::1]:1080'])
    assert q.get_nowait() is None
asyncio.run(main())
""", encoding='utf-8')
        self.assertEqual(self.cli('run', '--file', self.file, '--confirm-owner', '-i', self.selection, script),
                         'http://192.0.2.1:8080\n')

    def test_private_source_rechecks_membership_and_never_admits_public_rows(self):
        conn = self.enterContext(proxytool.Workbench(self.home)).conn
        group = db.create_collection(conn, 'Local', collection_id='col-owner')
        store_profile(conn, 'owned@2', dict(targets=[dict(url='https://service.invalid/')]), revision=2)
        for index in (0, 2):
            uri = self.rows[index]['proxy']
            endpoint = add_candidate(conn, uri, collection_id=group, origin='public' if index else 'manual')
            payload = dict(self.rows[index], endpoint_id=endpoint, check_passed=True)
            store_result(conn, ('owned', uri, payload), profile_revision=2, collection_id=group)
        conn.commit()
        options = ['--data', self.home, '--collection', group, '--collection-revision', '1', '--profile', 'owned',
                   '--profile-revision', '2', '--confirm-owner', '-i', self.selection]
        self.assertEqual(self.cli('find', *options), 'http://192.0.2.1:8080\n')

        async def collect():
            source = proxybroker.PrivateCollection(self.home, group, 1, 'owned', 2)
            with proxybroker.local_proxybroker(source=source, confirm_owner=True) as module:
                q = asyncio.Queue()
                broker = module.Broker(q)
                conn.execute("UPDATE membership SET origin='public' WHERE collection_id=?", (group,))
                conn.commit()
                await broker.find(data=self.selection.read_text())
                self.assertIsNone(q.get_nowait())
                self.assertTrue(q.empty())

        asyncio.run(collect())
        self.assertEqual(conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_malformed_selection_never_returns_partial_rows_or_runs_script(self):
        script = self.home / 'never.py'
        script.write_text('raise AssertionError("script started")')
        args = ['run', '--file', self.file, '--confirm-owner', '-i']
        self.cli(*args, 'https://PRIVATE.invalid/list', script, error='invalid_file')
        self.cli(*args, self.selection, '-i', self.selection, script, error='invalid_arguments')
        for bad in (b'http://user:PRIVATE@owner.invalid:8080', b'\xff', b'http://owner.invalid:8080/?x=PRIVATE'):
            self.selection.write_bytes(b'192.0.2.1:8080\n' + bad)
            self.cli(*args, self.selection, script, error='invalid_filter')

        async def collect():
            q = asyncio.Queue()
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (module.Broker(q), proxybroker.Broker(q, file=self.file)):
                    for bad in (['192.0.2.1:8080', ('owner.invalid', True)], ['192.0.2.1:8080'] * 1001,
                                ['192.0.2.1:8080', 'PRIVATE'], self.selection):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^(unsupported_mode|invalid_filter)$'):
                            await broker.find(data=bad)
                        self.assertIsNone(q.get_nowait())
                        self.assertTrue(q.empty())
                    await broker.grab(data=[])
                    self.assertIsNone(q.get_nowait())

        asyncio.run(collect())
