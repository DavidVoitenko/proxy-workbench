"""Restore private client assignments only across approved file password rotations."""
import base64
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.proxies.providers import test_groupproxy214 as clients
from tests.proxies.own import test_groups227 as checks
from tests.proxies.checks import test_teams218 as tls
from tests.proxies.own import test_vaultqueue213 as saved
from tests.gateway.test_group_network_lab import _free_port
from tests.web.test_quick_start_browser import QuickStartFixture


def updated(case):
    # Different file order and line numbers, same account identities.
    return '\n' + '\n'.join(f'http://user{n}:new-sample@edge.invalid:{s.server_port}'
                            for n, s in ((2, case.b), (1, case.a)))


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class RestoreClients(unittest.TestCase):
    post = saved.SavedGroup.post
    observe = saved.SavedGroup.observe
    save = checks.ClientChecks.save
    resume = checks.ClientChecks.resume
    finish = checks.ClientChecks.finish

    def setUp(self):
        saved.SavedGroup.setUp(self)
        # These clients close their port and open the same one much later. The
        # system must not give it to another socket or connection meanwhile.
        self.enterContext(patch.object(clients, 'spare_port', _free_port))

    def scope(self, text):
        scope = dict(ticket=self.post('preview', text=text)['ticket'], storage='file')
        return dict(scope, comparison=self.post('compare', **scope)['comparison'])

    def unlock(self):
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))

    def subset(self):
        plan = clients.fixture(self)
        self.save(plan, plan['exits'][::2])
        port = self.upstream.getsockname()[1]
        text = '\n'.join(f'http://user{n}:test-only@edge.invalid:{port}' for n in (1, 2, 3))
        text = text.replace('user1:test-only', 'user1:new-sample')
        self.post('rotate', line=1, confirm=True, **self.scope(text))
        return text

    @staticmethod
    def request(plan):
        return dict(saved.save_request(plan), proof=plan['restore']['proof'])

    def test_batch_reordered_after_unlock_real_tls_country_and_replacement_credentials(self):
        plan = tls.prepare(self)
        previous = self.save(plan, plan['exits'])
        scope = self.scope(updated(self))
        approval = self.post('review-rotation', **scope, lines=[2, 3])
        self.post('rotate-batch', **scope, **approval, confirm=True)
        self.unlock()
        self.assertTrue(self.post('open-group')['changed'])
        plan = self.post('review-group', **self.scope(updated(self)))
        restore = plan['restore']
        self.assertEqual(restore['profiles'], [dict(line=1, source=3, country='DE'),
                                               dict(line=2, source=2, country='NL')])
        self.assertEqual(restore['rotated'], [1, 2])
        self.assertEqual(restore['port'], previous['port'])
        self.post('restore-clients', **self.request(plan))
        self.post('restore-clients', 409, **self.request(plan))
        self.assertIsNone(self.desk.ticket)
        self.assertIsNone(self.desk.listener)
        self.assertEqual([len(s.requests) for s in (self.a, self.b)], [1, 1])
        for ip in (echo.IP_A, echo.IP_B):
            self.unlock()
            plan = self.post('open-group')
            self.assertTrue(plan['resume_blocked'])
            self.a.answers.append((200, echo.IP_A.encode()))
            self.b.answers.append((200, ip.encode()))
            run = self.post('check-group', **checks.ClientChecks.request(plan))
            self.assertEqual(self.finish(plan, run)['passed'], 2)
            fresh = self.post('review-group', batch=plan['batch'])
            if ip == echo.IP_A:
                self.assertTrue(fresh['resume_blocked'])
                self.resume(fresh, 409)
        for n, server in enumerate((self.a, self.b), 1):
            auth = 'Basic ' + base64.b64encode(f'user{n}:new-sample'.encode()).decode()
            self.assertEqual(server.tunnels[-1][1]['Proxy-Authorization'], auth)
        self.assertNotIn('resume_blocked', fresh)
        self.assertIsNone(self.desk.listener)
        current = self.resume(fresh)
        self.assertEqual(current['port'], previous['port'])
        for before, after in zip(previous['profiles'], current['profiles'], strict=True):
            self.assertEqual(before['username'], after['username'])
            self.assertNotEqual(before['password'], after['password'])
        self.post('stop-group-port', binding=current['binding'], confirm=True)

    def test_exact_review_only_no_changes_to_membership_or_owner_and_no_unapproved_rotation(self):
        text = self.subset()
        for variant in (text.split('\n', 1)[1], text + '\nhttp://extra.invalid:8080',
                        text.replace('edge.invalid', 'another.invalid', 1),
                        text.replace('user2', 'alternative'), text.replace('new-sample', 'old-sample')):
            plan = self.post('review-group', **self.scope(variant))
            self.assertNotIn('restore', plan)
            self.post('restore-clients', 409, **saved.save_request(plan), proof='0' * 64)
        self.desk.handle('rotate', dict(ids=[self.rows[1]['id']], password='manual-sample'))
        changed = text.replace('user2:test-only', 'user2:manual-sample')
        self.assertNotIn('restore', self.post('review-group', **self.scope(changed)))
        self.post('rotate', **self.scope(text), line=2, confirm=True)
        self.assertNotIn('restore', self.post('review-group', **self.scope(text)))
        self.assertTrue(self.post('open-group')['changed'])
        self.assertIsNone(self.desk.listener)
        self.assertIsNone(self.desk.worker)

    def test_consent_staleness_replay_failed_write_and_mandatory_recheck_with_fresh_exits(self):
        text = self.subset()
        plan = self.post('review-group', **self.scope(text))
        req = self.request(plan)
        self.post('restore-clients', 400, **req, profiles=plan['restore']['profiles'])
        for field in ('slot', 'approval', 'proof', 'confirm', 'batch'):
            self.post('restore-clients', 409, **dict(req, **{field:1 if field == 'confirm' else 'stale'}))
        refreshed = self.post('review-group', batch=plan['batch'])
        self.post('restore-clients', 409, **req)
        self.desk.scrapoxy_batch.deadline = 0
        self.post('restore-clients', 409, **self.request(refreshed))
        req = self.request(self.post('review-group', **self.scope(text)))
        with patch.object(self.desk._file, 'save', side_effect=OSError):
            self.assertEqual(self.post('restore-clients', 409, **req)['code'], 'vault_write')
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        self.assertTrue(self.post('open-group')['changed'])
        current = self.desk.listing()['items'][0]
        self.observe(current, code='DE', age=2)
        plan = self.post('review-group', **self.scope(text))
        self.post('restore-clients', **self.request(plan))
        self.unlock()
        fresh = self.post('open-group')
        self.assertEqual(len(fresh['exits']), 3)
        self.assertEqual([p['line'] for p in fresh['clients']['profiles']], [1, 3])
        self.assertTrue(fresh['resume_blocked'])
        self.resume(fresh, 409)
        self.assertIsNone(self.desk.listener)
        self.assertIsNone(self.desk.worker)

    def test_country_and_ambiguous_identity_rechecked_after_confirmation(self):
        text = self.subset()
        plan = self.post('review-group', **self.scope(text))
        self.observe(self.rows[2], code='NL', age=2)
        self.post('restore-clients', 409, **self.request(plan))
        self.assertNotIn('restore', self.post('review-group', batch=plan['batch']))
        self.observe(self.rows[2], code='GB', age=1)
        req = self.request(self.post('review-group', batch=plan['batch']))
        store = self.desk._store('file')
        other = store.create(store.require(self.rows[0]['id']).endpoint_id,
                             'http', username='user1', password='other-sample')
        store.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                           "VALUES(?,1,'Manual','','',0)", (other.id,))
        self.assertEqual(self.post('restore-clients', 409, **req)['code'], 'ambiguous_access')
        self.assertIsNone(self.desk.listener)
        self.assertIsNone(self.desk.worker)

    def test_repeated_single_change_invalidates_review_and_forgetting_clears_history(self):
        text = self.subset()
        old = self.request(self.post('review-group', **self.scope(text)))
        text = text.replace('new-sample', 'newer-sample')
        self.post('rotate', line=1, confirm=True, **self.scope(text))
        self.post('restore-clients', 409, **old)
        plan = self.post('review-group', **self.scope(text))
        self.assertEqual(plan['restore']['rotated'], [1])
        conn = self.desk._db['file']
        self.assertEqual([tuple(r) for r in conn.execute('SELECT line,revision FROM scrapoxy_rotations')], [(1, 3)])
        self.post('forget-group', slot=plan['slot'], confirm=True)
        self.post('restore-clients', 409, **self.request(plan))
        self.assertIsNone(conn.execute('SELECT 1 FROM scrapoxy_rotations').fetchone())
        self.post('open-group', 409)
        self.assertEqual(self.desk.listing()['summary']['total'], 3)


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class Desktop(QuickStartFixture):
    post = saved.SavedGroup.post
    save = checks.ClientChecks.save

    def test_review_cancel_restore_recheck_and_confirm_resume(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(clients, 'spare_port', _free_port))  # as in RestoreClients
        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        plan = tls.prepare(self)
        previous = self.save(plan, plan['exits'])
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')

        def button(label):
            return card.get_by_role('button', name=label)

        dialogs = []

        def accept(label):
            self.page.once('dialog', lambda d: (dialogs.append(d.message), d.accept()))
            button(label).click()

        button('Import my exported list').click()
        card.locator('input[type=file]').set_input_files(
            dict(name='list.txt', mimeType='text/plain', buffer=updated(self).encode()))
        button('Review records').click()
        card.locator('select').first.select_option('file')
        for line in (2, 3):
            card.get_by_role('checkbox', name=f'Line {line}', exact=True).check()
        accept('Replace selected passwords from file')
        expect(card).to_contain_text('Passwords changed 2')
        button('Review all matching accounts').click()
        restore = 'Restore client assignments after password changes'
        expect(card).to_contain_text('workbench-1 · DE · Line in updated file 3')
        self.page.once('dialog', lambda d: d.dismiss())
        button(restore).click()
        expect(button(restore)).to_be_enabled()
        accept(restore)
        self.assertIn('127.0.0.1:' + str(previous['port']), dialogs[-1])
        self.assertIn('workbench-2 · NL', dialogs[-1])
        resume = button('Resume saved clients')
        expect(resume).to_be_disabled()
        self.assertEqual([len(s.requests) for s in (self.a, self.b)], [1, 1])
        self.assertIsNone(self.desk.listener)
        self.a.answers.append((200, echo.IP_A.encode()))
        self.b.answers.append((200, echo.IP_B.encode()))
        card.get_by_label('Saved check profile').select_option(index=1)
        accept('Recheck saved clients')
        expect(resume).to_be_enabled()
        self.assertIsNone(self.desk.listener)
        accept('Resume saved clients')
        expect(card.get_by_role('group', name='Line 1 · DE')).to_contain_text('workbench-1')
        for private in ('edge.invalid', 'new-sample', 'user1', 'user2', 'acc_', 'sec_'):
            self.assertNotIn(private, card.inner_text() + ''.join(dialogs))
        accept('Stop private gateway')
        expect(resume).to_be_enabled()
        self.assertIsNone(self.desk.listener)
