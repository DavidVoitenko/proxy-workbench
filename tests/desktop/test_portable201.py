"""Offline cross-platform transfer through both frozen launcher entry points."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.desktop import host as desktop
from proxy_workbench.base import maintenance
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_portable_acceptance150 import BOOT, ROOT, snapshot


# Reuse the PE/AppImage launcher fixture, reverting the synthetic platform
# after Windows selects the portable path so native rename semantics apply.
START = BOOT.replace('runpy.run_path', '''
from proxy_workbench.desktop.updates import portable_profile
transfer = portable_profile.transfer
def run_transfer(*args, **kwargs):
    sys.platform = native
    return transfer(*args, **kwargs)
portable_profile.transfer = run_transfer
def audit(event, args):
    if event == "open" and str(args[0]).endswith(("personal.pwv", "personal.sqlite3")):
        raise AssertionError("private storage opened")
sys.addaudithook(audit)
runpy.run_path''')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'AppImage requires an ordinary POSIX user')
class PortableTransfer(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.image = self.root / 'Новая копия.AppImage'
        self.image.touch()
        self.mount = self.root / 'mount'
        (self.mount / 'usr/bin').mkdir(parents=True)
        (self.mount / 'usr/bin/proxy-workbench').touch()
        self.first = self.windows('Kit')
        self.home = self.root / 'host'
        self.home.mkdir()

    def windows(self, name):
        folder = self.root / name
        folder.mkdir(mode=0o700)
        desktop.portable_marker(folder).write_text(json.dumps(dict(
            schema=1, product='proxy-workbench', data='data', cache='cache', logs='logs')))
        exe = folder / 'proxy-workbench-cli.exe'
        exe.touch()
        return exe

    def launch(self, exe, *args, error=None):
        env = dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.home),
                   PROXY_WORKBENCH_PREVIOUS_DATA=str(self.home),
                   PYTHONPATH=os.pathsep.join([str(ROOT / 'tests/fixtures/offline'), str(ROOT)]))
        if exe == self.image:
            launcher = 'linux_portable.py'
            env.update(APPDIR=str(self.mount), APPIMAGE=str(self.image))
            exe = self.mount / 'usr/bin/proxy-workbench'
        else:
            launcher = 'cli_launcher.py'
        result = subprocess.run([sys.executable, '-B', '-c', START, ROOT / 'packaging' / launcher,
                                 exe, *args], env=env, cwd=self.root, capture_output=True,
                                encoding='utf-8', timeout=40)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        self.assertNotIn('private-canary', result.stdout + result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])
        if error:
            self.assertEqual(result.stdout, '')
            self.assertEqual(json.loads(result.stderr), {'error': error})
        else:
            return json.loads(result.stdout)

    def export(self, exe, output):
        args = ['--portable-export', output]
        preview = self.launch(exe, *args)
        self.assertFalse(output.exists())
        report = self.launch(exe, *args, '--confirm', preview['export_id'])
        self.assertEqual(report['sha256'], sha(output))
        self.assertEqual(preview['summary'], report['summary'])

    def restore(self, exe, source):
        args = ['--portable-import', source, '--sha256', sha(source)]
        before = snapshot(self.root)
        preview = self.launch(exe, *args)
        self.assertEqual(snapshot(self.root), before)
        args.extend(('--confirm', preview['plan_id']))
        if 'policy_id' in preview:
            self.launch(exe, *args, error='policy_confirmation_required')
            args.extend(('--approve-policy', preview['policy_id']))
        self.assertEqual(self.launch(exe, *args)['status'], 'imported')
        layout = self.launch(exe, '--print-paths')['layout']
        self.assertEqual(layout['mode'], 'portable')
        self.assertEqual(layout['data'], preview['data'])
        return self.launch(exe, 'profile', 'list', '--json')

    def test_windows_to_appimage_and_back(self):
        example = self.root / 'example.json'
        example.write_bytes((ROOT / 'examples/workspace-plan.json').read_bytes())
        initial = self.restore(self.first, example)
        self.assertEqual(len(initial), 2)
        for name in ('personal.pwv', 'personal.sqlite3'):
            (self.first.parent / 'data' / name).write_bytes(b'private-canary')
        before = snapshot(self.first.parent)
        out = self.root / 'на Linux.json'
        self.export(self.first, out)
        self.assertEqual(snapshot(self.first.parent), before)
        self.assertNotIn(b'private-canary', out.read_bytes())
        doc = json.loads(out.read_bytes())
        self.assertTrue(doc['pools'] and doc['schedules'] and doc['groups'])
        self.assertFalse(any(row['enabled'] for row in doc['schedules']))
        restored = self.restore(self.image, out)
        back = self.root / 'back.json'
        self.export(self.image, back)
        returned = self.restore(self.windows('Other kit'), back)
        for rows in (restored, returned):
            self.assertEqual(sorted(row['digest'] for row in rows), sorted(row['digest'] for row in initial))
        self.assertEqual(snapshot(self.first.parent), before)

    def test_open_workspace_and_existing_files_refused(self):
        data = self.first.parent / 'data'
        self.launch(self.first, 'profile', 'list', '--json')
        path = self.root / 'out.json'
        args = ['--portable-export', path]
        with maintenance.exclusive_lock(data / 'gui-instance.lock'):
            self.launch(self.first, *args, error='instance_running')
        with closing(sqlite3.connect(data / 'proxies.sqlite3')) as conn:
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('BEGIN IMMEDIATE')
            self.launch(self.first, *args, error='pending_wal_changes')
        self.assertFalse(path.exists())
        path.write_text('{"schema":1}')
        before = snapshot(self.root)
        self.launch(self.first, *args, error='target_conflict')
        self.launch(self.first, '--portable-import', path, '--sha256', sha(path), error='target_conflict')
        self.assertEqual(snapshot(self.root), before)

    def test_change_after_preview_wrong_schema_and_link(self):
        path = self.root / 'move.json'
        path.write_text('{"schema":1}')
        args = ['--portable-import', path, '--sha256', sha(path)]
        preview = self.launch(self.image, *args)
        path.write_text('{"schema":1} ')
        self.launch(self.image, *args, '--confirm', preview['plan_id'], error='sha256_mismatch')
        self.launch(self.image, *args[:-1], sha(path), '--confirm', preview['plan_id'], error='stale_plan')
        path.write_text('{"schema":999}')
        self.launch(self.image, *args[:-1], sha(path), error='invalid_document')
        link = self.root / 'link.json'
        link.symlink_to(path)
        self.launch(self.image, args[0], link, '--sha256', sha(path), error='unsafe_path')
        self.assertFalse(Path(str(self.image) + '.profile').exists())
