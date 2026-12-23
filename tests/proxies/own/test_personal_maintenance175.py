"""Private manual checks against a simulated service, without real DNS or sockets."""
import asyncio
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check, recovery as personal_recovery
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


TARGET = 'https://service.invalid/health'


class PersonalMaintenance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open_desk()
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def add(self, hosts='abcdef', storage='session'):
        text = '\n'.join(f'http://{host}.invalid:{8100+i}' for i, host in enumerate(hosts))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage=storage))['items']
        self.ids = [row['id'] for row in rows]
        return rows

    def check(self, results, *, target=TARGET, token=None, keep=False, workers=1, **fields):
        self.calls = []

        def client(endpoint, address, auth, settings):
            async def handle(request):
                index = endpoint.port - 8100
                self.calls.append((index, str(request.url)))
                reply = results[index]
                if isinstance(reply, Exception):
                    raise reply
                if callable(reply):
                    return await reply()
                return httpx.Response(reply) if isinstance(reply, int) else reply
            return httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)

        body = dict(token=token, confirm=True) if token else dict(ids=self.ids, keep_remaining=keep)
        with patch.object(personal_check, 'private_client', side_effect=client):
            self.desk.handle('check-resume' if token else 'check', dict(body, target=target, **fields),
                             launch_limits=dict(workers=workers, rate=10))
            self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        return view

    def test_equal_clock_values_keep_import_order(self):
        with patch('time.time', return_value=1800000000.0):
            rows = self.add('abcdefgh')
        self.assertEqual([row['proxy'] for row in rows],
                         [f'http://{host}.invalid:{8100+i}' for i, host in enumerate('abcdefgh')])

    def test_only_unfinished_entries_resume_and_previous_history_survives(self):
        self.add(storage='system')
        before = self.check([200] * 6)
        stopped = self.check([200, 407, 502, 502, 502, 200], keep=True)
        self.assertEqual(self.calls, [(i, TARGET) for i in range(5)])
        self.assertEqual(stopped['progress']['error'], 'target_unavailable')
        self.assertEqual(stopped['progress']['target_pause'], 502)
        self.assertEqual(stopped['progress']['repeated_status'], 502)
        self.assertEqual(stopped['progress']['checked'], 2)
        self.assertEqual(stopped['items'][1]['status'], 'auth_required')
        self.assertEqual(stopped['items'][2:], before['items'][2:])
        self.desk.close()
        self.open_desk()
        plan, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(plan['pending'], 4)
        self.assertIsNone(self.desk.worker)
        with self.assertRaisesRegex(personal.PersonalError, 'check_profile_changed'):
            self.check([], token=plan['token'], target=TARGET + '/other')
        self.assertEqual(self.calls, [])
        finished = self.check([200] * 6, token=plan['token'])
        self.assertEqual(self.calls, [(i, TARGET) for i in range(2, 6)])
        self.assertEqual(finished['items'][:2], stopped['items'][:2])
        self.assertEqual(finished['saved_checks'], [])

    def test_explicit_cooldown_stops_immediately_and_keeps_uncommitted_errors(self):
        rows = self.add()
        reply = httpx.Response(503, headers={'Retry-After': '60', 'X-Private': 'fixture-marker'})
        view = self.check([504, 504, reply])
        self.assertEqual(self.calls, [(i, TARGET) for i in range(3)])
        self.assertEqual(view['progress']['target_pause'], 503)
        self.assertNotIn('repeated_status', view['progress'])
        self.assertNotIn('fixture-marker', str(view))
        self.assertGreater(view['remaining']['retry_at'], time.time())
        self.assertEqual(view['remaining']['pending'], 6)
        self.assertEqual(view['items'], rows)
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.check([], token=view['remaining']['token'])
        self.assertEqual(self.calls, [])

    def test_single_delayed_gateway_refusal_survives_restart(self):
        self.add(storage='system')
        view = self.check([httpx.Response(502, headers={'Retry-After': '120'})], keep=True)
        self.assertEqual(self.calls, [(0, TARGET)])
        self.assertEqual(view['progress']['target_pause'], 502)
        self.assertNotIn('repeated_status', view['progress'])
        self.desk.close()
        self.open_desk()
        plan, = self.desk.handle('list', {})['saved_checks']
        self.assertGreater(plan['retry_at'], time.time())
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.check([], token=plan['token'])
        self.assertEqual(self.calls, [])

    def test_matching_gateway_errors_on_first_run_keep_inflight_success(self):
        rows = self.add()
        ready = asyncio.Event()

        async def late_success():
            await asyncio.wait_for(ready.wait(), 2)
            return httpx.Response(200)

        async def last_error():
            ready.set()
            return httpx.Response(504)

        view = self.check([late_success, 504, 504, last_error, 200, 200], workers=4)
        self.assertEqual(self.calls, [(i, TARGET) for i in range(4)])
        self.assertEqual(view['progress']['target_pause'], 504)
        self.assertEqual(view['remaining']['pending'], 5)
        self.assertEqual(view['items'][0]['status'], 'passed')
        self.assertEqual(view['items'][1:], rows[1:])

    def test_same_host_mixed_status_tunnel_refusal_and_plain_http_do_not_confirm(self):
        self.add('aaabcdef')
        for replies, site in (
            ([502, 502, 502, 200, 504, 504, 502, 502], TARGET),
            ([502, 502, 502, 502, httpx.ProxyError('502 refused'), 502, 502, 407], TARGET),
            ([504] * 8, 'http://service.invalid/health'),
        ):
            with self.subTest(site=site, replies=replies):
                view = self.check(replies, target=site)
                self.assertEqual(view['progress']['checked'], 8)
                self.assertNotIn('error', view['progress'])
                self.assertIsNone(view['remaining'])
                self.assertEqual(view['items'][0]['history']['sites'][0]['status'], 'service_error')
                self.assertEqual(view['items'][0]['history']['failure_streak'], 0)

    def test_unverified_references_stay_pending_without_replacing_history(self):
        rows = self.add()
        view = self.check([504] * 6, reference=dict(sha256='a' * 64, bytes=42))
        self.assertEqual(view['progress']['reference_skipped'], 3)
        self.assertEqual(view['remaining']['pending'], 6)
        self.assertEqual(view['items'], rows)

    def test_expired_evidence_and_silence_cannot_confirm_a_target_failure(self):
        window = personal_recovery.NetworkWindow([], None, resuming=True)
        row = personal_recovery.Receipt('id', 1, 'session', 0, 'failed')
        with patch.object(personal_recovery.time, 'monotonic', side_effect=[0, 20, 61, 62, 63]):
            self.assertEqual(window.observe('a', row, False, 502), [])
            self.assertEqual(window.observe('b', row, False, 502), [])
            self.assertEqual(window.observe('c', row, False, 502), [row])
            self.assertEqual(window.observe('d', row, True), [row, row])
            self.assertEqual(window.observe('e', row, False, 502), [row])
        self.assertFalse(window.paused)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class MaintenancePanel(unittest.TestCase):
    def test_repeated_error_is_explained_and_resume_uses_the_same_target(self):
        from tests.web.test_personal_ui import HARNESS, SCRIPT
        from tests.support.web_support import node_ok, panel_script
        node_ok(HARNESS + panel_script(SCRIPT) + r"""
(async () => {
  const progress = {checked:0,total:3,error:'target_unavailable',target_pause:502,repeated_status:502};
  answer({...data,progress,remaining:{pending:3,total:3,token:'unfinished'}});
  await click('My proxies');
  assert.match(root.textContent, /HTTP 502/);
  assert.match(root.textContent, /three different proxy hosts/);
  const target = 'https://service.invalid/health';
  byType('url')[0].value = target;
  assert.equal(calls.length, 1);
  answer({started:true});
  await click('Continue unfinished checks');
  assert.deepEqual(calls.at(-1),['/api/personal/check-resume',{target,token:'unfinished',confirm:true}]);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
