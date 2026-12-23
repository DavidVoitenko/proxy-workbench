"""Installation checks on throwaway data, without any outbound I/O."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db
from proxy_workbench.reports import doctor
from tests.support.offline_guard import offline_network


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'fixture-private-marker'
        self.path = self.data / db.DB_FILENAME
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data),
                                     PROXY_WORKBENCH_API_TOKEN='do-not-echo-this'))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def cli(self, *args, json_output=True):
        out, err = io.StringIO(), io.StringIO()
        command = ['doctor', '--api-port', '0', '--gateway-port', '0', *args]
        if json_output:
            command.append('--json')
        with redirect_stdout(out), redirect_stderr(err):
            code = entry.main(command)
        self.assertNotIn('fixture-private-marker', out.getvalue() + err.getvalue())
        self.assertNotIn('do-not-echo-this', out.getvalue() + err.getvalue())
        self.assertEqual(err.getvalue(), '')
        if not json_output:
            return code, out.getvalue()
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        self.assertFalse(report['internet_checked'])
        for check in report['checks']:
            if not check['ok']:
                self.assertTrue(check['action'], check)
        return {check['name']: check for check in report['checks']}

    def test_port_details_are_opt_in_and_report_requested_conflicts(self):
        self.data.mkdir()
        for enabled in (False, True):
            args = ['doctor','--data',str(self.data),'--api-port','0','--gateway-port','0','--json']
            if enabled:
                args.extend(['--port-details','--api-port','38175','--gateway-port','38175'])
            out = io.StringIO()
            with redirect_stdout(out):
                code = entry.main(args)
            report = json.loads(out.getvalue())
            self.assertEqual('port_details' in report,enabled)
            self.assertNotIn('fixture-private-marker',out.getvalue())
            if enabled:
                self.assertEqual(code,1)
                self.assertFalse(report['ok'])
                self.assertFalse(report['port_details']['owner_verified'])
                self.assertEqual(report['port_details']['conflicts'],1)
                self.assertEqual(report['port_details']['ports'][0]['port'],38175)

    def test_module_starts_without_importing_the_cli_or_keyring(self):
        # The child inherits offline_guard, including the prohibition on DNS.
        script = """import runpy, sys
sys.modules['httpx'] = None
sys.modules['keyring'] = None
sys.argv = ['proxy-workbench', 'doctor', '--api-port', '0', '--gateway-port', '0', '--json']
try:
    runpy.run_module('proxy_workbench', run_name='__main__')
finally:
    assert 'proxy_workbench.proxies.checks.engine' not in sys.modules
