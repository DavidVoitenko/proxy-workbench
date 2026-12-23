"""Existing queue clients can read only the owner's approved local measurements."""
import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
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


ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / 'examples' / 'proxybroker' / 'queue_app.py'


class PrivateBroker(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'PRIVATE', collection_id='col-owner')
        self.conn.execute('UPDATE collections SET revision=3 WHERE id=?', (self.group,))
        config = dict(targets=[dict(url='https://service.invalid/PRIVATE')])
        store_profile(self.conn, 'owned@2', config, revision=2)
        self.now = int(time.time())
        for n in range(1, 13):
            uri = ('https' if n == 2 else 'http') + f'://192.0.2.{n}:8080'
            endpoint = add_candidate(self.conn, uri, collection_id=self.group,
                                     origin={1: 'import', 3: 'public'}.get(n, 'manual'))
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (uri, 'NL' if n == 2 else 'DE'))
            if n == 4:
                self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision,secret_ref) "
                                  "VALUES ('auth',?,'basic',1,'PRIVATE')", (endpoint,))
            payload = dict(endpoint_id=endpoint, check_passed=n != 5, min_target_reliability=1, marker='PRIVATE',
                           checked_at=self.now + {6: 100, 7: -901}.get(n, -5),
                           valid_until=self.now + (-1 if n == 8 else 300 + n))
            store_result(self.conn, ('owned', uri, payload), profile_revision=1 if n == 9 else 2,
                         collection_id=db.PUBLIC_COLLECTION_ID if n == 10 else self.group,
                         access_revision=2 if n == 11 else 1, network_id='other' if n == 12 else 'default')
        self.conn.commit()
        self.options = ['--data', str(self.home), '--collection', self.group, '--collection-revision', '3',
                        '--profile', 'owned', '--profile-revision', '2', '--confirm-owner']
        self.source = proxybroker.PrivateCollection(self.home, self.group, 3, 'owned', 2)
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected network')))

    def cli(self, command, *args, error=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['proxybroker', command, *args])
        self.assertNotIn('PRIVATE', out.getvalue() + err.getvalue())
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
        else:
            self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def test_scopes_and_legacy_script_from_a_real_read_only_database(self):
        info = json.loads(self.cli('scopes', '--data', str(self.home)))
        self.assertEqual(info, dict(collections=[dict(id=self.group, revision=3)],
                                    profiles=[dict(id='owned', revision=2)]))
        files = set(self.home.iterdir())
        command = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'run', *self.options, APP]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=20, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout.splitlines(), ['192.0.2.2 8080 NL', '192.0.2.1 8080 DE'])
        self.assertEqual(files, set(self.home.iterdir()))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_same_checked_subset_and_filters_no_private_fields_or_fallback(self):
        self.assertEqual(self.cli('find', *self.options, '-p', 'http', '-c', 'de'), 'http://192.0.2.1:8080\n')
        rows = json.loads(self.cli('grab', *self.options, '--limit', '1', '--json'))
        self.assertEqual(rows, [dict(host='192.0.2.2', port=8080, scheme='https', country='NL', avg_resp_time=None,
                                     checked_at=self.now-5, valid_until=self.now+302)])
        self.conn.execute("UPDATE membership SET origin='public' WHERE collection_id=?", (self.group,))
        self.conn.commit()
        self.assertEqual(self.cli('grab', *self.options, '--json'), '[]\n')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_require_owner_and_exact_scope_before_output_or_launch(self):
        args = self.options
        self.cli('find', *args[:-1], error='owner_confirmation_required')
        self.cli('run', *args[:-1], str(APP), error='invalid_arguments')
        self.cli('find', *args, '--file', 'PRIVATE', error='invalid_arguments')
        self.cli('grab', *args, '--limit', '1001', error='invalid_limit')
        self.cli('grab', *args, '--page-size', '101', error='invalid_page_size')
        self.cli('grab', *args[:8], '--confirm-owner', error='invalid_scope')
        self.cli('find', *args, '--data', 'https://PRIVATE.invalid', error='invalid_database')
        for index, value, error in ((3, db.PUBLIC_COLLECTION_ID, 'scope_unavailable'),
                                    (5, '2', 'collection_revision_changed'), (7, 'unprofiled', 'invalid_scope'),
                                    (7, 'owned@2', 'invalid_scope'), (9, '1', 'scope_unavailable')):
            with self.subTest(index=index, value=value):
                changed = args.copy()
                changed[index] = value
                self.cli('run', *changed, str(APP), error=error)
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='owned@2'")
        self.conn.commit()
        self.cli('find', *args, error='scope_unavailable')

    def test_reject_cursor_after_filter_scope_or_unseen_result_changes(self):
        page = ['--page-size', '1']
        first = json.loads(self.cli('find', *self.options, *page))
        self.assertEqual([item['host'] for item in first['items']], ['192.0.2.2'])
        page.extend(['--cursor', first['next_cursor']])
        last = json.loads(self.cli('grab', *self.options, *page))
        self.assertEqual([item['host'] for item in last['items']], ['192.0.2.1'])
        self.assertIsNone(last['next_cursor'])
        self.cli('grab', *self.options, *page, '-p', 'HTTP', 'HTTPS', error='invalid_cursor')
        mirror = self.home / 'mirror'
        with closing(db.connect(mirror / db.DB_FILENAME)) as copied:
            self.conn.backup(copied)
        self.cli('grab', '--data', str(mirror), *self.options[2:], *page, error='invalid_cursor')
        self.conn.execute('UPDATE collections SET revision=4 WHERE id=?', (self.group,))
        self.conn.commit()
        self.cli('find', *self.options, *page, error='collection_revision_changed')
        self.options[5] = '4'
        self.cli('find', *self.options, *page, error='invalid_cursor')
        self.conn.execute('UPDATE collections SET revision=3 WHERE id=?', (self.group,))
        self.conn.execute("UPDATE candidate_meta SET country='FR' WHERE proxy='http://192.0.2.1:8080'")
        self.conn.commit()
        self.options[5] = '3'
        self.cli('grab', *self.options, *page, error='invalid_cursor')

    def test_temporary_import_rechecks_access_without_adding_new_addresses(self):
        async def collect():
            queue = asyncio.Queue()
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True) as module:
                broker = module.Broker(queue)
                self.conn.execute("UPDATE membership SET origin='manual' WHERE collection_id=?", (self.group,))
                self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) "
                                  "VALUES ('restricted',?,'basic',1)", (db.endpoint_id('https://192.0.2.2:8080'),))
                self.conn.commit()
                await broker.grab()
                self.assertEqual(queue.get_nowait().host, '192.0.2.1')
                self.assertIsNone(queue.get_nowait())
                self.conn.execute('UPDATE collections SET revision=4 WHERE id=?', (self.group,))
                self.conn.commit()
                with self.assertRaisesRegex(module.BrokerError, 'collection_revision_changed'):
                    await broker.find()
                self.assertIsNone(queue.get_nowait())
                self.assertTrue(queue.empty())
        asyncio.run(collect())

    def test_python_read_again_and_signal_end_even_when_archived(self):
        async def collect():
            queue = asyncio.Queue()
            with self.assertRaisesRegex(proxybroker.BrokerError, 'owner_confirmation_required'):
                proxybroker.Broker(queue, source=self.source, confirm_owner=1)
            with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_source'):
                proxybroker.Broker(queue, source=self.source, file='PRIVATE', confirm_owner=True)
            broker = proxybroker.Broker(queue, source=self.source, confirm_owner=True)
            await broker.grab(limit=1)
            self.assertEqual(queue.get_nowait().host, '192.0.2.2')
            self.assertIsNone(queue.get_nowait())
            self.conn.execute('UPDATE collections SET archived_at=1 WHERE id=?', (self.group,))
            self.conn.commit()
            with self.assertRaisesRegex(proxybroker.BrokerError, 'scope_unavailable'):
                await broker.find()
            self.assertIsNone(queue.get_nowait())
            self.assertTrue(queue.empty())
        asyncio.run(collect())
