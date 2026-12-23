"""Owner-initiated renewal of synthetic, loopback-only device subscriptions."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.sharing import grants as vpn_grants, server as vpn_subscription
from proxy_workbench.vpn import personal as vpn_personal
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_subscription_rotation import PHRASE, fetch
from tests.vpn.sharing.test_vpn_subscription import HOST, SECRETS, TARGET, TEXT, selection


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class SubscriptionRenewTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.now = time.time()
        self.subs = self.instance()
        self.rows = self.add_accesses(TEXT, 'session')

    def instance(self):
        return self.enterContext(closing(vpn_subscription.Subscriptions(self.desk, clock=lambda: self.now)))

    def add_accesses(self, text, storage):
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        items = self.desk.handle('import', dict(ticket=ticket, storage=storage, provider='Demo'))['items']
        rows = selection([item for item in items if item['storage'] == storage])
        self.now = time.time()
        for row in rows:
            self.record(row)
        return rows

    def record(self, row):
        conn = self.desk._db[row['storage']]
        self.assertTrue(personal_history.record(conn, row['id'], row['revision'], TARGET, 'passed', 10, self.now))
        conn.execute("UPDATE personal SET checked_at=?, status='passed' WHERE id=?", (self.now, row['id']))

    def issue(self, *, ttl=60, credentials=False):
        return self.subs.issue(self.rows, kind='links', ttl=ttl, confirm=True,
                               include_credentials=credentials, confirm_credentials=credentials)

    def refused(self, code, grant_id, *, confirm=True, ttl=120):
        with self.assertRaises(VpnError) as caught:
            self.subs.renew(grant_id, confirm=confirm, ttl=ttl)
        self.assertEqual(str(caught.exception), code)

    def test_only_the_chosen_lifetime_changes_and_the_original_url_still_works(self):
        first = self.issue(credentials=True)
        other = self.issue()
        grant = first['grant']
        code, body = fetch(first)
        self.assertEqual(code, 200)
        for marker in SECRETS:
            self.assertIn(marker.encode(), body)
        self.now += 45
        status = self.subs.renew(grant['id'], ttl=120, confirm=True)
        self.assertEqual(status, self.subs.status())
        served = {item['grant']['id']: item for item in status['served']}
        self.assertEqual(served[other['grant']['id']]['grant'], other['grant'])
        expected = dict(grant, uses=1, last_used_at=grant['created_at'], renewals=1, expires_at=int(self.now) + 120)
        self.assertEqual(served[grant['id']], dict(grant=expected, kind='links', credentials=True))
        journal = self.subs._store.journal()
        self.assertEqual(journal[0]['event'], 'renewed')
        public = json.dumps([status, journal])
        for marker in (*SECRETS, HOST, '127.0.0.1', '/sub/', 'pwg_', first['url'].rsplit('/', 1)[1]):
            self.assertNotIn(marker, public)
        self.now += 15
        self.assertEqual(fetch(other), (404, b''))
        self.assertEqual(fetch(first), (200, body))
        self.now += 105
        self.assertEqual(fetch(first), (404, b''))

    def test_strict_confirmation_session_scope_and_ttl_before_access(self):
        self.refused('unknown_grant', 'grt_' + '0' * 24)
        self.assertFalse((self.home / 'vpn-grants').exists())
        self.assertFalse(self.subs.status()['listening'])
        answer = self.issue()
        grant_id = answer['grant']['id']
        foreign = self.instance().issue(self.rows, kind='links', ttl=60, confirm=True)
        with patch.object(self.subs._pool, 'resolve') as resolve:
            for value in (False, None, 1, 'true', [True]):
                self.refused('confirmation_required', grant_id, confirm=value)
            for value in (59, True, '120', float('nan'), vpn_grants.MAX_TTL + 1):
                self.refused('invalid_ttl', grant_id, ttl=value)
            for value in (foreign['grant']['id'], answer['url'], None, [], {}):
                self.refused('unknown_grant', value)
            resolve.assert_not_called()
        self.assertEqual([g['renewals'] for g in self.subs._store.status()['grants']], [0, 0])
        self.assertEqual(fetch(foreign)[0], 200)
        self.subs.revoke(grant_id)
        self.refused('unknown_grant', grant_id)
        self.assertEqual(fetch(answer), (404, b''))
        self.subs.close()
        self.refused('closed', grant_id)

    def test_expired_and_externally_revoked_grants_cannot_prompt_or_restart(self):
        expired = self.issue()
        revoked = self.issue(ttl=300)
        store = vpn_grants.GrantStore(self.home, clock=lambda: self.now)
        store.revoke(revoked['grant']['id'])
        self.now += 60
        with patch.object(self.subs._pool, 'resolve') as resolve:
            self.refused('expired', expired['grant']['id'])
            self.refused('not_active', revoked['grant']['id'])
            self.now -= 60
            self.refused('clock_rollback', expired['grant']['id'])
            resolve.assert_not_called()
        for answer in (expired, revoked):
            self.assertEqual(fetch(answer), (404, b''))

    def test_renewal_rechecks_owner_trust_and_discards_temporary_approval(self):
        answer = self.issue()
        untrusted = parse_exit('https://untrusted.invalid:443', source=Source.IMPORT)
        with patch.object(self.subs._pool, 'resolve', return_value=[untrusted]):
            self.refused('unapproved_exit', answer['grant']['id'])
        with self.assertRaisesRegex(VpnError, '^approval_required$'):
            self.subs._pool.resolve()
        self.assertEqual(self.subs.status()['served'][0]['grant'], answer['grant'])

    def test_one_rotated_member_invalidates_the_entire_grant(self):
        answer = self.issue()
        key = self.rows[0]['id']
        changed = self.desk.handle('rotate', dict(ids=[key], password='replacement-fixture'))
        self.now = time.time()
        self.record(next(item for item in changed['items'] if item['id'] == key))
        self.refused('selection_changed', answer['grant']['id'])
        self.assertEqual(self.subs._store.status()['grants'][0]['state'], 'stale')
        self.assertEqual(fetch(answer), (404, b''))

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_locked_and_reopened_vault_requires_a_new_grant_even_at_same_revision(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.rows = self.add_accesses('https://demo:fixture@vault.invalid:8443', 'file')
        self.desk._save_file()
        answer = self.issue()
        self.desk.handle('vault-lock', {})
        self.refused('unavailable', answer['grant']['id'])
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        with patch.object(self.subs._pool, 'resolve') as resolve:
            self.refused('selection_changed', answer['grant']['id'])
            resolve.assert_not_called()
        self.assertEqual(fetch(answer), (404, b''))
        self.assertEqual(fetch(self.issue())[0], 200)

    def test_renewal_rechecks_freshness_after_rendering(self):
        answer = self.issue(ttl=1800)
        render = self.subs._render

        def delayed(*args):
            profile = render(*args)
            self.now += vpn_personal.MAX_AGE
            return profile

        with patch.object(self.subs, '_render', delayed):
            self.refused('unavailable', answer['grant']['id'], ttl=3600)
        self.assertEqual(self.subs.status()['served'][0]['grant'], answer['grant'])
        self.record(self.rows[0])
        self.refused('unavailable', answer['grant']['id'])
        self.record(self.rows[1])
        self.subs.renew(answer['grant']['id'], ttl=3600, confirm=True)
        self.assertEqual(fetch(answer)[0], 200)

    def test_expiry_or_external_revoke_during_renewal_wins(self):
        store = vpn_grants.GrantStore(self.home, clock=lambda: self.now)
        render = self.subs._render
        for reason in ('expired', 'not_active'):
            with self.subTest(reason=reason), ThreadPoolExecutor(max_workers=1) as pool:
                answer = self.issue()
                grant_id = answer['grant']['id']
                ready, resume = threading.Event(), threading.Event()

                def delayed(*args):
                    profile = render(*args)
                    ready.set()
                    self.assertTrue(resume.wait(5))
                    return profile

                with patch.object(self.subs, '_render', delayed):
                    task = pool.submit(self.refused, reason, grant_id)
                    try:
                        self.assertTrue(ready.wait(3))
                        if reason == 'expired':
                            self.now += 60
                        else:
                            store.revoke(grant_id)
                    finally:
                        resume.set()
                    task.result(timeout=3)
                self.assertEqual(fetch(answer), (404, b''))
        self.assertFalse(any(g['renewals'] for g in store.status()['grants']))

    def test_busy_store_can_be_retried_but_a_refused_get_is_final(self):
        retry, refused = self.issue(), self.issue()
        path = self.home / 'vpn-grants' / 'grants.sqlite3'
        with patch.object(vpn_grants, 'BUSY_TIMEOUT', 0), closing(sqlite3.connect(path)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.refused('store_unavailable', retry['grant']['id'])
            self.assertEqual(fetch(refused), (404, b''))
            conn.rollback()
        self.refused('unknown_grant', refused['grant']['id'])
        self.assertEqual(fetch(refused), (404, b''))
        self.assertEqual(self.subs.status()['served'][0]['grant'], retry['grant'])
        status = self.subs.renew(retry['grant']['id'], ttl=120, confirm=True)
        self.assertEqual(status['served'][0]['grant']['renewals'], 1)
        self.assertEqual(fetch(retry)[0], 200)
