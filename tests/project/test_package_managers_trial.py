"""The trial of WinGet, Scoop and Homebrew: the origin comes first, every step is looked at, and nothing leaves the machine."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import package_managers_trial as trial

TAG = 'v4.7.0'


class Trial(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.release = self.work / 'release'
        for folder in (self.release, self.work / 'home'):
            folder.mkdir()
        self.calls, self.installed, self.stays = [], None, False
        self.app = self.work / 'Programs'
        self.enterContext(patch.object(trial, 'command', self.command))
        self.enterContext(patch.object(trial, 'confirmed', self.confirmed))
        self.enterContext(patch.object(trial, 'opens', lambda program, home: self.calls.append('opened')))
        self.enterContext(patch.object(trial.winget_install, 'registration', lambda code: self.installed))
        self.enterContext(patch.object(trial.pm.desktop, 'sha256_file', lambda path: 'a' * 64))

    def confirmed(self, tag, name, folder):
        self.calls.append('confirmed')
        return dict(name=name, sha256='a' * 64)

    def command(self, *argv, **options):
        words = [str(part) for part in argv]
        self.calls.append(' '.join(words[:3]) if words[0] in ('brew', 'winget.exe') else Path(words[0]).name)
        if words[:2] == ['winget.exe', 'install']:
            self.app.mkdir()
            self.installed = '4.7.0', self.app
            self.manifests = {path.name: path.read_text() for path in Path(words[3]).iterdir()}
        if words[:2] == ['winget.exe', 'uninstall'] and not self.stays or words[0].endswith('unins000.exe'):
            self.app.rmdir()
            self.installed = None
        if words[:2] == ['brew', 'tap-new']:
            (self.work / 'tap').mkdir()
        if words[:2] == ['brew', '--repository']:
            return str(self.work / 'tap')
        if words[:3] == ['brew', 'install', '--cask']:
            self.cask = (self.work / 'tap' / 'Casks' / 'proxy-workbench.rb').read_text()
            (Path(words[3].partition('=')[2]) / trial.pm.APP_BUNDLE).mkdir()
        if words[:2] == ['brew', 'uninstall']:
            (self.work / 'Applications' / trial.pm.APP_BUNDLE).rmdir()
        return 'Proxy Workbench 4.7.0'

    def test_winget(self):
        for stays, by in ((False, 'winget uninstall'), (True, 'its own uninstaller')):
            with self.subTest(stays=stays), redirect_stdout(io.StringIO()):
                self.stays, self.calls = stays, []
                work = self.work / str(stays)
                work.mkdir()
                report = trial.by_winget(TAG, self.release, work)
                self.assertTrue(report['started'] and report['removed_by'].startswith(by))
                self.assertLess(self.calls.index('confirmed'), self.calls.index('winget.exe install --manifest'))
                self.assertLess(self.calls.index('winget.exe validate --manifest'), self.calls.index('winget.exe install --manifest'))
                self.assertLess(self.calls.index('opened'), self.calls.index('winget.exe uninstall --manifest'))
        text = next(text for name, text in self.manifests.items() if 'installer' in name)
        self.assertIn('proxy-workbench-4.7.0-windows-x64-setup.exe', text)

    def test_homebrew(self):
        with patch.object(trial.subprocess, 'run', return_value=SimpleNamespace(returncode=0)), \
                patch.object(trial.platform, 'machine', return_value='arm64'):
            report = trial.by_homebrew(TAG, self.release, self.work)
        self.assertEqual((report['arch'], report['asked_by_macos'], report['started']), ('arm64', True, True))
        self.assertEqual(self.calls[:3], ['confirmed', 'confirmed', 'brew tap-new --no-git'])
        self.assertEqual(self.calls[-1], 'brew untap --force')
        self.assertIn('on_intel do', self.cask)

    def test_a_failure_is_red_and_the_others_still_run(self):
        said, seen = io.StringIO(), []

        def works(tag, folder, work):
            seen.append(tag)
            return dict(installed='4.7.0')

        def fails(tag, folder, work):
            raise trial.pm.PackageManagerError('first line\nmore')

        with (patch.dict(trial.os.environ, {'RUNNER_ENVIRONMENT': 'github-hosted', 'GITHUB_STEP_SUMMARY': ''}),
              patch.dict(trial.WAYS, {'winget': (sys.platform, fails), 'scoop': (sys.platform, works)}), redirect_stdout(said)):
            self.assertEqual(trial.main(['--tag', TAG, 'winget', 'scoop']), 1)
        self.assertEqual(seen, [TAG])
        self.assertIn('::error title=winget does not work with v4.7.0::first line\n', said.getvalue())
        with patch.dict(trial.os.environ, {'RUNNER_ENVIRONMENT': ''}), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            trial.main(['scoop'])

    def test_the_workflow_only_reads(self):
        text = (ROOT / '.github/workflows/package-managers.yml').read_text(encoding='utf-8')
        job = text[text.index('  installs:\n'):text.index('\n  macos:\n')]
        self.assertNotIn('write', job)
        self.assertNotIn('secrets.', job)
        source = Path(trial.__file__).read_text(encoding='utf-8')
        for word in ('winget submit', 'wingetcreate', 'git push', 'gh pr', 'bump-cask'):
            self.assertNotIn(word, source + job)


if __name__ == '__main__':
    unittest.main()
