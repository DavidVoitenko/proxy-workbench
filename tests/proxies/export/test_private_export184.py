"""One real loopback Desktop port and an accelerated foreground archive. No client traffic."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import events as export_events, events_local as export_events_local
from proxy_workbench.gateway import group_ports
from proxy_workbench.delivery import offline_kit
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port


@unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'POSIX Desktop leases')
class PrivateWatchTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.target = self.home / 'private'
        exports = self.data / 'exports'
        exports.mkdir(parents=True)
        (exports / 'ranked.json').write_text(json.dumps([export_row('http://127.0.0.1:11000')]))
        (exports / 'status.json').write_text('{}')
        self.enterContext(patch.dict(os.environ, {'PROXY_WORKBENCH_LOCAL_ARCHIVE': '1',
                                                  export_events.WEBHOOK_ENV: 'Sensitive'}))
        self.manager = group_ports.GroupPorts(self.data)
        self.addCleanup(self.manager.close)
        self.port = free_port()
        self.key = self.manager.action(dict(action='save', name='Sensitive', port=self.port))['groups'][0]['id']
        self.action('start')
        for name in ('subprocess.run', 'proxy_workbench.proxies.export.events._pointer',
                     'proxy_workbench.proxies.export.events._endpoint', 'socket.create_connection'):
            self.enterContext(patch(name, side_effect=AssertionError(name)))
        self.clock = self.enterContext(patch.object(export_events_local, 'time'))
        self.now = 1800000000
        self.clock.time.side_effect = self.clock.monotonic.side_effect = lambda: self.now
        self.clock.sleep.side_effect = self.advance

    def advance(self, step):
        self.now += step

    def action(self, action):
        self.manager.action(dict(action=action, id=self.key))

    def cli(self, *extra, code=0, interval=2, until=1800000005):
        args = ['export-events', '--data', str(self.data), '--archive', str(self.target),
                '--watch-local', '--local-port', str(self.port),
                '--local-until', str(until), '--interval', str(interval), *extra]
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                status = __main__.main(args)
            except SystemExit as exc:
                status = exc.code
        raw = out.getvalue()
        self.assertEqual(status, code, raw)
        for marker in (self.key, 'Sensitive', str(self.home), '127.0.0.1:11000'):
            self.assertNotIn(marker, raw)
        return [json.loads(line) for line in raw.splitlines() if line.startswith('{')]

    def approve(self):
        plan, = self.cli()
        self.assertEqual(plan['result'], 'local_watch_preview')
        self.assertFalse(self.target.exists())
        return '--confirm-local', plan['confirmation']

    def test_exact_approved_files_and_expiry(self):
        plan, = self.cli()
        approved = self.approve()
        self.cli(*approved, interval=1, code=2)
        self.cli(*approved, until=1800000006, code=2)
        results = self.cli(*approved)
        self.assertEqual([r['result'] for r in results], ['local_snapshot'] * 3 + ['local_expired'])
        self.assertEqual(len(list(self.target.iterdir())), 4)
        for i, record in enumerate(results[:-1]):
            self.assertEqual(record['snapshot'], 'snapshot-' + str(1800000000 + 2 * i))
            folder = self.target / record['snapshot']
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()},
                             plan['sha256'])
            self.assertEqual(json.loads((folder / 'proxies.json').read_bytes()), plan['entries'])
            self.assertEqual((folder / 'all.txt').read_text(),
                             f'http://127.0.0.1:{self.port}\nsocks5://127.0.0.1:{self.port}\n')
        self.cli(*approved, code=2)

    def test_missing_lease_restart_and_modes(self):
        approved = self.approve()
        for option in ('--once', '--confirm-commit', '--send', '--collect', '--status'):
            self.cli(option, code=2)
        self.cli(until=self.now, code=2)
        self.cli(until=self.now + 97, interval=1, code=2)
        self.cli(until=self.now + 86401, interval=86400, code=2)
        self.action('stop')
        self.cli(code=2)
        self.action('start')
        self.cli(*approved, code=2)
        self.action('stop')
        with patch.dict(os.environ, {'PROXY_WORKBENCH_LOCAL_ARCHIVE': '0'}):
            self.action('start')
        self.cli(code=2)
        self.assertFalse(self.target.exists())

    def test_revocation_and_tamper_leave_only_historical_copy(self):
        def replace_directory():
            old = self.home / 'old'
            self.target.rename(old)
            shutil.copytree(old, self.target)

        for index, change in enumerate((
                lambda: (self.target / 'approval.json').rename(self.home / 'revoked'),
                lambda: (self.target / 'approval.json').chmod(0o644),
                lambda: next(self.target.glob('snapshot-*/all.txt')).write_text('Sensitive'),
                lambda: (self.target / '.git').mkdir(),
                lambda: (self.target / 'extra').symlink_to(self.data),
                replace_directory,
                lambda: self.action('stop'))):
            with self.subTest(index=index):
                self.target = self.home / str(index)
                self.clock.sleep.side_effect = lambda step: (self.advance(step), change())
                self.now = 1800000000
                rows = self.cli(*self.approve(), code=2)
                self.assertEqual([r['result'] for r in rows], ['local_snapshot', 'local_state_error'])
                self.assertEqual(len(list(self.target.glob('snapshot-*'))), 1)
                self.assertFalse((self.target / 'current').exists())

    def test_policy_change_while_staging_aborts_publication(self):
        original = offline_kit._write_new

        def write(path, raw, transaction):
            original(path, raw, transaction)
            if path.name == 'all.txt' and self.target.exists():
                settings = self.data / group_ports.CONFIG
                data = json.loads(settings.read_text())
                data['groups'][0]['country'] = 'DE'
                settings.write_text(json.dumps(data))

        with patch.object(offline_kit, '_write_new', write):
            self.cli(*self.approve(), code=2)
        self.assertEqual({p.name for p in self.target.iterdir()}, {'approval.json', 'snapshot-1800000000'})

    def test_interrupt_stops_without_restart_or_overwrite(self):
        self.clock.sleep.side_effect = KeyboardInterrupt
        approved = self.approve()
        self.cli(*approved, code=130)
        self.cli(*approved, code=2)
        self.assertEqual(len(list(self.target.iterdir())), 2)
