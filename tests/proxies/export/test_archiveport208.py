"""Restart a private group-port history via the actual CLI, listeners and Git."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.export import events_local as export_events_local, events_repo as export_events_repo
from proxy_workbench.gateway import group_ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port


@unittest.skipUnless(shutil.which('git') and (os.name != 'nt' or sys.version_info >= (3, 13)), 'private Git')
class RestartTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / 'history'
        self.data = self.home / 'data'
        exports = self.data / 'exports'
        exports.mkdir(parents=True)
        (exports / 'ranked.json').write_text(json.dumps([export_row('http://127.0.0.1:11000')]))
        (exports / 'status.json').write_text('{}')
        self.enterContext(patch.dict(os.environ, {'PROXY_WORKBENCH_LOCAL_ARCHIVE': '1'}))
        self.manager = self.open_manager()
        self.ids = []
        self.ports = []
        for name in ('SensitiveFirst', 'SensitiveSecond'):
            port = free_port()
            groups = self.manager.action(dict(action='save', name=name, port=port))['groups']
            key = next(g['id'] for g in groups if g['port'] == port)
            self.manager.action(dict(action='start', id=key))
            self.ports.append(port)
            self.ids.append(key)
        # Keep the actual listener heartbeats and lock probes on real time.
        self.now = int(time.time())
        self.until = self.now + 300
        self.clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now, sleep=self.advance)
        for module in (export_events_local, export_events_repo):
            self.enterContext(patch.object(module, 'time', self.clock))

    def open_manager(self):
        manager = group_ports.GroupPorts(self.data)
        self.addCleanup(manager.close)
        return manager

    def advance(self, step):
        self.now += step

    def cli(self, plan=None, *, status=0, ports=None):
        args = ['export-events', '--data', str(self.data), '--archive', str(self.target), '--watch-local',
                '--local-repo', '--interval', '300', '--local-until', str(self.until)]
        for port in ports or self.ports:
            args.extend(['--local-port', str(port)])
        if plan:
            args.extend(['--confirm-commit', '--confirm-local', plan['confirmation']])
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            self.assertEqual(__main__.main(args), status, out.getvalue())
        self.assertNotIn('Sensitive', out.getvalue())
        self.assertNotIn(str(self.home), out.getvalue())
        records = [json.loads(line) for line in out.getvalue().splitlines()]
        if status == 2:
            self.assertEqual(records, [{'result': 'local_state_error'}])
        return records

    def git(self, *args):
        env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='')
        return subprocess.check_output(['git', '--no-optional-locks', *args], cwd=self.target,
                                       env=env, text=True, timeout=15, stderr=subprocess.PIPE).strip()

    def create(self):
        plan, = self.cli()
        first, end = self.cli(plan)
        self.assertEqual(end['result'], 'local_expired')
        self.until += 300
        return first['commit']

    def test_pulse_during_manager_save_and_external_replacement(self):
        lease = self.manager._archive_leases[self.ids[0]]
        checking, done = threading.Event(), threading.Event()
        write = group_ports.desktop._write_json
        check = self.manager._check_config
        loop_thread = []
        ready = threading.Event()
        lease.listener.loop.call_soon_threadsafe(
            lambda: (loop_thread.append(threading.get_ident()), ready.set()))
        self.assertTrue(ready.wait(5))
        loop_id = loop_thread[0]
        state = threading.Lock()
        active_on_loop = 0
        waiting = False
        entered = False

        def pulse():
            try:
                lease._pulse()
            finally:
                checking.set()
                done.set()

        def checking_config():
            nonlocal active_on_loop, entered
            if threading.get_ident() != loop_id:
                return check()
            if self.manager._storage_lock.acquire(blocking=False):
                try:
                    return check()
                finally:
                    self.manager._storage_lock.release()
            with state:
                active_on_loop += 1
                if waiting:
                    entered = True
                    checking.set()
            try:
                return check()
            finally:
                with state:
                    active_on_loop -= 1

        def write_and_pulse(path, payload):
            nonlocal waiting, entered
            write(path, payload)
            # The manager still holds the storage lock and hasn't recorded
            # the new stamp. Run the first port's heartbeat in that window.
            with state:
                waiting = True
                if active_on_loop:
                    entered = True
                    checking.set()
            lease.listener.loop.call_soon_threadsafe(pulse)
            self.assertTrue(checking.wait(5))
            self.assertTrue(entered)

        with patch.object(self.manager, '_check_config', checking_config), \
                patch.object(group_ports.desktop, '_write_json', write_and_pulse):
            self.manager.action(dict(action='save', name='Third', port=free_port()))
            self.assertTrue(done.wait(5))
        preview, = self.cli()
        self.assertEqual(preview['result'], 'local_repo_preview')

        # A same-byte replacement outside the manager must still revoke the lease.
        write(self.manager.path, json.loads(self.manager.path.read_bytes()))
        done.clear()
        lease.listener.loop.call_soon_threadsafe(pulse)
        self.assertTrue(done.wait(5))
        self.assertIsNone(lease.fd)
        self.cli(status=2)

    def test_expiry_restart_interrupt_and_new_deadline_preserve_history(self):
        first = self.create()
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            preview, = self.cli()
            self.assertEqual(preview['previous_commit'], first)
            self.cli(ports=self.ports[:1], status=2)
            self.cli(ports=self.ports[::-1], status=2)
            self.manager.close()
            self.manager = self.open_manager()
            self.manager.action(dict(action='start', id=self.ids[0]))
            self.cli(status=2)
            self.manager.action(dict(action='start', id=self.ids[1]))
            self.cli(preview, status=2)
            approved, = self.cli()
            self.assertNotEqual(approved['confirmation'], preview['confirmation'])
        with patch.object(self.clock, 'sleep', side_effect=KeyboardInterrupt):
            second, = self.cli(approved, status=130)
        self.now += 1
        self.cli(approved, status=2)
        again, = self.cli()
        self.assertEqual(again['previous_commit'], second['commit'])
        third, end = self.cli(again)
        self.assertEqual(end['result'], 'local_expired')
        self.assertEqual(self.git('rev-list', '--reverse', 'main').splitlines(),
                         [first, second['commit'], third['commit']])
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.git('fsck', '--strict'), '')
        self.assertEqual(self.git('remote'), '')
        self.assertIn(str(self.until), self.git('show', 'HEAD:workflow.yml.example'))
        self.assertNotIn(str(self.until), self.git('show', first + ':workflow.yml.example'))
        self.assertEqual(json.loads(self.git('show', 'HEAD:proxies.json'))['entries'], again['entries'])

    def test_no_git_in_unmanaged_or_modified_checkout(self):
        self.target.mkdir()
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            self.cli(status=2)
        self.target.rmdir()
        tip = self.create()
        approved, = self.cli()
        git = self.target / '.git'
        receipt, = self.data.glob('export-local-repo-*.json')
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            for path in (receipt, self.target / 'user.txt', git / 'hooks', git / 'refs/heads/other',
                         git / 'objects/info/alternates'):
                with self.subTest(path=path):
                    if path == receipt:
                        receipt.rename(self.home / 'saved')
                    else:
                        path.write_text('Sensitive')
                    self.cli(status=2)
                    self.cli(approved, status=2)
                    if path == receipt:
                        (self.home / 'saved').rename(receipt)
                    else:
                        path.unlink()
            if os.name == 'posix':
                link = git / 'hooks'
                link.symlink_to(self.home, target_is_directory=True)
                self.cli(approved, status=2)
                link.unlink()
            (git / 'config').write_text('[core]\n\tfsmonitor = Sensitive\n')
            self.cli(status=2)
            self.cli(approved, status=2)
        self.assertEqual((git / 'refs/heads/main').read_text().strip(), tip)

    def test_partial_git_update_cannot_be_approved_on_restart(self):
        git = export_events_repo._git

        def receipts():
            return {p: p.read_bytes() for p in self.data.glob('export-local-repo-*.json')}

        for operation in ('update-ref', 'read-tree'):
            with self.subTest(operation=operation):
                self.target = self.home / operation
                first = self.create()
                approved, = self.cli()
                original = receipts()

                def fail(folder, *args, **kwargs):
                    if folder == self.target and operation in args:
                        raise OSError('Sensitive')
                    return git(folder, *args, **kwargs)

                with patch.object(export_events_repo, '_git', fail):
                    self.cli(approved, status=2)
                # Failure can leave loose objects or an advanced branch. Keep
                # the last confirmed receipt and refuse either partial state.
                self.assertEqual(receipts(), original)
                self.assertEqual(self.git('rev-parse', 'HEAD' if operation == 'update-ref' else 'HEAD^'), first)
                with patch.object(subprocess, 'run', side_effect=AssertionError):
                    self.cli(status=2)
                    self.cli(approved, status=2)

    def test_second_listener_lost_before_branch_update(self):
        tip = self.create()
        approved, = self.cli()
        commit = export_events_repo._commit_files

        def revoke(*args, **kwargs):
            result = commit(*args, **kwargs)
            self.manager.action(dict(action='stop', id=self.ids[1]))
            return result

        with patch.object(export_events_repo, '_commit_files', revoke):
            self.cli(approved, status=2)
        self.assertEqual(self.git('rev-parse', 'HEAD'), tip)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.manager.action(dict(action='start', id=self.ids[1]))
        preview, = self.cli()
        self.assertEqual(preview['previous_commit'], tip)
        self.assertNotEqual(preview['confirmation'], approved['confirmation'])
