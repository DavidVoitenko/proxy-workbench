"""Reconcile a lost home removal through the CLI. All Webshare replies are synthetic."""
import json
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.providers import test_provider_ip175 as home


class ReconcileTests(unittest.TestCase):
    setUp = home.HomeTests.setUp
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait
    invoke = home.HomeTests.invoke

    def reconcile(self, *extra):
        return self.invoke(*extra, mode='--reconcile-ip', apply=False, phrase='')

    def interrupt(self, *, completed=True):
        def lose_reply(request):
            if request.method == 'DELETE':
                if completed:
                    self.rows.pop(1)
                raise httpx.ReadTimeout('vendor-secret')

        self.before = lose_reply
        code, result = self.invoke()
        self.assertEqual((code, result['state']), (3, 'removal_unconfirmed'))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.before = lambda request: None
        self.state, = self.path.parent.glob('*.home.json')
        self.pending = self.state.read_bytes()
        self.assertEqual(json.loads(self.pending)['ids'], [42])
        for value in (home.OLD, home.NEW, home.OTHER, home.KEY, str(self.path)):
            self.assertNotIn(value, self.pending.decode())

    def test_completed_delete_reconciles_once_without_provider_writes_or_reusable_consent(self):
        self.interrupt()
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.requests.clear()
        self.assertEqual(self.reconcile(), (0, dict(state='verified', remaining=1)))
        self.assertEqual(self.requests.count(('GET', home.AUTH)), 2)
        self.assertIn(('GET', home.AUTH + '77/'), self.requests)
        self.assertTrue(all(method == 'GET' for method, _ in self.requests))
        self.assertEqual(json.loads(self.state.read_bytes())['ids'], [42, 77])
        self.assertEqual(self.reconcile()[1]['error'], 'no_pending_removal')
        self.current = home.OLD
        self.assertEqual(self.invoke()[1]['error'], 'cancelled')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertEqual(self.invoke(phrase=home.RESUME), (0, dict(state='verified', remaining=0)))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])

    def test_lost_final_get_at_move_limit(self):
        def lose_read(request):
            if len(self.writes) == 2 and request.method == 'GET':
                raise httpx.ReadError(home.KEY)

        self.write(max_moves=1)
        self.before = lose_read
        self.assertEqual(self.invoke(phrase=home.APPROVE.replace('42 2', '42 1'))[0], 3)
        self.before = lambda request: None
        self.assertEqual(self.reconcile(), (0, dict(state='verified', remaining=0)))
        self.assertEqual(self.invoke()[1]['error'], 'move_limit')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_incomplete_delete_remains_blocked(self):
        self.interrupt(completed=False)
        self.assertEqual(self.reconcile()[0], 3)
        self.assertEqual(self.state.read_bytes(), self.pending)
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_lost_post_cannot_adopt_an_existing_destination(self):
        def lose_post(request):
            if request.method == 'POST':
                self.rows[1] = home.row(77, home.NEW)
                raise httpx.ReadError(home.KEY)

        self.before = lose_post
        self.assertEqual(self.invoke()[0], 3)
        self.assertEqual(self.reconcile()[1]['error'], 'no_pending_removal')
        self.prompt.assert_called_once()
        self.assertEqual(self.writes, [home.ADD])

    def test_concurrent_list_edit_changed_plan_or_wrong_network_never_adopted(self):
        self.interrupt()
        for target, change in ((self.rows[0], dict(last_used_at=home.NOW)),
                               (self.rows[1], dict(id=79)), (self.rows[1], dict(created_at=home.CREATED)),
                               (self.plan, dict(monthly_price=11)), (self.plan, dict(updated_at=home.NOW))):
            with self.subTest(change=change), patch.dict(target, change):
                self.assertEqual(self.reconcile()[0], 3)
                self.assertEqual(self.state.read_bytes(), self.pending)
        self.current = home.OLD
        self.assertEqual(self.reconcile()[0], 3)
        self.current = home.NEW

        def change_during_get(request):
            if request.url.path == home.AUTH + '77/':
                self.rows[0]['id'] = 51

        self.before = change_during_get
        self.assertEqual(self.reconcile()[1]['error'], 'state_changed')
        self.assertEqual(self.state.read_bytes(), self.pending)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_concurrent_local_edit_survives(self):
        self.interrupt()
        changed = self.pending + b' '

        def edit(request):
            if request.url.path == home.AUTH + '77/':
                self.state.write_bytes(changed)

        self.before = edit
        self.assertEqual(self.reconcile()[0], 3)
        self.assertEqual(self.state.read_bytes(), changed)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_backoff_survives_restart_and_revocation_prevents_recovery(self):
        self.interrupt()
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'})
        self.assertEqual(self.reconcile()[1]['wait_seconds'], 900)
        self.now += 60
        self.requests.clear()
        self.assertEqual(self.reconcile()[1]['wait_seconds'], 840)
        self.now += 841
        self.assertEqual(self.invoke(mode='--revoke-ip', apply=False)[0], 0)
        self.assertEqual(self.reconcile()[1]['error'], 'revoked')
        self.assertFalse(self.requests)

    def test_only_standalone_with_matching_private_claim(self):
        for extra in ('--reconcile-ip', '--apply', '--maintain-ip', '--watch-ip', '--revoke-ip', '--sync-ip',
                      '--checks=2', '--interval=60'):
            self.assertEqual(self.reconcile(extra)[1]['error'], 'invalid_arguments')
        self.assertEqual(self.reconcile()[1]['error'], 'no_pending_removal')
        self.prompt.assert_not_called()
        self.interrupt()
        marker, = self.path.parent.glob('*.sync.json')
        marker.write_text('{}')
        self.assertEqual(self.reconcile()[1]['error'], 'invalid_home_state')
        self.prompt.assert_called_once()
