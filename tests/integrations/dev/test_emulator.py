"""Android emulator-only proxy helper tests using a stateful fake adb runner."""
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
from proxy_workbench.integrations.dev import emulator, tools
from tests.gateway.test_launch_local import Fixture
from tests.support.offline_guard import offline_network


class FakeAdb:
    """In-memory adb simulating emulators and a physical phone."""

    def __init__(self, devices):
        self.devices = dict(devices)  # serial -> (state, http_proxy)
        self.calls = []

    def __call__(self, cmd, shell=False, capture_output=True, text=True, timeout=15):
        assert shell is False
        self.calls.append(list(cmd))
        if cmd == ['adb', 'devices']:
            lines = ['List of devices attached']
            for serial, (state, _) in self.devices.items():
                lines.append(f'{serial}\t{state}')
            return subprocess.CompletedProcess(cmd, 0, stdout='\n'.join(lines) + '\n', stderr='')
        if cmd[:2] == ['adb', '-s'] and cmd[3:5] == ['shell', 'settings']:
            serial = cmd[2]
            state, current = self.devices[serial]
            action = cmd[5]
            if action == 'get':
                return subprocess.CompletedProcess(cmd, 0, stdout=(current or 'null') + '\n', stderr='')
            if action == 'put':
                self.devices[serial] = (state, cmd[8])
                return subprocess.CompletedProcess(cmd, 0, stdout='', stderr='')
            if action == 'delete':
                self.devices[serial] = (state, None)
                return subprocess.CompletedProcess(cmd, 0, stdout='', stderr='')
        raise AssertionError(f'unexpected adb command: {cmd}')


