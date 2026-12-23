"""Private loopback repository via the CLI, a real Desktop lease and local Git."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import (
    events as export_events, events_live as export_events_live, events_local as export_events_local,
    events_repo as export_events_repo,
)
from proxy_workbench.gateway import group_ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port


@unittest.skipUnless(shutil.which('git') and (os.name != 'nt' or sys.version_info >= (3, 13)), 'Git and private folders')
class LocalRepositoryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / 'private-ports'
        self.data = self.home / 'data'
        exports = self.data / 'exports'
        exports.mkdir(parents=True)
        (exports / 'ranked.json').write_text(json.dumps([export_row('http://127.0.0.1:11000')]))
        (exports / 'status.json').write_text('{}')
        self.enterContext(patch.dict(os.environ, {
            'PROXY_WORKBENCH_LOCAL_ARCHIVE': '1', export_events.WEBHOOK_ENV: 'Sensitive',
            'GIT_DIR': str(self.home / 'decoy'), 'GIT_AUTHOR_NAME': 'Sensitive',
            'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'core.hooksPath', 'GIT_CONFIG_VALUE_0': str(self.home),
        }))
        self.manager = group_ports.GroupPorts(self.data)
        self.addCleanup(self.manager.close)
        self.port = free_port()
        self.key = self.manager.action(dict(action='save', name='Sensitive', port=self.port))['groups'][0]['id']
        self.manager.action(dict(action='start', id=self.key))
        for name in ('_pointer', '_post', '_endpoint'):
            self.enterContext(patch.object(export_events, name, side_effect=AssertionError))
        self.now = self.start = int(time.time()) - 1200
        self.clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now, sleep=self.advance)
        for module in (export_events_local, export_events_repo):
            self.enterContext(patch.object(module, 'time', self.clock))

    def advance(self, step):
        self.now += step

    def cli(self, *extra, code=0, repo=True, interval=600):
        args = ['export-events', '--data', str(self.data), '--archive', str(self.target), '--watch-local',
                '--local-port', str(self.port), '--interval', str(interval), '--local-until', str(self.start + 1300)]
        if repo:
            args.append('--local-repo')
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                status = __main__.main(args + list(extra))
            except SystemExit as exc:
                status = exc.code
        raw = out.getvalue()
        self.assertEqual(status, code, raw)
        self.redacted(raw)
        return [json.loads(line) for line in raw.splitlines() if line.startswith('{')]

    def redacted(self, text):
        for marker in (self.key, 'Sensitive', str(self.home), '127.0.0.1:11000'):
            self.assertNotIn(marker, text)

    def git(self, *args):
        env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='')
        return subprocess.check_output(['git', '--no-optional-locks', *args], cwd=self.target,
                                       env=env, text=True, timeout=15, stderr=subprocess.PIPE).strip()

    def approve(self):
        plan, = self.cli()
        self.assertEqual(plan['result'], 'local_repo_preview')
        self.assertFalse(self.target.exists())
        return '--confirm-commit', '--confirm-local', plan['confirmation']

    def test_schedule_history_and_offline_template(self):
        preview, = self.cli()
        records = self.cli(*self.approve())
        self.assertEqual([x['result'] for x in records], ['local_committed'] * 3 + ['local_expired'])
        self.assertEqual(self.git('remote'), '')
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.git('fsck', '--strict'), '')
        self.assertFalse((self.home / 'decoy').exists())
        self.assertEqual(set(self.git('ls-files').splitlines()),
                         {'README.md', 'workflow.yml.example', 'proxies.json', 'all.txt', 'http.txt', 'socks5.txt'})
        self.assertEqual(self.git('rev-list', '--reverse', 'HEAD').splitlines(),
                         [r['commit'] for r in records[:-1]])
        self.redacted(self.git('log', '--all', '--format=fuller', '-p'))
        for i, record in enumerate(records[:-1]):
            checked = self.start + 600 * i
            expected = dict(schema=1, checked_at=checked, entries=preview['entries'],
                            expires_at=min(checked + 600, self.start + 1300))
            self.assertEqual(json.loads(self.git('show', record['commit'] + ':proxies.json')), expected)
        for name, digest in records[-2]['sha256'].items():
            self.assertEqual(hashlib.sha256((self.target / name).read_bytes()).hexdigest(), digest)
            if name != 'proxies.json':
                self.assertEqual(digest, preview['template_sha256'][name])
        self.assertIn('Сделано с Proxy Workbench', (self.target / 'README.md').read_text(encoding='utf-8'))
        template = (self.target / 'workflow.yml.example').read_text()
        self.assertNotRegex(template, r'uses:|secrets|push|curl|wget|\$\{\{')
        self.assertFalse((self.target / '.github').exists())
        # Exercise only the fixed Python validation body against a temporary copy.
        script = textwrap.dedent(template.split('run: |\n')[1])

        def check():
            return subprocess.run([sys.executable, '-I', '-c', script], capture_output=True, timeout=10,
                                  env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))

        self.assertEqual(check().returncode, 0)
        metadata = self.target / 'proxies.json'
        metadata.write_text(self.git('show', 'HEAD~2:proxies.json') + '\n', encoding='utf-8', newline='\n')
        self.assertIn(b'outside its time window', check().stderr)
        metadata.write_text(self.git('show', 'HEAD:proxies.json') + '\n', encoding='utf-8', newline='\n')
        (self.target / 'all.txt').write_text('http://127.0.0.1:11000\n', encoding='utf-8', newline='\n')
        self.assertIn(b'Unexpected list', check().stderr)

    def test_separate_consent_and_no_git_until_approved(self):
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            approved = self.approve()
            legacy, = self.cli(repo=False)
            for args in (approved[:1], approved[1:], (*approved, '--publish-local', str(self.home / 'other')),
                         (*approved, '--once'), (*approved, '--collection', 'other'),
                         (*approved, '--command', 'Sensitive'), (*approved, '--local-port', '8900'),
                         ('--confirm-commit', '--confirm-local', legacy['confirmation'])):
                self.cli(*args, code=2)
            self.cli(*approved, interval=500, code=2)
            with patch.object(export_events_live, 'time', SimpleNamespace(time=lambda: time.time() + 10)):
                self.cli(*approved, code=2)
            self.manager.action(dict(action='stop', id=self.key))
            self.cli(*approved, code=2)
            self.assertFalse(self.target.exists())

    def test_modified_git_or_checkout_and_revocation_stop_updates(self):
        for index, change in enumerate((
                lambda: (self.target / '.git' / 'config').write_text('Sensitive'),
                lambda: (self.target / 'all.txt').write_text('Sensitive'),
                lambda: (self.target / 'extra').mkdir(),
                lambda: self.manager.action(dict(action='stop', id=self.key)))):
            with self.subTest(index=index):
                self.now = self.start
                self.target = self.home / str(index)

                def modify(step):
                    self.advance(step)
                    change()
                    self.clock.sleep = self.advance

                self.clock.sleep = modify
                records = self.cli(*self.approve(), code=2)
                self.assertEqual([r['result'] for r in records], ['local_committed', 'local_state_error'])
                tip = self.target / '.git' / 'refs' / 'heads' / 'main'
                self.assertEqual(tip.read_text().strip(), records[0]['commit'])
                self.assertEqual(json.loads((self.target / 'proxies.json').read_text())['checked_at'], self.start)

    def test_loss_of_lease_while_building_commit_preserves_previous_snapshot(self):
        commit = export_events_repo._commit_files

        def stop_after_staging(folder, files, previous, *args):
            tip = commit(folder, files, previous, *args)
            if previous:
                self.manager.action(dict(action='stop', id=self.key))
            return tip

        with patch.object(export_events_repo, '_commit_files', stop_after_staging):
            success, error = self.cli(*self.approve(), code=2)
        self.assertEqual(error['result'], 'local_state_error')
        self.assertEqual(self.git('rev-parse', 'HEAD'), success['commit'])
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(json.loads((self.target / 'proxies.json').read_text())['checked_at'], self.start)
