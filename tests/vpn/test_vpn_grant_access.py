"""Subscription grants across real personal desk and encrypted vault transitions."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.exits import Source, VpnError
from proxy_workbench.vpn.sharing.grants import GrantStore
from proxy_workbench.vpn.personal import PersonalPool
from tests.support.offline_guard import offline_network


PHRASE = 'synthetic-only-vault-passphrase'
HOST = 'shared-endpoint.invalid'
FIRST = f'https://first-login:first-marker@{HOST}:8080'
SECOND = f'https://second-login:second-marker@{HOST}:8080'


def keys(*items):
    return [{k: row[k] for k in ('id', 'revision', 'storage')} for row in items]


@unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class GrantAccessTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.now = time.time()
        self.pool = PersonalPool(self.desk, clock=self.clock)
        self.store = GrantStore(self.home, clock=self.clock)
        self.first, self.second = self.add(FIRST + '\n' + SECOND)

    def clock(self):
        return self.now

    def add(self, text):
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        items = self.desk.handle('import', dict(ticket=ticket, storage='file', provider='Synthetic',
                                                note='private-note'))['items']
        added = [row for row in items if row['status'] == 'unchecked']
        for item in added:
            self.passed(item)
        return added

    def passed(self, item):
        conn = self.desk._db['file']
        self.now = time.time()
        self.assertTrue(personal_history.record(conn, item['id'], item['revision'], 'https://service.invalid/ready',
                                                'passed', 15, self.now, country='DE'))
        conn.execute("UPDATE personal SET checked_at=?,status='passed',country='DE' WHERE id=?",
                     (self.now, item['id']))
        self.desk._save_file()

    def issue(self, *items):
        grant = self.store.issue(keys(*items), available=self.pool.candidates(), ttl=60, confirm=True)
        return grant.grant['id'], grant.take()

    def refuse(self, code, function, *args, **kwargs):
        with self.assertRaises(VpnError) as caught:
            function(*args, **kwargs)
        self.assertEqual((caught.exception.code, str(caught.exception)), (code, code))

    def test_owner_consent_and_same_endpoint_accounts_stay_distinct(self):
        current = self.pool.candidates()
        for value in (False, None, 1, 'true'):
            self.refuse('confirmation_required', self.store.issue, keys(self.first),
                        available=current, ttl=60, confirm=value)
        self.assertEqual(self.store.status()['active'], 0)
        _, token = self.issue(self.first)
        grant = self.store.authorize(token, available=self.pool.candidates())
        self.refuse('confirmation_required', self.pool.approve, grant.rows(), confirm=False)
        self.refuse('approval_required', self.pool.resolve)
        self.pool.approve(grant.rows(), confirm=True)
        exit_, = self.pool.resolve()
        self.assertIs(exit_.source, Source.OWNER_APPROVED)
        self.assertEqual(exit_.entry.username, 'first-login')
        self.assertEqual(exit_.entry.password, 'first-marker')
        self.pool.revoke()
        public = json.dumps([self.store.status(), self.store.journal(), self.pool.candidates()]) + repr(grant)
        for marker in (token, HOST, 'private-note', 'first-login', 'first-marker', 'second-marker', PHRASE):
            self.assertNotIn(marker, public)

    def test_device_requests_never_replace_a_manual_approval_or_each_other(self):
        _, first = self.issue(self.first)
        _, second = self.issue(self.second)
        self.pool.approve(keys(self.first), confirm=True)

        def login(token):
            exit_, = self.pool.resolve_grant(self.store, token)
            return exit_.entry.username

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(list(workers.map(login, [first, second] * 4)), ['first-login', 'second-login'] * 4)
        self.refuse('denied', self.pool.resolve_grant, self.store, 'invalid-token')
        self.assertEqual(self.pool.resolve()[0].entry.username, 'first-login')
        self.pool.revoke()
        self.assertEqual(login(second), 'second-login')
        self.refuse('approval_required', self.pool.resolve)

    def test_locked_file_hides_all_accesses_and_reopen_needs_new_authorization(self):
        _, token = self.issue(self.first)
        auth = self.store.authorize(token, available=self.pool.candidates())
        self.pool.approve(auth.rows(), confirm=True)
        self.desk.handle('vault-lock', {})
        self.assertEqual(self.pool.candidates(), [])
        self.refuse('denied', self.store.authorize, token, available=self.pool.candidates())
        self.refuse('denied', self.pool.resolve_grant, self.store, token)
        self.refuse('invalid_selection', self.pool.approve, auth.rows(), confirm=True)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.refuse('approval_required', self.pool.resolve)
        # Reopening an encrypted file always starts a new approval session.
        reopened = GrantStore(self.home, clock=self.clock)
        self.refuse('denied', self.pool.resolve_grant, reopened, token)
        _, fresh = self.issue(self.first)
        self.assertEqual(self.pool.resolve_grant(reopened, fresh)[0].entry.username, 'first-login')

    def test_rotation_invalidates_old_selection_and_stale_grant_after_restore(self):
        grant_id, token = self.issue(self.first)
        grant = self.store.authorize(token, available=self.pool.candidates())
        vault = self.home / file_vault.FILENAME
        previous = vault.read_bytes()
        changed = self.desk.handle('rotate', dict(ids=[self.first['id']], password='new-marker'))
        self.refuse('denied', self.pool.resolve_grant, self.store, token)
        rotated = next(item for item in changed['items'] if item['id'] == self.first['id'])
        self.passed(rotated)
        self.refuse('invalid_selection', self.pool.approve, grant.rows(), confirm=True)
        self.refuse('denied', self.pool.resolve_grant, self.store, token)
        self.assertEqual(self.store.status()['grants'][0]['state'], 'stale')
        self.desk.handle('vault-lock', {})
        vault.write_bytes(previous)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.refuse('denied', self.pool.resolve_grant, self.store, token)
        self.refuse('not_active', self.store.renew, grant_id, available=self.pool.candidates(), ttl=60)

    def test_same_revision_after_restoring_a_backup_cannot_substitute_another_password(self):
        vault = self.home / file_vault.FILENAME
        previous = vault.read_bytes()

        def rotate(password):
            changed = self.desk.handle('rotate', dict(ids=[self.first['id']], password=password))
            row = next(item for item in changed['items'] if item['id'] == self.first['id'])
            self.passed(row)
            return row

        fixed_time = time.time() + 1
        with patch.object(time, 'time', return_value=fixed_time):
            approved = rotate('first-rotation')
        _, token = self.issue(approved)
        renewable_id, _ = self.issue(approved)
        self.assertEqual(self.pool.resolve_grant(self.store, token)[0].entry.password, 'first-rotation')
        self.desk.handle('vault-lock', {})
        vault.write_bytes(previous)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        with patch.object(time, 'time', return_value=fixed_time):
            replacement = rotate('different-rotation')
        self.assertEqual(keys(approved), keys(replacement))
        restarted = GrantStore(self.home, clock=self.clock)
        self.refuse('denied', self.pool.resolve_grant, restarted, token)
        self.refuse('selection_changed', restarted.renew, renewable_id, available=self.pool.candidates())
        self.assertEqual([g['state'] for g in restarted.status()['grants']], ['stale', 'stale'])
        _, fresh = self.issue(replacement)
        self.assertEqual(self.pool.resolve_grant(restarted, fresh)[0].entry.password, 'different-rotation')

    def test_fingerprints_are_private_and_old_unbound_grants_fail_closed(self):
        current = self.pool.candidates()
        public = json.loads(json.dumps(current))
        self.assertEqual(public, list(current))
        issued = self.store.issue(keys(self.first), available=current, ttl=60, confirm=True)
        token = issued.take()
        auth = self.store.authorize(token, available=self.pool.candidates())
        self.assertEqual(auth.rows(), keys(self.first))
        self.assertEqual(issued.grant['selection'], keys(self.first))
        self.assertEqual(self.store.status()['grants'][0]['selection'], keys(self.first))
        self.assertEqual(self.store.renew(auth.grant_id, available=self.pool.candidates())['selection'],
                         keys(self.first))
        # A plain JSON list models an older caller with no proof in storage.
        old = self.store.issue(keys(self.first), available=public, ttl=60, confirm=True)
        self.refuse('denied', self.pool.resolve_grant, self.store, old.take())
        self.refuse('denied', self.store.authorize, token, available=public)
        self.assertEqual(self.store.status()['active'], 0)

    def test_deleted_member_cannot_be_substituted_after_reimport(self):
        _, token = self.issue(self.first, self.second)
        grant = self.store.authorize(token, available=self.pool.candidates())
        self.pool.approve(grant.rows(), confirm=True)
        self.desk.handle('delete', dict(ids=[self.first['id']]))
        self.refuse('approval_expired', self.pool.resolve)
        self.refuse('denied', self.pool.resolve_grant, self.store, token)
        imported, = self.add(FIRST)
        self.assertNotEqual(imported['id'], self.first['id'])
        with patch.object(self.desk._file, 'get', side_effect=AssertionError('unexpected credential read')) as read:
            self.refuse('denied', self.pool.resolve_grant, self.store, token)
            read.assert_not_called()
        self.refuse('invalid_selection', self.pool.approve, grant.rows(), confirm=True)
        self.refuse('approval_required', self.pool.resolve)

    def test_revoke_or_expiry_during_credential_read_closes_the_request(self):
        read = self.desk._file.get
        for action in ('revoke', 'expire', 'vault_error'):
            with self.subTest(action=action):
                grant_id, token = self.issue(self.first)
                other = GrantStore(self.home, clock=self.clock)

                def during_read(ref):
                    if action == 'revoke':
                        other.revoke(grant_id)
                    elif action == 'expire':
                        self.now += 60
                    else:
                        raise RuntimeError('private-marker')
                    return read(ref)

                with patch.object(self.desk._file, 'get', side_effect=during_read) as called:
                    self.refuse('denied', self.pool.resolve_grant, self.store, token)
                    called.assert_called_once()
                self.refuse('approval_required', self.pool.resolve)

    def test_vault_closure_or_account_removal_during_read_releases_nothing(self):
        for action in ('lock', 'delete'):
            with self.subTest(action=action):
                grant_id, token = self.issue(self.first, self.second)
                read = self.desk._file.get

                def during_read(ref):
                    payload = read(ref)
                    if called.call_count == 2:
                        if action == 'lock':
                            self.desk.handle('vault-lock', {})
                        else:
                            self.desk.handle('delete', dict(ids=[self.first['id']]))
                    return payload

                with patch.object(self.desk._file, 'get', side_effect=during_read) as called:
                    self.refuse('denied', self.pool.resolve_grant, self.store, token)
                    self.assertGreaterEqual(called.call_count, 2)
                self.refuse('approval_required', self.pool.resolve)
                if action == 'lock':
                    self.desk.handle('vault-unlock', dict(password=PHRASE))
                self.store.revoke(grant_id)
