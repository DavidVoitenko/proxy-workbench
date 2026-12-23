"""Public CLI recovery of interrupted home creations on an offline Webshare wire."""
import json
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.providers import test_provider_ip175 as home


RECOVER = '--recover-add-ip'
FINISH = f'FINISH 71 42 77 {home.NEW}\n'


class CreationRecovery(unittest.TestCase):
    setUp = home.HomeTests.setUp
    write = home.HomeTests.write
    wait = home.HomeTests.wait
    invoke = home.HomeTests.invoke

    def respond(self, request):
        if request.method == 'GET' and request.url.path == home.AUTH + '77/':
            self.assertEqual(request.headers.get('authorization'), 'Token ' + home.KEY)
            self.assertEqual(request.url.params['plan_id'], '71')
            self.requests.append(('GET', request.url.path))
            return self.before(request) or httpx.Response(200, json=next(r for r in self.rows if r['id'] == 77))
        return home.HomeTests.respond(self, request)

    def recover(self, *extra, phrase=None):
        flags = ('--apply',) if phrase is not None else ()
        return self.invoke(*extra, *flags, mode=RECOVER, apply=False, phrase=phrase or '')

    def interrupt(self, *, receipt=True, applied=True):
        def lose(request):
            if request.method == 'POST' and not receipt:
                if applied:
                    self.rows.append(dict(home.row(77, home.NEW), created_at=home.NOW))
                raise httpx.ReadTimeout(home.KEY)
            if self.writes and request.method == 'GET':
                raise httpx.ReadError('vendor-secret')

        self.before = lose
        code, result = self.invoke()
        self.assertEqual((code, result['state']), (3, 'add_unconfirmed'))
        self.assertEqual(self.writes, [home.ADD])
        self.before = lambda request: None
        self.requests.clear()
        self.state, = self.path.parent.glob('*.home.json')
        self.original = self.state.read_bytes()
        for value in (home.OLD, home.NEW, home.OTHER, home.KEY, str(self.path)):
            self.assertNotIn(value, self.original.decode())
        self.assertEqual(bool(json.loads(self.original)['addition']['receipt']), receipt)

    def test_receipt_allows_only_confirmed_old_id_removal_then_normal_resume(self):
        self.interrupt()
        self.assertEqual(self.recover(), (0, dict(state='preview', remaining=2)))
        self.assertEqual(self.requests.count(('GET', home.AUTH)), 2)
        self.assertEqual(self.state.read_bytes(), self.original)
        self.assertEqual(self.recover(phrase=FINISH.replace('77', '78'))[1]['error'], 'cancelled')
        self.assertTrue(all(method == 'GET' for method, _ in self.requests))
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.recover(phrase=FINISH), (0, dict(state='verified', remaining=1)))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertEqual(self.rows, [home.row(3, home.OTHER), dict(home.row(77, home.NEW), created_at=home.NOW)])
        self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'no_pending_add')
        self.current = home.OLD
        self.assertEqual(self.invoke(phrase=home.RESUME), (0, dict(state='verified', remaining=0)))

    def test_lost_post_same_ip_is_observation_only_even_with_correct_phrase(self):
        self.interrupt(receipt=False)
        for phrase in (None, FINISH):
            self.assertEqual(self.recover(phrase=phrase)[1]['error'], 'add_unproven')
        self.assertEqual(self.requests.count(('GET', home.AUTH)), 4)
        self.assertEqual(self.requests.count(('GET', home.AUTH + '77/')), 2)
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.state.read_bytes(), self.original)
        self.assertEqual(self.writes, [home.ADD])

    def test_missing_add_never_reposts_or_unblocks_claim(self):
        self.interrupt(receipt=False, applied=False)
        self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'add_not_observed')
        self.assertEqual(self.invoke()[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [home.ADD])

    def test_replacement_drift_or_changed_plan_blocks_removal(self):
        self.interrupt()
        for row, change in ((self.rows[0], dict(last_used_at=home.NOW)), (self.rows[1], dict(id=79)),
                            (self.rows[2], dict(id=85)), (self.rows[2], dict(created_at=home.CREATED)),
                            (self.plan, dict(updated_at=home.NOW)), (self.plan, dict(monthly_price=11)),
                            (self.plan, dict(is_unlimited_ip_authorizations=False))):
            with self.subTest(change=change), patch.dict(row, change):
                self.assertEqual(self.recover(phrase=FINISH)[0], 3)
        self.current = home.OLD
        self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'ip_changed')
        self.current = home.NEW
        self.rows.append(home.row(80, home.NEW))
        self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'ambiguous_list')
        self.assertEqual(self.state.read_bytes(), self.original)
        self.assertEqual(self.writes, [home.ADD])

    def test_recheck_after_confirmation_detects_edit_and_lost_removal_settles_once(self):
        self.interrupt()

        def change(request):
            if self.requests.count(('GET', home.AUTH + '77/')) == 2:
                self.rows[0]['last_used_at'] = home.NOW

        self.before = change
        with patch.dict(self.rows[0]):
            self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'state_changed')
        self.assertEqual(self.writes, [home.ADD])

        def lose(request):
            if request.method == 'DELETE':
                self.rows.pop(1)
                raise httpx.ReadTimeout(home.KEY)

        self.before = lose
        self.assertEqual(self.recover(phrase=FINISH)[1]['state'], 'removal_unconfirmed')
        self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'no_pending_add')
        self.assertEqual(self.invoke(mode='--reconcile-ip', apply=False), (0, dict(state='verified', remaining=1)))
        self.assertEqual(self.invoke(mode='--reconcile-ip', apply=False)[1]['error'], 'no_pending_removal')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_modes_rate_limit_and_revocation(self):
        for flag in ('--maintain-ip', RECOVER, '--reconcile-ip', '--watch-ip', '--verify-on-poll',
                     '--interval=60', '--checks=1', '--revoke-ip', '--sync-ip'):
            self.assertEqual(self.recover(flag, phrase=FINISH)[1]['error'], 'invalid_arguments')
        self.assertEqual(self.recover()[1]['error'], 'no_pending_add')
        self.prompt.assert_not_called()
        self.interrupt()
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'})
        self.assertEqual(self.recover()[1]['wait_seconds'], 900)
        self.now += 60
        self.requests.clear()
        self.assertEqual(self.recover(phrase=FINISH)[1]['wait_seconds'], 840)
        self.now += 841
        self.invoke(mode='--revoke-ip', apply=False)
        self.assertEqual(self.recover(phrase=FINISH)[1]['error'], 'revoked')
        self.assertFalse(self.requests)
        self.assertEqual(self.writes, [home.ADD])
