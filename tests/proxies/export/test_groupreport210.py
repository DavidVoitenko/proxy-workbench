"""Private bundle handoff through export-events, real loopback leases and offline Git."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import events as export_events, events_bundle as export_events_bundle
from proxy_workbench.gateway import group_ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port


@unittest.skipUnless(shutil.which('git') and (os.name != 'nt' or sys.version_info >= (3, 13)), 'private Git')
class BundleTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / 'handoff'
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
        self.until = int(time.time()) + 600
        self.options = ['--once', '--local-bundle', '--local-until', str(self.until)]

    def cli(self, *extra, code=0, options=None):
        args = ['export-events', '--data', str(self.data), '--archive', str(self.target),
                '--local-port', str(self.port), *(self.options if options is None else options), *extra]
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                status = __main__.main(args)
            except SystemExit as error:
                status = error.code
        self.assertEqual(status, code, out.getvalue())
        for marker in ('Sensitive', self.key, str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        if not code:
            return json.loads(out.getvalue())

    def git(self, *args):
        env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='')
        return subprocess.check_output(['git', '-c', 'core.hooksPath=' + os.devnull, *args], cwd=self.home,
                                       env=env, timeout=15, stderr=subprocess.PIPE)

    def test_exact_snapshot_unpacks_offline(self):
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            preview = self.cli()
        self.assertFalse(self.target.exists())
        self.assertEqual(preview['result'], 'local_bundle_preview')
        approval = ['--confirm-commit', '--confirm-local', preview['confirmation']]
        result = self.cli(*approval)
        self.assertEqual(result['result'], 'local_bundled')
        bundle, = self.target.iterdir()
        self.assertEqual(bundle.name, 'group-ports.bundle')
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(bundle.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o700)
        self.cli(*approval, code=2)
        self.assertEqual(hashlib.sha256(bundle.read_bytes()).hexdigest(), result['bundle_sha256'])
        self.assertFalse((self.home / 'decoy').exists())
        self.assertFalse((self.data / export_events.INBOX).exists())
        self.git('init', '--quiet', '--bare', '--template=', '--initial-branch=main')
        self.git('bundle', 'verify', str(bundle))
        tip = result['commit']
        self.assertEqual(self.git('bundle', 'unbundle', str(bundle)).decode(), f'{tip} refs/heads/main\n')
        self.assertEqual(self.git('remote'), b'')
        self.assertEqual(self.git('rev-list', '--count', tip), b'1\n')
        objects = self.git('cat-file', '--batch-all-objects', '--batch-check=%(objectname)').splitlines()
        self.assertEqual(len(objects), 8)
        names = set(self.git('ls-tree', '--name-only', tip).decode().splitlines())
        self.assertEqual(names, {'all.txt', 'http.txt', 'socks5.txt', 'README.md', 'workflow.yml.example', 'proxies.json'})
        contents = {name: self.git('show', tip + ':' + name) for name in names}
        for name, raw in contents.items():
            self.assertEqual(hashlib.sha256(raw).hexdigest(), result['sha256'][name])
            if name != 'proxies.json':
                self.assertEqual(result['sha256'][name], preview['template_sha256'][name])
        self.assertEqual(contents['all.txt'], f'http://127.0.0.1:{self.port}\nsocks5://127.0.0.1:{self.port}\n'.encode())
        self.assertEqual(json.loads(contents['proxies.json']), dict(schema=1, checked_at=result['checked_at'],
                         expires_at=self.until, entries=preview['entries']))
        log = self.git('log', '--format=fuller', '-p', tip).decode()
        for marker in ('Sensitive', self.key, str(self.home), '127.0.0.1:11000', preview['confirmation']):
            self.assertNotIn(marker, log)
        self.assertIn('Proxy Workbench <reports@example.invalid>', log)

    def test_consent_deadline_paths_and_restart(self):
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            approved = ['--confirm-commit', '--confirm-local', self.cli()['confirmation']]
            ordinary = self.cli(options=['--once'])
            self.cli('--confirm-commit', '--confirm-local', ordinary['confirmation'], code=2)
            for args in (approved[:1], approved[1:], [*approved, '--watch-local'], [*approved, '--local-repo'],
                         [*approved, '--interval', '300'], [*approved, '--publish-local', 'Sensitive'],
                         [*approved, '--collection', 'Sensitive'], [*approved, '--local-port', str(self.port)]):
                self.cli(*args, code=2)
            self.cli(*approved, options=self.options[:2], code=2)
            for until in (self.until - 1, self.until - 900, self.until + 86400):
                self.cli(*approved, options=[*self.options[:-1], str(until)], code=2)
            original = self.target
            self.target = self.data / 'bad'
            self.cli(code=2)
            self.target = self.home / 'different'
            self.cli(*approved, code=2)
            self.target = original
            self.manager.action(dict(action='stop', id=self.key))
            self.cli(code=2)
            self.manager.action(dict(action='start', id=self.key))
            self.cli(*approved, code=2)
            self.assertFalse(self.target.exists())

    def test_extra_ref_and_listener_loss_never_leave_a_bundle(self):
        approved = ['--confirm-commit', '--confirm-local', self.cli()['confirmation']]
        git = export_events_bundle._git

        def inject(repo, *args, **kwargs):
            result = git(repo, *args, **kwargs)
            if args[:2] == ('bundle', 'create'):
                path = repo / args[-2]
                raw = path.read_bytes()
                extra = raw.splitlines()[1].replace(b'main', b'Sensitive')
                path.write_bytes(raw.replace(b'\n\nPACK', b'\n' + extra + b'\n\nPACK'))
            return result

        with patch.object(export_events_bundle, '_git', inject):
            self.cli(*approved, code=2)
        self.assertEqual(list(self.home.iterdir()), [self.data])
        build = export_events_bundle._build

        def stop(*args):
            result = build(*args)
            self.manager.action(dict(action='stop', id=self.key))
            return result

        with patch.object(export_events_bundle, '_build', stop):
            self.cli(*approved, code=2)
        self.assertEqual(list(self.home.iterdir()), [self.data])
