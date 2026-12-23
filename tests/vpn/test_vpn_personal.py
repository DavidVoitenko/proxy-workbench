"""Manual approvals against synthetic PersonalDesk data with no external I/O."""
from contextlib import closing
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.core import Bindings, render_config
from proxy_workbench.vpn.exits import Source, Trust, VpnError
from proxy_workbench.vpn.personal import MAX_AGE, PersonalPool
from tests.support.offline_guard import offline_network


HOST = 'hidden-endpoint.invalid'
TEXT = f'https://private-user:private-password@{HOST}:8080'
TARGET = 'https://service.invalid/ready'


def selection(rows):
    return [{k: item[k] for k in ('id', 'revision', 'storage')} for item in rows]


class PoolTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)))
        self.desk._db['system'] = personal._connect(':memory:')
        self.now = time.time()
        self.pool = PersonalPool(self.desk, clock=lambda: self.now)

    def add(self, text=TEXT, storage='session', **fields):
        plan = self.desk.handle('preview', {'text':text})
        result = self.desk.handle('import', dict(ticket=plan['ticket'], storage=storage, **fields))
        return [r for r in result['items'] if r['storage'] == storage]

    def record(self, item, *, age=1, status='passed', update=True):
        conn = self.desk._db[item['storage']]
        at = self.now - age
        self.assertTrue(personal_history.record(conn, item['id'], item['revision'], TARGET,
                                                status, 15.5, at, country='DE'))
        if update:
            conn.execute('UPDATE personal SET checked_at=?, status=?, country=?, latency_ms=? WHERE id=?',
                         (at, status, 'DE', 15.5, item['id']))

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(VpnError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), code)

    def test_real_desk_to_private_config_without_secrets_or_vault_reads_in_chooser(self):
        items = self.add(TEXT + '\nsocks5h://user2:password2@another.invalid:1080',
                         provider='Demo', note='private-note')
        self.assertEqual(self.pool.candidates(), [])
        for item in items:
            self.record(item)
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('premature secret read')):
            seen = self.pool.candidates()
            self.assertEqual(len(seen), 2)
            self.assertEqual(seen[0], dict(id=items[0]['id'], revision=1, storage='session',
                                            provider='Demo', latency_ms=15.5, country='DE', checked_at=self.now - 1))
            self.error('approval_required', self.pool.resolve)
            request = selection(seen[::-1])
            receipt = self.pool.approve(request, confirm=True)
            self.assertEqual(receipt, request)
            for marker in ('private-', HOST, 'another.invalid', 'sec_', 'password2', 'user2'):
                self.assertNotIn(marker, json.dumps([seen, receipt]) + repr(self.pool._approved))
            receipt.clear()
            request[0]['revision'] = 9999
        exits = self.pool.resolve()
        self.assertEqual([x.entry.endpoint.scheme for x in exits], ['socks5h', 'https'])
        self.assertTrue(all(x.trust is Trust.OWN and x.source is Source.OWNER_APPROVED for x in exits))
        self.assertTrue(all(x.udp is None and x.ipv6 is None for x in exits))
        encoded = json.loads(render_config(exits, Bindings(17123, 17124)).to_bytes())
        self.assertEqual({p['password'] for p in encoded['proxies']}, {'private-password', 'password2'})
        self.assertNotIn('private-password', repr(self.pool._approved))
        self.assertEqual(list(self.home.iterdir()), [])
        self.pool.revoke()
        self.error('approval_required', self.pool.resolve)
        self.error('approval_required', PersonalPool(self.desk).resolve)

    def test_exact_confirmation_and_unambiguous_bounded_selection(self):
        items = self.add('\n'.join(f'node-{i}.invalid:8000' for i in range(31)))
        for item in items:
            self.record(item)
        keys = selection(self.pool.candidates())
        self.assertEqual(len(keys), 31)
        first = keys[0]
        for confirm in (False, None, 1, 'true', [], {}):
            self.error('confirmation_required', self.pool.approve, [first], confirm=confirm)
        for choice in ([], None, first, keys, [first,first], [items[0]], ['invalid'],
                       [dict(first, storage='system')], [dict(first, revision=True)],
                       [dict(first, revision=2)], [dict(first, storage='other')],
                       [dict(first, id='acc_' + '0'*24)], [dict(first, trust='own')]):
            self.error('invalid_selection', self.pool.approve, choice, confirm=True)
        self.assertEqual(len(self.pool.approve(keys[:30], confirm=True)), 30)
        exits = self.pool.resolve()
        self.assertEqual(len(exits), 30)
        self.assertTrue(all(x.entry.username is None and x.entry.password is None for x in exits))
        self.error('invalid_selection', self.pool.approve, keys, confirm=True)
        self.error('approval_required', self.pool.resolve)

    def test_freshness_future_status_and_quarantine(self):
        items = self.add('\n'.join(f'node-{i}.invalid:8000' for i in range(5)))
        self.record(items[0], age=MAX_AGE - 1)
        self.record(items[1], age=MAX_AGE)
        self.record(items[2], age=-1)
        self.record(items[3], status='blocked')
        self.record(items[4], age=10)
        for age in (8, 7, 6):
            self.record(items[4], age=age, status='proxy_error', update=False)
        self.assertTrue(list(self.desk._items())[4]['history']['quarantined'])
        self.assertEqual(selection(self.pool.candidates()), selection(items[:1]))
        self.pool.approve(selection(items[:1]), confirm=True)
        self.now += 1
        self.error('approval_expired', self.pool.resolve)
        self.error('approval_required', self.pool.resolve)

    def test_rotation_and_new_pass_require_fresh_approval(self):
        item, = self.add()
        self.record(item)
        self.pool.approve(selection([item]), confirm=True)
        result = self.desk.handle('rotate', dict(ids=[item['id']], password='replacement-password'))
        updated, = result['items']
        self.assertEqual(updated['revision'], 2)
        self.now = time.time()
        self.record(updated, age=0)
        self.error('approval_expired', self.pool.resolve)
        self.error('invalid_selection', self.pool.approve, selection([item]), confirm=True)
        self.pool.approve(selection([updated]), confirm=True)
        self.assertEqual(self.pool.resolve()[0].entry.password, 'replacement-password')
        self.desk.handle('delete', dict(ids=[item['id']]))
        self.error('approval_expired', self.pool.resolve)

    def test_store_lock_and_replacement_revoke_the_whole_group(self):
        first, = self.add()
        second, = self.add('http://a:b@another.invalid:8080', 'system')
        for item in (first, second):
            self.record(item)
        keys = selection([first, second])
        self.pool.approve(keys, confirm=True)
        self.vault.lock()
        self.error('approval_expired', self.pool.resolve)
        self.assertEqual(selection(self.pool.candidates()), keys[:1])
        self.vault.unlock()
        self.error('approval_required', self.pool.resolve)
        self.pool.approve(keys, confirm=True)
        # Reopening an identical database and vault must not resurrect consent.
        replacement = secrets.MemoryVault()
        for ref in self.vault.refs():
            replacement.stage(ref, self.vault.get(ref))
            replacement.mark_ready(ref)
        self.desk._system = replacement
        self.error('approval_expired', self.pool.resolve)
        self.pool.approve(keys, confirm=True)
        self.assertEqual(len(self.pool.resolve()), 2)
        replacement.lock()
        self.pool.candidates()
        replacement.unlock()
        self.error('approval_required', self.pool.resolve)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_unlock_same_file_before_next_pool_call_does_not_restore_approval(self):
        phrase = 'synthetic-only-passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        item, = self.add(storage='file')
        self.record(item)
        self.desk._save_file()
        path = self.home / file_vault.FILENAME
        before = path.read_bytes()
        keys = selection([item])
        self.pool.approve(keys, confirm=True)
        self.assertEqual(len(self.pool.resolve()), 1)
        self.assertEqual(path.read_bytes(), before)
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=phrase))
        self.error('approval_expired', self.pool.resolve)
        self.assertEqual(selection(self.pool.candidates()), keys)
        self.pool.approve(keys, confirm=True)
        self.assertEqual(len(self.pool.resolve()), 1)
        self.assertEqual(path.read_bytes(), before)

    def test_desk_closure_and_corrupt_storage_do_not_expose_details(self):
        item, = self.add()
        self.record(item)
        self.pool.approve(selection([item]), confirm=True)
        with patch.object(self.desk, '_items', side_effect=ValueError('hidden-endpoint.invalid')):
            self.error('unavailable', self.pool.candidates)
        self.error('approval_required', self.pool.resolve)
        self.pool.approve(selection([item]), confirm=True)
        self.desk.close()
        self.error('approval_expired', self.pool.resolve)
        self.error('unavailable', self.pool.candidates)
        self.error('unavailable', self.pool.approve, selection([item]), confirm=True)

    def test_prompt_delay_vault_failure_and_duplicate_exits(self):
        first, = self.add()
        self.record(first)
        self.pool.approve(selection([first]), confirm=True)
        read = self.desk._session.get

        def delayed(ref):
            self.now += MAX_AGE
            return read(ref)

        with patch.object(self.desk._session, 'get', side_effect=delayed):
            self.error('approval_expired', self.pool.resolve)
        self.now -= MAX_AGE
        self.pool.approve(selection([first]), confirm=True)
        with patch.object(self.desk._session, 'get', side_effect=RuntimeError('PRIVATE-marker')):
            self.error('approval_expired', self.pool.resolve)
        self.error('approval_required', self.pool.resolve)
        second, = self.add(TEXT, 'system')
        self.record(second)
        self.pool.approve(selection([first, second]), confirm=True)
        self.error('approval_expired', self.pool.resolve)

    def test_expired_budget_and_local_rules_are_rechecked_and_metadata_is_bounded(self):
        item, = self.add(provider=HOST, limit_mb=1)
        self.record(item)
        conn = self.desk._db['session']
        conn.execute("UPDATE personal SET country='private-marker',latency_ms=-1")
        seen, = self.pool.candidates()
        self.assertEqual((seen['provider'], seen['country'], seen['latency_ms']), ('',None,None))
        self.pool.approve(selection([item]), confirm=True)
        path = self.home / 'denylist.txt'
        path.write_text('https://' + HOST + ':8080\n')
        self.error('approval_expired', self.pool.resolve)
        self.assertFalse(self.pool.candidates())
        path.write_text('')
        self.pool.approve(selection([item]), confirm=True)
        conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER)')
        conn.execute('INSERT INTO private_traffic VALUES(?,1000000)', (item['id'],))
        self.error('approval_expired', self.pool.resolve)
        conn.execute('DELETE FROM private_traffic')
        conn.execute('UPDATE personal SET expires=?', ((date.today()-timedelta(days=1)).isoformat(),))
        self.assertFalse(self.pool.candidates())
