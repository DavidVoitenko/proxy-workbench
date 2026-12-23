"""Private session refresh with real desk approvals and a recording controller."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from proxy_workbench.base import secrets
from proxy_workbench.vpn.controller import Controller, ControllerError, UpdateStatus
from proxy_workbench.vpn.exits import Source, VpnError
from proxy_workbench.vpn.personal import MAX_AGE, PersonalPool
from proxy_workbench.vpn.pool_update import PoolStopRequired, refresh
from tests.support.offline_guard import offline_network


class RefreshTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.pool = PersonalPool(self.desk, clock=lambda: self.now)
        self.controller = Mock(spec=Controller)
        self.controller.replace.return_value = UpdateStatus.APPLIED
        text = ('https://alice:private-one@first.invalid:8080\n'
                'socks5h://bob:private-two@second.invalid:1080\n'
                'http://third.invalid:8123')
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        items = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.first, self.second, self.other = items
        self.record(self.first, age=120)
        self.record(self.second, age=60)
        self.record(self.other)

    def record(self, item, status='passed', observation='passed', *, age=0):
        key = (item['id'], item['revision'])
        last = self.__dict__.setdefault('_last_recorded_at', {})
        previous = last.get(key)
        now = time.time()
        at = now - age
        deadline = time.monotonic() + 1.0
        while previous is not None and at <= previous and time.monotonic() < deadline:
            time.sleep(0.001)
            now = time.time()
            at = now - age
        self.now = now
        last[key] = at
        conn = self.desk._db['session']
        with self.desk.lock, conn:
            self.assertTrue(personal_history.record(conn, item['id'], item['revision'],
                                                    'https://service.invalid/ready', observation, 10, at))
            conn.execute('UPDATE personal SET checked_at=?, status=? WHERE id=? AND revision=?',
                         (at, status, item['id'], item['revision']))

    def approve(self, *items):
        rows = [{key: item[key] for key in ('id', 'revision', 'storage')} for item in items]
        self.pool.approve(rows, confirm=True)

    def applied(self):
        self.assertIs(refresh(self.pool, self.controller), UpdateStatus.APPLIED)
        exits, = self.controller.replace.call_args.args
        self.assertTrue(all(item.source is Source.OWNER_APPROVED for item in exits))
        self.assertEqual(self.pool.resolve(), exits)
        return exits

    def stop(self, *, calls=0):
        self.controller.reset_mock()
        with self.assertRaises(PoolStopRequired) as caught:
            refresh(self.pool, self.controller)
        self.assertIsInstance(caught.exception, VpnError)
        self.assertEqual(caught.exception.code, 'pool_stop_required')
        self.assertIsNone(caught.exception.__context__)
        self.assertEqual(self.controller.replace.call_count, calls)
        with self.assertRaisesRegex(VpnError, 'approval_required'):
            self.pool.resolve()

    def test_only_selected_records_in_approval_order_and_no_implicit_recovery(self):
        self.approve(self.second, self.first)
        selected = self.pool.resolve()
        self.assertEqual(self.applied(), selected)
        self.record(self.first, *personal_check._outcome({}, None, {}, 'proxy_error'))
        self.assertEqual(self.applied(), selected[:1])
        self.record(self.first)
        self.assertEqual(self.applied(), selected[:1])
        self.approve(self.second, self.first, self.other)
        self.assertEqual(len(self.applied()), 3)

    def test_stale_member_then_empty_pool_even_with_fresh_unselected_record(self):
        self.approve(self.first, self.second)
        second = self.pool.resolve()[1]
        self.now += MAX_AGE - 90
        self.assertEqual(self.applied(), [second])
        self.now += 60
        self.stop()
        self.assertEqual([row['id'] for row in self.pool.candidates()], [self.other['id']])

    def test_rotation_with_a_new_pass_still_needs_explicit_approval(self):
        self.approve(self.first, self.second)
        first, second = self.pool.resolve()
        rows = self.desk.handle('rotate', dict(ids=[self.first['id']], password='new-private'))['items']
        updated = next(row for row in rows if row['id'] == self.first['id'])
        self.assertGreater(updated['revision'], self.first['revision'])
        self.record(updated)
        self.assertEqual(self.applied(), [second])
        self.approve(updated)
        new, = self.applied()
        self.assertEqual(first.id, new.id)
        self.assertEqual(new.entry.password, 'new-private')

    def test_same_revision_and_credentials_in_another_vault_do_not_transfer_consent(self):
        self.approve(self.first, self.second)
        old = self.desk._session
        self.addCleanup(old.close)
        replacement = secrets.SessionVault()
        self.desk._session = replacement
        for ref in old.refs():
            replacement.stage(ref, old.get(ref))
            replacement.mark_ready(ref)
        self.stop()
        self.approve(self.first, self.second)
        self.assertEqual(len(self.applied()), 2)

    def test_local_rule_removes_only_the_disallowed_member(self):
        self.approve(self.first, self.second)
        second = self.pool.resolve()[1]
        (self.home / 'denylist.txt').write_text('https://first.invalid:8080\n', encoding='utf-8')
        self.assertEqual(self.applied(), [second])

    def test_service_refusals_and_unknown_failures_never_switch_to_another_exit(self):
        for sample in ({'status': 403}, {'status': 429}, {'status': 503}, {'status': 500},
                       {'outcome': 'verification_required'}, {'error': 'CONTENT_MISMATCH'}, {}):
            with self.subTest(sample=sample):
                self.record(self.first)
                self.approve(self.first, self.second)
                self.record(self.first, *personal_check._outcome(sample, None, {}, None))
                self.stop()

    def test_absent_revoked_or_empty_approval_never_reaches_controller(self):
        self.stop()
        self.approve(self.first)
        self.pool.revoke()
        self.stop()
        self.approve(self.first)
        self.desk.handle('delete', dict(ids=[self.first['id']]))
        self.stop()

    def test_other_thread_can_revoke_while_controller_is_waiting(self):
        self.approve(self.first)
        completed = []

        def replace(exits):
            worker.submit(self.pool.revoke).result(timeout=2)
            completed.append(True)
            return UpdateStatus.APPLIED

        with ThreadPoolExecutor(max_workers=1) as worker:
            self.controller.replace.side_effect = replace
            self.stop(calls=1)
        self.assertEqual(completed, [True])

    def test_reapproval_or_freshness_loss_while_replacing_overrides_success(self):
        def expire():
            self.now += MAX_AGE

        for action in (lambda: self.approve(self.first), expire):
            with self.subTest(action=action):
                self.approve(self.first)
                self.controller.replace.side_effect = lambda exits: action() or UpdateStatus.APPLIED
                self.stop(calls=1)

    def test_rollback_unknown_result_and_controller_errors_require_stop_without_retry(self):
        for result in (UpdateStatus.ROLLED_BACK, 'applied', True, None, ControllerError('rollback_failed'),
                       RuntimeError('private-one@first.invalid')):
            with self.subTest(result=result):
                self.record(self.first)
                self.approve(self.first, self.second)
                self.record(self.first, 'timeout', 'proxy_timeout')
                self.controller.replace.side_effect = [result]
                self.stop(calls=1)
