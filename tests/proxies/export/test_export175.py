"""Private archive CLI with synthetic saved ports, no publications or network."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import events as export_events
from proxy_workbench.gateway import group_ports
from proxy_workbench.delivery import offline_kit
from tests.support.offline_guard import offline_network


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'owner-only directories unavailable')
class LocalArchiveTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        self.target = self.home / 'private'
        self.settings = self.data / group_ports.CONFIG
        self.group = dict(id='a' * 16, port=8901, protocol='socks4', name='Private group', country='DE',
                          tag='Private tag', selection=['e' * 16], pool_id='', max_latency=0,
                          limit_bytes=None, period='total', used_bytes=0, period_start=None)
        self.groups = [self.group, dict(self.group, id='b' * 16, port=8902),
                       dict(self.group, id='c' * 16, port=8903)]
        self.save()
        self.enterContext(patch.dict(os.environ, {export_events.WEBHOOK_ENV: 'Private webhook'}))
        for name in ('socket.socket', 'subprocess.run', 'sqlite3.connect', 'proxy_workbench.proxies.export.events._pointer',
                     'proxy_workbench.proxies.export.events._endpoint', 'proxy_workbench.gateway.group_ports.GroupPorts'):
            self.enterContext(patch(name, side_effect=AssertionError(name)))

    def save(self):
        self.settings.write_text(json.dumps(dict(schema=1, groups=self.groups)), encoding='utf-8')

    def cli(self, *args, ports=('8901',), status=0, once=True):
        argv = ['export-events', '--data', str(self.data), '--archive', str(self.target)]
        if once:
            argv.append('--once')
        for port in ports:
            argv.extend(['--local-port', port])
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            try:
                code = __main__.main([*argv, *args])
            except SystemExit as exc:
                code = exc.code
        raw = log.getvalue()
        self.assertEqual(status, code, raw)
        for marker in ('Private', str(self.home), 'a' * 16, 'e' * 16, '203.0.113.', '"port": 8903'):
            self.assertNotIn(marker, raw)
        if not status:
            return json.loads(raw)

    def test_selected_only_private_and_deterministic(self):
        ports = ['8902', '8901']
        original = self.settings.read_bytes()
        plan = self.cli(ports=ports)
        self.assertEqual(plan['result'], 'local_preview')
        self.assertFalse(self.target.exists())
        expected = [dict(protocol=scheme, host='127.0.0.1', port=int(port))
                    for port in ports for scheme in ('http', 'socks5')]
        self.assertEqual(plan['entries'], expected)
        report = self.cli('--confirm-local', plan['confirmation'], ports=ports)
        self.assertEqual(report, dict(result='local_archived', ports=2, sha256=plan['sha256']))
        blobs = {p.name: p.read_bytes() for p in self.target.iterdir()}
        self.assertEqual(set(blobs), {'all.txt', 'http.txt', 'socks5.txt', 'proxies.json'})
        self.assertEqual(json.loads(blobs['proxies.json']), expected)
        for label in ('all', 'http', 'socks5'):
            self.assertEqual(blobs[label + '.txt'], ''.join(
                f"{e['protocol']}://127.0.0.1:{e['port']}\n" for e in expected
                if label in ('all', e['protocol'])).encode())
        self.assertEqual({name: hashlib.sha256(raw).hexdigest() for name, raw in blobs.items()}, plan['sha256'])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o700)
            for path in self.target.iterdir():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.cli('--confirm-local', plan['confirmation'], ports=ports, status=2)
        self.assertEqual(self.settings.read_bytes(), original)
        self.assertEqual(list(self.data.iterdir()), [self.settings])

    def test_no_other_modes_or_unapproved_ports(self):
        for option in (['--send'], ['--confirm-commit'], ['--collect'], ['--interval', '30'],
                       ['--collection', 'Private'], ['--inbox'], ['--status'], ['--diagnose']):
            self.cli(*option, status=2)
        self.cli(once=False, status=2)
        self.cli('--confirm-local', 'Private', ports=[], status=2)
        self.cli('--confirm-local', 'Private', status=2)
        for invalid in ('http://203.0.113.8:8901', 'user:Private@127.0.0.1:8901', '8904', '0', '65536', '+8901'):
            self.cli(ports=[invalid], status=2)
        self.cli(ports=['8901', '8901'], status=2)
        self.assertFalse(self.target.exists())

    def test_approval_is_bound_to_directory_selection_and_settings(self):
        token = self.cli()['confirmation']
        self.cli('--confirm-local', token, ports=['8902'], status=2)
        with patch.object(self, 'target', self.home / 'other'):
            self.cli('--confirm-local', token, status=2)
        self.group['country'] = 'NL'
        self.save()
        self.cli('--confirm-local', token, status=2)
        self.assertEqual(list(self.home.iterdir()), [self.data])

    def test_mutation_during_write_discards_staging(self):
        token = self.cli()['confirmation']
        write = offline_kit._write_new

        def changed(path, raw, transaction):
            write(path, raw, transaction)
            self.group['id'] = 'f' * 16
            self.save()

        with patch.object(offline_kit, '_write_new', changed):
            self.cli('--confirm-local', token, status=2)
        self.assertEqual(list(self.home.iterdir()), [self.data])

    def test_refuse_unsafe_data_and_destinations(self):
        repo = self.home / 'checkout'
        repo.mkdir()
        (repo / '.git').write_text('gitdir: Private')
        for target in (self.data / 'nested', repo / 'output', repo, self.home / '.git', '//host/path'):
            with patch.object(self, 'target', target):
                self.cli(status=2)
        for field in (dict(auth='Private'), dict(host='203.0.113.8'), dict(name='Bearer Private'),
                      dict(port=True), dict(port=8902), dict(source='Private')):
            with patch.dict(self.group, field):
                self.save()
                self.cli(status=2)
        self.settings.write_text('{"schema":1,"schema":1,"groups":[]}')
        self.cli(status=2)
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and permissions')
    def test_links_and_writable_directories(self):
        alias = self.home / 'alias'
        alias.symlink_to(self.home, target_is_directory=True)
        with patch.object(self, 'target', alias / 'child'):
            self.cli(status=2)
        unsafe = self.home / 'unsafe'
        unsafe.mkdir()
        unsafe.chmod(0o777)
        with patch.object(self, 'target', unsafe / 'child'):
            self.cli(status=2)
        copy = self.home / 'copy'
        self.settings.rename(copy)
        self.settings.symlink_to(copy)
        self.cli(status=2)
        self.settings.unlink()
        self.settings.hardlink_to(copy)
        self.cli(status=2)
        self.assertFalse(self.target.exists())
