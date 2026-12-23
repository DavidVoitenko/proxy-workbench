"""Review a real, synthetic encrypted index through the ordinary CLI, entirely offline."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import getpass
from io import StringIO
import json
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import history
from proxy_workbench.proxies.providers import replacement as review
from tests.proxies.own import test_provider_sync as fixture
from tests.support.offline_guard import offline_network


PHRASE = 'synthetic file password'
TARGET = 'https://owned.invalid/private-path'
PROFILE = history.profile_id(TARGET)


class EncryptedReviewTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        account = fixture.ProviderTests()
        self.addCleanup(lambda: self.assertTrue(account.doCleanups()))
        account.setUp()
        self.home = account.home
        self.desk = account.desk
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        account.pages.append(fixture.page(*(fixture.row(i, host=f'11.22.33.{i}') for i in range(1, 5))))
        ticket = account.call('preview', storage='file', key=fixture.TOKEN)['ticket']
        account.call('connect', storage='file', ticket=ticket, automatic=False, confirm=True)
        self.conn = self.desk._db['file']
        self.vault = self.home / file_vault.FILENAME
        self.copy = self.home / 'review.pwv'
        self.policy_file = self.home / 'review.json'
        self.now = int(time.time()) + 3600
        today = datetime.fromtimestamp(self.now, timezone.utc).date()
        rows = sorted(account.listing(), key=lambda row: row['proxy'])
        self.ids = [row['id'] for row in rows]
        entries = [dict(id=row['id'], revision=row['revision']) for row in rows]
        self.policy = dict(schema='provider-replacement-policy/1', source='webshare', static=entries[:3],
                           controls=entries[3:], owned_profiles=[PROFILE], prior_used=0, already_submitted=[],
                           period_start=str(today), period_end=str(today + timedelta(days=7)), limit=2)
        self.args = ['--file-copy', str(self.copy), '--policy', str(self.policy_file), '--confirm-owner', '--dry-run']
        self.enterContext(patch.object(review.time, 'time', side_effect=lambda: self.now))
        self.prompt = self.enterContext(patch.object(getpass, 'getpass', return_value=PHRASE))

    def event(self, i, age, status, target=TARGET):
        self.assertTrue(history.record(self.conn, self.ids[i], 1, target, status, 15, self.now - age))

    def series(self):
        for age in (3600, 1800, 0):
            for i in range(3):
                self.event(i, age, 'proxy_timeout' if i == 0 else 'proxy_error')
            self.event(3, age + 1, 'passed')

    def seal(self):
        self.desk._save_file()
        self.copy.write_bytes(self.vault.read_bytes())

    def cli(self, error=None, args=None):
        self.policy_file.write_text(json.dumps(self.policy), encoding='utf-8')
        out, err = StringIO(), StringIO()
        loads = json.loads

        def no_credentials(data, *args, **kwargs):
            self.assertNotIn(fixture.PASSWORD, str(data))
            self.assertNotIn(fixture.TOKEN, str(data))
            return loads(data, *args, **kwargs)

        with (redirect_stdout(out), redirect_stderr(err), patch.object(json, 'loads', no_credentials),
              patch.object(review, '_index', side_effect=AssertionError('system index opened')),
              patch.object(file_vault.FileVault, 'get', side_effect=AssertionError('credential lookup')),
              patch.object(file_vault.FileVault, 'stage', side_effect=AssertionError('credential decoded')),
              patch.object(sqlite3, 'connect', wraps=sqlite3.connect) as connect):
            code = __main__.main(['provider-replacement', *(self.args if args is None else args)])
        for call in connect.call_args_list:
            self.assertEqual(call.args, (':memory:',))
        self.assertEqual(err.getvalue(), '')
        value = out.getvalue()
        for marker in (fixture.TOKEN, fixture.PASSWORD, fixture.USER, PHRASE, 'acc_', 'sec_', PROFILE,
                       'owned.invalid', '11.22.', 'private-path', str(self.home)):
            self.assertNotIn(marker, value)
        result = json.loads(value)
        self.assertEqual(code, 2 if error else 0, result)
        self.assertEqual(result.get('error'), error, result)
        self.assertEqual(result['provider_changes'], 0)
        self.assertNotIn('revision', result)
        return result

    def test_anonymous_read_only_budget_and_ranking(self):
        self.series()
        self.event(2, 5400, 'connect_refused')
        self.event(3, 5400, 'passed')
        self.seal()
        self.desk.handle('vault-lock', {})
        original = {f.name: f.read_bytes() for f in self.home.iterdir()}
        self.policy.update(prior_used=1, already_submitted=[self.ids[1]])
        plan = self.cli()
        self.assertTrue(plan['dry_run'])
        self.assertEqual(plan['storage'], 'file')
        self.assertEqual(plan['schema'], 'provider-replacement-file-review/1')
        self.assertEqual((plan['planned'], plan['remaining'], plan['used']), (1, 1, 1))
        self.assertEqual([r['state'] for r in plan['rows']], ['review', 'already_submitted', 'limit_reached'])
        self.assertEqual(plan['rows'][0]['failures'], 3)
        self.policy.update(proposal_hours=1, already_submitted=[])
        ranked = self.cli()
        self.assertEqual(ranked['proposals'], [3])
        self.assertEqual(ranked['rows'][0]['reason'], 'proxy_timeout')
        self.policy.update(limit=1)
        self.assertEqual(self.cli()['planned'], 0)
        self.assertEqual(original, {f.name: f.read_bytes() for f in self.home.iterdir() if f != self.policy_file})

    def test_scope_and_controls_on_the_saved_revision_only(self):
        self.seal()
        self.series()
        self.assertEqual(self.cli()['rows'][0]['state'], 'no_checks')
        self.seal()
        self.policy['owned_profiles'] = [history.profile_id(TARGET + '-other')]
        self.assertEqual(self.cli()['rows'][0]['state'], 'outside_scope')
        self.policy['owned_profiles'] = [PROFILE]
        self.event(3, 0, 'network_down')
        self.seal()
        self.assertEqual(self.cli()['rows'][0]['state'], 'missing_control')
        self.policy['controls'][0]['revision'] += 1
        self.cli('revision_conflict')
        self.policy['controls'][0]['revision'] -= 1
        self.conn.execute('DELETE FROM provider_link WHERE access_id=?', (self.ids[1],))
        self.seal()
        self.cli('ownership_conflict')

    def test_distinct_times_and_addresses(self):
        for age in (1200, 60, 0):
            self.event(0, age, 'proxy_error')
        for age in (1200, 0):
            self.event(3, age, 'passed')
        self.seal()
        self.assertEqual(self.cli()['rows'][0]['state'], 'missing_control')
        self.conn.execute('UPDATE accesses SET endpoint_id=(SELECT endpoint_id FROM accesses WHERE id=?) '
                          'WHERE id=?', (self.ids[0], self.ids[3]))
        self.seal()
        self.cli('duplicate_address')

    def test_reject_other_modes_before_unlock(self):
        self.seal()
        selection = ['--plan-id', '1', '--item', '1', '--revision', 'a' * 64]
        for extra in ([], ['--record', 'submitted', *selection[2:]], ['--webshare-preview', *selection],
                      ['--webshare-submit', 'b' * 64, *selection], ['--webshare-prepare', *selection],
                      ['--dry-run', '--webshare-queue', '1', *selection[:2], *selection[4:]],
                      ['--dry-run', '--confirm-owner'], ['--dry-run', '--data', str(self.home)],
                      ['--dry-run', '--file-copy', str(self.copy)], ['--dry-run', '--password', PHRASE]):
            self.cli('invalid_arguments', self.args[:-1] + extra)
        self.cli('invalid_arguments', self.args[:-2] + ['--dry-run'])
        self.cli('invalid_arguments', ['--data', str(self.home), *self.args[2:]])
        self.policy.update(limit=True)
        self.cli('invalid_policy')
        self.prompt.assert_not_called()

    def test_missing_or_linked_file_is_never_opened(self):
        self.cli('invalid_storage')
        self.copy.hardlink_to(self.vault)
        self.cli('invalid_storage')
        self.prompt.assert_not_called()

    def test_bad_password_damage_and_changed_copy(self):
        self.seal()
        original = self.copy.read_bytes()
        self.prompt.side_effect = getpass.GetPassWarning('unsafe terminal')
        self.cli('vault_password')
        self.prompt.side_effect = None
        self.prompt.return_value = PHRASE + 'wrong'
        self.cli('vault_unauthorized')
        self.assertEqual(original, self.copy.read_bytes())
        self.prompt.return_value = PHRASE
        self.copy.write_bytes(original[:-1])
        self.cli('vault_unauthorized')
        self.assertEqual(original[:-1], self.copy.read_bytes())
        self.copy.write_bytes(original)

        def change(prompt):
            self.copy.write_bytes(b'changed')
            return PHRASE

        self.prompt.side_effect = change
        self.cli('vault_changed')
        self.assertEqual(self.copy.read_bytes(), b'changed')
