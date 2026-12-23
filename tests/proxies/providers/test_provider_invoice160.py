"""Saved counter CSVs through the public offline CLI and Desktop comparison."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import invoice as provider_invoice
from proxy_workbench.base import secrets
from tests.proxies.providers import test_budgets245 as fixture
from tests.support.offline_guard import offline_network


START, END = fixture.START, fixture.END
LABEL = 'Offline sample'


class SavedCounters(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(desk.close)
        self.server = SimpleNamespace(app=SimpleNamespace(personal=desk))
        fixture.prepare(self, provider=LABEL, storage='system')
        self.first = self.home / 'private-initial.csv'
        self.last = self.home / 'private-final.csv'
        self.write(self.first, self.body['rows'][:2])
        self.write(self.last, self.body['rows'][2:])

    def write(self, path, rows, sep=','):
        with path.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, delimiter=sep, quoting=csv.QUOTE_ALL)
            writer.writerow(['account_id', 'at', 'unit', 'used'])
            writer.writerow([])
            writer.writerows(rows)

    def cli(self, *files, extra=(), error=None, process=False, data=None, provider=LABEL):
        args = ['readings', '--data-dir', str(data or self.home), '--provider', provider]
        for path in files or (self.first, self.last):
            args.extend(['--snapshot', str(path)])
        args.extend(extra)
        if process:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'provider-invoice', *args],
                                  text=True, capture_output=True, timeout=30)
            output, stderr, status = proc.stdout, proc.stderr, proc.returncode
        else:
            out, err = io.StringIO(), io.StringIO()
            with (redirect_stdout(out), redirect_stderr(err),
                  patch.object(self.vault, 'get', side_effect=AssertionError),
                  patch.object(secrets, '_import_keyring', side_effect=AssertionError)):
                status = provider_invoice.main(args)
            output, stderr = out.getvalue(), err.getvalue()
        self.assertEqual(stderr, '')
        for token in (*self.ids, str(self.home), LABEL, 'private-', 'acc_', 'sec_', 'one.invalid', 'hidden-value'):
            self.assertNotIn(token, output)
        result = json.loads(output)
        self.assertEqual(status, 2 if error else 0, output)
        self.assertEqual(result.get('error'), error, output)
        if error:
            self.assertLessEqual(result.keys(), {'error', 'period', 'snapshot'})
        return result

    def test_public_cli_matches_desktop_and_leaves_every_input_untouched(self):
        at = datetime.fromtimestamp(START, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        self.body['rows'][0][1] = at
        self.write(self.first, self.body['rows'][:2])
        expected = provider_invoice.handler(self.server.app, self.body)['report']

        def saved():
            return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.home.iterdir()}

        before = saved()
        report = self.cli(process=True)
        self.assertEqual(report, expected)
        self.assertEqual(report, self.cli())
        self.assertEqual(saved(), before)
        self.assertEqual(report['totals'], dict(provider_change_bytes=157, gateway_bytes=150, failed_bytes=6,
                                                sessions=2, provider_minus_gateway_bytes=7, different=2))
        self.assertEqual([row['provider_minus_gateway_bytes'] for row in report['accounts']], [17, -10])

    def test_series_checks_shared_boundary_and_omits_all_results_on_late_failure(self):
        third = self.home / 'private-third.csv'
        rows = [[code, str(END + 60), 'B', value] for code, value in zip(self.ids, ['247', '560'])]
        self.write(third, rows)
        files = self.first, self.last, third
        self.assertEqual(self.cli(*files, error='history_gap')['period'], 2)
        fixture.session(self.conn, self.logins[0], END, END + 3, 20, 'system')
        fixture.session(self.conn, self.logins[1], END + 5, END + 60, 30, 'system')
        report = self.cli(*files, process=True)
        self.assertEqual(report['schema'], 'provider-readings-series/1')
        first, second = report['periods']
        self.assertEqual(first, self.cli())
        self.assertEqual(second, self.cli(self.last, third))
        self.assertEqual((second['totals']['provider_minus_gateway_bytes'], second['totals']['different']), (0, 2))
        rows[1][3] = '539'
        self.write(third, rows)
        self.assertEqual(self.cli(*files, error='counter_reset', process=True)['period'], 2)
        self.write(third, rows[:1])
        self.assertEqual(self.cli(*files, error='counter_mapping')['period'], 2)
        self.cli(self.last, self.first, error='invalid_time')
        self.cli(self.first, self.first, error='invalid_time')

    def test_full_series_uses_one_read_only_transaction(self):
        files = [self.first, self.last]
        for index in range(1, 31):
            at = END + index * 60
            for login in self.logins:
                fixture.session(self.conn, login, at - 60, at, 10, 'system')
            path = self.home / f'private-{index}.csv'
            self.write(path, [[code, str(at), 'B', str(initial + 10 * index)]
                              for code, initial in zip(self.ids, (217, 540))])
            files.append(path)

        connect = sqlite3.connect
        trace = []

        def observe(database, **kwargs):
            self.assertTrue(database.endswith('?mode=ro'))
            conn = connect(database, **kwargs)
            conn.set_trace_callback(trace.append)
            return conn

        with patch.object(sqlite3, 'connect', side_effect=observe) as opened:
            periods = self.cli(*files)['periods']
        opened.assert_called_once()
        self.assertEqual(trace.count('BEGIN'), 1)
        self.assertIn('PRAGMA query_only=ON', trace)
        self.assertEqual(len(periods), 31)
        self.assertTrue(all(row['totals']['different'] == 0 for row in periods[1:]))

    def test_all_storage_gaps_have_same_decisions_as_desktop(self):
        original = sqlite3.connect(':memory:')
        self.addCleanup(original.close)
        self.conn.backup(original)
        for sql, code in (
                ('UPDATE private_traffic SET bytes=bytes+1', 'history_gap'),
                ('DELETE FROM private_gateway_usage WHERE seq=2', 'history_gap'),
                ('DELETE FROM private_gateway_session_account WHERE seq=1', 'unassigned'),
                ('UPDATE private_gateway_session_account SET revision=2', 'login_changed'),
                ("UPDATE private_gateway_session_account SET source='unknown'", 'login_changed'),
                ('UPDATE private_gateway_usage SET ended=ended+1 WHERE seq=2', 'session_overlap'),
                ('UPDATE private_gateway_usage SET started=started-1 WHERE seq=1', 'session_overlap'),
                ('UPDATE private_gateway_usage SET ended=NULL WHERE seq=1', 'unfinished_session'),
                ('UPDATE private_gateway_usage SET verified=0', 'unverified_session')):
            with self.subTest(sql=sql):
                self.conn.execute(sql)
                try:
                    self.assertEqual(provider_invoice.handler(self.server.app, self.body)['code'], code)
                    self.cli(error=code)
                finally:
                    original.backup(self.conn)

    def test_units_exact_large_integer_bytes_and_decimal_comma(self):
        for unit, values, expected, delimiter, sep in (
                ('KiB', ['0,5', '0', '1', '0,5'], 1024, 'tab', '\t'),
                ('GB', ['0', '0', '0,000000001', '0'], 1, 'semicolon', ';'),
                ('B', ['9007199254740990', '0', '0', '9007199254740991'], 1, 'comma', ',')):
            with self.subTest(unit=unit):
                rows = [[code, at, unit, value] for (code, at, _, _), value in zip(self.body['rows'], values)]
                self.write(self.first, rows[:2], sep)
                self.write(self.last, rows[2:], sep)
                report = self.cli(extra=['--delimiter', delimiter, '--decimal', ','])
                self.assertEqual(report['totals']['provider_change_bytes'], expected)
                self.assertEqual(report, provider_invoice.handler(
                    self.server.app, dict(self.body, rows=rows, unit=unit, decimal=','))['report'])

    def test_unknown_duplicate_missing_mixed_columns_and_bounds(self):
        for column, value, code in (
                (0, 'f' * 32, 'counter_mapping'), (0, self.ids[0], 'counter_mapping'),
                (1, str(START), 'invalid_time'), (1, datetime.fromtimestamp(END, timezone.utc).isoformat(), 'invalid_time'),
                (2, 'KB', 'unit_mismatch'), (3, '499', 'counter_reset'),
                *((3, v, 'invalid_number') for v in ['9007199254740992', '+540', '0.5', '5e2', ' 540', 'hidden-value'])):
            with self.subTest(column=column, value=value):
                row = self.body['rows'][2].copy()
                row[column] = value
                self.write(self.last, [row, self.body['rows'][3]])
                self.cli(error=code)
        self.write(self.last, self.body['rows'][2:3])
        self.cli(error='counter_mapping')
        for at in (START + 366 * 86400 + 1, 10**10):
            self.write(self.last, [[code, str(at), 'B', '700'] for code in self.ids])
            self.cli(error='invalid_time')
        self.write(self.last, [[code, str(END), 'B', str(2**53 - 1)] for code in self.ids])
        self.cli(error='invalid_number')

    def test_bounded_files_and_redacted_errors(self):
        header = b'account_id,at,unit,used\n'
        original = self.last.read_bytes()
        self.last.write_bytes(original.ljust(256 * 1024, b'\n'))
        self.cli()
        for raw in (b'', b'\xff', b'hidden-value', header, header + b'a,b,c,d,e\n', header + b'"hidden-value',
                    header + b'a,b,c,d\n' * 2049, original + b'\0', original.ljust(256 * 1024 + 1, b'\n')):
            with self.subTest(size=len(raw)):
                self.last.write_bytes(raw)
                self.assertEqual(self.cli(error='invalid_file')['snapshot'], 2)
        self.cli(self.first, self.home, error='invalid_file')
        self.cli(self.first, self.home / 'hidden-value', error='invalid_file', process=True)
        self.cli(self.first, error='invalid_arguments')
        self.cli(*([self.first] * 33), error='invalid_arguments')
        self.cli(provider='hidden-value@example.invalid', error='invalid_request')
        for extra in (['--provider', 'hidden-value'], ['--data', 'hidden-value'], ['--hidden-value'],
                      ['--decimal', '.', '--decimal', ','], ['--delimiter', 'hidden-value']):
            self.cli(error='invalid_arguments', extra=extra)

    def test_no_links_special_files_or_initializing_storage(self):
        data = self.home / 'private-folder'
        self.cli(data=data, error='unavailable')
        self.assertFalse(data.exists())
        data.mkdir()
        self.cli(data=data, error='unavailable')
        self.assertEqual(list(data.iterdir()), [])
        db = data / personal.PRIVATE_DB
        db.write_bytes(b'hidden-value')
        self.cli(data=data, error='unavailable')
        self.assertEqual(db.read_bytes(), b'hidden-value')
        if hasattr(os, 'mkfifo'):
            fifo = self.home / 'private-fifo'
            os.mkfifo(fifo)
            self.cli(self.first, fifo, error='invalid_file', process=True)
        if os.name == 'nt':
            return
        linked = self.home / 'private-index'
        linked.mkdir()
        (linked / personal.PRIVATE_DB).symlink_to(self.home / personal.PRIVATE_DB)
        self.cli(data=linked, error='unavailable')
        (self.home / 'private-hardlink').hardlink_to(self.last)
        self.cli(error='invalid_file')
        link = self.home / 'private-link'
        link.symlink_to(self.first)
        self.cli(link, self.first, error='invalid_file')
        folder = self.home / 'private-alias'
        folder.symlink_to(self.home, target_is_directory=True)
        self.cli(folder / self.first.name, self.first, error='invalid_file')
        self.cli(self.first, self.first, data=folder, error='unavailable')