class EmulatorTests(unittest.TestCase):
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

    def test_ignores_physical_phones_and_offline_emulators(self):
        fake = FakeAdb({
            'ABC123PHONE': ('device', None),
            'emulator-5554': ('device', None),
            'emulator-5556': ('offline', None),
        })
        with patch.object(emulator.shutil, 'which', return_value='/usr/bin/adb'), \
                patch.object(emulator.subprocess, 'run', fake):
            self.assertEqual(emulator.list_emulators(), ['emulator-5554'])
            out = self.cli('emulator', 'status')
            self.assertIn('emulator-5554', out)
            self.assertNotIn('ABC123PHONE', out)
            self.assertIn(f'-http-proxy http://127.0.0.1:{self.port}', out)
            self.cli('emulator', 'on', '--serial', 'ABC123PHONE', '--yes', code=1)

    def test_on_decline_confirm_and_offline_restore(self):
        fake = FakeAdb({'emulator-5554': ('device', None)})
        with patch.object(emulator.shutil, 'which', return_value='/usr/bin/adb'), \
                patch.object(emulator.subprocess, 'run', fake):
            with patch('builtins.input', return_value='no') as ask:
                self.cli('emulator', 'on', code=1)
                ask.assert_called_once()
            self.assertIsNone(fake.devices['emulator-5554'][1])

            with patch('builtins.input', return_value='y'):
                self.cli('emulator', 'on')
            self.assertEqual(fake.devices['emulator-5554'][1], f'10.0.2.2:{self.port}')
            self.assertIn('already set', self.cli('emulator', 'on', '--yes'))

            with patch.object(tools, 'endpoint', side_effect=AssertionError):
                self.cli('emulator', 'off')
            self.assertEqual(fake.devices['emulator-5554'][1], ':0')
            self.assertFalse((self.folder / 'emulator-emulator-5554.json').exists())

    def test_restores_previous_proxy_and_leaves_manual_change(self):
        fake = FakeAdb({'emulator-5554': ('device', 'old.proxy:8080')})
        with patch.object(emulator.shutil, 'which', return_value='/usr/bin/adb'), \
                patch.object(emulator.subprocess, 'run', fake):
            self.cli('emulator', 'on', '--yes')
            self.assertEqual(fake.devices['emulator-5554'][1], f'10.0.2.2:{self.port}')
            self.cli('emulator', 'off')
            self.assertEqual(fake.devices['emulator-5554'][1], 'old.proxy:8080')

            self.cli('emulator', 'on', '--yes')
            fake.devices['emulator-5554'] = ('device', 'manual:9999')
            out = self.cli('emulator', 'off')
            self.assertIn('left as it is', out)
            self.assertIn('old.proxy:8080', out)
            self.assertEqual(fake.devices['emulator-5554'][1], 'manual:9999')

    def test_manual_changes_during_confirmation_and_restore_are_preserved(self):
        serial = 'emulator-5554'
        fake = FakeAdb({serial: ('device', None)})

        def change_during_prompt(_):
            fake.devices[serial] = ('device', 'manual.proxy:9000')
            return 'y'

        with patch.object(emulator.subprocess, 'run', fake):
            with patch('builtins.input', side_effect=change_during_prompt):
                self.cli('emulator', 'on', '--serial', serial, code=1)
            self.assertEqual(fake.devices[serial][1], 'manual.proxy:9000')
            self.assertFalse((self.folder / 'emulator-emulator-5554.json').exists())
            self.cli('emulator', 'on', '--serial', serial, '--yes')
            plan = emulator.plan_off(self.folder, serial)
            fake.devices[serial] = ('device', 'another.proxy:9000')
            with self.assertRaises(emulator.EmulatorError):
                emulator.apply_off(plan)
            self.assertEqual(fake.devices[serial][1], 'another.proxy:9000')
            self.assertTrue(plan.journal.exists())

    def test_damaged_journal_cannot_claim_a_manual_proxy_as_ours(self):
        serial = 'emulator-5554'
        fake = FakeAdb({serial: ('device', 'manual:9000')})
        self.folder.mkdir(parents=True, exist_ok=True)
        journal = self.folder / 'emulator-emulator-5554.json'
        journal.write_text('{"serial":"emulator-5554","before":null,"after":"manual:9000",'
                           '"source":"gateway","port":8899}', encoding='utf-8')
        journal.chmod(0o600)
        with self.assertRaises(emulator.EmulatorError):
            emulator.plan_off(self.folder, serial, runner=fake)
        self.assertTrue(journal.exists())

    def test_failed_write_that_took_effect_keeps_undo(self):
        serial = 'emulator-5554'
        fake = FakeAdb({serial: ('device', None)})
        plan = emulator.plan_on(self.folder, serial, self.port, 'gateway', runner=fake)

        def late_failure(cmd, **kwargs):
            result = fake(cmd, **kwargs)
            if 'put' in cmd:
                result.returncode = 1
            return result

        with self.assertRaises(emulator.EmulatorError):
            emulator.apply_on(plan, runner=late_failure)
        self.assertIsNotNone(fake.devices[serial][1])
        self.assertTrue(plan.journal.exists())

    def test_success_exit_code_without_restoration_keeps_undo(self):
        serial = 'emulator-5554'
        fake = FakeAdb({serial: ('device', 'old.proxy:8080')})
        plan = emulator.plan_on(self.folder, serial, self.port, 'gateway', runner=fake)
        emulator.apply_on(plan, runner=fake)
        undo = emulator.plan_off(self.folder, serial, runner=fake)

        def ignored(cmd, **kwargs):
            if 'put' in cmd:
                return subprocess.CompletedProcess(cmd, 0)
            return fake(cmd, **kwargs)

        with self.assertRaises(emulator.EmulatorError):
            emulator.apply_off(undo, runner=ignored)
        self.assertTrue(undo.journal.exists())
        self.assertTrue(emulator.apply_off(undo, runner=fake))

    def test_requires_serial_when_multiple_emulators_are_running(self):
        fake = FakeAdb({
            'emulator-5554': ('device', None),
            'emulator-5556': ('device', None),
        })
        with patch.object(emulator.shutil, 'which', return_value='/usr/bin/adb'), \
                patch.object(emulator.subprocess, 'run', fake):
            out = self.cli('emulator', 'on', '--yes', code=1)
            self.assertIn('--serial', out)

    def test_timeout_reports_error_and_preserves_journal_on_put(self):
        fake = FakeAdb({'emulator-5554': ('device', None)})

        def timeout_on_put(cmd, shell=False, capture_output=True, text=True, timeout=15):
            if 'put' in cmd:
                raise subprocess.TimeoutExpired(cmd, timeout)
            return fake(cmd, shell=shell, capture_output=capture_output, text=text, timeout=timeout)

        with patch.object(emulator.shutil, 'which', return_value='/usr/bin/adb'), \
                patch.object(emulator.subprocess, 'run', timeout_on_put):
            out = self.cli('emulator', 'on', '--yes', code=1)
            self.assertIn('timed out', out.lower())
            self.assertTrue((self.folder / 'emulator-emulator-5554.json').exists())

    def test_corrupt_journal_raises_emulator_error(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        journal = self.folder / 'emulator-emulator-5554.json'
        journal.write_text('{bad-json', encoding='utf-8')
        journal.chmod(0o600)
        with self.assertRaises(emulator.EmulatorError):
            emulator.plan_off(self.folder, 'emulator-5554')
        with self.assertRaises(emulator.EmulatorError):
            emulator.plan_on(self.folder, 'emulator-5554', self.port, 'gateway', runner=FakeAdb({'emulator-5554': ('device', None)}))


if __name__ == '__main__':
    unittest.main()