"""
        child = subprocess.run([sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[2],
                               text=True, capture_output=True, timeout=30, encoding='utf-8')
        self.assertEqual(child.returncode, 1, child.stderr)
        self.assertNotIn('Traceback', child.stderr)
        self.attempts.collect_children()
        checks = json.loads(child.stdout)['checks']
        missing = {check['name'] for check in checks if check['code'] == 'DEPENDENCY_MISSING'}
        self.assertTrue({'httpx', 'keyring'} <= missing, checks)
        self.assertFalse(self.data.exists())

    def test_no_default_data_creation_or_network_connection(self):
        with patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connection')), \
                patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')):
            checks = self.cli()
        self.assertEqual(checks['database']['params']['type'], 'missing')
        self.assertFalse(checks['data']['params']['exists'])
        self.assertGreater(checks['disk']['params']['free_bytes'], 0)
        self.assertFalse(self.data.exists())
        for name in ('api_port', 'gui_port', 'gateway_port', 'resources', 'python'):
            self.assertTrue(checks[name]['ok'], checks[name])
        for name in doctor.DEPENDENCIES:
            self.assertTrue(checks[name]['params']['version'], checks[name])

    def test_current_database_verified_without_changing_files(self):
        db.migrate(self.path)
        before = {path.name: path.read_bytes() for path in self.data.iterdir()}
        checks = self.cli('--data', str(self.data))
        self.assertEqual(checks['database']['params']['schema'], db.SCHEMA_VERSION)
        self.assertEqual(checks['database']['params']['quick_check'], 'ok')
        self.assertEqual({path.name: path.read_bytes() for path in self.data.iterdir()}, before)
        code, text = self.cli(json_output=False)
        self.assertEqual(code, 0, text)
        self.assertIn('quick_check OK', text)

    def test_committed_wal_schema_is_not_ignored(self):
        db.migrate(self.path)
        with closing(db.connect(self.path)) as conn:
            conn.execute('PRAGMA wal_autocheckpoint=0')
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
            check = self.cli()['database']
            self.assertEqual(check['code'], 'DATABASE_VERSION')
            self.assertEqual(check['params']['schema'], db.SCHEMA_VERSION + 1)

    def test_check_budget_never_reports_an_unfinished_integrity_check_as_success(self):
        db.migrate(self.path)
        with closing(db.connect(self.path)) as conn, conn:
            conn.execute('BEGIN')
            conn.executemany('INSERT INTO endpoints(id,canonical) VALUES (?,?)',
                             [(str(i), f'http://item-{i}.invalid:80') for i in range(5000)])
        with patch.object(doctor, 'CHECK_SECONDS', 0):
            self.assertEqual(self.cli()['database']['code'], 'DATABASE_CHECK_INCOMPLETE')

    def test_registered_cli_path_preserves_data_before_verb(self):
        with patch.object(doctor, 'run', return_value=0) as run:
            self.assertEqual(entry.main(['--data', str(self.data), 'doctor', '--json']), 0)
        self.assertEqual(run.call_args.kwargs['data'], self.data)
        self.assertTrue(run.call_args.kwargs['as_json'])

    def test_foreign_newer_broken_and_incomplete_sqlite_are_not_migrated(self):
        self.data.mkdir()
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('CREATE TABLE unrelated(a)')
            self.assertEqual(self.cli()['database']['code'], 'DATABASE_FOREIGN')
            conn.execute(f'PRAGMA application_id={db.APPLICATION_ID}')
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
            self.assertEqual(self.cli()['database']['code'], 'DATABASE_VERSION')
            self.assertEqual(db.read_header(conn)[0], db.SCHEMA_VERSION + 1)
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION}')
            self.assertEqual(self.cli()['database']['code'], 'DATABASE_SCHEMA')
        self.path.write_bytes(b'broken sqlite data')
        self.assertEqual(self.cli()['database']['code'], 'DATABASE_UNREADABLE')
        self.assertEqual(self.path.read_bytes(), b'broken sqlite data')

    def test_busy_port_flagged_without_connecting_or_disrupting_listener(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            port = listener.getsockname()[1]
            checks = self.cli('--api-port', str(port))
            self.assertEqual(checks['api_port']['code'], 'PORT_UNAVAILABLE')
            self.assertEqual(listener.getsockname()[1], port)
            listener.setblocking(False)
            with self.assertRaises(BlockingIOError):
                listener.accept()

    def test_bad_version_and_storage_failures_do_not_hide_other_checks(self):
        with patch.object(doctor, '_pins', return_value={'httpx': '0.0.0'}), \
                patch.object(doctor.shutil, 'disk_usage', return_value=SimpleNamespace(free=0)), \
                patch.object(doctor.tempfile, 'TemporaryFile', side_effect=PermissionError('fixture-private-marker')):
            checks = self.cli()
        self.assertEqual(checks['httpx']['code'], 'DEPENDENCY_VERSION')
        self.assertEqual(checks['disk']['code'], 'DISK_LOW')
        self.assertEqual(checks['data']['code'], 'DATA_UNWRITABLE')
        self.assertTrue(checks['gateway_port']['ok'])

    def test_broken_default_path_still_returns_safe_json(self):
        with patch.object(doctor.paths, 'default_data', side_effect=PermissionError('fixture-private-marker')):
            checks = self.cli()
        self.assertEqual(checks['data']['code'], 'DATA_UNAVAILABLE')
        self.assertTrue(checks['api_port']['ok'])

    def test_headless_image_has_no_ui_but_needs_valid_service_presets(self):
        package = self.home / 'proxy_workbench'
        (package / 'data').mkdir(parents=True)
        for name in ('requirements.txt', 'proxytool.py'):
            (self.home / name).touch()
        for name, body in [('sources.json', [1]), ('source-catalog.json', {'sources': [1]}),
                           ('openapi.json', {'openapi': '3', 'paths': {'/': {}}}),
                           ('data/service_sets.json', {'presets': [1], 'service_sets': [1]})]:
            (package / name).write_text(json.dumps(body), encoding='utf-8')
        self.assertEqual(doctor._installation(package), 'headless')
        self.assertTrue(doctor._resources(package, 'headless').ok)
        for kind in ('wheel', 'frozen', 'source'):
            self.assertIn('ui/index.html', doctor._resources(package, kind).detail)
        (package / 'data/service_sets.json').write_text('{}', encoding='utf-8')
        self.assertFalse(doctor._resources(package, 'headless').ok)
