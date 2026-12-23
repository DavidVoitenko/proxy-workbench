"""Offline tests for single-file declarative workspace plans (H33)."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import re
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
from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
from proxy_workbench.workspace import plan as workspace_plan, plan_store as workspace_plan_store
from tests.support.offline_guard import offline_network


EXAMPLE_PLAN = Path(__file__).resolve().parents[2] / 'examples' / 'workspace-plan.json'


def _minimal_plan() -> dict:
    return {
        'schema': 1,
        'name': 'Minimal Test Workspace',
        'sources': {
            'catalog_ids': ['cur-06', 'cur-04'],
            'disabled_ids': ['cur-04'],
            'use_sources': True,
        },
        'profiles': [
            {'id': 'basic', 'gallery_id': 'service-basic', 'is_default': True},
        ],
        'pools': [
            {
                'id': 'eu-pool',
                'profile': 'basic',
                'collection_id': 'public-base',
                'desired': 3,
                'minimum': 1,
                'reserve': 1,
                'policy': {'countries': ['DE']},
            },
        ],
        'schedules': [
            {
                'id': 'sched-refill',
                'enabled': False,
                'pool_id': 'eu-pool',
                'action': 'refill',
                'kind': 'interval',
                'interval_minutes': 60,
                'timezone': 'UTC',
            },
        ],
        'groups': [
            {
                'id': '0123456789abcdef',
                'name': 'EU Port',
                'port': 18951,
                'pool_id': 'eu-pool',
            },
        ],
    }


class WorkspacePlanTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        # Any attempt to open a gateway listener must fail loudly.
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener_started')))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.root, 0o700)
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.files, 0o700)

    def _write_plan(self, content: dict | str, name: str = 'workspace-plan.json') -> Path:
        path = self.files / name
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
        path.write_text(text, encoding='utf-8')
        return path

    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = workspace_plan.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_everything_that_names_the_revision_of_the_catalog_names_the_present_one(self):
        """A new list of sources refuses every plan that was written for an older one, our examples too."""
        root, revision = EXAMPLE_PLAN.parent.parent, source_catalog.load_bundled()['revision']
        for name, place in (('examples/workspace-plan.json', r'"catalog_revision": (\d+)'),
                            ('examples/workspace-plan.yaml', r'catalog_revision: (\d+)'),
                            ('proxy_workbench/proxies/sources/catalog.py', r'DEFAULT_REVISION = (\d+)')):
            with self.subTest(name):
                self.assertEqual(re.findall(place, (root / name).read_text(encoding='utf-8')), [str(revision)],
                                 f'proxy_workbench/source-catalog.json has another revision now. '
                                 f'Write {revision} into {name} too.')

    def test_example_plan_end_to_end_create_noop_and_real_readers(self):
        report = workspace_plan.check(EXAMPLE_PLAN)
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['warnings'], [])
        self.assertIsNotNone(report['normalized_sha256'])
        self.assertIsNotNone(report['source_sha256'])
        # Privacy: destination host patterns never leak into check output
        report_text = json.dumps(report, ensure_ascii=False)
        self.assertNotIn('admin.demo.invalid', report_text)
        self.assertNotIn('*.demo.invalid', report_text)

        target = self.root / 'fresh-workbench'
        preview = workspace_plan.plan(target, EXAMPLE_PLAN)
        self.assertEqual(preview['status'], 'create')
        self.assertTrue(preview['can_apply'])
        self.assertTrue(preview['will_write'])
        self.assertIn('policy_id', preview)
        self.assertFalse(target.exists())
        preview_text = json.dumps(preview, ensure_ascii=False)
        self.assertNotIn('admin.demo.invalid', preview_text)
        self.assertNotIn('*.demo.invalid', preview_text)

        # Missing/wrong confirmations create nothing
        with self.assertRaises(workspace_plan.WorkspacePlanError) as missing_pol:
            workspace_plan.apply(target, EXAMPLE_PLAN, preview['plan_id'])
        self.assertEqual(missing_pol.exception.code, 'policy_confirmation_required')
        self.assertFalse(target.exists())

        with self.assertRaises(workspace_plan.WorkspacePlanError) as stale_plan:
            workspace_plan.apply(target, EXAMPLE_PLAN, '0' * 64, approve_policy=preview['policy_id'])
        self.assertEqual(stale_plan.exception.code, 'stale_plan')
        self.assertFalse(target.exists())

        with self.assertRaises(workspace_plan.WorkspacePlanError) as stale_pol:
            workspace_plan.apply(target, EXAMPLE_PLAN, preview['plan_id'], approve_policy='1' * 64)
        self.assertEqual(stale_pol.exception.code, 'stale_policy')
        self.assertFalse(target.exists())

        # Confirmed apply creates and verifies the workspace atomically
        applied = workspace_plan.apply(
            target, EXAMPLE_PLAN, preview['plan_id'], approve_policy=preview['policy_id']
        )
        self.assertTrue(applied['applied'])
        self.assertEqual(applied['status'], 'created')
        self.assertTrue(target.is_dir())
        self.assertFalse(target.is_symlink())
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)
            for fname in applied['files']:
                self.assertEqual(stat.S_IMODE((target / fname).stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((target / workspace_plan_store.STATE_FILENAME).stat().st_mode), 0o600)

        # No leftover staging dirs, locks, or WAL sidecars
        self.assertEqual([p.name for p in self.root.iterdir()], ['fresh-workbench'])
        self.assertEqual(
            sorted(p.name for p in target.iterdir()),
            sorted(['gui-settings.json', db.DB_FILENAME, group_ports.CONFIG, workspace_plan_store.STATE_FILENAME]),
        )

        # Repeated plan on unchanged directory -> noop (no overwrite)
        before_hashes = {
            name: (target / name).read_bytes()
            for name in os.listdir(target)
        }
        noop_plan = workspace_plan.plan(target, EXAMPLE_PLAN)
        self.assertEqual(noop_plan['status'], 'noop')
        self.assertFalse(noop_plan['can_apply'])
        self.assertFalse(noop_plan['will_write'])
        self.assertEqual(noop_plan['changes'], [])
        self.assertNotIn('policy_id', noop_plan)

        # Old create plan_id is stale on noop
        with self.assertRaises(workspace_plan.WorkspacePlanError) as reused_create:
            workspace_plan.apply(target, EXAMPLE_PLAN, preview['plan_id'], approve_policy=preview['policy_id'])
        self.assertEqual(reused_create.exception.code, 'stale_plan')

        # Unnecessary policy approval on noop is refused
        with self.assertRaises(workspace_plan.WorkspacePlanError) as extra_pol:
            workspace_plan.apply(target, EXAMPLE_PLAN, noop_plan['plan_id'], approve_policy=preview['policy_id'])
        self.assertEqual(extra_pol.exception.code, 'stale_policy')

        # Apply on noop does not rewrite anything
        noop_apply = workspace_plan.apply(target, EXAMPLE_PLAN, noop_plan['plan_id'])
        self.assertFalse(noop_apply['applied'])
        self.assertEqual(noop_apply['status'], 'noop')
        for name, raw in before_hashes.items():
            self.assertEqual((target / name).read_bytes(), raw)

        # Verify through real app readers
        settings = source_management.read_settings(target, persist_migration=False)
        self.assertIsNotNone(settings)
        self.assertTrue(settings['use_sources'])
        sel = settings['source_selection']
        self.assertEqual(sel['custom_sources'], [])
        self.assertIn('cur-01', sel['selected_ids'])
        self.assertIn('cur-06', sel['selected_ids'])
        self.assertEqual(sel['download_disabled_ids'], ['cur-01'])
        self.assertGreater(len(settings['sources']), 0)

        with closing(db.connect(target / db.DB_FILENAME, read_only=True)) as conn:
            pstore = profiles.ProfileStore(conn)
            profs = pstore.list(include_archived=True)
            self.assertEqual(len(profs), 2)
            default_prof = pstore.default()
            self.assertIsNotNone(default_prof)
            self.assertEqual(default_prof.name, 'Базовая передача')

            pool_store = pools.PoolStore(conn)
            pool_list = pool_store.list()
            self.assertEqual([p.id for p in pool_list], ['eu-basic', 'qa-demo'])
            eu_pool = pool_store.get('eu-basic')
            self.assertEqual(eu_pool.state, pools.STATE_EMPTY)
            self.assertEqual(eu_pool.profile_id, default_prof.profile_id)
            self.assertEqual(eu_pool.profile_revision, 1)
            self.assertEqual(eu_pool.policy.countries, ('DE', 'NL'))
            self.assertEqual(pool_store.members('eu-basic'), [])

            sched_store = scheduler.SqliteScheduleStore(conn)
            scheds = sched_store.load_specs()
            self.assertEqual(len(scheds), 1)
            self.assertEqual(scheds[0].id, 'refill-eu-basic')
            self.assertFalse(scheds[0].enabled)
            self.assertEqual(scheds[0].pool_id, 'eu-basic')
            self.assertEqual(sched_store.recent_runs('refill-eu-basic'), [])

        manager = group_ports.GroupPorts(target)
        self.addCleanup(manager.close)
        gp_status = manager.status()
        self.assertEqual(len(gp_status['groups']), 2)
        self.assertFalse(any(g['running'] for g in gp_status['groups']))
        self.assertEqual(manager._listeners, {})
        gp_raw = json.loads((target / group_ports.CONFIG).read_text(encoding='utf-8'))
        self.assertEqual(gp_raw['reserved'], [])
        eu_group = next(g for g in gp_raw['groups'] if g['id'] == '0123456789abcdef')
        self.assertEqual(eu_group['pool_id'], 'eu-basic')
        self.assertIsNone(eu_group['selection'])
        self.assertEqual(eu_group['used_bytes'], 0)
        self.assertEqual(
            eu_group['route_policy'],
            {
                'schema': 1,
                'rules': [
                    {'match': 'admin.demo.invalid', 'action': 'block'},
                    {'match': '*.demo.invalid', 'action': 'allow'},
                ],
            },
        )

    def test_manual_changes_and_existing_directory_report_conflict(self):
        plan_path = self._write_plan(_minimal_plan())
        target = self.root / 'ws'
        preview = workspace_plan.plan(target, plan_path)
        self.assertNotIn('policy_id', preview)

        # Plan without destinations rejects approve_policy
        with self.assertRaises(workspace_plan.WorkspacePlanError) as unnec_pol:
            workspace_plan.apply(target, plan_path, preview['plan_id'], approve_policy='a' * 64)
        self.assertEqual(unnec_pol.exception.code, 'stale_policy')

        workspace_plan.apply(target, plan_path, preview['plan_id'])

        # 1. Different plan against existing managed workspace -> conflict
        changed_plan = _minimal_plan()
        changed_plan['groups'][0]['name'] = 'Modified Name'
        changed_path = self._write_plan(changed_plan, 'changed.json')
        c_plan = workspace_plan.plan(target, changed_path)
        self.assertEqual(c_plan['status'], 'conflict')
        self.assertTrue(any(c['code'] == 'plan_mismatch' for c in c_plan['conflicts']))
        with self.assertRaises(workspace_plan.WorkspacePlanError) as exc:
            workspace_plan.apply(target, changed_path, preview['plan_id'])
        self.assertEqual(exc.exception.code, 'target_conflict')

        # 2. Manual edit to group-ports.json -> conflict and never overwritten
        gp_path = target / group_ports.CONFIG
        gp_doc = json.loads(gp_path.read_text(encoding='utf-8'))
        gp_doc['groups'][0]['name'] = 'Manual Edit'
        gp_path.write_text(json.dumps(gp_doc), encoding='utf-8')
        edited_bytes = gp_path.read_bytes()
        drift_plan = workspace_plan.plan(target, plan_path)
        self.assertEqual(drift_plan['status'], 'conflict')
        self.assertTrue(any(c['code'] == 'file_modified' and c.get('file') == group_ports.CONFIG
                            for c in drift_plan['conflicts']))
        rc, out, err = self._run_cli(['plan', '--data', str(target), str(plan_path)])
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(out)['status'], 'conflict')
        self.assertEqual(err, '')
        with self.assertRaises(workspace_plan.WorkspacePlanError) as apply_drift:
            workspace_plan.apply(target, plan_path, preview['plan_id'])
        self.assertEqual(apply_drift.exception.code, 'target_conflict')
        self.assertEqual(gp_path.read_bytes(), edited_bytes)

        # 3. Pre-existing unmanaged directory -> conflict, untouched
        unmanaged = self.root / 'existing-user-dir'
        unmanaged.mkdir(mode=0o700)
        marker = unmanaged / 'user-notes.txt'
        marker.write_text('keep me', encoding='utf-8')
        unmanaged_plan = workspace_plan.plan(unmanaged, plan_path)
        self.assertEqual(unmanaged_plan['status'], 'conflict')
        self.assertEqual(unmanaged_plan['conflicts'], [{'code': 'existing_directory_unmanaged'}])
        with self.assertRaises(workspace_plan.WorkspacePlanError) as unmanaged_apply:
            workspace_plan.apply(unmanaged, plan_path, preview['plan_id'])
        self.assertEqual(unmanaged_apply.exception.code, 'target_conflict')
        self.assertEqual(marker.read_text(encoding='utf-8'), 'keep me')

    def test_application_resolves_each_pool_and_leaves_every_schedule_disabled(self):
        target = self.root / 'application'
        plan = workspace_plan.plan(target, EXAMPLE_PLAN)
        workspace_plan.apply(target, EXAMPLE_PLAN, plan['plan_id'], approve_policy=plan['policy_id'])
        with closing(gui.App(target)) as app:
            self.assertEqual(app.settings()['source_selection']['download_disabled_ids'], ['cur-01'])
            self.assertEqual({row['id'] for row in app.pools_view()['pools']}, {'eu-basic', 'qa-demo'})
            schedule, = app.schedules_view()['schedules']
            self.assertFalse(schedule['enabled'])
            self.assertFalse(schedule['recent'])
            self.assertIsNone(schedule['next_at'])
        with proxytool.Workbench(target) as work:
            for pool in work.pools().list():
                identifier, revision, config = jobrunner.resolve_profile(
                    work, pool.profile_id, pool.profile_revision, active=True)
                self.assertEqual((identifier, revision), (pool.profile_id, pool.profile_revision))
                concrete, _, _ = jobrunner._scan_config(work, config)
                self.assertTrue(concrete['targets'])
            self.assertEqual(work.conn.execute('SELECT COUNT(*) FROM job').fetchone()[0], 0)

    def test_reject_unresolvable_profiles_ambiguous_activation_and_mismatched_pool_scope(self):
        for section, fields, reason in [
                ('profiles', dict(gallery_id='demo-public-api'), 'invalid_profile'),
                ('schedules', dict(collection_id=db.LEGACY_COLLECTION_ID), 'collection_mismatch'),
                ('schedules', dict(notifications=dict(os_notifications='false')), 'invalid_type'),
                ('schedules', dict(notifications=dict(os_notifications=True)), 'activation_forbidden'),
                ('schedules', dict(interval_minutes=True), 'invalid_type'),
                ('schedules', dict(max_catch_up=10**30), 'invalid_value'),
                ('pools', dict(desired=2**63), 'invalid_pool')]:
            with self.subTest(section=section, fields=fields):
                document = _minimal_plan()
                document[section][0].update(fields)
                report = workspace_plan.check(self._write_plan(document))
                self.assertIn(reason, [item['code'] for item in report['errors']])
        disabled = _minimal_plan()
        disabled['sources']['use_sources'] = False
        self.assertEqual(workspace_plan.check(self._write_plan(disabled))['summary']['sources']['active'], 0)

    def test_preparsed_nested_edits_do_not_bypass_confirmation(self):
        target = self.root / 'stale'
        source = self._write_plan(_minimal_plan())
        model = workspace_plan.load_plan(source)
        preview = workspace_plan.plan(target, model)
        model.groups[0]['route_policy'] = dict(schema=1, rules=[])
        with self.assertRaisesRegex(workspace_plan.WorkspacePlanError, 'stale_plan'):
            workspace_plan.apply(target, model, preview['plan_id'])
        self.assertFalse(target.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_receipt_tampering_is_conflict_and_noop_cannot_write_again(self):
        target = self.root / 'receipt'
        path = self._write_plan(_minimal_plan())
        preview = workspace_plan.plan(target, path)
        workspace_plan.apply(target, path, preview['plan_id'])
        noop = workspace_plan.plan(target, path)
        receipt = target / workspace_plan_store.STATE_FILENAME
        original = json.loads(receipt.read_bytes())
        for field in ('source_sha256', 'service_catalog_sha256', 'catalog_sha256', 'profile_refs'):
            modified = copy.deepcopy(original)
            if field == 'profile_refs':
                modified[field]['basic']['name'] = 'Alternate'
            else:
                modified[field] = '0' * 64
            receipt.write_text(json.dumps(modified), encoding='utf-8')
            before = {item.name: item.read_bytes() for item in target.iterdir()}
            self.assertEqual(workspace_plan.plan(target, path)['status'], 'conflict')
            with self.assertRaisesRegex(workspace_plan.WorkspacePlanError, 'target_conflict'):
                workspace_plan.apply(target, path, noop['plan_id'])
            self.assertEqual({item.name: item.read_bytes() for item in target.iterdir()}, before)

    def test_bad_receipt_or_racing_empty_directory_cannot_be_published_over(self):
        target = self.root / 'publish'
        path = self._write_plan(_minimal_plan())
        preview = workspace_plan.plan(target, path)
        original = workspace_plan_store._write_private_json

        def malformed(fd, folder, name, payload):
            original(fd, folder, name, dict(payload, files={}))

        with patch.object(workspace_plan_store, '_write_private_json', malformed):
            with self.assertRaisesRegex(workspace_plan_store.WorkspaceStoreError, 'verification_failed'):
                workspace_plan.apply(target, path, preview['plan_id'])
        self.assertEqual(list(self.root.iterdir()), [])
        publish = workspace_plan_store._publish_dir_noreplace
        created = []

        def race(*args):
            target.mkdir(mode=0o700)
            created.append(target.stat())
            publish(*args)

        with patch.object(workspace_plan_store, '_publish_dir_noreplace', race):
            with self.assertRaisesRegex(workspace_plan_store.WorkspaceStoreError, 'target_conflict'):
                workspace_plan.apply(target, path, preview['plan_id'])
        self.assertTrue(os.path.samestat(created[0], target.stat()))
        self.assertFalse(list(target.iterdir()))

    def test_extra_file_and_db_drift_detect_conflict(self):
        plan_path = self._write_plan(_minimal_plan())
        target = self.root / 'ws-db-drift'
        preview = workspace_plan.plan(target, plan_path)
        workspace_plan.apply(target, plan_path, preview['plan_id'])

        # Enable schedule manually in SQLite -> conflict
        conn = db.connect(target / db.DB_FILENAME)
        conn.execute('UPDATE schedules SET enabled = 1 WHERE id = ?', ('sched-refill',))
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        conn.close()
        drift = workspace_plan.plan(target, plan_path)
        self.assertEqual(drift['status'], 'conflict')
        self.assertTrue(any(c['code'] == 'file_modified' for c in drift['conflicts']))

        # Also test extra unexpected file on a fresh workspace
        target2 = self.root / 'ws-extra-file'
        p2 = workspace_plan.plan(target2, plan_path)
        workspace_plan.apply(target2, plan_path, p2['plan_id'])
        (target2 / 'extra.txt').write_text('x', encoding='utf-8')
        drift2 = workspace_plan.plan(target2, plan_path)
        self.assertEqual(drift2['status'], 'conflict')
        self.assertTrue(any(c['code'] == 'unexpected_directory_contents' for c in drift2['conflicts']))

    def test_cross_reference_and_duplicate_errors(self):
        cat = source_catalog.load_bundled()
        uncollectable_id = next(
            src['id'] for src in cat['sources'] if not source_catalog.collectable_source(src)
        )

        cases = []

        # 1. disabled_ids not in selected_ids
        p = _minimal_plan()
        p['sources']['disabled_ids'] = ['cur-05']
        cases.append(('unknown_disabled_source', p))

        # 2. unknown catalog source
        p = _minimal_plan()
        p['sources']['catalog_ids'] = ['does-not-exist-999']
        p['sources']['disabled_ids'] = []
        cases.append(('unknown_source', p))

        # 3. uncollectable catalog source
        p = _minimal_plan()
        p['sources']['catalog_ids'] = [uncollectable_id]
        p['sources']['disabled_ids'] = []
        cases.append(('uncollectable_source', p))

        # 4. custom set refused
        p = _minimal_plan()
        p['sources'] = {'set': 'custom'}
        cases.append(('unknown_source_set', p))

        # 5. pool referencing unknown profile
        p = _minimal_plan()
        p['pools'][0]['profile'] = 'missing-profile'
        cases.append(('unknown_profile_ref', p))

        # 6. pool referencing unknown collection
        p = _minimal_plan()
        p['pools'][0]['collection_id'] = 'private-vault'
        cases.append(('unknown_collection_ref', p))

        # 7. schedule referencing unknown pool
        p = _minimal_plan()
        p['schedules'][0]['pool_id'] = 'missing-pool'
        cases.append(('unknown_pool_ref', p))

        # 8. refill schedule missing pool_id
        p = _minimal_plan()
        del p['schedules'][0]['pool_id']
        cases.append(('missing_pool_ref', p))

        # 9. group referencing unknown pool
        p = _minimal_plan()
        p['groups'][0]['pool_id'] = 'missing-pool'
        cases.append(('unknown_pool_ref', p))

        # 10. duplicate group port
        p = _minimal_plan()
        p['groups'].append({'id': 'fedcba9876543210', 'name': 'Second', 'port': 18951})
        cases.append(('duplicate_port', p))

        # 11. duplicate profile name via NFKC/casefold
        p = _minimal_plan()
        alt_entry = json.loads((Path(__file__).resolve().parents[2] / 'examples' / 'gallery' / 'demo-public-api.json').read_text(encoding='utf-8'))
        alt_entry['id'] = 'demo-alt'
        alt_entry['profile']['name'] = 'базовая передача'  # collides with service-basic!
        p['profiles'].append({'id': 'alt', 'entry': alt_entry})
        cases.append(('invalid_profile', p))

        # 12. multiple default profiles
        p = _minimal_plan()
        demo_entry = json.loads((Path(__file__).resolve().parents[2] / 'examples' / 'gallery' / 'demo-public-api.json').read_text(encoding='utf-8'))
        p['profiles'].append({'id': 'demo', 'entry': demo_entry, 'is_default': True})
        cases.append(('multiple_default_profiles', p))

        for expected_code, doc in cases:
            with self.subTest(expected_code=expected_code):
                path = self._write_plan(doc, f'{expected_code}.json')
                rep = workspace_plan.check(path, roundtrip=False)
                self.assertFalse(rep['ok'], rep)
                codes = [err['code'] for err in rep['errors']]
                self.assertIn(expected_code, codes, rep)
                with self.assertRaises(workspace_plan.WorkspacePlanError):
                    workspace_plan.plan(self.root / 'never-created', path)

    def test_security_refusals_and_no_secret_leak(self):
        # 1. YAML-only syntax, comments, duplicate keys, NaN, BOM
        bad_texts = {
            'json_subset_required': 'schema: 1\nname: test\n',
            'invalid_json': '{"schema": 1, "name": "x", "groups": [{"id": "0123456789abcdef", "name": "A", "port": NaN}]}',
            'duplicate_field': '{"schema": 1, "schema": 1}',
            'invalid_encoding': '\ufeff{"schema": 1}',
        }
        for expected, raw_text in bad_texts.items():
            path = self._write_plan(raw_text, f'bad-{expected}.yaml')
            rep = workspace_plan.check(path, roundtrip=False)
            self.assertFalse(rep['ok'])
            self.assertEqual(rep['errors'][0]['code'], expected)

        # 2. Symlink input file refused
        real_file = self._write_plan(_minimal_plan(), 'real.json')
        sym_file = self.files / 'link.json'
        sym_file.symlink_to(real_file)
        sym_rep = workspace_plan.check(sym_file)
        self.assertFalse(sym_rep['ok'])
        self.assertEqual(sym_rep['errors'][0]['code'], 'invalid_file')

        # 3. Activation attempts and external notification channels
        active_sched = _minimal_plan()
        active_sched['schedules'][0]['enabled'] = True
        rep = workspace_plan.check(self._write_plan(active_sched, 'active.json'), roundtrip=False)
        self.assertIn('activation_forbidden', [e['code'] for e in rep['errors']])

        ext_notif = _minimal_plan()
        ext_notif['schedules'][0]['notifications'] = {'webhook': {'label': 'ops', 'enabled': True, 'user_confirmed': True}}
        rep = workspace_plan.check(self._write_plan(ext_notif, 'webhook.json'), roundtrip=False)
        self.assertIn('external_channel_forbidden', [e['code'] for e in rep['errors']])

        # 4. Forbidden inputs: arbitrary URL, credentials, includes, env vars, code, internal fields
        secret_sentinel = 'SUPER_SECRET_TOKEN_XYZ_98765'
        forbidden_docs = [
            ('forbidden_url', {**_minimal_plan(), 'description': 'https://arbitrary.example.org/list.txt'}),
            ('secret_in_file', {**_minimal_plan(), 'description': f'Bearer {secret_sentinel}'}),
            ('forbidden_field', {**_minimal_plan(), 'include': './other.json'}),
            ('forbidden_field', {**_minimal_plan(), '$ref': '#/defs/x'}),
            ('forbidden_content', {**_minimal_plan(), 'name': '${SECRET_TOKEN}'}),
            ('forbidden_content', {**_minimal_plan(), 'name': '<script>alert(1)</script>'}),
            ('forbidden_field', {**_minimal_plan(), 'groups': [{**_minimal_plan()['groups'][0], 'route_policy': {'schema': 1, 'rules': []}}]}),
            ('forbidden_field', {**_minimal_plan(), 'groups': [{**_minimal_plan()['groups'][0], 'selection': ['0123456789abcdef']}]}),
        ]
        for expected_code, doc in forbidden_docs:
            path = self._write_plan(doc, f'sec-{expected_code}.json')
            rep = workspace_plan.check(path, roundtrip=False)
            self.assertFalse(rep['ok'], doc)
            self.assertIn(expected_code, [e['code'] for e in rep['errors']], rep)
            serialized = json.dumps(rep, ensure_ascii=False)
            self.assertNotIn(secret_sentinel, serialized)
            self.assertNotIn('arbitrary.example.org', serialized)

    def test_atomic_staging_cleanup_on_verification_or_publish_failure(self):
        plan_path = self._write_plan(_minimal_plan())
        target = self.root / 'atomic-fail'
        preview = workspace_plan.plan(target, plan_path)

        # Simulate verification failure during stage_and_publish
        with patch.object(
            workspace_plan_store,
            '_verify_all_sections',
            side_effect=workspace_plan_store.WorkspaceStoreError('verification_failed', section='database'),
        ):
            with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as exc:
                workspace_plan.apply(target, plan_path, preview['plan_id'])
            self.assertEqual(exc.exception.code, 'verification_failed')

        self.assertFalse(target.exists())
        self.assertEqual(list(self.root.iterdir()), [])

        # Simulate concurrent creation race right at publish time
        def race_publish(parent_fd, source_name, target_name, parent):
            (parent / target_name).mkdir(mode=0o700)
            (parent / target_name / 'foreign.txt').write_text('foreign', encoding='utf-8')
            raise workspace_plan_store.WorkspaceStoreError('target_conflict')

        with patch.object(workspace_plan_store, '_publish_dir_noreplace', side_effect=race_publish):
            with self.assertRaises(workspace_plan_store.WorkspaceStoreError) as exc2:
                workspace_plan.apply(target, plan_path, preview['plan_id'])
            self.assertEqual(exc2.exception.code, 'target_conflict')

        # Foreign directory preserved; staging dir completely cleaned up
        self.assertEqual([p.name for p in self.root.iterdir()], ['atomic-fail'])
        self.assertEqual((target / 'foreign.txt').read_text(encoding='utf-8'), 'foreign')

    def test_cli_parser_and_main_exit_codes(self):
        parser = workspace_plan._parser()
        parsed = parser.parse_args(['check', '--strict', str(EXAMPLE_PLAN)])
        self.assertEqual(parsed.command, 'check')
        self.assertTrue(parsed.strict)

        # check exit 0
        rc, out, err = self._run_cli(['check', '--strict', str(EXAMPLE_PLAN)])
        self.assertEqual(rc, 0, err)
        self.assertTrue(json.loads(out)['ok'])

        # check --strict exits 1 on warning (empty workspace plan)
        empty_path = self._write_plan({'schema': 1}, 'empty.json')
        rc_plain, out_plain, _ = self._run_cli(['check', str(empty_path)])
        self.assertEqual(rc_plain, 0)
        self.assertTrue(any(w['code'] == 'empty_workspace_plan' for w in json.loads(out_plain)['warnings']))
        rc_strict, _, _ = self._run_cli(['check', '--strict', str(empty_path)])
        self.assertEqual(rc_strict, 1)

        # plan + apply via CLI
        target = self.root / 'cli-ws'
        rc_plan, out_plan, err_plan = self._run_cli(['plan', '--data', str(target), str(EXAMPLE_PLAN)])
        self.assertEqual(rc_plan, 0, err_plan)
        plan_doc = json.loads(out_plan)
        self.assertEqual(plan_doc['status'], 'create')

        rc_apply, out_apply, err_apply = self._run_cli([
            'apply', '--data', str(target), str(EXAMPLE_PLAN),
            '--confirm', plan_doc['plan_id'],
            '--approve-policy', plan_doc['policy_id'],
        ])
        self.assertEqual(rc_apply, 0, err_apply)
        apply_doc = json.loads(out_apply)
        self.assertTrue(apply_doc['applied'])
        self.assertEqual(apply_doc['status'], 'created')

        # CLI error exits 2 with JSON on stderr
        rc_err, _, err_json = self._run_cli([
            'apply', '--data', str(target), str(EXAMPLE_PLAN), '--confirm', 'bad'
        ])
        self.assertEqual(rc_err, 2)
        self.assertEqual(json.loads(err_json)['error'], 'confirmation_required')


if __name__ == '__main__':
    unittest.main()
