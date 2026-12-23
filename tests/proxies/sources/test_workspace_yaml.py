"""Offline CLI tests for block-YAML workspace-plan support (H33)."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
import io
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.gateway import group_ports
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.proxies.checks import profiles
from proxy_workbench.proxies.jobs import schedule as scheduler
from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
from proxy_workbench.workspace import plan_store as workspace_plan_store
from tests.support.offline_guard import offline_network


REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_JSON = REPO_ROOT / 'examples' / 'workspace-plan.json'
EXAMPLE_YAML = REPO_ROOT / 'examples' / 'workspace-plan.yaml'
PRIVATE_DEST_MARKERS = ('admin.demo.invalid', '*.demo.invalid', 'blocked.demo.invalid')

FULL_EXAMPLE_BLOCK_YAML = f"""\
schema: 1
name: Default New Workbench Workspace
description: Declarative initial installation with catalog sources, verified profiles, named pools, disabled schedules, and stopped group ports.
sources:
  catalog_revision: {source_catalog.load_bundled()['revision']}
  set: quick
  catalog_ids:
    - cur-01
  disabled_ids:
    - cur-01
  use_sources: true
profiles:
  - id: basic-service
    gallery_id: service-basic
    is_default: true
  - id: search-service
    gallery_id: service-search
pools:
  - id: eu-basic
    profile: basic-service
    collection_id: public-base
    desired: 5
    minimum: 2
    reserve: 2
    policy:
      countries:
        - DE
        - NL
      quota:
        exit_ip: 1
      quota_unknown:
        exit_ip: reject
      refill_budget: 10
      scan_limit: 200
  - id: qa-demo
    profile: search-service
    collection_id: public-base
    desired: 2
    minimum: 1
    reserve: 1
schedules:
  - id: refill-eu-basic
    name: EU Basic Refill (Disabled)
    enabled: false
    pool_id: eu-basic
    action: refill
    kind: interval
    interval_minutes: 30
    timezone: UTC
    windows:
      - window: "08:00-22:00"
        weekdays:
          - mon
          - tue
          - wed
          - thu
          - fri
        label: workday
    quiet_hours:
      - window: "00:00-06:00"
        label: night
    budgets:
      requests: 500
      bytes: 10485760
      reset: daily
      timezone: UTC
    power:
      on_battery: pause
      metered: cheap_only
    notifications:
      in_app: true
      os_notifications: false
groups:
  - id: "0123456789abcdef"
    name: EU Basic Gateway
    port: 18901
    protocol: all
    country: DE
    max_latency: 800
    tag: eu
    pool_id: eu-basic
    limit_bytes: 1073741824
    period: month
    destinations:
      schema: 1
      rules:
        - match: admin.demo.invalid
          action: block
        - match: "*.demo.invalid"
          action: allow
  - id: fedcba9876543210
    name: QA Demo Gateway
    port: 18902
    pool_id: qa-demo
"""

MINIMAL_BLOCK_YAML = """\
schema: 1
name: Minimal YAML Workspace
sources:
  catalog_ids:
    - cur-02
    - cur-04
  disabled_ids:
    - cur-04
  use_sources: true
profiles:
  - id: basic
    gallery_id: service-basic
    is_default: true
pools:
  - id: eu-pool
    profile: basic
    collection_id: public-base
    desired: 3
    minimum: 1
    reserve: 1
    policy:
      countries:
        - DE
schedules:
  - id: sched-refill
    enabled: false
    pool_id: eu-pool
    action: refill
    kind: interval
    interval_minutes: 60
    timezone: UTC
groups:
  - id: "0123456789abcdef"
    name: EU Port
    port: 18951
    pool_id: eu-pool
    destinations:
      schema: 1
      rules:
        - match: blocked.demo.invalid
          action: block
