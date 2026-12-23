"""Publish aggregate reports and retrieve them with a separate offline Git client."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import events as export_events, events_archive as archive, service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


PRIVATE = 'PRIVATE-REPORT-CANARY'


@unittest.skipUnless(shutil.which('git'), 'Git is optional')
class PublishReports(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.source = self.home / 'data', self.home / 'reports'
        self.repo, self.reader = self.home / 'counts.git', self.home / 'reader'
        self.data.mkdir()
        self.args = ['export-events', '--data', str(self.data), '--archive', str(self.source),
                     '--collection', 'col-1']
        self.enterContext(patch.dict(os.environ, {
            'GIT_DIR': str(self.home / 'decoy'), 'GIT_AUTHOR_NAME': PRIVATE, 'GIT_AUTHOR_EMAIL': PRIVATE,
            'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'core.hooksPath', 'GIT_CONFIG_VALUE_0': str(self.home),
            export_events.WEBHOOK_ENV: PRIVATE,
        }))
        self.enterContext(patch.object(export_events, '_post', side_effect=AssertionError))

    def publish(self, count):
        root = self.data / 'exports'
        artifact = exportsvc.write_snapshot(root, rows(count), scope=scope(), now=NOW,
                                           options=exportsvc.ExportOptions(readonly=False),
                                           extra=dict(private=PRIVATE))
        exportsvc.publish(artifact, root, confirm=True)

    def cli(self, *, status=0, destination=None, interval=None):
        output = io.StringIO()
        args = self.args + ['--confirm-commit', '--publish-local', str(destination or self.repo)]
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(args + (['--interval', str(interval)] if interval else ['--once']))
        self.assertEqual(code, status, output.getvalue())
        self.redacted(output.getvalue())
        return [json.loads(line)['result'] for line in output.getvalue().splitlines()]

    def git(self, directory, *args):
        env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='file')
        return subprocess.check_output(['git', '-c', 'core.hooksPath=' + os.devnull, *args],
                                       cwd=directory, env=env, text=True, timeout=15, stderr=subprocess.PIPE).strip()

    def redacted(self, text):
        for marker in (PRIVATE, '203.0.113.', 'col-1', 'prof-1', '.generation-', str(self.home)):
            self.assertNotIn(marker, text)

    def test_schedule_clone_pull_and_restart(self):
        self.publish(3)
        ticks = []

        def wait(seconds):
            ticks.append(seconds)
            if len(ticks) == 1:
                self.git(self.home, 'clone', '--no-local', str(self.repo), 'reader')
                self.assertEqual(json.loads((self.reader / 'summary.json').read_text())['exported'], 3)
                self.publish(3)
            elif len(ticks) == 2:
                self.publish(0)
            else:
                raise KeyboardInterrupt

        with patch.object(export_events, 'time', SimpleNamespace(time=export_events.time.time, sleep=wait)):
            self.assertEqual(self.cli(interval=900, status=130), ['published', 'unchanged', 'published'])
        self.assertEqual(ticks, [900] * 3)
        self.assertEqual(self.cli(), ['unchanged'])
        self.assertEqual(self.git(self.repo, 'rev-parse', '--is-bare-repository'), 'true')
        self.assertEqual(self.git(self.repo, 'remote'), '')
        self.assertFalse((self.home / 'decoy').exists())
        self.git(self.reader, 'pull', '--ff-only')
        self.assertEqual(self.git(self.reader, 'rev-list', '--count', 'HEAD'), '2')
        self.assertEqual(json.loads((self.reader / 'summary.json').read_text())['exported'], 0)
        files = {'README.md', 'summary.json', 'http.json', 'https.json', 'socks4.json', 'socks5.json'}
        self.assertEqual(set(self.git(self.reader, 'ls-files').splitlines()), files)
        for name in files:
            self.assertEqual((self.reader / name).read_bytes(), (self.source / name).read_bytes())
        self.redacted(self.git(self.reader, 'log', '--all', '--format=fuller', '-p'))

    def test_publication_starts_with_current_report_and_can_be_paused(self):
        def commit_only():
            with redirect_stdout(io.StringIO()):
                self.assertEqual(__main__.main(self.args + ['--confirm-commit', '--once']), 0)

        self.publish(1)
        commit_only()
        self.assertFalse(self.repo.exists())
        self.publish(3)
        commit_only()
        self.assertEqual(self.cli(), ['published'])
        self.assertEqual(self.git(self.repo, 'rev-list', '--count', 'HEAD'), '1')
        self.publish(2)
        commit_only()
        self.assertEqual(json.loads(self.git(self.repo, 'show', 'HEAD:summary.json'))['exported'], 3)
        self.assertEqual(self.cli(), ['published'])
        self.assertEqual(json.loads(self.git(self.repo, 'show', 'HEAD:summary.json'))['exported'], 2)

    def test_opt_in_and_dedicated_local_paths(self):
        for args in (self.args, ['export-events', '--data', str(self.data), '--confirm-commit'],
                     self.args + ['--local-port', '8901', '--confirm-commit', '--once']):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                __main__.main(args + ['--publish-local', str(self.repo)])
        self.assertFalse(self.repo.exists())
        self.publish(1)
        foreign = self.home / 'existing'
        foreign.mkdir()
        for path in (foreign, self.data / 'receiver', self.source, 'file:///receiver.git',
                     'ssh://invalid.invalid/receiver', 'host:receiver.git', '//share/repo'):
            with self.subTest(path=path):
                self.assertEqual(self.cli(destination=path, status=2), ['local_state_error'])
        self.assertFalse(self.source.exists())
        self.assertEqual(list(foreign.iterdir()), [])

    def test_divergence_and_untrusted_metadata_stop_the_watcher(self):
        self.publish(1)
        self.cli()
        ref = self.repo / 'refs/heads/main'
        old = ref.read_bytes()
        self.publish(2)
        self.cli()
        latest = ref.read_bytes()
        self.assertNotEqual(old, latest)
        self.publish(3)
        ref.write_bytes(old)
        self.assertEqual(self.cli(status=2, interval=1), ['local_state_error'])
        self.assertEqual(ref.read_bytes(), old)
        ref.write_bytes(latest)
        config = self.repo / 'config'
        original = config.read_bytes()
        config.write_bytes(original + b'\n[remote "test"]\n\turl = file:///private\n')
        self.cli(status=2)
        config.write_bytes(original)
        alternate = self.repo / 'objects/info/alternates'
        alternate.write_text(str(self.source / '.git/objects'))
        self.cli(status=2)
        alternate.unlink()
        hook = self.repo / 'hooks/reference-transaction'
        hook.parent.mkdir()
        hook.write_text('#!/bin/sh\ntouch hook-ran\n')
        hook.chmod(0o700)
        self.cli(status=2)
        self.assertFalse((self.repo / 'hook-ran').exists())
        self.assertEqual(ref.read_bytes(), latest)
        self.assertEqual(json.loads((self.source / 'summary.json').read_text())['exported'], 2)

    def test_retry_after_interruption_on_either_side_of_ref_update(self):
        real_git = archive._git
        for count, after in ((1, False), (2, True)):
            self.publish(count)

            def interrupt(directory, *args, **kwargs):
                if 'update-ref' in args:
                    if after:
                        real_git(directory, *args, **kwargs)
                    raise KeyboardInterrupt
                return real_git(directory, *args, **kwargs)

            with patch.object(archive, '_git', side_effect=interrupt):
                self.assertEqual(self.cli(status=130), [])
            self.assertEqual(self.cli(), ['unchanged' if after else 'published'])
            self.assertEqual(self.git(self.repo, 'rev-list', '--count', 'HEAD'), str(count))
