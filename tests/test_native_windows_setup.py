"""The check of the real Windows installer: refusal, order of the changes and its verdicts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

FOLDER = Path(__file__).resolve().parents[1] / 'packaging' / 'native_checks'
sys.path.insert(0, str(FOLDER))
try:
    import split_tun as tun
    import windows_setup as check
finally:
    sys.path.remove(str(FOLDER))

APP = Path('/work/Программа')


class Windows:
    """The user's Path, one installer and the guard's side of the check."""

    def __init__(self, fault=''):
        self.fault, self.value, self.calls, self.folder = fault, None, [], False

    def write(self, value):
        self.value = value

    def change(self, label, do, undo, **_):
        self.calls.append(label)
        text = self.value[1] if self.value else ''
        if label in ('setup', 'update'):
            assert '/MERGETASKS=addtopath,!desktopicon' in do and f'/DIR={APP}' in do
            self.folder = True
            if f';{APP}' not in text and self.fault != 'not added' or self.fault == 'added twice':
                self.value = [2, f'{text};{APP}']
        elif label == 'removal':
            assert do[0] == str(APP / 'unins000.exe')
            self.folder = self.fault == 'files left'
            kept = {'entry left': text, 'path deleted': '', 'separator lost': text.replace(f';{APP}', '').replace(';;', ';')}
            text = kept.get(self.fault, text.replace(f';{APP}', ''))
            self.value = [2, text] if text else None

    def ask(self, op, label):
        self.calls.append((op, label))


class WindowsSetup(unittest.TestCase):
    def run_round(self, windows, before):
        with patch.object(check, 'stored', side_effect=lambda: windows.value), \
                patch.object(check, 'write', side_effect=windows.write), \
                patch.object(Path, 'exists', lambda path: windows.folder), \
                patch.object(check, 'wait', side_effect=lambda probe, code, _: tun.require(probe(), code)):
            check.check_round(windows, Path('/work/setup.exe'), APP, before)

    def test_every_path_returns_unchanged_and_the_way_back_is_forgotten_last(self):
        for before in ([2, 'C:\\Tools'], [2, check.ROUNDS[1]], None):
            with self.subTest(before=before):
                windows = Windows()
                self.run_round(windows, before)
                self.assertEqual(windows.value, before and [2, before[1] + ';' + check.LATER])
                self.assertEqual(windows.calls, ['setup', 'update', 'removal', ('forget', 'setup')])

    def test_each_mistake_of_the_installer_has_its_own_code(self):
        for fault, code in {'not added': 'path_entry_missing', 'added twice': 'path_entry_repeated',
                            'files left': 'program_folder_left', 'entry left': 'path_changed',
                            'path deleted': 'path_changed', 'separator lost': 'path_changed'}.items():
            with self.subTest(fault=fault), self.assertRaises(tun.CheckFailed) as caught:
                self.run_round(Windows(fault), [2, check.ROUNDS[1]])
            self.assertEqual(caught.exception.code, code)

    def test_the_first_value_is_saved_before_any_setup_starts(self):
        machine = Mock()
        steps = Mock()
        with patch.object(check, 'disposable'), patch.object(check, 'compile_setup', return_value=Path('setup.exe')), \
                patch.object(check, 'Machine') as guard, patch.object(check, 'stored', return_value=[1, 'C:\\Old']), \
                patch.object(check, 'check_round', steps.round):
            guard.return_value.__enter__.return_value = machine
            guard.return_value.__exit__.return_value = False
            steps.attach_mock(machine.change, 'change')
            self.assertEqual(check.run(), dict(ok=True, platform='windows', rounds=3, restored=True))
        first, *rounds = steps.mock_calls
        self.assertEqual(first.args, ('path', [], [check.write_command([1, 'C:\\Old'])]))
        self.assertEqual([call.args[3] for call in rounds], [[2, 'C:\\Old'], [2, check.ROUNDS[1]], None])
        self.assertEqual(json.loads(check.write_command([1, 'C:\\Old'])[-1]), [1, 'C:\\Old'])
        compile(check._WRITE, 'the restoring process', 'exec')

    def test_an_ordinary_computer_is_refused(self):
        env = {name: value for name, value in os.environ.items()
               if name not in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT', 'GITHUB_STEP_SUMMARY')}
        done = subprocess.run([sys.executable, '-B', FOLDER / 'windows_setup.py'], env=env, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual((done.returncode, json.loads(done.stdout)),
                         (2, dict(code='disposable_machine_required', ok=False)))


if __name__ == '__main__':
    unittest.main()
