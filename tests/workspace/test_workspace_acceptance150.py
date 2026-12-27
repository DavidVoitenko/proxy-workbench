"""N33. Apply the shipped declarations and open the result in the desktop."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.workspace import plan_store as store
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / 'examples' / 'workspace-plan.json'


class WorkspaceAcceptance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / 'new workspace'

    def cli(self, *args, expected=0):
        done = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench', 'workspace-plan', *map(str, args)],
            cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=60,
        )
        self.assertEqual(done.returncode, expected, done.stderr or done.stdout)
        self.assertNotIn('demo.invalid', done.stdout + done.stderr)
        return json.loads(done.stdout or done.stderr)

    def test_json_to_desktop(self):
        self.install_and_open(EXAMPLE)

    def test_yaml_to_desktop(self):
        self.install_and_open('--yaml', EXAMPLE.with_suffix('.yaml'))

    def install_and_open(self, *source):
        checked = self.cli('check', '--strict', *source)
        args = ('--data', self.target, *source)
        preview = self.cli('plan', *args)
        self.assertEqual(preview['status'], 'create')
        self.assertEqual(preview['sections'], checked['summary'])
        self.assertFalse(self.target.exists())
        approved = (*args, '--confirm', preview['plan_id'], '--approve-policy', preview['policy_id'])
        created = self.cli('apply', *approved)
        self.assertEqual(created['status'], 'created')
        self.assertEqual(created['normalized_sha256'], checked['normalized_sha256'])

        def snapshot():
            return {p.name: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
                    for p in self.target.iterdir()}

        before = snapshot()
        self.assertEqual(self.cli('apply', *approved, expected=2)['error'], 'stale_plan')
        again = self.cli('plan', *args)
        self.assertEqual(again['status'], 'noop')
        self.assertFalse(again['will_write'])
        repeated = self.cli('apply', *args, '--confirm', again['plan_id'])
        self.assertEqual(repeated['status'], 'noop')
        self.assertFalse(repeated['applied'])
        self.assertEqual(snapshot(), before)

        with patch.object(version_notice.VersionNotice, 'start'), closing(ServerFixture(self.target)) as server:
            client = server.client
            settings = client.get('/api/settings').raise_for_status().json()
            self.assertEqual(settings['source_selection']['download_disabled_ids'], ['cur-01'])
            pools = client.get('/api/pools').raise_for_status().json()['pools']
            refs = created['profile_refs']
            self.assertEqual(
                {p['id']: (p['profile_id'], p['profile_revision'], p['served']) for p in pools},
                {p['id']: (refs[p['profile']]['profile_id'], refs[p['profile']]['profile_revision'], 0)
                 for p in checked['summary']['pools']},
            )
            schedule, = client.get('/api/schedules').raise_for_status().json()['schedules']
            self.assertEqual((schedule['id'], schedule['pool_id']), ('refill-eu-basic', 'eu-basic'))
            self.assertFalse(schedule['enabled'])
            self.assertIsNone(schedule['next_at'])
            self.assertEqual(schedule['recent'], [])
            groups = client.get('/api/group-ports').raise_for_status().json()
            self.assertCountEqual(groups['pools'], ['eu-basic', 'qa-demo'])
            self.assertEqual({g['port']: (g['pool_id'], g['running']) for g in groups['groups']},
                             {18901: ('eu-basic', False), 18902: ('qa-demo', False)})
            policy = client.post('/api/group-ports', json=dict(action='policy-get', id='0123456789abcdef'))
            self.assertEqual(policy.raise_for_status().json()['policy'],
                             json.loads(EXAMPLE.read_bytes())['groups'][0]['destinations'])

        self.assertEqual(self.cli('plan', *args, expected=2)['status'], 'conflict')
        self.assertEqual(self.cli('apply', *approved, expected=2)['error'], 'target_conflict')

    def test_failures_discard_only_the_stage_and_allow_retry(self):
        sibling = self.root / 'keep.txt'
        sibling.write_bytes(b'unchanged')
        args = ('--data', str(self.target), '--yaml', str(EXAMPLE.with_suffix('.yaml')))
        preview = self.cli('plan', *args)
        approved = (*args, '--confirm', preview['plan_id'], '--approve-policy', preview['policy_id'])
        replace = os.replace
        disk_usage = shutil.disk_usage
        reader = store._connect_immutable_ro

        def fail_settings(path, target):
            if Path(target).name == 'gui-settings.json':
                raise OSError('synthetic write failure')
            return replace(path, target)

        def no_space(directory):
            usage = disk_usage(directory)
            return usage._replace(free=0) if Path(directory).name.startswith('.pwb-ws-') else usage

        def fail_final_read(path):
            if (path.parent / store.STATE_FILENAME).exists():
                raise sqlite3.OperationalError('synthetic read failure')
            return reader(path)

        # Use the same CLI dispatcher in process only to inject filesystem failures.
        for owner, method, fault, code in (
            (os, 'replace', fail_settings, 'storage_failed'),
            (shutil, 'disk_usage', no_space, 'storage_failed'),
            (store, '_connect_immutable_ro', fail_final_read, 'verification_failed'),
        ):
            with self.subTest(operation=method):
                out, err = io.StringIO(), io.StringIO()
                with patch.object(owner, method, fault), redirect_stdout(out), redirect_stderr(err):
                    rc = __main__.main(['workspace-plan', 'apply', *approved])
                self.assertEqual(rc, 2, out.getvalue())
                self.assertEqual(out.getvalue(), '')
                self.assertEqual(json.loads(err.getvalue())['error'], code)
                self.assertNotIn(str(self.root), err.getvalue())
                self.assertEqual(list(self.root.iterdir()), [sibling])
                self.assertEqual(sibling.read_bytes(), b'unchanged')

        self.assertEqual(self.cli('apply', *approved)['status'], 'created')
