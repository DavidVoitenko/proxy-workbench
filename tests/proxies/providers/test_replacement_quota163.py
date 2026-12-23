"""Reconcile local, synthetic Webshare histories without opening an OS vault."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import getpass
from io import StringIO
import json
import os
import select
import sqlite3
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import replacement as review
from proxy_workbench.proxies.providers import replacement_webshare as webshare
from tests.proxies.own import test_provider_sync as fixture, test_replacement_copy162 as copy
from tests.support.offline_guard import offline_network


UNVERIFIED = 'system_quota_unverified'


class QuotaTests(unittest.TestCase):
    event = copy.EncryptedReviewTests.event
    series = copy.EncryptedReviewTests.series
    seal = copy.EncryptedReviewTests.seal

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        account = fixture.ProviderTests()
        self.addCleanup(lambda: self.assertTrue(account.doCleanups()))
        self.now = int(time.time()) - 10
        self.enterContext(patch.object(review.time, 'time', side_effect=lambda: self.now))
        account.setUp()
        self.home = account.home
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.desk = account.desk
        self.desk.handle('vault-create', dict(password=copy.PHRASE, confirm=True))
        items = [fixture.row(i, host=f'11.22.33.{i}') for i in range(1, 6)]
        account.connect(*items)
        account.pages.append(fixture.page(*reversed(items)))
        ticket = account.call('preview', storage='file', key=fixture.TOKEN)['ticket']
        account.call('connect', storage='file', ticket=ticket, automatic=False, confirm=True)
        self.vault = self.home / file_vault.FILENAME
        self.copy = self.home / 'review.pwv'
        self.policy_file = self.home / 'review.json'
        self.system = self.desk._db['system']
        self.db = self.home / personal.PRIVATE_DB
        today = datetime.fromtimestamp(self.now, timezone.utc).date()
        policies = {}
        for storage in ('system', 'file'):
            rows = sorted((r for r in account.listing() if r['storage'] == storage), key=lambda r: r['proxy'])
            self.conn = self.desk._db[storage]
            self.ids = [r['id'] for r in rows]
            entries = [dict(id=r['id'], revision=r['revision']) for r in rows]
            policies[storage] = dict(schema='provider-replacement-policy/1', source='webshare', static=entries[:3],
                                     controls=entries[3:4], owned_profiles=[copy.PROFILE], already_submitted=[],
                                     period_start=str(today - timedelta(days=1)),
                                     period_end=str(today + timedelta(days=7)), limit=2)
            self.series()
        self.system_policy = dict(policies['system'], prior_used=0)
        self.policy = dict(policies['file'], schema='provider-replacement-file-quota/1', external_used=0)
        self.assertNotEqual(self.system_policy['static'], self.policy['static'])
        self.seal()
        self.args = ['--file-copy', str(self.copy), '--policy', str(self.policy_file), '--confirm-owner',
                     '--dry-run', '--system-quota', str(self.home), '--confirm-same-account']
        self.prompt = self.enterContext(patch.object(getpass, 'getpass', return_value=copy.PHRASE))
        self.enterContext(patch.object(account.vault, 'get', side_effect=AssertionError('vault read')))
        self.enterContext(patch.object(personal, '_system_vault', side_effect=AssertionError('keychain')))

    def decide(self, item=1, decision='submitted'):
        plan = review._run(self.home, self.system_policy)
        review._run(self.home, self.system_policy, item=item, record=decision, revision=plan['revision'])
        return plan['revision']

    def cli(self, error=None, args=None):
        self.policy_file.write_text(json.dumps(self.policy), encoding='utf-8')
        out, err = StringIO(), StringIO()
        with (redirect_stdout(out), redirect_stderr(err),
              patch.object(review, '_index', side_effect=AssertionError('live system index')),
              patch.object(file_vault.FileVault, 'get', side_effect=AssertionError('file credential')),
              patch.object(sqlite3, 'connect', wraps=sqlite3.connect) as connect):
            code = __main__.main(['provider-replacement', *(self.args if args is None else args)])
        for call in connect.call_args_list:
            self.assertEqual(call.args, (':memory:',))
        self.assertEqual(err.getvalue(), '')
        value = out.getvalue()
        for marker in (fixture.TOKEN, fixture.PASSWORD, fixture.USER, copy.PHRASE, 'acc_', 'sec_', copy.PROFILE,
                       'owned.invalid', '11.22.', 'private-path', str(self.home)):
            self.assertNotIn(marker, value)
        self.assertNotRegex(value, '[a-f0-9]{24}')
        result = json.loads(value)
        self.assertEqual(code, 2 if error else 0, result)
        if error:
            self.assertEqual(result, dict(error=error, provider_changes=0))
        else:
            self.assertNotIn('revision', result)
            self.assertTrue(result['dry_run'])
            self.assertEqual(result['provider_changes'], 0)
        return result

    def test_budget_and_ranking_use_copy_evidence_and_system_submissions_once(self):
        self.decide()
        self.system.execute('DELETE FROM personal_history')
        self.desk.handle('vault-lock', {})
        original = {f.name: f.read_bytes() for f in self.home.iterdir()}
        self.policy['proposal_hours'] = 1
        plan = self.cli()
        self.assertEqual(plan['system_quota'], dict(submitted=1, external_used=0, account_confirmed_by_owner=True))
        self.assertEqual((plan['remaining'], plan['planned'], plan['used']), (1, 1, 1))
        self.assertEqual(plan['proposals'], [2])
        self.assertEqual([r['state'] for r in plan['rows']], ['already_submitted', 'review', 'limit_reached'])
        self.assertEqual(plan, self.cli())
        self.assertEqual(original, {f.name: f.read_bytes() for f in self.home.iterdir() if f != self.policy_file})

    def test_external_usage_requires_identifiable_disjoint_actions(self):
        self.system_policy.update(prior_used=1, already_submitted=[self.system_policy['static'][1]['id']])
        self.decide()
        self.cli(UNVERIFIED)
        self.policy.update(external_used=1, already_submitted=[self.ids[1]])
        plan = self.cli()
        self.assertEqual((plan['used'], plan['remaining'], plan['planned']), (2, 0, 0))
        self.assertEqual([r['state'] for r in plan['rows']], ['already_submitted', 'already_submitted', 'limit_reached'])
        self.policy.update(already_submitted=[self.ids[0]])
        self.cli(UNVERIFIED)
        self.policy.update(already_submitted=[self.ids[2]])
        self.cli(UNVERIFIED)

    def test_unknown_job_stays_reserved_and_an_inconsistent_saved_balance_blocks(self):
        revision = self.decide()
        self.system.execute(webshare._JOBS)
        self.system.execute("""INSERT INTO provider_webshare_job
            (review,approval,plan_id,preview_id,available,body_key,old_port,state)
            VALUES(?,?,?,?,?,?,?,?)""", (revision, 'a' * 64, 13, 1, 10, 'b' * 64, 8500, 'unknown'))
        self.assertEqual(self.cli()['used'], 1)
        self.system.execute('UPDATE provider_webshare_job SET available=8')
        self.cli(UNVERIFIED)

    def test_no_inference_from_unbound_or_mismatched_history(self):
        self.cli(UNVERIFIED)
        self.decide()
        self.policy.update(limit=3)
        self.cli(UNVERIFIED)
        self.policy.update(limit=2)
        for sql in ("UPDATE provider_account SET ref='sec_' || lower(hex(randomblob(16)))",
                    "UPDATE provider_account SET failure='provider_rate'",
                    "UPDATE provider_account SET last_sync=last_sync-1000",
                    "DELETE FROM provider_replacement_context",
                    "UPDATE provider_replacement_baseline SET inventory='{}'",
                    "UPDATE provider_replacement SET prior_used=1",
                    "UPDATE provider_replacement SET recorded_at=recorded_at+60",
                    "UPDATE provider_replacement SET period_end='2099-12-31'",
                    "UPDATE provider_link SET row_key=lower(hex(randomblob(32))) WHERE access_id="
                    "(SELECT a.id FROM accesses a JOIN endpoints e ON a.endpoint_id=e.id WHERE canonical LIKE '%.5:%')"):
            with self.subTest(sql=sql):
                self.system.execute('SAVEPOINT mutation')
                try:
                    self.assertEqual(self.system.execute(sql).rowcount, 1)
                    raw = self.system.serialize()
                finally:
                    self.system.execute('ROLLBACK TO mutation')
                    self.system.execute('RELEASE mutation')
                with review._memory_index(raw) as snapshot:
                    with self.assertRaisesRegex(review._Refused, UNVERIFIED):
                        review._system_quota(snapshot, self.conn, self.system_policy, set(), self.now)
        self.decide(item=2, decision='kept')
        self.cli(UNVERIFIED)

    def test_changed_unselected_identity_or_embedded_log_blocks_even_with_consent(self):
        self.decide()
        key, = self.conn.execute('SELECT row_key FROM provider_link WHERE access_id=?', (self.ids[4],)).fetchone()
        self.conn.execute('UPDATE provider_link SET row_key=? WHERE access_id=?', ('a' * 64, self.ids[4]))
        self.seal()
        self.cli(UNVERIFIED)
        self.conn.execute('UPDATE provider_link SET row_key=? WHERE access_id=?', (key, self.ids[4]))
        self.conn.execute(review._LEDGER)
        self.seal()
        self.cli(UNVERIFIED)

    def test_two_consents_and_distinct_policy_required_before_unlock(self):
        for args in (self.args[:-1], self.args[:-3] + self.args[-1:], self.args + self.args[-1:],
                     self.args + self.args[-3:-1], self.args[:4] + self.args[5:], self.args[:5] + self.args[6:],
                     ['--data', str(self.home), *self.args[2:4], *self.args[5:]],
                     self.args + ['--webshare-submit', 'a' * 64]):
            self.cli('invalid_arguments', args=args)
        self.cli('invalid_policy', self.args[:-3])
        self.policy['prior_used'] = 1
        self.cli('invalid_policy')
        self.policy = self.system_policy
        self.cli('invalid_policy')
        self.prompt.assert_not_called()

    def test_sidecar_and_change_during_password_are_refused(self):
        self.decide()
        journal = self.home / (personal.PRIVATE_DB + '-wal')
        journal.write_bytes(b'pending')
        self.cli('invalid_storage')
        self.prompt.assert_not_called()
        journal.rename(self.home / 'saved-journal')
        self.prompt.side_effect = lambda _: self.db.touch() or copy.PHRASE
        self.cli('invalid_storage')

    @unittest.skipUnless(hasattr(os, 'openpty'), 'requires an isolated pseudo-terminal')
    def test_module_with_hidden_prompt_and_stopped_system(self):
        self.decide()
        self.desk.close()
        self.policy_file.write_text(json.dumps(self.policy), encoding='utf-8')
        original = {f.name: f.read_bytes() for f in self.home.iterdir() if f.is_file()}
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        args = [sys.executable, '-B', '-m', 'proxy_workbench', 'provider-replacement', *self.args]
        transcript = bytearray()
        with subprocess.Popen(args, stdin=slave, stderr=slave, stdout=subprocess.PIPE, start_new_session=True) as process:
            try:
                while b'passphrase: ' not in transcript:
                    self.assertTrue(select.select([master], [], [], 10)[0], 'terminal prompt timed out')
                    transcript.extend(os.read(master, 2048))
                os.write(master, copy.PHRASE.encode() + b'\n')
                out, _ = process.communicate(timeout=20)
                while select.select([master], [], [], 0)[0]:
                    transcript.extend(os.read(master, 2048))
                self.assertNotIn(copy.PHRASE.encode(), transcript + out)
                self.assertEqual(process.returncode, 0, out)
            finally:
                if process.poll() is None:
                    process.kill()
        self.assertEqual(json.loads(out)['system_quota']['submitted'], 1)
        self.assertEqual(original, {f.name: f.read_bytes() for f in self.home.iterdir() if f.is_file()})
