"""Reconcile synthetic Decodo syncs and gateway settlements without an OS vault."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, usage as personal_usage
from proxy_workbench.proxies.providers import invoice as provider_invoice
from proxy_workbench.base import secrets
from tests.proxies.own import test_decodo196 as fixture
from tests.support.offline_guard import offline_network


START = 1_755_000_000.75
END = START + 60


class DecodoReadings(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)
        fixture.simulate(self)
        with patch('time.time', return_value=START):
            preview = self.sync('preview', **fixture.FORM)
            self.sync('connect', ticket=preview['ticket'], confirm=True)
        self.conn = self.desk._db['system']
        self.entry, = self.conn.execute('SELECT access_id FROM provider_link').fetchone()

    def sync(self, action, **data):
        return self.desk.handle('provider-' + action, dict(storage='system', source='decodo', **data))

    def refresh(self, used=1.130000117, *, at=END, limit=10):
        self.users[1].update(traffic=used, traffic_limit=limit)
        with patch('time.time', return_value=at):
            self.sync('refresh')

    def session(self, begin=START + 5, stop=START + 10, *, entry=None):
        entry = entry or self.entry
        options = dict(access_id=entry, storage='system', revision=1)
        with patch('time.time', return_value=begin):
            seq = personal_usage.begin(self.conn, 'Decodo', **options)
        if stop is not None:
            counts = dict(bytes_up=40, bytes_down=60, failed_bytes=7, requests=2, errors=1, verified=True)
            with patch('time.time', return_value=stop):
                personal_usage.settle(self.conn, seq, counts, 100)
            self.conn.execute('CREATE TABLE IF NOT EXISTS private_traffic(id TEXT PRIMARY KEY,bytes INTEGER)')
            self.conn.execute('INSERT INTO private_traffic VALUES(?,100) ON CONFLICT(id) DO UPDATE SET bytes=bytes+100',
                              (entry,))

    def cli(self, action, error=None, *, process=False):
        args = [action, '--data-dir', str(self.home)]
        calls = list(self.calls)
        if process:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'provider-invoice', *args],
                                  text=True, capture_output=True, timeout=30)
            self.assertEqual(proc.stderr, '')
            output, status = proc.stdout, proc.returncode
        else:
            stream = io.StringIO()
            with patch.object(self.vault, 'get', side_effect=AssertionError), redirect_stdout(stream):
                status = provider_invoice.main(args)
            output = stream.getvalue()
        self.assertEqual(calls, self.calls)
        for marker in (fixture.KEY, fixture.LOGIN, fixture.PASSWORD, self.entry, 'sec_', 'gate.decodo', str(self.home)):
            self.assertNotIn(marker, output)
        result = json.loads(output)
        self.assertIs(result['invoice'], False)
        self.assertIs(result['billing_period_verified'], False)
        self.assertEqual(result.get('error'), error, output)
        self.assertEqual(status, 2 if error else 0)
        if error:
            self.assertNotIn('provider_minus_gateway_bytes', result)
        return result

    def test_public_cli_compares_two_saved_sync_times_only_once(self):
        self.session(START - 12, START - 5)
        self.assertEqual(self.cli('start', process=True)['start'], START)
        self.session()
        self.refresh()
        old = self.desk.path.read_bytes()
        result = self.cli('compare', process=True)
        self.assertEqual((result['start'], result['end']), (START, END))
        self.assertEqual((result['gateway_bytes'], result['failed_bytes'], result['sessions']), (100, 7, 1))
        self.assertEqual((result['provider_change_bytes'], result['provider_minus_gateway_bytes']), (117, 17))
        self.assertEqual(self.cli('compare'), result)
        self.assertEqual(old, self.desk.path.read_bytes())
        self.sync('disconnect', confirm=True)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM provider_usage_baseline').fetchone()[0], 0)
        self.cli('compare', 'sync_required')

    def test_first_gateway_session_and_active_baseline(self):
        self.cli('compare', 'start_required')
        self.cli('start')
        self.cli('compare', 'new_sync_required')
        self.session()
        self.cli('start', 'gateway_not_idle_at_sync')
        self.refresh(1.13)
        self.assertEqual(self.cli('compare')['provider_minus_gateway_bytes'], -100)
        self.cli('start')
        self.refresh(1.14, at=END + 1)
        self.cli('compare', 'no_sessions')

    def test_intermediate_reset_and_malformed_or_changed_reading(self):
        self.cli('start')
        self.session()
        self.refresh(0.5)
        self.cli('compare', 'counter_reset_or_limit_changed')
        self.refresh(2, at=END + 10)
        self.cli('compare', 'reading_gap')
        self.cli('start')
        self.refresh(2.5, at=END + 20, limit=None)
        self.cli('compare', 'counter_reset_or_limit_changed')
        self.conn.execute("UPDATE provider_usage_snapshot SET used_gb=0.0000000005")
        self.cli('compare', 'inexact_reading')
        self.conn.execute("UPDATE provider_usage_snapshot SET used_gb='invalid'")
        self.cli('start', 'invalid_reading')
        self.conn.execute("UPDATE provider_account SET failure='provider_key'")
        self.cli('compare', 'sync_required')

    def test_same_label_manual_login_does_not_contribute(self):
        plan = self.desk.handle('preview', dict(text='http://other:fake@private.invalid:7337'))
        items = self.desk.handle('import', dict(ticket=plan['ticket'], storage='system', provider='Decodo'))['items']
        other, = [item['id'] for item in items if item['id'] != self.entry]
        self.cli('start')
        self.session()
        self.session(START + 13, START + 16, entry=other)
        self.refresh()
        self.assertEqual(self.cli('compare')['gateway_bytes'], 100)

    def test_errors_are_private_and_do_not_create_a_baseline(self):
        self.cli(fixture.KEY, 'invalid_arguments', process=True)
        self.conn.execute('DELETE FROM provider_usage_snapshot')
        self.cli('start', 'sync_required')
        self.assertIsNone(self.conn.execute(
            "SELECT name FROM sqlite_master WHERE name='provider_usage_baseline'").fetchone())

    def test_source_and_entry_changes_invalidate_baseline(self):
        self.cli('start')
        self.session()
        self.refresh()
        for table, field, replacement in (
                ('private_gateway_session_account', 'source', 'manual'),
                ('private_gateway_session_account', 'revision', 2),
                ('provider_account', 'ref', 'sec_' + 'b' * 32),
                ('provider_link', 'row_key', 'decodo:' + 'c' * 64)):
            with self.subTest(field=field):
                original, = self.conn.execute(f'SELECT {field} FROM {table}').fetchone()
                self.conn.execute(f'UPDATE {table} SET {field}=?', (replacement,))
                self.cli('compare', 'login_changed')
                self.conn.execute(f'UPDATE {table} SET {field}=?', (original,))
                self.assertEqual(self.cli('compare')['provider_change_bytes'], 117)

    def test_missing_settlements_are_never_reported_as_zero(self):
        self.cli('start')
        self.session()
        self.session(START + 15, START + 23)
        self.refresh()
        self.conn.execute('DELETE FROM private_gateway_usage WHERE seq=1')
        self.cli('compare', 'history_gap')
        self.conn.execute('UPDATE private_gateway_usage SET verified=0')
        self.cli('compare', 'unverified_session')
        self.conn.execute('DELETE FROM private_gateway_session_account')
        self.cli('compare', 'unassigned')

    def test_partial_seconds_and_unfinished_sessions(self):
        self.cli('start')
        self.session(START, START + 3)
        self.refresh()
        self.cli('compare', 'session_overlap')
        self.session(END - 2, END)
        self.cli('compare', 'gateway_not_idle_at_sync')
        self.session(END + 3, None)
        self.cli('start', 'gateway_not_idle_at_sync')
