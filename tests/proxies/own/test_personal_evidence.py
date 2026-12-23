"""Private observations, old readers and saved jobs. Synthetic local data only."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history, profiles
from proxy_workbench.proxies.providers import trial as provider_trial
from tests.support.offline_guard import offline_network


URL = 'https://qa.invalid/health'
REF = dict(sha256='ab' * 32, bytes=123)
RULE = dict(url=URL, reference=REF)
LEGACY_TASK = 'a57c8dfeb4c3f650f3704147'


class PrivateEvidenceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.now = int(time.time()) - 1
        self.key = self.add('session')
        self.conn = self.desk._db['session']

    def add(self, storage):
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8031'))['ticket']
        listing = self.desk.handle('import', dict(ticket=ticket, storage=storage))
        return next(item['id'] for item in listing['items'] if item['storage'] == storage)

    def save(self, storage='session', **fields):
        return self.desk.handle('profile-save', dict(storage=storage, name='Health', target=URL, **fields))['profiles']

    def record(self, delta=0, rule=RULE, reference='matched', tunnel=True, status='passed', revision=1):
        return history.record(self.conn, self.key, revision, rule, status, 10, self.now + delta,
                              reference_status=reference, https_connect=tunnel)

    def read(self, delta=0):
        return history.summary(self.conn, self.now + delta)[self.key]

    def assertFacts(self, row, reference=None, tunnel=None):
        self.assertEqual(row['reference_status'], reference)
        self.assertIs(row['https_connect'], tunnel)

    def test_strict_reference_and_stable_old_key(self):
        self.assertEqual(profiles.validate(dict(target=URL))[0], LEGACY_TASK)
        self.assertEqual(profiles.validate(dict(target=URL, expected_status=200))[0], 'e6222bb218c10ea0c1635746')
        task = history.profile_id(RULE)
        self.assertEqual(task, profiles.validate(dict(target=URL, reference=REF, expected_status=200))[0])
        self.assertEqual(task, profiles.validate(dict(target=URL, reference=REF))[0])
        variants = [REF, dict(REF, bytes=1), dict(REF, bytes=131072), dict(REF, sha256='c' * 64)]
        self.assertEqual(len({history.profile_id(dict(RULE, reference=ref)) for ref in variants} | {LEGACY_TASK}), 5)
        for ref in (None, [], {}, dict(REF, body='private'), dict(REF, sha256='a' * 63),
                    dict(REF, sha256='A' * 64), dict(REF, sha256='f' * 64 + '\n'), dict(REF, sha256=1),
                    *(dict(REF, bytes=size) for size in (True, 1.0, '5', -1, 0, 131073))):
            with self.subTest(reference=ref), self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
                self.save(reference=ref)
        for options in (dict(exit_lookup=True), dict(expected_status=None), dict(expected_status=204)):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
                self.save(reference=REF, **options)
        self.assertFalse(profiles.entries(self.desk._db))

    def test_profiles_share_limit_and_keep_same_name_in_different_versions(self):
        with patch.object(profiles, 'MAX_PROFILES', 2):
            self.save()
            both = self.save(reference=REF)
            self.assertEqual({row['id'] for row in both}, {LEGACY_TASK, history.profile_id(RULE)})
            self.assertEqual(self.save(reference=REF), both)
            with self.assertRaisesRegex(personal.PersonalError, 'profile_limit'):
                self.save(reference=dict(REF, bytes=45))
            old, = self.conn.execute('SELECT id,spec FROM private_profiles')
            self.assertEqual((old[0], json.loads(old[1])), (LEGACY_TASK, dict(target=URL)))
            listing = self.desk.handle('profile-delete', dict(storage='session', confirm=True, id=history.profile_id(RULE)))
            self.assertEqual([p['id'] for p in listing['profiles']], [LEGACY_TASK])

    def test_old_events_and_new_evidence_survive_file_vault_lock(self):
        password = 'synthetic-only-test-passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        key = self.add('file')
        self.save('file')
        db = self.desk._db['file']
        db.execute(history._HISTORY)
        old = [self.now - 2, 'https://qa.invalid', LEGACY_TASK, 'passed', 2, 'FR', 15]
        db.execute('INSERT INTO personal_history VALUES(?,1,?,NULL,0,NULL,?)',
                   (key, self.now - 2, json.dumps([old, [self.now - 1, *old[1:], 6]])))
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        db = self.desk._db['file']
        self.assertFacts(history.summary(db)[key])
        self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='personal_evidence'").fetchone())
        expected = self.save('file', reference=REF)
        history.record(db, key, 1, RULE, 'passed', 5, self.now, reference_status='changed', https_connect=True)
        raw, = db.execute('SELECT events FROM personal_history').fetchone()
        self.assertEqual([len(ev) for ev in json.loads(raw)], [8, 8, 8])
        self.assertNotIn(REF['sha256'], raw + db.execute('SELECT facts FROM personal_evidence').fetchone()[0])
        self.desk.handle('vault-lock', {})
        self.assertFalse(self.desk.handle('list', {})['profiles'])
        self.assertNotIn(REF['sha256'].encode(), (self.home / 'personal.pwv').read_bytes())
        self.desk.handle('vault-unlock', dict(password=password))
        again = self.desk.handle('list', {})
        self.assertEqual(again['profiles'], expected)
        row = next(item['history'] for item in again['items'] if item['id'] == key)
        self.assertFacts(row, 'changed', True)
        self.assertFacts(row['sites'][1])
        self.assertEqual((row['checks_7d'], row['sites'][1]['exit_family']), (3, 6))

    def test_newer_attempt_and_expiry_never_reuse_evidence(self):
        self.assertTrue(self.record(-2))
        self.assertTrue(self.record(-1, rule=URL, tunnel=False))
        self.assertFacts(self.read())
        self.assertFacts(self.read()['sites'][1], 'matched', True)
        self.assertTrue(self.record(reference=None, status='unknown', tunnel=None))
        self.assertFacts(self.read(), 'unverified')
        self.assertFacts(self.read()['sites'][0], 'unverified')
        self.assertTrue(self.record(-3, reference='changed'))
        self.assertFacts(self.read(), 'unverified')
        self.assertFacts(self.read(-2), 'matched', True)
        self.assertFalse(self.read(history.WEEK + 1)['sites'])
        self.assertFacts(self.read(history.WEEK + 1))
        self.assertNotIn(REF['sha256'], '\n'.join(self.conn.iterdump()))

    def test_conflicting_record_invalidates_only_ambiguous_evidence(self):
        self.assertTrue(self.record())
        self.assertFalse(self.record())
        self.assertFacts(self.read(), 'matched', True)
        self.assertTrue(self.record(rule=URL))
        self.assertFacts(self.read())
        self.assertFalse(self.record(reference='changed'))
        sites = {site['profile_id']: site for site in self.read()['sites']}
        self.assertFacts(sites[history.profile_id(RULE)], 'unverified')
        self.assertFacts(sites[LEGACY_TASK], None, True)
        self.assertEqual(self.read()['checks_7d'], 2)

    def test_bounded_retention_rollback_rotation_and_cascade(self):
        for delta in range(-history.MAX_HISTORY - 5, 0):
            self.record(delta)
        facts, = self.conn.execute('SELECT facts FROM personal_evidence').fetchone()
        self.assertEqual(len(json.loads(facts)), history.MAX_HISTORY)
        self.conn.execute('BEGIN')
        self.assertTrue(self.record(reference='changed'))
        self.conn.rollback()
        self.assertFacts(self.read(), 'matched', True)
        self.conn.execute('UPDATE accesses SET access_revision=2')
        self.conn.execute('UPDATE personal SET revision=2')
        self.assertFacts(self.read())
        self.assertFalse(self.record())
        self.assertTrue(self.record(-1, revision=2, reference=None, tunnel=None))
        self.assertFacts(self.read(), 'unverified')
        self.conn.execute('DELETE FROM personal')
        self.assertIsNone(self.conn.execute('SELECT * FROM personal_evidence').fetchone())

    def test_conflicting_legacy_event_is_never_reconfirmed_by_an_append(self):
        self.record(-1)
        raw, = self.conn.execute('SELECT events FROM personal_history').fetchone()
        event, = json.loads(raw)
        conflict = [*event[:3], 'unknown', *event[4:7]]
        self.conn.execute('UPDATE personal_history SET events=?', (json.dumps([event, conflict]),))
        self.assertFacts(self.read())
        self.assertFacts(self.read()['sites'][0])
        self.record(rule=URL, tunnel=None)
        self.assertFacts(self.read()['sites'][1])

    def test_schedule_and_trial_rebuild_the_same_private_target(self):
        profile, = self.save(reference=REF, interval_min=15)
        task = profile['id']
        spec, config, minutes = provider_trial._load_https_profile(self.desk, 'session', task)
        self.assertEqual((spec['reference'], config['targets'][0]['reference'], minutes), (REF, REF, 15))
        self.assertEqual(history.profile_id(config['targets'][0]), task)
        self.desk.schedule.background = False
        self.desk.schedule.clock = lambda: self.now
        created = self.desk.handle('schedule', dict(action='create', confirm=True, storage='session', ids=[self.key],
                                                    profile_id=task, interval_min=15))
        self.assertNotIn(REF['sha256'], json.dumps(created))
        self.now += 900
        with patch.object(self.desk, '_worker') as worker:
            run = self.desk.schedule.action(dict(action='run-due'))
            self.assertEqual(run['started'], created['created'])
            self.desk.worker.join(2)
            self.assertEqual(worker.call_args.args[1]['targets'], config['targets'])
