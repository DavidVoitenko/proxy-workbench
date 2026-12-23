"""Plan, migrate and re-check a stopped workspace through the offline CLI."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import schedule as scheduler
from proxy_workbench.workspace import plan_store as workspace_plan_store
from tests.support.offline_guard import offline_network


PLAN = """schema: 1
profiles:
  - id: service
    gallery_id: service-basic
    is_default: true
schedules:
  - id: morning
    action: check
    kind: slots
    slots:
      - at: "08:15"
        label: private-marker
        weekdays:
          - mon
    timezone: UTC
"""


class WorkspacePlanCli(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / 'plan.yaml'
        self.file.write_text(PLAN, encoding='utf-8')

    def cli(self, command, *args, expected=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = __main__.main(['workspace-plan', command, '--yaml', *map(str, args), str(self.file)])
        self.assertEqual(rc, expected, out.getvalue())
        self.assertNotIn('private-marker', out.getvalue())
        return json.loads(out.getvalue())

    def test_profile_revision_after_upgrade_is_a_verified_noop(self):
        old, new = self.root / 'old', self.root / 'new'
        first = self.cli('plan', '--data', old)
        self.cli('apply', '--data', old, '--confirm', first['plan_id'])
        self.file.write_text(PLAN.replace('service-basic', 'service-search').replace('08:15', '10:30'),
                             encoding='utf-8')
        args = ('--data', old, '--to', new)
        upgrade = self.cli('plan', *args)
        self.assertEqual(upgrade['status'], 'upgrade')
        self.assertEqual(upgrade['sections']['schedules'][0]['slots'], [dict(at='10:30', weekdays=['mon'])])
        self.cli('apply', *args, '--confirm', upgrade['plan_id'])
        before = {p.name: p.read_bytes() for p in new.iterdir()}
        again = self.cli('plan', '--data', new)
        self.assertEqual(again['status'], 'noop')
        self.assertFalse(self.cli('apply', '--data', new, '--confirm', again['plan_id'])['applied'])
        self.assertEqual({p.name: p.read_bytes() for p in new.iterdir()}, before)

        receipt = new / workspace_plan_store.STATE_FILENAME
        data = json.loads(receipt.read_bytes())
        self.assertEqual(data['profile_refs']['service']['profile_revision'], 2)
        data['profile_refs']['service']['profile_revision'] = 1
        receipt.write_text(json.dumps(data), encoding='utf-8')
        conflict = self.cli('plan', '--data', new, expected=2)
        self.assertIn(dict(code='state_drift', section='profiles'), conflict['conflicts'])

    def test_schedule_preview_tracks_inherited_collection_and_runtime_enablement(self):
        old, new = self.root / 'old', self.root / 'new'
        text = PLAN + """  - id: upkeep
    pool_id: example
    interval_minutes: 15
    catch_up: true
    max_catch_up: 2
    quiet_hours:
      - window: "21:30-07:30"
        label: private-marker
pools:
  - id: example
    profile: service
    collection_id: legacy-collected
    desired: 3
"""
        self.file.write_text(text, encoding='utf-8')
        preview = self.cli('plan', '--data', old)
        spec = preview['sections']['schedules'][1]
        self.assertEqual((spec['collection_id'], spec['action'], spec['enabled']), ('legacy-collected', 'refill', False))
        self.assertEqual((spec['interval_minutes'], spec['catch_up'], spec['max_catch_up']), (15, True, 2))
        self.assertEqual(spec['quiet_hours'][0]['window'], '21:30-07:30')
        self.cli('apply', '--data', old, '--confirm', preview['plan_id'])
        # Simulate the runtime flag in a stopped, temporary database only.
        with closing(sqlite3.connect(old / db.DB_FILENAME)) as conn, conn:
            conn.execute("UPDATE schedules SET enabled=1 WHERE id='upkeep'")
        self.file.write_text(text.replace('desired: 3', 'desired: 4'), encoding='utf-8')
        args = ('--data', old, '--to', new)
        upgrade = self.cli('plan', *args)
        result = self.cli('apply', *args, '--confirm', upgrade['plan_id'])
        for report in (upgrade, result):
            self.assertEqual([s['enabled'] for s in report['sections']['schedules']], [False, True])
        with closing(workspace_plan_store._connect_immutable_ro(new / db.DB_FILENAME)) as conn:
            installed = scheduler.SqliteScheduleStore(conn).load_specs()
            self.assertEqual([(s.id, s.enabled) for s in installed], [('morning', False), ('upkeep', True)])
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM schedule_run').fetchone()[0], 0)
