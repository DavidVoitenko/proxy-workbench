"""Offline lookups via the same early doctor path as a dependency-less launch."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import diagnostics, i18n
from proxy_workbench.reports import doctor
from proxy_workbench.reports.doctor_explain import explain
from tests.support.offline_guard import offline_network


class DoctorExplainTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'fixture-private-marker'
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def cli(self, *args, lang='en', expected=0):
        env = dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_LANG=lang,
                   PROXY_WORKBENCH_DATA=str(self.data), PROXY_WORKBENCH_API_TOKEN='fixture-private-marker')
        child = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'doctor', *args],
                               env=env, cwd=Path(__file__).resolve().parents[2],
                               text=True, capture_output=True, timeout=30, encoding='utf-8')
        self.attempts.collect_children()
        self.assertNotIn('fixture-private-marker', child.stdout + child.stderr)
        self.assertNotIn('Traceback', child.stdout + child.stderr)
        self.assertEqual(child.returncode, expected, child.stderr)
        self.assertFalse(self.data.exists())
        if '--json' in args:
            self.assertEqual(child.stderr, '')
            report = json.loads(child.stdout)
            self.assertIs(report['ok'], expected == 0)
            self.assertIs(report['internet_checked'], False)
            self.assertTrue(report['title'] and report['action'])
            return report
        self.assertFalse(child.stdout if expected else child.stderr)
        return child.stderr if expected else child.stdout

    def test_normal_doctor_options_still_dispatch_to_the_checks(self):
        with patch.object(doctor, 'run', return_value=0) as run:
            self.assertEqual(entry.main(['doctor', '--api-p', '0', '--json']), 0)
        self.assertEqual(run.call_args.kwargs['api_port'], 0)
        self.assertTrue(run.call_args.kwargs['as_json'])
        self.assertNotIn('explain', run.call_args.kwargs)

    def test_collection_recovery_in_both_languages(self):
        for lang, word in [('en', 'free space'), ('ru', 'свободное место')]:
            report = self.cli('--json', '--explain', 'E_DATA_WRITE', lang=lang)
            self.assertEqual(report['code'], 'E_DATA_WRITE')
            for fragment in (word, 'run', 'API', '--data', '/resume', 'paused'):
                self.assertIn(fragment, report['action'])
            text = self.cli('--explain=E_STATE_JOB_INTERRUPTED', lang=lang)
            self.assertIn('E_STATE_JOB_INTERRUPTED', text)
            self.assertIn('run', text)
            self.assertIn('/resume', text)

    def test_startup_api_and_network_codes(self):
        text = self.cli('--explain', 'STARTUP_ADDRESS_IN_USE', lang='ru')
        self.assertIn('порт', text)
        self.assertIn('--api-port', text)
        api = self.cli('--explain', 'E_AUTH_EXPIRED', '--json')
        self.assertIn('expired', api['title'])
        self.assertIn('API key', api['action'])
        for code in ('HTTP_407', 'HTTP_429', 'HTTP_503', 'DNS_ERROR', 'TLS_ERROR'):
            result = self.cli('--explain', code, '--json')
            self.assertEqual(result['code'], code)
            self.assertEqual(result['action'], diagnostics.help_for(code, lang='en').action)

    def test_unknown_and_malformed_input_never_echoes_arguments(self):
        secret = 'fixture-private-marker'
        self.assertIn('Unknown error code', self.cli('--explain', secret, expected=2))
        for args in [(f'https://user:{secret}@example.invalid/',), ('DNS_ERROR', secret),
                     ('--token=' + secret,), ('--explain=' + secret,), ('DNS_ERROR', '--port', secret),
                     ('DNS_ERROR', '--explain', 'TLS_ERROR'),
                     ('DNS_ERROR\n' + secret,), ('SOURCE_REDIRECT_' + secret,), ('',), ()]:
            with self.subTest(args=args):
                report = self.cli('--json', '--explain', *args, expected=2, lang='ru')
                self.assertEqual(report['code'], 'UNKNOWN_CODE')
                self.assertIn('Неизвестный', report['title'])

    def test_never_inspects_the_machine_or_uses_a_data_argument(self):
        with patch.object(doctor, 'inspect', side_effect=AssertionError), \
                patch.object(doctor.paths, 'default_data', side_effect=AssertionError), \
                patch.object(doctor.sqlite3, 'connect', side_effect=AssertionError), \
                patch.object(doctor.socket, 'socket', side_effect=AssertionError):
            for code, expected in [('E_DATA_WRITE', 0), ('E_VALIDATION_FIELD', 0), ('unknown', 2)]:
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    result = entry.main(['doctor', '--data', str(self.data), '--explain', code, '--json'])
                self.assertEqual(result, expected)
                self.assertNotIn('fixture-private-marker', output.getvalue())
                self.assertEqual(json.loads(output.getvalue())['ok'], expected == 0)
        self.assertFalse(self.data.exists())

    def test_lookup_still_works_with_missing_dependencies(self):
        script = """import runpy, sys
for name in ('httpx', 'keyring', 'cryptography', 'socksio'):
    sys.modules[name] = None
sys.argv = ['proxy-workbench', 'doctor', '--explain', 'E_AUTH_EXPIRED', '--json']
try:
    runpy.run_module('proxy_workbench', run_name='__main__')
finally:
    assert 'proxy_workbench.proxies.checks.engine' not in sys.modules
    assert 'proxy_workbench.web.app' not in sys.modules
"""
        child = subprocess.run([sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[2],
                               env=dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data)),
                               text=True, capture_output=True, timeout=30, encoding='utf-8')
        self.attempts.collect_children()
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(json.loads(child.stdout)['code'], 'E_AUTH_EXPIRED')
        self.assertFalse(self.data.exists())

    def test_known_codes_have_translated_advice(self):
        from proxy_workbench.web.api.v1 import MESSAGES
        codes = set(diagnostics.CODES) | set(diagnostics.CONTRACT_CODES) | set(i18n.CODES) | set(MESSAGES) | {
            'STARTUP_DEPENDENCY_MISSING', 'STARTUP_ADDRESS_IN_USE', 'STARTUP_ACCESS_DENIED',
            'STARTUP_DISK_FULL', 'STARTUP_DATABASE_NEWER', 'STARTUP_DATABASE_FOREIGN', 'STARTUP_DATABASE',
            'DATABASE_CHECK_INCOMPLETE', 'DATA_UNWRITABLE', 'DATABASE_BUSY', 'PORT_UNAVAILABLE',
            'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE', 'DEADLINE_EXCEEDED', 'ConnectTimeout',
            'E_STATE_JOB_TRANSITION', 'E_STATE_JOB_INTERRUPTED', 'E_DATA_WRITE',
            'EACCES', 'ENOSPC', 'EADDRINUSE', 'SOURCE_DNS_ERROR', 'SOURCE_REDIRECT_TOO_MANY',
        }
        for code in sorted(codes):
            with self.subTest(code=code):
                with patch.object(i18n, 'LANG', 'ru'):
                    ru = explain(code)
                with patch.object(i18n, 'LANG', 'en'):
                    en = explain(code)
                self.assertEqual(ru[0], code)
                self.assertEqual(en[0], code)
                self.assertNotEqual(ru[1], en[1])
                self.assertNotEqual(ru[2], en[2])
