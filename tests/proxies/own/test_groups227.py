"""Private client-only rechecks through the owner API and offline TLS echo servers."""
import asyncio
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.proxies.providers import test_groupproxy214 as clients
from tests.proxies.checks import test_teams218 as tls
from tests.proxies.own import test_vaultqueue213 as saved


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class ClientChecks(unittest.TestCase):
    setUp = saved.SavedGroup.setUp
    post = saved.SavedGroup.post
    observe = saved.SavedGroup.observe

    def save(self, plan, selection):
        old = self.post('start-group-port', port=clients.spare_port(), batch=plan['batch'],
                        profiles=selection, remember=plan['slot'], confirm=True)
        self.post('stop-group-port', confirm=True, binding=old['binding'])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        return old

    def subset(self):
        self.desk.handle('profile-save', tls.PROFILE)
        plan = clients.fixture(self)
        self.save(plan, plan['exits'][::2])
        return self.post('open-group')

    @staticmethod
    def request(plan):
        return dict(batch=plan['batch'], resume=plan['slot'], approval=plan['approval'],
                    confirm=True, profile=plan['profiles'][0]['token'])

    def resume(self, plan, status=200):
        assigned = {p['line'] for p in plan['clients']['profiles']}
        return self.post('start-group-port', status, port=plan['clients']['port'], batch=plan['batch'],
                         profiles=[p for p in plan['exits'] if p['line'] in assigned],
                         resume=plan['slot'], confirm=True)

    def finish(self, plan, run):
        self.desk.worker.join(6)
        self.assertFalse(self.desk.running)
        data = self.post('group-progress', batch=plan['batch'], run=run['run'])
        self.assertIsNone(self.desk.listener)
        return data

    def test_real_tls_country_change_then_complete_new_review_and_new_passwords(self):
        plan = tls.prepare(self)
        old = self.save(plan, plan['exits'])
        for ip in (echo.IP_A, echo.IP_B):
            plan = self.post('open-group')
            self.a.answers.append((200, echo.IP_A.encode()))
            self.b.answers.append((200, ip.encode()))
            run = self.post('check-group', **self.request(plan))
            data = self.finish(plan, run)
            self.assertEqual((data['passed'], data['checked']), (2, 2))
            self.resume(plan, 409)
            fresh = self.post('review-group', batch=plan['batch'])
            if ip == echo.IP_A:
                self.assertTrue(fresh['resume_blocked'])
                self.resume(fresh, 409)
                self.assertIsNone(self.desk.listener)
        self.assertNotIn('resume_blocked', fresh)
        self.assertEqual([len(server.requests) for server in (self.a, self.b)], [3, 3])
        current = self.resume(fresh)
        for before, after in zip(old['profiles'], current['profiles'], strict=True):
            self.assertEqual(before['username'], after['username'])
            self.assertNotEqual(before['password'], after['password'])
            self.assertIn(b' 407 ', clients.http(self, current['port'], before).recv(4096))
        self.post('stop-group-port', confirm=True, binding=current['binding'])

    def test_exact_subset_and_interval_skip_remains_blocked_after_unlock(self):
        self.desk.handle('profile-save', dict(tls.PROFILE, interval_min=60))
        plan = clients.fixture(self)
        self.save(plan, plan['exits'][::2])
        self.observe(self.rows[2], code='GB', age=1, target=tls.PROFILE['target'])
        plan = self.post('open-group')
        measurement = personal_check._Measurement(('passed', 15, 'DE', 'passed', 0, 4))
        measurement.country_evidence = ('confirmed', 'DE', 'DE')
        with patch.object(personal_check, 'check_one', return_value=measurement) as check:
            run = self.post('check-group', **self.request(plan))
            data = self.finish(plan, run)
        self.assertEqual([(r['line'], r['status']) for r in data['rows']], [(1, 'passed'), (3, 'skipped')])
        self.assertEqual(check.await_count, 1)
        self.assertEqual(check.await_args.args[1].id, self.rows[0]['id'])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        fresh = self.post('open-group')
        self.assertTrue(fresh['resume_blocked'])
        self.assertEqual(len(fresh['exits']), 3)
        self.resume(fresh, 409)
        self.assertIsNone(self.desk.listener)

    def test_cancel_and_no_reuse_of_old_passes(self):
        plan = self.subset()

        async def hold(*args, **kwargs):
            await asyncio.Event().wait()

        with patch.object(personal_check, 'check_one', hold):
            run = self.post('check-group', **self.request(plan))
            self.post('check-group', 409, **self.request(plan))
            self.post('stop-group', batch=plan['batch'], run=run['run'])
            data = self.finish(plan, run)
        self.assertTrue(data['stopped'])
        self.assertEqual(data['checked'], 0)
        self.assertEqual([r['line'] for r in data['rows']], [1, 3])
        fresh = self.post('open-group')
        self.resume(fresh, 409)
        self.post('forget-group', slot=fresh['slot'], confirm=True)
        self.assertFalse(self.desk._db['file'].execute('SELECT 1 FROM scrapoxy_recheck').fetchone())

    def test_consent_scope_profile_budget_and_revisions_before_network(self):
        plan = self.subset()
        request = self.request(plan)
        for extra in (dict(lines=[1, 2]), dict(target=tls.PROFILE['target']), dict(retry_quarantined=True)):
            self.post('check-group', 400, **request, **extra)
        for change in (dict(confirm=1), dict(approval='old'), dict(resume='old'), dict(profile='old')):
            self.post('check-group', 409, **dict(request, **change))
        self.desk.handle('profile-save', dict(tls.PROFILE, exit_lookup=False))
        self.post('check-group', 409, **request)
        self.post('check-group', 409, **self.request(self.post('open-group')))
        self.desk.handle('profile-save', tls.PROFILE)
        request = self.request(self.post('open-group'))
        scope = dict(storage='file', provider='Scrapoxy', confirm=True)
        self.desk.handle('provider-budget', dict(scope, limit_bytes=0, period='day'))
        self.assertEqual(self.post('check-group', 409, **request)['code'], 'budget_exhausted')
        self.desk.handle('provider-budget', dict(scope, limit_bytes=None))
        self.desk.handle('rotate', dict(ids=[self.rows[2]['id']], password='replacement-test-credential'))
        self.post('check-group', 409, **request)
        self.assertIsNone(self.desk.worker)
        self.assertIsNone(self.desk.listener)
