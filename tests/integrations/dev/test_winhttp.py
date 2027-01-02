"""Opt-in WinHTTP parser, scope table and stateful offline undo tests."""
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n
from proxy_workbench.base.local_network import LocalHTTPServer
from proxy_workbench.integrations.dev import tools, winhttp
from tests.gateway.test_launch_local import Fixture
from tests.support.offline_guard import offline_network


class FakeNetsh:
    """In-memory state machine simulating `netsh winhttp` without touching the OS."""

    def __init__(self, server=None, bypass=None):
        self.server = server
        self.bypass = bypass
        self.calls = []
        self.fail_writes = False

    def __call__(self, cmd, shell=False, capture_output=True, text=True, timeout=15):
        assert shell is False
        self.calls.append(list(cmd))
        if cmd[:3] == ['netsh', 'winhttp', 'show']:
            if self.server is None:
                out = 'Current WinHTTP proxy settings:\n\n    Direct access (no proxy server).\n'
            else:
                out = f'Current WinHTTP proxy settings:\n\n    Proxy Server(s) :  {self.server}\n'
                if self.bypass:
                    out += f'    Bypass List     :  {self.bypass}\n'
                else:
                    out += '    Bypass List     :  (none)\n'
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr='')
        if self.fail_writes:
            return subprocess.CompletedProcess(cmd, 1, stdout='', stderr='Access is denied.')
        if cmd[:4] == ['netsh', 'winhttp', 'set', 'proxy']:
            self.server = None
            self.bypass = None
            for part in cmd[4:]:
                if part.startswith('proxy-server='):
                    self.server = part.partition('=')[2]
                elif part.startswith('bypass-list='):
                    self.bypass = part.partition('=')[2]
            return subprocess.CompletedProcess(cmd, 0, stdout='', stderr='')
        if cmd[:4] == ['netsh', 'winhttp', 'reset', 'proxy']:
            self.server = None
            self.bypass = None
            return subprocess.CompletedProcess(cmd, 0, stdout='', stderr='')
        raise AssertionError(f'unexpected command: {cmd}')


class WinHTTPTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.folder = self.data / 'tools'
        env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP') if k in os.environ}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), PROXY_WORKBENCH_DATA=str(self.data))
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(tools, '_session', return_value={}))
        self.server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.calls = []
        self.server.status = 200, b'{"available":1}'
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_port
        os.environ['PROXY_WORKBENCH_GATEWAY_PORT'] = str(self.port)

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            actual = entry.main(['tools', *args])
        self.assertEqual(actual, code, out.getvalue())
        return out.getvalue()

    def test_parse_show_proxy_direct_configured_and_invalid(self):
        self.assertEqual(
            winhttp.parse_show_proxy('Current WinHTTP proxy settings:\n    Direct access (no proxy server).\n'),
            {'direct': True, 'server': None, 'bypass': None},
        )
        self.assertEqual(
            winhttp.parse_show_proxy('Proxy Server(s) :  corp:8080\nBypass List     :  *.internal;<local>\n'),
            {'direct': False, 'server': 'corp:8080', 'bypass': '*.internal;<local>'},
        )
        for bad in ('', 'garbage output', 'Proxy Server(s) : user:pass@corp:8080\n'):
            with self.assertRaises(winhttp.WinHTTPError):
                winhttp.parse_show_proxy(bad)

    def test_scope_command_explains_each_layer(self):
        out = self.cli('scope')
        self.assertIn('WinINet', out)
        self.assertIn('WinHTTP', out)
        self.assertIn('PowerShell', out)
        self.assertIn('Excel', out)

    def test_manual_changes_during_confirmation_and_restore_are_preserved(self):
        fake = FakeNetsh()

        def change_during_prompt(_):
            fake.server = 'manual.proxy:9000'
            return 'y'

        with patch.object(winhttp, '_current_platform', return_value='win32'), patch.object(winhttp.subprocess, 'run', fake):
            with patch('builtins.input', side_effect=change_during_prompt):
                self.cli('winhttp', 'on', code=1)
            self.assertEqual(fake.server, 'manual.proxy:9000')
            self.assertFalse((self.folder / 'winhttp.json').exists())
            self.cli('winhttp', 'on', '--yes')
            plan = winhttp.plan_off(self.folder)
            fake.server = 'another.proxy:9000'
            with self.assertRaises(winhttp.WinHTTPError):
                winhttp.apply_off(plan)
            self.assertEqual(fake.server, 'another.proxy:9000')
            self.assertTrue(plan.journal.exists())

    def test_damaged_journal_cannot_claim_a_manual_proxy_as_ours(self):
        fake = FakeNetsh(server='manual:9000')
        self.folder.mkdir(parents=True, exist_ok=True)
        journal = self.folder / 'winhttp.json'
        journal.write_text('{"before":{"direct":true,"server":null,"bypass":null},'
                           '"after":{"direct":false,"server":"manual:9000","bypass":null},'
                           '"source":"gateway","port":8899}', encoding='utf-8')
        journal.chmod(0o600)
        with self.assertRaises(winhttp.WinHTTPError):
            winhttp.plan_off(self.folder, platform='win32', runner=fake)
        self.assertTrue(journal.exists())

    def test_failed_write_that_took_effect_keeps_undo(self):
        fake = FakeNetsh()
        plan = winhttp.plan_on(self.folder, self.port, 'gateway', platform='win32', runner=fake)

        def late_failure(cmd, **kwargs):
            result = fake(cmd, **kwargs)
            if 'set' in cmd:
                result.returncode = 1
            return result

        with self.assertRaises(winhttp.WinHTTPError):
            winhttp.apply_on(plan, runner=late_failure, platform='win32')
        self.assertIsNotNone(fake.server)
        self.assertTrue(plan.journal.exists())

    def test_success_exit_code_without_restoration_keeps_undo(self):
        fake = FakeNetsh()
        options = dict(platform='win32', runner=fake)
        plan = winhttp.plan_on(self.folder, self.port, 'gateway', **options)
        winhttp.apply_on(plan, **options)
        undo = winhttp.plan_off(self.folder, **options)

        def ignored(cmd, **kwargs):
            if cmd[2] == 'reset':
                return subprocess.CompletedProcess(cmd, 0)
            return fake(cmd, **kwargs)

        with self.assertRaises(winhttp.WinHTTPError):
            winhttp.apply_off(undo, runner=ignored, platform='win32')
        self.assertTrue(undo.journal.exists())
        self.assertTrue(winhttp.apply_off(undo, **options))

    def test_on_decline_confirm_and_offline_restore_from_direct(self):
        fake = FakeNetsh()
        with patch.object(winhttp, '_current_platform', return_value='win32'), patch.object(winhttp.subprocess, 'run', fake):
            with patch('builtins.input', return_value='no') as ask:
                self.cli('winhttp', 'on', code=1)
                ask.assert_called_once()
            self.assertIsNone(fake.server)
            self.assertFalse((self.folder / 'winhttp.json').exists())

            with patch('builtins.input', return_value='y'):
                self.cli('winhttp', 'on')
            self.assertEqual(fake.server, winhttp.expected_server(self.port))
            self.assertEqual(fake.bypass, winhttp.BYPASS)
            self.assertIn('A saved undo record is present', self.cli('winhttp', 'status'))
            self.assertIn('already set', self.cli('winhttp', 'on', '--yes'))

            # Restore works offline even when the gateway is down.
            with patch.object(tools, 'endpoint', side_effect=AssertionError):
                self.cli('winhttp', 'off')
            self.assertIsNone(fake.server)
            self.assertIsNone(fake.bypass)
            self.assertFalse((self.folder / 'winhttp.json').exists())

    def test_exact_restore_of_previous_proxy_and_manual_override_left_alone(self):
        fake = FakeNetsh(server='old.proxy:3128', bypass='*.corp;<local>')
        with patch.object(winhttp, '_current_platform', return_value='win32'), patch.object(winhttp.subprocess, 'run', fake):
            out = self.cli('winhttp', 'on', '--yes')
            self.assertIn('Replaces the current WinHTTP setting', out)
            self.assertEqual(fake.server, winhttp.expected_server(self.port))
            self.cli('winhttp', 'off')
            self.assertEqual((fake.server, fake.bypass), ('old.proxy:3128', '*.corp;<local>'))

            # If the user changes WinHTTP later, off keeps their value and prints what was saved.
            self.cli('winhttp', 'on', '--yes')
            fake.server = 'manual.proxy:9000'
            out = self.cli('winhttp', 'off')
            self.assertIn('left as it is', out)
            self.assertIn('old.proxy:3128', out)
            self.assertIn('Bypass: *.corp;<local>', out)
            self.assertEqual(fake.server, 'manual.proxy:9000')
            self.assertFalse((self.folder / 'winhttp.json').exists())

    def test_failed_netsh_cleans_up_journal_and_non_windows_refuses_safely(self):
        fake = FakeNetsh()
        fake.fail_writes = True
        with patch.object(winhttp, '_current_platform', return_value='win32'), patch.object(winhttp.subprocess, 'run', fake):
            self.cli('winhttp', 'on', '--yes', code=1)
            self.assertFalse((self.folder / 'winhttp.json').exists())

        with patch.object(winhttp, '_current_platform', return_value='darwin'):
            out = self.cli('winhttp', 'status', code=1)
            self.assertIn('only on Windows', out)

    def test_timeout_reports_error_and_preserves_journal_on_set(self):
        fake = FakeNetsh()

        def timeout_on_set(cmd, shell=False, capture_output=True, text=True, timeout=15):
            if cmd[:3] == ['netsh', 'winhttp', 'set']:
                raise subprocess.TimeoutExpired(cmd, timeout)
            return fake(cmd, shell=shell, capture_output=capture_output, text=text, timeout=timeout)

        with patch.object(winhttp, '_current_platform', return_value='win32'), \
                patch.object(winhttp.subprocess, 'run', timeout_on_set):
            out = self.cli('winhttp', 'on', '--yes', code=1)
            self.assertIn('timed out', out.lower())
            self.assertTrue((self.folder / 'winhttp.json').exists())

    def test_corrupt_journal_raises_winhttp_error_instead_of_running_none(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        journal = self.folder / 'winhttp.json'
        journal.write_text('{not-json', encoding='utf-8')
        journal.chmod(0o600)
        with patch.object(winhttp, '_current_platform', return_value='win32'):
            with self.assertRaises(winhttp.WinHTTPError):
                winhttp.plan_off(self.folder)
            journal.write_text('{"before": {"direct": false, "server": null, "bypass": null}, "after": {"direct": false, "server": "http=127.0.0.1:8899;https=127.0.0.1:8899", "bypass": "<local>"}}', encoding='utf-8')
            journal.chmod(0o600)
            with self.assertRaises(winhttp.WinHTTPError):
                winhttp.plan_off(self.folder)


if __name__ == '__main__':
    unittest.main()
