"""Offline tests for workspace-plan safe upgrade and migration into a new directory (H33)."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.gateway import server as gateway, group_ports
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner, schedule as scheduler
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.proxies.checks import profiles, engine as proxytool
from proxy_workbench.proxies.sources import management as source_management
from proxy_workbench.workspace import (
    plan as workspace_plan, plan_store as workspace_plan_store, upgrade as workspace_upgrade,
)
from tests.support.offline_guard import offline_network


EXAMPLE_PLAN = Path(__file__).resolve().parents[2] / 'examples' / 'workspace-plan.json'


def _v1_plan() -> dict:
    return {
        'schema': 1,
        'name': 'Upgrade Base Workspace',
        'sources': {
            'catalog_ids': ['cur-01'],
            'disabled_ids': ['cur-01'],
            'use_sources': True,
        },
        'profiles': [
            {'id': 'basic', 'gallery_id': 'service-basic', 'is_default': True},
        ],
        'pools': [
            {
                'id': 'eu-basic',
                'profile': 'basic',
                'collection_id': 'public-base',
                'desired': 4,
                'minimum': 1,
                'reserve': 1,
                'policy': {'countries': ['DE']},
            },
        ],
        'schedules': [
            {
                'id': 'refill-eu',
                'enabled': False,
                'pool_id': 'eu-basic',
                'action': 'refill',
                'kind': 'interval',
                'interval_minutes': 60,
                'timezone': 'UTC',
            },
        ],
        'groups': [
            {
                'id': '0123456789abcdef',
                'name': 'EU Gateway',
                'port': 18971,
                'pool_id': 'eu-basic',
                'destinations': {
                    'schema': 1,
                    'rules': [{'match': 'blocked.demo.invalid', 'action': 'block'}],
                },
            },
        ],
    }


def _v2_plan() -> dict:
    doc = _v1_plan()
    doc['name'] = 'Upgrade V2 Workspace'
    doc['sources']['catalog_ids'] = ['cur-01', 'cur-02']
    doc['sources']['disabled_ids'] = ['cur-01']
    doc['profiles'].append({'id': 'search', 'gallery_id': 'service-search'})
    doc['pools'][0]['desired'] = 6
    doc['pools'][0]['policy'] = {'countries': ['DE', 'NL']}
    doc['pools'].append({
        'id': 'search-pool',
        'profile': 'search',
        'collection_id': 'public-base',
        'desired': 2,
        'minimum': 1,
        'reserve': 0,
    })
    doc['schedules'][0]['interval_minutes'] = 30
    doc['schedules'].append({
        'id': 'refill-search',
        'enabled': False,
        'pool_id': 'search-pool',
        'action': 'refill',
        'kind': 'interval',
        'interval_minutes': 45,
        'timezone': 'UTC',
    })
    doc['groups'][0]['name'] = 'EU Gateway V2'
    doc['groups'].append({
        'id': 'fedcba9876543210',
        'name': 'Search Gateway',
        'port': 18972,
        'pool_id': 'search-pool',
        'destinations': {
            'schema': 1,
            'rules': [{'match': 'allowed.demo.invalid', 'action': 'allow'}],
        },
    })
    return doc


class WorkspaceUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener_started')))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.root, 0o700)
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.files, 0o700)

    def _write_plan(self, content: dict | str, name: str = 'plan.json') -> Path:
        path = self.files / name
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
        path.write_text(text, encoding='utf-8')
        return path

    def _init_workspace(self, name: str = 'v1', plan_doc: dict | None = None) -> tuple[Path, Path]:
        doc = _v1_plan() if plan_doc is None else plan_doc
        plan_path = self._write_plan(doc, f'{name}.json')
        target = self.root / name
        preview = workspace_plan.plan(target, plan_path)
        workspace_plan.apply(
            target,
            plan_path,
            preview['plan_id'],
            approve_policy=preview.get('policy_id'),
        )
        return target, plan_path

    def _snapshot_tree_bytes(self, folder: Path) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for root_dir, dirnames, filenames in os.walk(folder):
            dirnames.sort()
            for fname in sorted(filenames):
                p = Path(root_dir) / fname
                rel = p.relative_to(folder).as_posix()
                out[rel] = p.read_bytes()
        return out

    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = workspace_plan.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_real_post_app_open_upgrade_adds_profile_and_pool_preserving_user_data_and_history(self):
        v1_dir, _ = self._init_workspace('ws-v1')

        # Simulate real Workbench & GUI usage after initial creation:
        # 1) Open gui.App, change user setting, add denylist, saved view, user group, user subdir/file
        with closing(gui.App(v1_dir)) as app:
            # The gateway password is now created on first use.
            self.assertTrue(app.gateway_token)
            settings = app.settings()
            settings['denylist'] = 'manual-deny.example\n'
            source_management.write_settings(v1_dir, settings)
            app.add_collection_members({
                'collection': db.PUBLIC_COLLECTION_ID,
                'proxies': ['http://127.0.0.1:18080', 'http://127.0.0.1:18081'],
            })
            saved_view = app.store_view({
                'name': 'User Saved View',
                'columns': ['endpoint', 'status'],
                'query': {'country': 'DE'},
            })

        # 2) Use Workbench to create user profile, user pool, pool membership, and schedule run history
        with proxytool.Workbench(v1_dir) as work:
            base_prof = work.profiles().find('Базовая передача')
            user_prof_ref = work.profiles().copy(base_prof.profile_id, new_name='User Custom Profile')
            work.pools().create(
                'user-pool',
                collection_id=db.PUBLIC_COLLECTION_ID,
                profile_id=user_prof_ref.profile_id,
                profile_revision=user_prof_ref.revision,
                desired=1,
                minimum=0,
                reserve=0,
            )
            ep1 = db.endpoint_id('http://127.0.0.1:18080')
            work.pools().add_member('eu-basic', ep1, pools.MEMBER_ACTIVE, now=1700000001.0)
            sched_store = work.schedules()
            run_req = scheduler.RunRequest(
                run_id='run-hist-1',
                schedule_id='refill-eu',
                action='refill',
                pool_id='eu-basic',
                collection_id=db.PUBLIC_COLLECTION_ID,
                scheduled_for=1700000000.0,
                requested_at=1700000000.5,
                reason='manual',
            )
            sched_store.append_run('refill-eu', run_req, finished_at=1700000005.0, run_state='succeeded')
            work.conn.commit()
            work.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')

        # 3) Add a stopped user-created group port and custom user files
        gp_mgr = group_ports.GroupPorts(v1_dir)
        try:
            gp_mgr.action({
                'action': 'save',
                'name': 'User Local Group',
                'port': 18999,
                'pool_id': 'user-pool',
            })
            user_gid = next(
                gid for gid, grp in gp_mgr._groups.items()
                if grp['name'] == 'User Local Group'
            )
        finally:
            gp_mgr.close()
        with closing(db.connect(v1_dir)) as chk_conn:
            chk_conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')

        (v1_dir / 'denylist.txt').write_text('manual-deny.example\n', encoding='utf-8')
        # The person has answered the one invitation and has turned the sign off. The new folder must not ask again.
        answer = {**json.loads((v1_dir / 'project-sign.json').read_text(encoding='utf-8')), 'thanked': True, 'mode': 'off'}
        (v1_dir / 'project-sign.json').write_text(json.dumps(answer), encoding='utf-8')
        user_notes_dir = v1_dir / 'notes'
        user_notes_dir.mkdir(mode=0o700)
        (user_notes_dir / 'operator.txt').write_text('keep operator notes\n', encoding='utf-8')
        os.chmod(user_notes_dir / 'operator.txt', 0o600)

        v1_before = self._snapshot_tree_bytes(v1_dir)

        # Ensure standard plan without --to still reports conflict after app usage
        v2_path = self._write_plan(_v2_plan(), 'v2.json')
        self.assertEqual(workspace_plan.plan(v1_dir, v2_path)['status'], 'conflict')

        # Plan upgrade to a brand-new directory ws-v2
        v2_dir = self.root / 'ws-v2'
        preview = workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
        self.assertEqual(preview['status'], 'upgrade')
        self.assertTrue(preview['can_apply'])
        self.assertTrue(preview['will_write'])
        self.assertIn('policy_id', preview)
        self.assertFalse(v2_dir.exists())

        # Privacy: no destination host patterns leaked in preview diff/output
        preview_json = json.dumps(preview, ensure_ascii=False)
        self.assertNotIn('blocked.demo.invalid', preview_json)
        self.assertNotIn('allowed.demo.invalid', preview_json)

        # Verify rich diff & preserved summary
        self.assertEqual(preview['diff']['sources']['added_ids'], ['cur-02'])
        self.assertEqual([p['id'] for p in preview['diff']['profiles']], ['search'])
        self.assertEqual({p['id']: p['action'] for p in preview['diff']['pools']}, {'eu-basic': 'update', 'search-pool': 'add'})
        self.assertEqual(preview['preserved']['user_profiles'], 1)
        self.assertEqual(preview['preserved']['user_pools'], 1)
        self.assertEqual(preview['preserved']['user_groups'], 1)
        self.assertEqual(preview['preserved']['user_files'], 3)
        for marker in ('User Custom Profile', 'user-pool', user_gid, 'notes/operator.txt', str(v1_dir)):
            self.assertNotIn(marker, preview_json)

        # Missing or wrong policy confirmation must fail and leave v2 uncreated and v1 untouched
        with self.assertRaises(workspace_plan.WorkspacePlanError) as missing_pol:
            workspace_plan.apply(v1_dir, v2_path, preview['plan_id'], to=v2_dir)
        self.assertEqual(missing_pol.exception.code, 'policy_confirmation_required')
        self.assertFalse(v2_dir.exists())
        self.assertEqual(self._snapshot_tree_bytes(v1_dir), v1_before)

        # Apply upgrade
        applied = workspace_plan.apply(
            v1_dir,
            v2_path,
            preview['plan_id'],
            approve_policy=preview['policy_id'],
            to=v2_dir,
        )
        self.assertTrue(applied['applied'])
        self.assertEqual(applied['status'], 'upgraded')
        self.assertTrue(v2_dir.is_dir())
        self.assertFalse(v2_dir.is_symlink())
        # Source directory must remain completely untouched
        self.assertEqual(self._snapshot_tree_bytes(v1_dir), v1_before)

        # No lock files, WAL sidecars, or leftover staging directories in v2 or parent
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['ws-v1', 'ws-v2'])
        self.assertNotIn('gui-instance.lock', os.listdir(v2_dir))
        self.assertIn('gateway-password.json', os.listdir(v1_dir))
        self.assertNotIn('gateway-password.json', os.listdir(v2_dir))
        self.assertEqual(json.loads((v2_dir / 'project-sign.json').read_text(encoding='utf-8')), answer)
        self.assertNotIn(f'{db.DB_FILENAME}-wal', os.listdir(v2_dir))

        # Verify v2 works end-to-end with real gui.App and proxytool.Workbench
        self.assertEqual((v2_dir / 'denylist.txt').read_text(encoding='utf-8'), 'manual-deny.example\n')
        self.assertEqual((v2_dir / 'notes' / 'operator.txt').read_text(encoding='utf-8'), 'keep operator notes\n')

        with closing(gui.App(v2_dir)) as app2:
            s2 = app2.settings()
            self.assertEqual(s2['denylist'], 'manual-deny.example\n')
            self.assertEqual(sorted(s2['source_selection']['selected_ids']), ['cur-01', 'cur-02'])
            self.assertEqual(s2['source_selection']['download_disabled_ids'], ['cur-01'])
            self.assertTrue(any(
                v.get('id') == saved_view['id'] and v.get('name') == 'User Saved View'
                for v in app2.saved_views()
            ))
            pool_ids = {row['id'] for row in app2.pools_view()['pools']}
            self.assertEqual(pool_ids, {'eu-basic', 'search-pool', 'user-pool'})
            sched_rows = {row['id']: row for row in app2.schedules_view()['schedules']}
            self.assertEqual(set(sched_rows), {'refill-eu', 'refill-search'})
            self.assertFalse(sched_rows['refill-eu']['enabled'])
            self.assertFalse(sched_rows['refill-search']['enabled'])

        with proxytool.Workbench(v2_dir) as work2:
            pstore = work2.pools()
            self.assertEqual(len(pstore.members('eu-basic')), 1)
            self.assertEqual(pstore.get('eu-basic').desired, 6)
            self.assertEqual(pstore.get('search-pool').desired, 2)
            self.assertEqual(pstore.get('user-pool').desired, 1)
            runs = work2.schedules().recent_runs('refill-eu')
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]['id'], 'run-hist-1')
            # Every pool's profile resolves cleanly through jobrunner
            for pool in pstore.list():
                ident, rev, cfg = jobrunner.resolve_profile(
                    work2, pool.profile_id, pool.profile_revision, active=True
                )
                self.assertEqual((ident, rev), (pool.profile_id, pool.profile_revision))
                concrete, _, _ = jobrunner._scan_config(work2, cfg)
                self.assertTrue(concrete['targets'])

        gp2 = group_ports.GroupPorts(v2_dir)
        self.addCleanup(gp2.close)
        self.assertEqual(set(gp2._groups), {'0123456789abcdef', 'fedcba9876543210', user_gid})
        self.assertEqual(gp2._groups['0123456789abcdef']['name'], 'EU Gateway V2')
        self.assertEqual(gp2._groups[user_gid]['port'], 18999)
        self.assertEqual(gp2._listeners, {})

    def test_noop_upgrade_and_chained_upgrade(self):
        v1_dir, v1_path = self._init_workspace('chain-v1')
        # Even after gui.App open/close left gui-instance.lock, same plan reports noop
        with closing(gui.App(v1_dir)):
            pass
        v2_dir = self.root / 'chain-v2'
        noop_prev = workspace_plan.plan(v1_dir, v1_path, to=v2_dir)
        self.assertEqual(noop_prev['status'], 'noop')
        self.assertFalse(noop_prev['can_apply'])
        self.assertFalse(noop_prev['will_write'])
        self.assertNotIn('policy_id', noop_prev)

        noop_res = workspace_plan.apply(v1_dir, v1_path, noop_prev['plan_id'], to=v2_dir)
        self.assertFalse(noop_res['applied'])
        self.assertEqual(noop_res['status'], 'noop')
        self.assertFalse(v2_dir.exists())

        # Upgrade chain v1 -> v2 -> v3
        v2_doc = _v2_plan()
        v2_path = self._write_plan(v2_doc, 'v2.json')
        p12 = workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
        workspace_plan.apply(v1_dir, v2_path, p12['plan_id'], approve_policy=p12['policy_id'], to=v2_dir)

        v3_doc = _v2_plan()
        v3_doc['pools'][1]['desired'] = 3
        v3_path = self._write_plan(v3_doc, 'v3.json')
        v3_dir = self.root / 'chain-v3'
        p23 = workspace_plan.plan(v2_dir, v3_path, to=v3_dir)
        self.assertEqual(p23['status'], 'upgrade')
        self.assertNotIn('policy_id', p23)  # destinations unchanged
        with self.assertRaises(workspace_plan.WorkspacePlanError) as extra_pol:
            workspace_plan.apply(v2_dir, v3_path, p23['plan_id'], approve_policy='a' * 64, to=v3_dir)
        self.assertEqual(extra_pol.exception.code, 'stale_policy')
        res23 = workspace_plan.apply(v2_dir, v3_path, p23['plan_id'], to=v3_dir)
        self.assertEqual(res23['status'], 'upgraded')
        with closing(db.connect(v3_dir / db.DB_FILENAME, read_only=True)) as conn:
            self.assertEqual(pools.PoolStore(conn).get('search-pool').desired, 3)

    def test_refuses_incompatible_changes_and_preserves_enabled_schedule_when_unchanged(self):
        v1_dir, _ = self._init_workspace('incompat-v1')

        # 1. Profile removal
        rem_prof = _v1_plan()
        rem_prof['profiles'] = []
        rem_prof['pools'] = []
        rem_prof['schedules'] = []
        rem_prof['groups'] = []
        c1 = workspace_plan.plan(v1_dir, self._write_plan(rem_prof, 'rem_prof.json'), to=self.root / 'o1')
        self.assertEqual(c1['status'], 'conflict')
        self.assertIn('profile_removal_refused', [c['code'] for c in c1['conflicts']])

        # 2. Source removal
        rem_src = _v1_plan()
        rem_src['sources']['catalog_ids'] = ['cur-02']
        rem_src['sources']['disabled_ids'] = []
        c2 = workspace_plan.plan(v1_dir, self._write_plan(rem_src, 'rem_src.json'), to=self.root / 'o2')
        self.assertIn('sources_removal_refused', [c['code'] for c in c2['conflicts']])

        # 3. Pool collection change
        col_pool = _v1_plan()
        col_pool['pools'][0]['collection_id'] = db.LEGACY_COLLECTION_ID
        c3 = workspace_plan.plan(v1_dir, self._write_plan(col_pool, 'col_pool.json'), to=self.root / 'o3')
        self.assertIn('pool_collection_change_refused', [c['code'] for c in c3['conflicts']])

        # 4. Policy removal on existing group
        rem_pol = _v1_plan()
        del rem_pol['groups'][0]['destinations']
        c4 = workspace_plan.plan(v1_dir, self._write_plan(rem_pol, 'rem_pol.json'), to=self.root / 'o4')
        self.assertIn('policy_removal_refused', [c['code'] for c in c4['conflicts']])

        # 5. Profile in use spec change
        in_use_prof = _v1_plan()
        in_use_prof['profiles'][0] = {'id': 'basic', 'gallery_id': 'service-search', 'is_default': True}
        c5 = workspace_plan.plan(v1_dir, self._write_plan(in_use_prof, 'in_use.json'), to=self.root / 'o5')
        self.assertIn('profile_in_use_conflict', [c['code'] for c in c5['conflicts']])

        # 6. Schedule enabled at runtime: editing refused, unchanged preserved with warning
        conn = db.connect(v1_dir / db.DB_FILENAME)
        conn.execute("UPDATE schedules SET enabled = 1 WHERE id = 'refill-eu'")
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        conn.close()

        edit_sched = _v1_plan()
        edit_sched['schedules'][0]['interval_minutes'] = 15
        c6 = workspace_plan.plan(v1_dir, self._write_plan(edit_sched, 'edit_sched.json'), to=self.root / 'o6')
        self.assertIn('schedule_enabled_conflict', [c['code'] for c in c6['conflicts']])

        add_pool = _v1_plan()
        add_pool['pools'][0]['desired'] = 5
        p_ok = workspace_plan.plan(v1_dir, self._write_plan(add_pool, 'keep_sched.json'), to=self.root / 'o7')
        self.assertEqual(p_ok['status'], 'upgrade')
        self.assertIn('schedule_runtime_enabled_preserved', [w['code'] for w in p_ok['warnings']])
        res_ok = workspace_plan.apply(v1_dir, self._write_plan(add_pool, 'keep_sched2.json'), p_ok['plan_id'], to=self.root / 'o7')
        self.assertEqual(res_ok['status'], 'upgraded')
        with closing(db.connect((self.root / 'o7') / db.DB_FILENAME, read_only=True)) as rconn:
            s_row = scheduler.SqliteScheduleStore(rconn).load_specs()[0]
            self.assertTrue(s_row.enabled)

    def test_refuses_unmanaged_damaged_target_overlap_and_port_collision(self):
        unmanaged = self.root / 'unmanaged'
        unmanaged.mkdir(mode=0o700)
        (unmanaged / 'note.txt').write_text('hi', encoding='utf-8')
        v2_path = self._write_plan(_v2_plan(), 'v2.json')
        c_unm = workspace_plan.plan(unmanaged, v2_path, to=self.root / 'out-unm')
        self.assertEqual(c_unm['status'], 'conflict')
        self.assertEqual(c_unm['conflicts'], [{'code': 'existing_directory_unmanaged'}])

        v1_dir, _ = self._init_workspace('dmg-v1')
        # Port collision with an untouched user group
        gp = group_ports.GroupPorts(v1_dir)
        try:
            gp.action({'action': 'save', 'name': 'User Port', 'port': 18972})
        finally:
            gp.close()
        with closing(db.connect(v1_dir)) as chk_conn:
            chk_conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        c_port = workspace_plan.plan(v1_dir, v2_path, to=self.root / 'out-port')
        self.assertEqual(c_port['status'], 'conflict')
        self.assertIn('duplicate_port', [c['code'] for c in c_port['conflicts']])

        # Target overlaps source or already exists
        with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as overlap:
            workspace_plan.plan(v1_dir, v2_path, to=v1_dir / 'sub')
        self.assertEqual(overlap.exception.code, 'target_overlaps_source')

        existing_target = self.root / 'already-there'
        existing_target.mkdir(mode=0o700)
        c_exist = workspace_plan.plan(v1_dir, v2_path, to=existing_target)
        self.assertEqual(c_exist['status'], 'conflict')
        self.assertIn('target_exists', [c['code'] for c in c_exist['conflicts']])

        # Damaged manifest
        (v1_dir / workspace_plan_store.STATE_FILENAME).write_text('{bad json', encoding='utf-8')
        c_man = workspace_plan.plan(v1_dir, v2_path, to=self.root / 'out-man')
        self.assertEqual(c_man['conflicts'][0]['code'], 'damaged_manifest')

        # Damaged DB
        v1_bad_db, _ = self._init_workspace('dmg-db')
        (v1_bad_db / db.DB_FILENAME).write_bytes(b'not a sqlite database')
        c_db = workspace_plan.plan(v1_bad_db, v2_path, to=self.root / 'out-db')
        self.assertIn('damaged_database', [c['code'] for c in c_db['conflicts']])

    def test_security_running_instance_wal_symlinks_hardlinks_and_races(self):
        v1_dir, _ = self._init_workspace('sec-v1')
        v2_path = self._write_plan(_v2_plan(), 'v2.json')
        v2_dir = self.root / 'sec-v2'
        preview = workspace_plan.plan(v1_dir, v2_path, to=v2_dir)

        # 1. Stale confirmations when plan file, --to, or source file changes
        other_v2 = _v2_plan()
        other_v2['pools'][0]['desired'] = 7
        with self.assertRaises(workspace_plan.WorkspacePlanError) as stale_plan:
            workspace_plan.apply(
                v1_dir,
                self._write_plan(other_v2, 'other.json'),
                preview['plan_id'],
                approve_policy=preview['policy_id'],
                to=v2_dir,
            )
        self.assertEqual(stale_plan.exception.code, 'stale_plan')

        with self.assertRaises(workspace_plan.WorkspacePlanError) as stale_to:
            workspace_plan.apply(
                v1_dir,
                v2_path,
                preview['plan_id'],
                approve_policy=preview['policy_id'],
                to=self.root / 'sec-v2-other',
            )
        self.assertEqual(stale_to.exception.code, 'stale_plan')

        # Changing --data source directory also makes plan_id stale
        v1_other, _ = self._init_workspace('sec-v1-other')
        with self.assertRaises(workspace_plan.WorkspacePlanError) as stale_data:
            workspace_plan.apply(
                v1_other,
                v2_path,
                preview['plan_id'],
                approve_policy=preview['policy_id'],
                to=v2_dir,
            )
        self.assertEqual(stale_data.exception.code, 'stale_plan')

        # 2. Running gui.App holds gui-instance.lock -> refused
        with closing(gui.App(v1_dir)):
            with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as busy:
                workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
            self.assertEqual(busy.exception.code, 'instance_running')

        # Non-empty desktop-instance.lock -> refused
        dlock = v1_dir / 'desktop-instance.lock'
        dlock.write_text('12345', encoding='utf-8')
        os.chmod(dlock, 0o600)
        with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as dbusy:
            workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
        self.assertEqual(dbusy.exception.code, 'instance_running')
        dlock.unlink()

        # 3. WAL sidecars (proxies.sqlite3-wal and personal.sqlite3-wal) -> refused
        for sidecar in (f'{db.DB_FILENAME}-wal', 'personal.sqlite3-wal'):
            wal_path = v1_dir / sidecar
            wal_path.write_bytes(b'wal')
            os.chmod(wal_path, 0o600)
            with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as wal_err:
                workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
            self.assertEqual(wal_err.exception.code, 'pending_wal_changes')
            wal_path.unlink()

        # 4. Hard link inside source -> refused
        victim = v1_dir / 'note.txt'
        victim.write_text('x', encoding='utf-8')
        os.chmod(victim, 0o600)
        hl = self.files / 'hardlink.txt'
        os.link(victim, hl)
        with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as hl_err:
            workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
        self.assertEqual(hl_err.exception.code, 'hardlink_refused')
        victim.unlink()

        # 5. Symlink inside source -> refused
        sym = v1_dir / 'sym.txt'
        sym.symlink_to(v2_path)
        with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as sym_err:
            workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
        self.assertEqual(sym_err.exception.code, 'unsafe_path')
        sym.unlink()

        # Re-preview clean state
        clean_preview = workspace_plan.plan(v1_dir, v2_path, to=v2_dir)

        # 6. Mid-stage source mutation race -> refused & staging cleaned up
        orig_recheck_step = workspace_upgrade._merge_settings_for_upgrade

        def mutate_source_mid_apply(cur, model, cat):
            (v1_dir / 'raced.txt').write_text('race', encoding='utf-8')
            return orig_recheck_step(cur, model, cat)

        with patch.object(workspace_upgrade, '_merge_settings_for_upgrade', side_effect=mutate_source_mid_apply):
            with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as race_err:
                workspace_plan.apply(
                    v1_dir,
                    v2_path,
                    clean_preview['plan_id'],
                    approve_policy=clean_preview['policy_id'],
                    to=v2_dir,
                )
            self.assertEqual(race_err.exception.code, 'source_changed')
        self.assertFalse(v2_dir.exists())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['sec-v1', 'sec-v1-other'])
        (v1_dir / 'raced.txt').unlink()

        # 7. Concurrent target creation race at publish -> refused & staging cleaned up
        fresh_preview = workspace_plan.plan(v1_dir, v2_path, to=v2_dir)
        orig_pub = workspace_plan_store._publish_dir_noreplace

        def race_publish(parent_fd, src_name, dst_name, parent):
            (parent / dst_name).mkdir(mode=0o700)
            (parent / dst_name / 'keep.txt').write_text('keep', encoding='utf-8')
            orig_pub(parent_fd, src_name, dst_name, parent)

        with patch.object(workspace_plan_store, '_publish_dir_noreplace', side_effect=race_publish):
            with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as pub_err:
                workspace_plan.apply(
                    v1_dir,
                    v2_path,
                    fresh_preview['plan_id'],
                    approve_policy=fresh_preview['policy_id'],
                    to=v2_dir,
                )
            self.assertEqual(pub_err.exception.code, 'target_conflict')
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['sec-v1', 'sec-v1-other', 'sec-v2'])
        self.assertEqual((v2_dir / 'keep.txt').read_text(encoding='utf-8'), 'keep')

    def test_sensitive_sidecars_block_plans_and_recheck_before_apply(self):
        source, _ = self._init_workspace()
        desired = self._write_plan(_v2_plan(), 'next.json')
        target = self.root / 'next'
        args = ['--data', str(source), '--to', str(target), str(desired)]
        valid = workspace_plan.plan(source, desired, to=target)
        marker = 'private-fixture-marker'
        for name, payload in (
            ('exports/local.json', json.dumps({'password': marker})),
            ('vpn-grants/grants.sqlite3', marker),
            ('desktop-instance.json', json.dumps({'token': marker})),
            ('gui-address.json', json.dumps({'port': 12345, 'instance': 'a' * 32, 'token': marker})),
            ('personal.sqlite3', marker),
            ('personal.pwv', marker),
            ('notes/private.txt', 'Authorization: Bearer ' + marker),
            ('notes/key.txt', '-----BEGIN PRIVATE KEY-----\n' + marker),
            ('denylist.txt', 'password=' + marker),
            ('gui-views.json', json.dumps({'views': [], 'key': marker})),
        ):
            with self.subTest(name=name):
                path = source / name
                path.parent.mkdir(mode=0o700, exist_ok=True)
                path.write_text(payload)
                snapshot = self._snapshot_tree_bytes(source)
                for command in (['plan', *args], ['apply', *args, '--confirm', valid['plan_id'],
                                                 '--approve-policy', valid['policy_id']]):
                    code, out, err = self._run_cli(command)
                    self.assertEqual(code, 2)
                    self.assertIn('unsupported_or_sensitive_files', out + err)
                    for private in (name, marker, str(source), str(target)):
                        self.assertNotIn(private, out + err)
                    self.assertFalse(target.exists())
                    self.assertEqual(self._snapshot_tree_bytes(source), snapshot)
                path.unlink()
                if path.parent != source:
                    path.parent.rmdir()

    def test_refuse_local_authorization_and_unfinished_jobs(self):
        source, _ = self._init_workspace()
        desired = self._write_plan(_v2_plan(), 'next.json')
        target = self.root / 'next'
        for sql, reason in (
            ("INSERT INTO api_keys(id,prefix,name,permissions_json,resource_scope_json,verifier,"
             "verifier_salt,verifier_algo) VALUES ('key','demo','demo','[]','{}','v','s','scrypt')",
             'local_authorization_present'),
            ("INSERT INTO job(id,kind,state) VALUES ('queue','scan','queued')", 'unfinished_jobs'),
            ("CREATE TABLE arbitrary_grant (token TEXT)", 'unsupported_database_schema'),
            ("CREATE TRIGGER unexpected AFTER INSERT ON pools BEGIN SELECT 1; END", 'unsupported_database_schema'),
        ):
            with self.subTest(reason=reason):
                copy_dir = self.root / ('sample-' + str(len(list(self.root.iterdir()))))
                shutil.copytree(source, copy_dir)
                with closing(db.connect(copy_dir)) as conn:
                    conn.execute(sql)
                result = workspace_plan.plan(copy_dir, desired, to=target)
                self.assertEqual(result['status'], 'conflict')
                self.assertEqual(result['conflicts'], [{'code': reason}])
                self.assertNotIn('plan_id', result)
                self.assertFalse(target.exists())

    def test_owner_restrictions_and_public_gui_address(self):
        initial = _v1_plan()
        initial['groups'][0]['limit_bytes'] = 4096
        source, _ = self._init_workspace(plan_doc=initial)
        target = self.root / 'next'
        discovery = source / 'gui-address.json'
        discovery.write_text(json.dumps({'port':12345, 'instance':'a' * 32}))
        unsafe = _v2_plan()
        unsafe['sources']['disabled_ids'] = []
        blocked = workspace_plan.plan(source, self._write_plan(unsafe), to=target)
        self.assertIn('source_reactivation_refused', [item['code'] for item in blocked['conflicts']])
        self.assertIn('group_budget_relaxation_refused', [item['code'] for item in blocked['conflicts']])
        safe = _v2_plan()
        safe['groups'][0]['limit_bytes'] = 4096
        desired = self._write_plan(safe)
        before = self._snapshot_tree_bytes(source)
        result = workspace_plan.plan(source, desired, to=target)
        self.assertEqual(result['status'], 'upgrade')
        workspace_plan.apply(source, desired, result['plan_id'], to=target, approve_policy=result['policy_id'])
        self.assertEqual(before, self._snapshot_tree_bytes(source))
        self.assertFalse((target / discovery.name).exists())
        self.assertEqual(json.loads((target / 'group-ports.json').read_text())['groups'][0]['limit_bytes'], 4096)

    def test_cli_plan_and_apply_with_to(self):
        v1_dir, _ = self._init_workspace('cli-v1')
        v2_path = self._write_plan(_v2_plan(), 'cli-v2.json')
        v2_dir = self.root / 'cli-v2'

        parser = workspace_plan._parser()
        parsed = parser.parse_args(['plan', '--data', str(v1_dir), '--to', str(v2_dir), str(v2_path)])
        self.assertEqual(parsed.command, 'plan')
        self.assertEqual(parsed.to, v2_dir)

        rc, out, err = self._run_cli(['plan', '--data', str(v1_dir), '--to', str(v2_dir), str(v2_path)])
        self.assertEqual(rc, 0, err)
        pdoc = json.loads(out)
        self.assertEqual(pdoc['status'], 'upgrade')

        rc2, out2, err2 = self._run_cli([
            'apply', '--data', str(v1_dir), '--to', str(v2_dir), str(v2_path),
            '--confirm', pdoc['plan_id'], '--approve-policy', pdoc['policy_id'],
        ])
        self.assertEqual(rc2, 0, err2)
        adoc = json.loads(out2)
        self.assertTrue(adoc['applied'])
        self.assertEqual(adoc['status'], 'upgraded')


if __name__ == '__main__':
    unittest.main()
