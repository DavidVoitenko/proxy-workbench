"""Offline local reports, including the opt-in Git workflow in a temporary directory."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import events, service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


SECRET = 'SYNTHETIC-PRIVATE-ARCHIVE-CANARY'


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data, self.target = self.home / 'data', self.home / 'reports'
        self.data.mkdir()
        self.root = self.data / 'exports'
        self.enterContext(patch.dict(os.environ, {events.WEBHOOK_ENV: SECRET, 'GIT_AUTHOR_NAME': SECRET,
                                                  'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'user.name',
                                                  'GIT_CONFIG_VALUE_0': SECRET, 'GIT_DIR': str(self.home / 'decoy')}))
        self.enterContext(patch.object(events, '_post', side_effect=AssertionError))

    def publish(self, count=4, run=None):
        items = rows(count)
        for row, name in zip(items, ('http', 'https', 'socks4', 'socks5')):
            row['proxy'] = row['proxy'].replace('http:', name + ':')
        artifact = exportsvc.write_snapshot(
            self.root, items, scope=scope(), now=NOW, run_state=run,
            options=exportsvc.ExportOptions(readonly=False), extra=dict(private=SECRET))
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact

    def cli(self, *args, collection='col-1', once=True, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = __main__.main(['export-events', '--data', str(self.data), '--archive', str(self.target),
                                    '--collection', collection, *(['--once'] if once else []), *args])
        raw = log.getvalue()
        self.assertEqual(actual, status, raw)
        self.redacted(raw)
        return [json.loads(line) for line in raw.splitlines()]

    def redacted(self, text):
        for marker in (SECRET, '203.0.113.', 'col-1', 'prof-1', 'http://', '.generation-', str(self.home)):
            self.assertNotIn(marker, text)

    def test_no_implicit_collection_or_commit_mode(self):
        for options in (['--confirm-commit'], ['--archive', str(self.target)],
                        ['--archive', str(self.target), '--collection', 'col-1', '--interval', '0'],
                        ['--archive', str(self.target), '--collection', 'col-1', '--send']):
            with self.subTest(options=options), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                __main__.main(['export-events', '--data', str(self.data), *options])
            self.assertEqual(error.exception.code, 2)
        self.assertEqual(list(self.data.iterdir()), [])
        self.assertFalse(self.target.exists())

    def test_schedule_skips_equal_content_and_collects_empty_export(self):
        self.publish()
        waits = []

        def tick(delay):
            waits.append(delay)
            if len(waits) == 3:
                raise KeyboardInterrupt
            self.publish(4 if len(waits) == 1 else 0)

        with patch.object(events, 'time', SimpleNamespace(time=time.time, sleep=tick)):
            log = self.cli('--interval', '15', once=False, status=130)
        self.assertEqual(waits, [15] * 3)
        self.assertEqual(log, [dict(result='archived', seq=1), dict(result='unchanged', seq=2),
                               dict(result='archived', seq=3)])
        self.assertEqual(events._inbox_report(self.data / events.INBOX, 10)['retained'], 3)
        self.assertFalse((self.data / events.JOURNAL).exists())
        self.assertFalse((self.target / '.git').exists())
        self.assertEqual(json.loads((self.target / 'summary.json').read_text())['exported'], 0)
        self.assertEqual(self.cli(), [dict(result='unchanged', seq=3)])

    def test_verification_and_collection_scope(self):
        self.assertEqual(self.cli()[0]['result'], 'no_publication')
        self.publish(run=dict(state='partial', stop_reason='stopped', checked=4, scope_candidates=5))
        self.assertEqual(self.cli()[0]['result'], 'incomplete')
        artifact = self.publish()
        self.assertEqual(self.cli(collection='different')[0]['result'], 'other_collection')
        filename = artifact.directory / 'status.json'
        saved = filename.read_bytes()
        filename.write_text(json.dumps(dict(json.loads(saved), collection_id='different')))
        self.cli(status=2)
        filename.write_bytes(saved)
        (artifact.directory / 'https.txt').write_bytes(b'changed\n')
        self.cli(status=2)
        self.assertFalse(self.target.exists())
        self.assertEqual(events._inbox_report(self.data / events.INBOX, 10)['retained'], 0)

    def test_refuse_foreign_directory_and_changed_files(self):
        self.publish()
        self.target.mkdir()
        (self.target / '.git').mkdir()
        self.cli('--confirm-commit', status=2)
        self.assertEqual(list((self.target / '.git').iterdir()), [])
        self.target = self.target / 'nested'
        self.cli('--confirm-commit', status=2)
        self.assertFalse(self.target.exists())
        self.target = self.home / 'dedicated'
        self.cli()
        (self.target / 'README.md').write_text(SECRET)
        self.publish(0)
        self.cli('--confirm-commit', status=2)
        self.assertEqual((self.target / 'README.md').read_text(), SECRET)
        self.assertFalse((self.target / '.git').exists())

    @unittest.skipUnless(shutil.which('git'), 'Git is optional')
    def test_opt_in_only_commits_verified_reports_and_ignores_hooks(self):
        def git(*args):
            env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
            env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='')
            return subprocess.check_output(['git', *args], cwd=self.target, env=env, text=True, timeout=15)

        self.publish()
        self.cli()
        self.assertFalse((self.target / '.git').exists())
        self.assertEqual(self.cli('--confirm-commit')[0]['result'], 'committed')
        self.assertFalse((self.home / 'decoy').exists())
        self.assertEqual(self.cli('--confirm-commit')[0]['result'], 'unchanged')
        names = git('ls-files').splitlines()
        self.assertEqual(set(names), {'README.md', 'summary.json', 'http.json', 'https.json',
                                      'socks4.json', 'socks5.json'})
        self.assertIn('Proxy Workbench', git('show', 'HEAD:README.md'))
        for name in ('http', 'https', 'socks4', 'socks5'):
            self.assertEqual(json.loads(git('show', f'HEAD:{name}.json')),
                             dict(protocol=name, published_at=NOW, exported=1))
        hook = self.target / '.git/hooks/pre-commit'
        hook.parent.mkdir()
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o700)
        self.publish(0)
        self.assertEqual(self.cli()[0]['result'], 'archived')
        self.assertEqual(git('rev-list', '--count', 'HEAD').strip(), '1')
        self.assertEqual(self.cli('--confirm-commit')[0]['result'], 'committed')
        self.assertEqual(git('rev-list', '--count', 'HEAD').strip(), '2')
        self.assertEqual(git('status', '--porcelain'), '')
        self.redacted(git('log', '--all', '--format=fuller', '-p'))
        # Even a staged file no longer visible on disk must not enter the next commit.
        private = self.target / 'private.txt'
        private.write_text(SECRET)
        git('add', '--', 'private.txt')
        private.unlink()
        self.publish()
        self.cli('--confirm-commit', status=2)
        self.assertEqual(git('rev-list', '--count', 'HEAD').strip(), '2')
        git('restore', '--staged', '--', 'private.txt')
        with (self.target / '.git/config').open('a') as handle:
            handle.write('\n[user]\n\tname = ' + SECRET + '\n')
        self.publish()
        self.cli('--confirm-commit', status=2)
        self.assertEqual(git('rev-list', '--count', 'HEAD').strip(), '2')
