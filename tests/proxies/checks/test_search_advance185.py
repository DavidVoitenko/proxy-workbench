"""An explicit private CLI advance consumes the original allowance only once."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find_plan
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile


class AdvanceSearch(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.plan = str(folder / 'personal.plan')
        self.work = self.enterContext(proxytool.Workbench(folder / 'data'))
        self.conn = self.work.conn
        self.group = db.create_collection(self.conn, 'Local')
        config = proxytool.validate_targets([dict(url='http://127.0.0.1:8080/', contains='healthy')],
                                            SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        store_profile(self.conn, 'personal', config)
        self.addresses = [f'http://127.0.0.1:{port}' for port in range(10001, 10007)]
        for address in reversed(self.addresses):
            add_candidate(self.conn, address, collection_id=self.group, origin='import')
        self.checked = []
        self.good = {self.addresses[0], self.addresses[2], self.addresses[3]}
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))
        self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError))

    def client(self, proxy, config):
        async def answer(request):
            self.checked.append(proxy)
            return httpx.Response(200, content=b'healthy' if proxy in self.good else b'missing')

        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def cli(self, expected, *args):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(['quick-find', '--data', str(self.work.data), '--json', *args])
        self.assertEqual(code, expected, (out.getvalue(), err.getvalue()))
        return json.loads(err.getvalue() if code == 2 else out.getvalue())

    def first(self, *args, expected=1):
        return self.cli(expected, '--plan', self.plan, '--collection', self.group, '--profile', 'personal',
                        '--profile-revision', '1', '--want', '2', '--workers', '1', '--rate', '100',
                        '--max-items', '2', *args)

    def resume(self, expected, *args):
        return self.cli(expected, '--resume', self.plan, *args)

    def test_only_the_shortfall_is_checked_and_a_stale_approval_does_nothing(self):
        first = self.first('--max-requests', '5')
        self.assertTrue(first['can_advance'])
        self.assertFalse(first['can_resume'])
        self.assertEqual(self.resume(1)['items'], first['items'])
        self.assertCountEqual(self.checked, self.addresses[:2])
        result = self.resume(0, '--advance', first['job_id'])
        self.assertEqual((result['requests'], result['budget_remaining']['requests']), (3, 2))
        self.assertEqual((result['found'], result['eligible'], result['checked']), (2, 4, 3))
        self.assertIn(self.addresses[0], [item['proxy'] for item in result['items']])
        self.assertNotEqual(first['job_id'], result['job_id'])
        self.assertEqual(self.resume(2, '--advance', first['job_id'])['error'], 'stale_advance')
        self.assertEqual(self.resume(0)['items'], result['items'])
        self.assertEqual(len(self.checked), 3)

    def test_no_new_members_public_entries_or_changed_access_and_no_expired_result(self):
        first = self.first()
        new = 'http://127.0.0.1:10009'
        add_candidate(self.conn, new, collection_id=self.group, origin='manual')
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(self.addresses[4]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.addresses[5]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',1) WHERE proxy=?",
                          (self.addresses[0],))
        result = self.resume(0, '--advance', first['job_id'])
        self.assertEqual([item['proxy'] for item in result['items']], self.addresses[2:4])
        self.assertCountEqual(self.checked, self.addresses[:4])
        self.assertFalse(result['can_advance'])
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(self.addresses[0]),))
        self.assertEqual(self.resume(2)['error'], 'plan_membership_or_access_changed')

    def test_crash_after_authorization_and_repeated_command_cannot_reset_budget(self):
        self.good.clear()
        first = self.first('--max-requests', '3')
        with patch.object(quick_find_plan._Pass, 'execute', side_effect=KeyboardInterrupt):
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = __main__.main(['quick-find', '--data', str(self.work.data), '--resume', self.plan,
                                      '--advance', first['job_id']])
            self.assertEqual(code, 130)
        self.assertEqual(self.resume(2, '--advance', first['job_id'])['error'], 'stale_advance')
        self.assertEqual(len(self.checked), 2)
        result = self.resume(1)
        self.assertEqual((result['requests'], result['budget_remaining']['requests']), (3, 0))
        self.assertFalse(result['can_advance'])
        self.resume(2, '--advance', result['job_id'])
        self.assertEqual(len(self.checked), 3)

    def test_revisions_pending_cooldown_and_strict_approval(self):
        pending = self.first('--plan-only', expected=0)
        key = pending['job_id']
        for args in [(key,), (key + ' ',), (key, '--advance', key), (key, '--max-items', '4')]:
            self.resume(2, '--advance', *args)
        self.assertFalse(self.checked)
        self.resume(1)
        store = self.work.jobs()
        state = store.checkpoint(key, 'execution')['state']
        store.save_checkpoint(key, 'execution', dict(state, next_attempt_at=time.time() + 100))
        self.resume(2, '--advance', key)
        store.save_checkpoint(key, 'execution', state)
        self.conn.execute("UPDATE collections SET revision=revision+1 WHERE id=?", (self.group,))
        self.resume(2, '--advance', key)
        self.conn.execute("UPDATE profiles SET revision=2 WHERE id='personal'")
        self.resume(2, '--advance', key)
        self.assertCountEqual(self.checked, self.addresses[:2])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)

    def test_multiple_queues_and_end_of_collection(self):
        self.good.clear()
        first = self.first()
        second = self.resume(1, '--advance', first['job_id'])
        third = self.resume(1, '--advance', second['job_id'])
        self.assertEqual((third['requests'], third['checked'], third['can_advance']), (6, 6, False))
        self.resume(2, '--advance', third['job_id'])
        self.assertCountEqual(self.checked, self.addresses)