"""


def _snapshot_db(folder: Path) -> dict[str, object]:
    with closing(db.connect(folder / db.DB_FILENAME, read_only=True)) as conn:
        pstore = profiles.ProfileStore(conn)
        prof_rows = [
            (p.name, p.digest, p.spec.as_dict(), p.is_default, p.revision)
            for p in pstore.list(include_archived=True)
        ]
        pool_store = pools.PoolStore(conn)
        pool_rows = [
            (
                pl.id,
                pl.collection_id,
                pl.profile_revision,
                pl.desired,
                pl.minimum,
                pl.reserve,
                pl.policy.to_dict(),
                pl.state,
                pool_store.members(pl.id),
            )
            for pl in pool_store.list()
        ]
        sched_store = scheduler.SqliteScheduleStore(conn)
        sched_rows = [
            (s.id, s.enabled, s.to_dict(), sched_store.recent_runs(s.id))
            for s in sched_store.load_specs()
        ]
        return {'profiles': prof_rows, 'pools': pool_rows, 'schedules': sched_rows}


class WorkspacePlanYamlCliTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.root, 0o700)
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(self.files, 0o700)

    def _write(self, content: str | bytes, name: str = 'plan.yaml') -> Path:
        path = self.files / name
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8')
        return path

    def _cli(self, *args: object) -> subprocess.CompletedProcess[str]:
        command = ['workspace-plan', *map(str, args)]
        # Keep the shipped example on the real process entry point. The
        # malformed-input matrix uses the same dispatcher without starting
        # another Python interpreter for every invalid field.
        if self._testMethodName != 'test_repo_example_yaml_matches_json':
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    code = __main__.main(command)
                except SystemExit as exc:
                    code = exc.code
            return subprocess.CompletedProcess(command, code, out.getvalue(), err.getvalue())
        return subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', *command],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def _assert_no_leaks(self, text: str, extra: tuple[str, ...] = ()) -> None:
        self.assertNotIn('Traceback', text)
        for marker in (*PRIVATE_DEST_MARKERS, *extra):
            self.assertNotIn(marker, text)

    def _assert_check_refused(self, path: Path, extra_leaks: tuple[str, ...] = ()) -> None:
        proc = self._cli('check', '--yaml', path)
        combined = proc.stdout + proc.stderr
        self._assert_no_leaks(combined, extra_leaks)
        self.assertNotEqual(proc.returncode, 0, combined)
        if proc.stdout.strip():
            rep = json.loads(proc.stdout)
            self.assertFalse(rep['ok'], rep)
            self.assertTrue(rep['errors'], rep)
            self.assertTrue(all(item.get('code') for item in rep['errors']), rep)
        else:
            err = json.loads(proc.stderr)
            self.assertTrue(err.get('error'), err)
            self.assertNotEqual(err.get('error'), 'invalid_arguments', err)

    def test_a_report_with_russian_words_reaches_a_file_on_windows(self):
        done = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'workspace-plan', 'check', EXAMPLE_JSON],
                              cwd=REPO_ROOT, capture_output=True, timeout=60,
                              env=dict(os.environ, PYTHONUTF8='0', PYTHONIOENCODING='cp1252'))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(json.dumps(json.loads(done.stdout.decode('utf-8')), ensure_ascii=False), '[а-я]')

    def _assert_plan_refused(self, path: Path, target: Path, extra_leaks: tuple[str, ...] = ()) -> None:
        proc = self._cli('plan', '--yaml', '--data', target, path)
        combined = proc.stdout + proc.stderr
        self._assert_no_leaks(combined, extra_leaks)
        self.assertNotEqual(proc.returncode, 0, combined)
        payload = json.loads(proc.stderr or proc.stdout)
        self.assertTrue(payload.get('error') or payload.get('status') == 'conflict', payload)
        self.assertNotEqual(payload.get('error'), 'invalid_arguments', payload)
        self.assertFalse(target.exists())

    def _verify_yaml_matches_json_lifecycle(self, yaml_path: Path, tag: str) -> None:
        # 1. check --strict parity
        c_json = self._cli('check', '--strict', EXAMPLE_JSON)
        self.assertEqual(c_json.returncode, 0, c_json.stderr)
        c_yaml = self._cli('check', '--yaml', '--strict', yaml_path)
        self._assert_no_leaks(c_yaml.stdout + c_yaml.stderr)
        self.assertEqual(c_yaml.returncode, 0, c_yaml.stdout + c_yaml.stderr)

        rep_json = json.loads(c_json.stdout)
        rep_yaml = json.loads(c_yaml.stdout)
        self.assertTrue(rep_yaml['ok'])
        self.assertEqual(rep_yaml['errors'], [])
        self.assertEqual(rep_yaml['warnings'], [])
        self.assertEqual(rep_yaml['format'], rep_json['format'])
        self.assertEqual(rep_yaml['normalized_sha256'], rep_json['normalized_sha256'])
        self.assertEqual(rep_yaml['summary'], rep_json['summary'])
        self.assertEqual(rep_yaml['source_sha256'], hashlib.sha256(yaml_path.read_bytes()).hexdigest())

        # 2. plan parity (and no side effects on target)
        dir_json = self.root / f'{tag}-json'
        dir_yaml = self.root / f'{tag}-yaml'
        p_json = self._cli('plan', '--data', dir_json, EXAMPLE_JSON)
        self.assertEqual(p_json.returncode, 0, p_json.stderr)
        p_yaml = self._cli('plan', '--yaml', '--data', dir_yaml, yaml_path)
        self._assert_no_leaks(p_yaml.stdout + p_yaml.stderr)
        self.assertEqual(p_yaml.returncode, 0, p_yaml.stderr)
        self.assertFalse(dir_json.exists())
        self.assertFalse(dir_yaml.exists())

        plan_json = json.loads(p_json.stdout)
        plan_yaml = json.loads(p_yaml.stdout)
        for key in (
            'status',
            'can_apply',
            'will_write',
            'normalized_sha256',
            'catalog_revision',
            'catalog_sha256',
            'service_catalog_sha256',
            'files_to_create',
            'sections',
        ):
            self.assertEqual(plan_yaml[key], plan_json[key], key)
        self.assertIn('policy_id', plan_yaml)
        self.assertNotEqual(plan_yaml['plan_id'], plan_yaml['policy_id'])

        # 3. missing/bad confirmations refuse without creating dir_yaml
        no_pol = self._cli('apply', '--yaml', '--data', dir_yaml, yaml_path, '--confirm', plan_yaml['plan_id'])
        self.assertEqual(no_pol.returncode, 2)
        self.assertEqual(json.loads(no_pol.stderr)['error'], 'policy_confirmation_required')
        self.assertFalse(dir_yaml.exists())

        bad_plan = self._cli(
            'apply', '--yaml', '--data', dir_yaml, yaml_path,
            '--confirm', '0' * 64, '--approve-policy', plan_yaml['policy_id'],
        )
        self.assertEqual(bad_plan.returncode, 2)
        self.assertEqual(json.loads(bad_plan.stderr)['error'], 'stale_plan')
        self.assertFalse(dir_yaml.exists())

        # 4. confirmed apply parity
        a_json = self._cli(
            'apply', '--data', dir_json, EXAMPLE_JSON,
            '--confirm', plan_json['plan_id'], '--approve-policy', plan_json['policy_id'],
        )
        self.assertEqual(a_json.returncode, 0, a_json.stderr)
        a_yaml = self._cli(
            'apply', '--yaml', '--data', dir_yaml, yaml_path,
            '--confirm', plan_yaml['plan_id'], '--approve-policy', plan_yaml['policy_id'],
        )
        self._assert_no_leaks(a_yaml.stdout + a_yaml.stderr)
        self.assertEqual(a_yaml.returncode, 0, a_yaml.stderr)

        app_json = json.loads(a_json.stdout)
        app_yaml = json.loads(a_yaml.stdout)
        for key in ('applied', 'status', 'normalized_sha256', 'canonical_state_sha256', 'state_file', 'sections'):
            self.assertEqual(app_yaml[key], app_json[key], key)
        self.assertEqual(set(app_yaml['files']), set(app_json['files']))
        norm_refs = lambda refs: {
            k: {f: v[f] for f in ('name', 'digest', 'profile_revision')}
            for k, v in refs.items()
        }
        self.assertEqual(norm_refs(app_yaml['profile_refs']), norm_refs(app_json['profile_refs']))

        # 5. materialized artifacts & real readers parity (including groups & receipt)
        self.assertEqual(
            sorted(p.name for p in dir_yaml.iterdir()),
            sorted(p.name for p in dir_json.iterdir()),
        )
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(dir_yaml.stat().st_mode), 0o700)
            for child in dir_yaml.iterdir():
                self.assertEqual(stat.S_IMODE(child.stat().st_mode), 0o600)

        for cfg_name in ('gui-settings.json', group_ports.CONFIG):
            self.assertEqual(
                json.loads((dir_yaml / cfg_name).read_text(encoding='utf-8')),
                json.loads((dir_json / cfg_name).read_text(encoding='utf-8')),
                cfg_name,
            )

        receipt_json = json.loads((dir_json / workspace_plan_store.STATE_FILENAME).read_text(encoding='utf-8'))
        receipt_yaml = json.loads((dir_yaml / workspace_plan_store.STATE_FILENAME).read_text(encoding='utf-8'))
        for key in (
            'schema',
            'normalized_sha256',
            'catalog_revision',
            'catalog_sha256',
            'service_catalog_sha256',
            'canonical_state_sha256',
        ):
            self.assertEqual(receipt_yaml[key], receipt_json[key], key)

        self.assertEqual(
            source_management.read_settings(dir_yaml, persist_migration=False),
            source_management.read_settings(dir_json, persist_migration=False),
        )
        # Verify no-op before opening the database. Even a read-only
        # SQLite client can create -wal and -shm beside a WAL database.
        noop_json = json.loads(self._cli('plan', '--data', dir_json, EXAMPLE_JSON).stdout)
        noop_proc = self._cli('plan', '--yaml', '--data', dir_yaml, yaml_path)
        self._assert_no_leaks(noop_proc.stdout + noop_proc.stderr)
        self.assertEqual(noop_proc.returncode, 0, noop_proc.stderr)
        noop_yaml = json.loads(noop_proc.stdout)
        self.assertEqual(noop_yaml['status'], 'noop')
        for key in ('status', 'can_apply', 'will_write', 'changes', 'sections', 'normalized_sha256'):
            self.assertEqual(noop_yaml[key], noop_json[key], key)

        self.assertEqual(_snapshot_db(dir_yaml), _snapshot_db(dir_json))

        mgr = group_ports.GroupPorts(dir_yaml)
        self.addCleanup(mgr.close)
        gp_status = mgr.status()
        self.assertEqual(len(gp_status['groups']), 2)
        self.assertFalse(any(g['running'] for g in gp_status['groups']))

    def test_without_yaml_flag_keeps_old_json_contract(self):
        yaml_path = self._write(MINIMAL_BLOCK_YAML, 'block.yaml')

        ok_json = self._cli('check', EXAMPLE_JSON)
        self.assertEqual(ok_json.returncode, 0, ok_json.stderr)
        self.assertTrue(json.loads(ok_json.stdout)['ok'])

        bad_check = self._cli('check', yaml_path)
        self.assertEqual(bad_check.returncode, 1)
        rep = json.loads(bad_check.stdout)
        self.assertFalse(rep['ok'])
        self.assertEqual(rep['errors'][0]['code'], 'json_subset_required')

        target = self.root / 'no-yaml-flag'
        bad_plan = self._cli('plan', '--data', target, yaml_path)
        self.assertEqual(bad_plan.returncode, 2)
        self.assertEqual(json.loads(bad_plan.stderr)['error'], 'json_subset_required')
        self.assertFalse(target.exists())

        # --yaml before subcommand must not be accepted
        before_sub = self._cli('--yaml', 'check', yaml_path)
        self.assertEqual(before_sub.returncode, 2)
        self.assertEqual(json.loads(before_sub.stderr)['error'], 'invalid_arguments')

    def test_block_yaml_full_example_matches_json(self):
        yaml_path = self._write(FULL_EXAMPLE_BLOCK_YAML, 'workspace-plan.yaml')
        self._verify_yaml_matches_json_lifecycle(yaml_path, 'inline')
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['inline-json', 'inline-yaml'])

    def test_repo_example_yaml_matches_json(self):
        self.assertTrue(EXAMPLE_YAML.is_file(), f'missing {EXAMPLE_YAML}')
        self._verify_yaml_matches_json_lifecycle(EXAMPLE_YAML, 'repo')

    def test_yaml_rejects_duplicate_keys_tags_aliases_and_merge_keys(self):
        cases = {
            'dup_top': MINIMAL_BLOCK_YAML + 'name: Duplicate Name\n',
            'dup_nested': MINIMAL_BLOCK_YAML.replace('use_sources: true', 'use_sources: true\n  use_sources: false'),
            'tag_exec': MINIMAL_BLOCK_YAML.replace(
                'name: Minimal YAML Workspace',
                'name: !!python/object/apply:os.system ["echo pwn_marker"]',
            ),
            'tag_str': MINIMAL_BLOCK_YAML.replace('name: Minimal YAML Workspace', 'name: !!str Minimal'),
            'tag_custom': MINIMAL_BLOCK_YAML.replace('name: Minimal YAML Workspace', 'name: !custom Minimal'),
            'alias_anchor': (
                'schema: 1\n'
                'profiles:\n'
                '  - &prof\n'
                '    id: basic\n'
                '    gallery_id: service-basic\n'
                '    is_default: true\n'
                '  - *prof\n'
            ),
            'merge_key': (
                'schema: 1\n'
                'profiles:\n'
                '  - id: basic\n'
                '    gallery_id: service-basic\n'
                '    is_default: true\n'
                'pools:\n'
                '  - id: eu-pool\n'
                '    profile: basic\n'
                '    <<:\n'
                '      desired: 3\n'
            ),
        }
        never = self.root / 'never-created'
        for case_name, text in cases.items():
            with self.subTest(case=case_name):
                path = self._write(text, f'{case_name}.yaml')
                self._assert_check_refused(path, extra_leaks=('pwn_marker',))
                self._assert_plan_refused(path, never, extra_leaks=('pwn_marker',))

    def test_yaml_rejects_references_substitutions_secrets_and_malicious_inputs(self):
        secret = 'SUPER_SECRET_YAML_TOKEN_98765'
        bad_docs: dict[str, str | bytes] = {
            'include_key': MINIMAL_BLOCK_YAML + 'include: ./other.yaml\n',
            'dollar_ref': MINIMAL_BLOCK_YAML + '$ref: "#/defs/x"\n',
            'https_url': MINIMAL_BLOCK_YAML + 'description: "https://evil.demo.invalid/plan.yaml"\n',
            'file_url': MINIMAL_BLOCK_YAML + 'description: "file:///etc/passwd"\n',
            'env_subst': MINIMAL_BLOCK_YAML.replace('Minimal YAML Workspace', '"${SECRET_ENV_VAR}"'),
            'cmd_subst': MINIMAL_BLOCK_YAML.replace('Minimal YAML Workspace', '"$(whoami_probe)"'),
            'backtick_subst': MINIMAL_BLOCK_YAML.replace('Minimal YAML Workspace', '"`whoami_probe`"'),
            'env_key': MINIMAL_BLOCK_YAML + 'env:\n  LEAK: value\n',
            'secret_key': MINIMAL_BLOCK_YAML + f'token: {secret}\n',
            'bearer_secret': MINIMAL_BLOCK_YAML + f'description: "Bearer {secret}"\n',
            'private_key': MINIMAL_BLOCK_YAML + 'description: "-----BEGIN PRIVATE KEY-----"\n',
            'script_tag': MINIMAL_BLOCK_YAML.replace('Minimal YAML Workspace', '"<script>alert(1)</script>"'),
            'eval_call': MINIMAL_BLOCK_YAML.replace('Minimal YAML Workspace', '"eval(1)"'),
            'bidi_char': MINIMAL_BLOCK_YAML.replace('Minimal YAML Workspace', '"bad\u202ename"'),
            'bom_prefix': '\ufeff' + MINIMAL_BLOCK_YAML,
            'bad_utf8': b'\xff\xfe\x00\x00schema: 1\n',
            'active_sched': MINIMAL_BLOCK_YAML.replace('enabled: false', 'enabled: true'),
            'deep_nesting': 'schema: 1\n' + ''.join('  ' * i + f'k{i}:\n' for i in range(20)) + '  ' * 20 + 'v: 1\n',
        }
        never = self.root / 'never-created-sec'
        leaks = (secret, 'evil.demo.invalid', '/etc/passwd', 'whoami_probe', 'SECRET_ENV_VAR')
        for case_name, payload in bad_docs.items():
            with self.subTest(case=case_name):
                path = self._write(payload, f'{case_name}.yaml')
                self._assert_check_refused(path, extra_leaks=leaks)
                self._assert_plan_refused(path, never, extra_leaks=leaks)

        # Symlinked input file and script suffix refused
        real_yaml = self._write(MINIMAL_BLOCK_YAML, 'real.yaml')
        sym_yaml = self.files / 'sym.yaml'
        sym_yaml.symlink_to(real_yaml)
        self._assert_check_refused(sym_yaml)
        self._assert_plan_refused(sym_yaml, never)

        script_name = self._write(MINIMAL_BLOCK_YAML, 'payload.py')
        self._assert_check_refused(script_name)

    def test_yaml_prevents_writes_outside_target_and_discloses_no_private_data(self):
        yaml_path = self._write(MINIMAL_BLOCK_YAML, 'bounded.yaml')
        files_before = sorted(p.name for p in self.files.iterdir())

        # 1. Path traversal in --data refused without writing anywhere outside
        traversal = self.root / 'sub' / '..' / '..' / 'escaped-yaml-ws'
        proc_trav = self._cli('plan', '--yaml', '--data', traversal, yaml_path)
        self._assert_no_leaks(proc_trav.stdout + proc_trav.stderr)
        self.assertEqual(proc_trav.returncode, 2)
        self.assertEqual(json.loads(proc_trav.stderr)['error'], 'invalid_data_path')
        self.assertFalse(traversal.resolve().exists())

        # 2. Symlinked parent in --data refused
        real_parent = self.root / 'real-parent'
        real_parent.mkdir(mode=0o700)
        sym_parent = self.root / 'sym-parent'
        sym_parent.symlink_to(real_parent)
        proc_sym = self._cli('plan', '--yaml', '--data', sym_parent / 'ws', yaml_path)
        self._assert_no_leaks(proc_sym.stdout + proc_sym.stderr)
        self.assertEqual(proc_sym.returncode, 2)
        self.assertEqual(json.loads(proc_sym.stderr)['error'], 'invalid_data_path')
        self.assertEqual(list(real_parent.iterdir()), [])

        # 3. Unmanaged existing directory reports conflict and apply leaves it untouched
        unmanaged = self.root / 'unmanaged'
        unmanaged.mkdir(mode=0o700)
        marker = unmanaged / 'keep.txt'
        marker.write_text('keep', encoding='utf-8')
        proc_conflict = self._cli('plan', '--yaml', '--data', unmanaged, yaml_path)
        self._assert_no_leaks(proc_conflict.stdout + proc_conflict.stderr)
        self.assertEqual(proc_conflict.returncode, 2)
        self.assertEqual(json.loads(proc_conflict.stdout)['status'], 'conflict')
        self.assertEqual(marker.read_text(encoding='utf-8'), 'keep')

        # 4. Successful isolated apply creates only target dir and leaves sibling/input dirs untouched
        target = self.root / 'isolated-ws'
        p_res = self._cli('plan', '--yaml', '--data', target, yaml_path)
        self._assert_no_leaks(p_res.stdout + p_res.stderr)
        self.assertEqual(p_res.returncode, 0, p_res.stderr)
        plan_doc = json.loads(p_res.stdout)

        a_res = self._cli(
            'apply', '--yaml', '--data', target, yaml_path,
            '--confirm', plan_doc['plan_id'], '--approve-policy', plan_doc['policy_id'],
        )
        self._assert_no_leaks(a_res.stdout + a_res.stderr)
        self.assertEqual(a_res.returncode, 0, a_res.stderr)
        self.assertEqual(
            sorted(p.name for p in self.root.iterdir()),
            sorted(['isolated-ws', 'real-parent', 'sym-parent', 'unmanaged']),
        )
        self.assertEqual(sorted(p.name for p in self.files.iterdir()), files_before)


if __name__ == '__main__':
    unittest.main()
