"""Private operator labels on temporary SQLite stores and synthetic grants."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.vpn.sharing.test_vpn_grants import A, LIVE, Clock, code


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class GrantNameTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'vpn-grants' / 'grants.sqlite3'
        self.clock = Clock()
        self.store = self.open_store()

    def open_store(self, *, read_only=False):
        return vpn_grants.GrantStore(self.home, clock=self.clock, read_only=read_only)

    def issue(self, ttl=3600):
        grant = self.store.issue([A], available=LIVE, ttl=ttl, confirm=True)
        return grant.grant['id'], grant.take()

    def reports(self):
        return (self.store.status(), self.store.activity(), self.store.activity(deliveries=True),
                self.store.journal(vpn_grants.JOURNAL_MAX))

    def test_duplicates_rename_and_clear_change_only_the_named_grant(self):
        a, token = self.issue()
        b, _ = self.issue()
        self.assertEqual(self.store.labels(), {})
        before = self.reports()
        for key in (a, b):
            self.assertIsNone(self.store.set_label(key, '  Телефон (дом)  ', confirm=True))
        self.assertEqual(self.open_store(read_only=True).labels(), {a: 'Телефон (дом)', b: 'Телефон (дом)'})
        self.store.set_label(a, 'Tablette-2', confirm=True)
        self.assertEqual(self.open_store().labels(), {a: 'Tablette-2', b: 'Телефон (дом)'})
        self.store.set_label(b, '', confirm=True)
        self.store.set_label(b, '', confirm=True)
        self.assertEqual(self.store.labels(), {a: 'Tablette-2'})
        self.assertEqual(self.reports(), before)
        self.assertEqual(self.store.authorize(token, available=LIVE).grant_id, a)
        self.store.renew(a, available=LIVE, ttl=7200)
        self.assertEqual(self.store.labels(), {a: 'Tablette-2'})
        self.assertNotIn(token.encode(), self.path.read_bytes())

    def test_old_schema_read_only_then_upgrade_preserves_tokens_and_journal(self):
        live, token = self.issue()
        revoked, old_token = self.issue()
        self.store.authorize(token, available=LIVE)
        self.store.record_delivery(live)
        self.store.revoke(revoked)
        # Reproduce the original v1 database with only grants, meta and journal.
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('DROP TABLE grant_labels')
        before, original = self.reports(), self.path.read_bytes()
        reader = self.open_store(read_only=True)
        self.assertEqual(reader.labels(), {})
        self.assertEqual(code(self, reader.set_label, live, 'Tablet', confirm=True), 'read_only')
        self.assertEqual(self.path.read_bytes(), original)
        writer = self.open_store()
        writer.set_label(revoked, 'Старый телефон', confirm=True)
        writer.set_label(live, 'Ноутбук', confirm=True)
        self.assertEqual(reader.labels(), {revoked: 'Старый телефон', live: 'Ноутбук'})
        self.assertEqual(self.reports(), before)
        self.assertEqual(writer.authorize(token, available=LIVE).grant_id, live)
        self.assertEqual(code(self, writer.authorize, old_token, available=LIVE), 'denied')

    def test_no_names_in_public_commands_or_reports(self):
        key, token = self.issue()
        self.store.set_label(key, 'Family tablet', confirm=True)
        self.store.authorize(token, available=LIVE)
        self.store.record_delivery(key)
        output = io.StringIO()
        with redirect_stdout(output):
            for action in (['status'], ['activity'], ['journal'], ['revoke', key], ['revoke-all']):
                self.assertEqual(vpn_grants.main(['--data', str(self.home), *action]), 0)
        self.assertEqual(self.store.labels(), {key: 'Family tablet'})
        public = json.dumps(self.reports()) + output.getvalue() + repr(self.store)
        for marker in ('Family tablet', 'label', token):
            self.assertNotIn(marker, public)

    def test_confirmation_id_and_private_text_rejections_preserve_the_old_name(self):
        key, token = self.issue()
        name = 'Дом ' * 9 + 'офис'
        self.assertEqual(len(name), vpn_grants.MAX_LABEL)
        self.store.set_label(key, name, confirm=True)
        before = self.path.read_bytes()
        for confirm in (False, None, 1, 'true', [], {}):
            self.assertEqual(code(self, self.store.set_label, key, '', confirm=confirm), 'confirmation_required')
        for unknown in ('grt_' + '0' * 24, None, [], token, key + '\n'):
            self.assertEqual(code(self, self.store.set_label, unknown, 'Home', confirm=True), 'unknown_grant')
        for text in (None, True, 123, [], {}, '   ', '1234', name + '1', 'A' * 32, 'pwk_sample',
                     token, 'pwg_ABC', 'sec_abc', key, 'Localhost', 'https://host.invalid/sub/',
                     '127.0.0.1', 'host.invalid', '::1', '2001:db8::1', 'demo@mail.invalid',
                     'user:pass', 'Bearer abc', 'password 123', 'API-key abc', 'secret-example',
                     'A\tB', 'X\n', '\x00X', 'A\u202eB', 'X\u200b', '\ud800', '<b>Device</b>'):
            with self.assertRaises(VpnError) as caught:
                self.store.set_label(key, text, confirm=True)
            self.assertEqual(str(caught.exception), 'invalid_label')
        self.assertEqual(self.store.labels(), {key: name})
        self.assertEqual(self.path.read_bytes(), before)

    def test_read_validates_stored_text_even_after_external_damage(self):
        good, _ = self.issue()
        bad, _ = self.issue()
        self.store.set_label(good, 'Дом', confirm=True)
        self.store.set_label(bad, 'Телефон', confirm=True)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE grant_labels SET label=? WHERE grant_id=?', ('http://hidden.invalid', bad))
        self.assertEqual(self.open_store(read_only=True).labels(), {good: 'Дом'})
        self.store.set_label(bad, '', confirm=True)
        self.assertEqual(self.store.revoke(bad)['state'], 'revoked')

    def test_many_revocations_and_expiry_keep_names_until_grants_are_pruned(self):
        names = {}
        for number in range(vpn_grants.MAX_ACTIVE + 1):
            key, _ = self.issue()
            names[key] = f'Phone {number}'
            self.store.set_label(key, names[key], confirm=True)
            self.store.revoke(key)
        expired, _ = self.issue(ttl=60)
        names[expired] = 'Temporary'
        self.store.set_label(expired, names[expired], confirm=True)
        keep, _ = self.issue(ttl=vpn_grants.MAX_TTL)
        names[keep] = 'Desktop'
        self.store.set_label(keep, names[keep], confirm=True)
        self.clock.advance(60)
        self.assertEqual(self.open_store().labels(), names)
        self.clock.advance(vpn_grants.RETAIN + 1)
        self.issue()  # Existing retention pass removes inactive grants and their names.
        self.assertEqual(self.store.labels(), {keep: 'Desktop'})
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute('SELECT grant_id, label FROM grant_labels').fetchall(), [(keep, 'Desktop')])
        self.assertEqual(code(self, self.store.set_label, expired, 'Old', confirm=True), 'unknown_grant')

    def test_concurrent_revoke_and_rename_never_restore_access(self):
        key, token = self.issue()
        other = self.open_store()
        ready = threading.Barrier(2, timeout=5)

        def rename():
            ready.wait()
            other.set_label(key, 'Рабочий', confirm=True)

        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(rename)
            ready.wait()
            self.store.revoke(key)
            task.result(timeout=5)
        self.assertEqual(self.open_store(read_only=True).labels(), {key: 'Рабочий'})
        self.assertEqual(code(self, other.authorize, token, available=LIVE), 'denied')
        self.assertEqual(other.status()['active'], 0)
