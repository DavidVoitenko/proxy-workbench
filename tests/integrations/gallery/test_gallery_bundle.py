"""Local profile gallery bundles (H35 / 10.4): strict JSON, plan, atomic import, rollback.

Offline and synthetic only: fresh databases in temporary folders on the internal
disk, copies of shipped ``examples/gallery/*.json`` entries (catalog presets and
``.invalid`` hosts only), and ``tests.support.offline_guard.offline_network`` around every test.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from proxy_workbench.base.storage import db  # noqa: E402
from proxy_workbench.integrations.gallery import bundle, profiles as gallery  # noqa: E402
from proxy_workbench.proxies.checks import profiles  # noqa: E402
from tests.support.offline_guard import offline_network  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / 'examples' / 'gallery'


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = bundle.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def example_dict(name):
    return json.loads((EXAMPLES / f'{name}.json').read_text(encoding='utf-8'))


def resign(entry):
    spec = profiles.ProfileSpec.from_dict(entry['profile']['config'])
    entry['profile']['config'] = spec.as_dict()
    entry['profile']['digest'] = spec.digest
    return entry


class BundleCase(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pw-gallery-bundle-')))
        self.folder = self.tmp / 'data'
        self.folder.mkdir()
        profiles.open_store(self.folder).close()
        self.database = self.folder / db.DB_FILENAME

    def entry_file(self, name='service-basic', *, filename=None):
        path = self.tmp / (filename or f'{name}.json')
        path.write_bytes((EXAMPLES / f'{name}.json').read_bytes())
        return path

    def array_file(self, names=('service-basic', 'demo-status-page'), *, filename='bundle.json'):
        payload = [example_dict(name) for name in names]
        path = self.tmp / filename
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        return path

    def write_json(self, filename, payload):
        path = self.tmp / filename
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        path.write_text(text, encoding='utf-8')
        return path

    @contextlib.contextmanager
    def reader(self):
        conn = db.connect(self.database, read_only=True)
        try:
            yield profiles.ProfileStore(conn)
        finally:
            conn.close()

    def writer(self):
        store = profiles.ProfileStore(db.connect(self.database))
        self.addCleanup(store.conn.close)
        return store

    def row_count(self):
        conn = db.connect(self.database, read_only=True)
        try:
            return conn.execute('SELECT count(*) FROM profiles').fetchone()[0]
        finally:
            conn.close()

    def snapshot(self):
        wal = self.database.with_name(self.database.name + '-wal')
        return self.database.read_bytes(), wal.read_bytes() if wal.exists() else b''


class ValidationAndSecurityTests(BundleCase):
    def test_embedded_credentials_are_never_printed_or_persisted(self):
        source = bundle.read_bundle([self.entry_file()])
        confirm = bundle.plan_bundle(source, db_path=self.folder)['confirm_sha256']
        samples = ('Bearer markerXYZ', 'Bearer <фиктивная-строка>', 'bAsIc dXNlcjpmaWN0aW9u', 'Basic YTpi',
                   'Bearer%20markerXYZ', 'pwk_' + 'X' * 12 + '_' + 'y' * 43, 'pwg_' + 'z' * 43)
        for sample in samples:
            with self.subTest(kind=sample[:3]):
                entry = example_dict('service-basic')
                entry['profile']['name'] = 'Мой профиль — ' + sample
                path = self.write_json('credential.json', entry)
                for action, args, expected in [('check', ['--json'], 1),
                                              ('plan', ['--db', str(self.folder)], 2),
                                              ('install', ['--db', str(self.folder), '--json',
                                                           '--confirm-sha256', confirm], 2)]:
                    code, out, err = run_cli(action, str(path), *args)
                    self.assertEqual(code, expected)
                    self.assertIn(bundle.E_GALLERY_FORBIDDEN, out + err)
                    self.assertNotIn(sample.split()[-1], out + err)
                    self.assertNotIn('markerXYZ', out + err)
        self.assertEqual(self.row_count(), 0)

    def test_strict_json_refusals_do_not_echo_keys_or_crash(self):
        entry = example_dict('service-basic')
        entry['profile']['name'] = 'example\ud800'
        for raw in (json.dumps(entry), '{"v":1e999}',
                    '{"Bearer markerXYZ":1,"Bearer markerXYZ":2}',
                    '{"v":' + '[' * 50 + '1' + ']' * 50 + '}'):
            code, out, err = run_cli('check', str(self.write_json('malformed.json', raw)), '--json')
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['error']['code'], bundle.E_GALLERY_JSON)
            self.assertNotIn('markerXYZ', out + err)
        path = self.write_json('key.json', {'Bearer markerXYZ': 'demo'})
        code, out, err = run_cli('check', str(path), '--json')
        self.assertEqual(code, 1)
        self.assertIn(bundle.E_GALLERY_FORBIDDEN, out)
        self.assertNotIn('markerXYZ', out + err)

    def test_check_accepts_multiple_files_and_json_array_bundles(self):
        f1 = self.entry_file('service-basic')
        f2 = self.entry_file('demo-public-api')
        arr = self.array_file(('service-search', 'demo-status-page'))
        code, out, err = run_cli('check', str(f1), str(f2), '--bundle', str(arr), '--json')
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertTrue(report['passed'])
        self.assertEqual(report['count'], 4)
        self.assertEqual([item['id'] for item in report['items']],
                         ['service-basic', 'demo-public-api', 'service-search', 'demo-status-page'])

    def test_rejects_empty_inputs_and_invalid_bundle_shapes(self):
        code, _, err = run_cli('check')
        self.assertEqual(code, 1)
        self.assertIn(bundle.E_GALLERY_SCHEMA, err)

        empty_arr = self.write_json('empty.json', [])
        code, out, _ = run_cli('check', '--bundle', str(empty_arr), '--json')
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['error']['code'], bundle.E_GALLERY_SCHEMA)

        single = self.entry_file('service-basic')
        code, _, err = run_cli('check', '--bundle', str(single))
        self.assertEqual(code, 1)
        self.assertIn(bundle.E_GALLERY_SCHEMA, err)

        path_inside = self.write_json('paths.json', ['examples/gallery/service-basic.json'])
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle(bundle_files=[path_inside])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN)

    def test_rejects_archives_scripts_symlinks_dirs_and_remote_paths(self):
        zip_path = self.tmp / 'profiles.zip'
        zip_path.write_bytes(b'PK\x03\x04dummy')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([zip_path])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN)

        disguised_zip = self.tmp / 'disguised.json'
        disguised_zip.write_bytes(b'PK\x03\x04' + b'\x00' * 32)
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([disguised_zip])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN)

        script_path = self.tmp / 'install.py'
        script_path.write_text('print(1)\n', encoding='utf-8')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([script_path])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN)

        shebang_json = self.tmp / 'shebang.json'
        shebang_json.write_text('#!/bin/sh\necho hi\n', encoding='utf-8')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([shebang_json])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN)

        real = self.entry_file('service-basic')
        link = self.tmp / 'link.json'
        os.symlink(real, link)
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([link])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_IO)

        subdir = self.tmp / 'folder'
        subdir.mkdir()
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([subdir])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_IO)

        for remote in ('https://example.invalid/bundle.json', '//server/share/bundle.json'):
            with self.assertRaises(bundle.BundleError) as caught:
                bundle.read_bundle([remote])
            self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN)

    def test_rejects_bom_duplicate_keys_nan_and_size_or_count_limits(self):
        raw_entry = (EXAMPLES / 'service-basic.json').read_text(encoding='utf-8')
        bom_path = self.tmp / 'bom.json'
        bom_path.write_bytes('\ufeff'.encode('utf-8') + raw_entry.encode('utf-8'))
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([bom_path])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_JSON)

        dup_key = self.write_json('dupkey.json', '{"a": 1, "a": 2}')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([dup_key])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_JSON)

        nan_json = self.write_json('nan.json', '{"x": NaN}')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([nan_json])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_JSON)

        big_entry = self.tmp / 'big.json'
        big_entry.write_bytes(b'{"a":"' + b'x' * bundle.MAX_ENTRY_BYTES + b'"}')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([big_entry])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_IO)

        too_many = [example_dict('service-basic')] * (bundle.MAX_BUNDLE_ENTRIES + 1)
        too_many_path = self.write_json('many.json', too_many)
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle(bundle_files=[too_many_path])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_IO)

    def test_rejects_forbidden_payloads(self):
        base = example_dict('service-basic')
        cases = [
            ('external_link', lambda d: d.__setitem__('summary', 'see https://example.com/list')),
            ('url_field', lambda d: d.__setitem__('url', 'https://example.com')),
            ('path_field', lambda d: d.__setitem__('path', '/etc/passwd')),
            ('exec_script_tag', lambda d: d.__setitem__('title', '<script>alert(1)</script>')),
            ('exec_eval', lambda d: d.__setitem__('summary', 'eval(payload)')),
            ('private_key_pem', lambda d: d.__setitem__('summary', '-----BEGIN PRIVATE KEY-----')),
            ('private_key_ssh', lambda d: d.__setitem__('summary', 'ssh-ed25519 AAAA')),
            ('password_key', lambda d: d['profile'].__setitem__('password', 'hunter2')),
            ('token_text', lambda d: d.__setitem__('summary', 'bearer token inside')),
            ('account_login', lambda d: d.__setitem__('summary', 'вход в аккаунт')),
            ('captcha_word', lambda d: d.__setitem__('summary', 'проверка cf-turnstile')),
        ]
        for label, mutator in cases:
            with self.subTest(case=label):
                bad = copy.deepcopy(base)
                mutator(bad)
                path = self.write_json(f'bad-{label}.json', [bad])
                with self.assertRaises(gallery.GalleryError) as caught:
                    bundle.read_bundle(bundle_files=[path])
                self.assertEqual(caught.exception.code, bundle.E_GALLERY_FORBIDDEN, str(caught.exception))


class DuplicateAndShadowingTests(BundleCase):
    def test_rejects_same_file_twice_and_duplicate_id_name_digest_or_demo_probe(self):
        f1 = self.entry_file('service-basic')
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle([f1, f1])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_SHADOW)

        e1 = example_dict('service-basic')
        e2 = example_dict('service-search')
        dup_id = copy.deepcopy(e2)
        dup_id['id'] = e1['id']
        p_id = self.write_json('dup-id.json', [e1, dup_id])
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle(bundle_files=[p_id])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_SHADOW)

        lookalike = copy.deepcopy(e2)
        lookalike['profile']['name'] = e1['profile']['name'].upper()
        p_name = self.write_json('dup-name.json', [e1, lookalike])
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle(bundle_files=[p_name])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_SHADOW)

        dup_digest = copy.deepcopy(e1)
        dup_digest['id'] = 'service-basic-copy'
        dup_digest['profile']['name'] = 'Другое имя профиля'
        p_digest = self.write_json('dup-digest.json', [e1, dup_digest])
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle(bundle_files=[p_digest])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_SHADOW)

        d1 = example_dict('demo-status-page')
        d2 = example_dict('demo-public-api')
        shared_target = d1['profile']['config']['targets'][0]['id']
        d2['profile']['config']['targets'] = [copy.deepcopy(d1['profile']['config']['targets'][0])]
        d2['profile']['config']['optional_rule'] = {'mode': 'none', 'k': None}
        d2 = resign(d2)
        d2['probes'] = {shared_target: {
            'url': 'https://other.invalid/status',
            'method': 'HEAD',
            'statuses': [200],
            'headers': {},
        }}
        p_probe = self.write_json('dup-probe.json', [d1, d2])
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.read_bundle(bundle_files=[p_probe])
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_SHADOW)


class PlanAndStorageTests(BundleCase):
    def test_confirmation_is_bound_to_the_actual_database(self):
        other = self.tmp / 'second'
        profiles.open_store(other).close()
        entry = self.entry_file()
        command = ('plan', str(entry), '--db')
        plans = []
        for folder in (self.folder, other):
            code, out, err = run_cli(*command, str(folder), '--json')
            self.assertEqual(code, 0, err)
            plans.append(json.loads(out))
        self.assertEqual(plans[0]['local_revision'], plans[1]['local_revision'])
        confirm = plans[0]['confirm_sha256']
        self.assertNotEqual(confirm, plans[1]['confirm_sha256'])
        code, _, err = run_cli('install', str(entry), '--db', str(other), '--confirm-sha256', confirm)
        self.assertEqual(code, 2)
        self.assertIn(bundle.E_GALLERY_CONFIRM, err)
        with contextlib.closing(db.connect(other, read_only=True)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM profiles').fetchone()[0], 0)
        self.assertEqual(self.row_count(), 0)

    def test_target_is_rechecked_in_write_transaction(self):
        entry = self.entry_file()
        other = self.tmp / 'second'
        profiles.open_store(other).close()
        confirm = bundle.plan_bundle(bundle.read_bundle([entry]), db_path=self.folder)['confirm_sha256']
        connect = db.connect
        redirected = []

        def redirect_writer(path, *, read_only=False):
            if not read_only and Path(path).resolve() == self.database.resolve():
                redirected.append(True)
                path = other
            return connect(path, read_only=read_only)

        with mock.patch.object(db, 'connect', redirect_writer):
            code, _, err = run_cli('install', str(entry), '--db', str(self.folder),
                                   '--confirm-sha256', confirm)
        self.assertEqual(redirected, [True])
        self.assertEqual(code, 2)
        self.assertIn(bundle.E_GALLERY_CONFIRM, err)
        with contextlib.closing(db.connect(other, read_only=True)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM profiles').fetchone()[0], 0)
        self.assertEqual(self.row_count(), 0)

    def test_relative_directory_and_absolute_database_match_without_printing_db_path(self):
        entry = self.entry_file()
        with contextlib.chdir(self.tmp):
            code, out, err = run_cli('plan', entry.name, '--db', './data', '--json')
            self.assertEqual(code, 0, err)
            confirm = json.loads(out)['confirm_sha256']
            self.assertNotIn('./data', out)
            self.assertNotIn(str(self.folder), out)
        code, out, err = run_cli('plan', str(entry), '--db', str(self.database))
        self.assertEqual(code, 0, err)
        self.assertIn(confirm, out)
        self.assertNotIn(str(self.folder), out)
        code, out, err = run_cli('install', str(entry), '--db', str(self.database),
                                 '--confirm-sha256', confirm, '--json')
        self.assertEqual(code, 0, err)
        self.assertNotIn(str(self.folder), out)
        self.assertEqual(self.row_count(), 1)

    def test_created_at_alone_invalidates_confirmation(self):
        store = self.writer()
        store.create('Профиль', profiles.ProfileSpec.create(targets=[{'id': 'own-a'}]))
        entry = self.entry_file()
        confirm = bundle.plan_bundle(bundle.read_bundle([entry]), db_path=self.folder)['confirm_sha256']
        store.conn.execute('UPDATE profiles SET created_at=created_at+1')
        before = self.snapshot()
        code, _, err = run_cli('install', str(entry), '--db', str(self.folder), '--confirm-sha256', confirm)
        self.assertEqual(code, 2)
        self.assertIn(bundle.E_GALLERY_CONFIRM, err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 1)

    def test_plan_and_install_without_confirm_leave_db_untouched(self):
        arr = self.array_file(('service-basic', 'demo-status-page'))
        before = self.snapshot()

        code1, out1, err1 = run_cli('plan', '--bundle', str(arr), '--db', str(self.folder), '--json')
        self.assertEqual(code1, 0, err1)
        plan = json.loads(out1)
        self.assertFalse(plan['applied'])
        self.assertTrue(plan['can_apply'])
        self.assertEqual(plan['status'], 'ready')
        self.assertEqual(plan['local_revision'], bundle.EMPTY_STORE_REVISION)
        self.assertEqual([item['entry']['id'] for item in plan['items']],
                         ['service-basic', 'demo-status-page'])
        self.assertRegex(plan['confirm_sha256'], r'^[0-9a-f]{64}$')
        self.assertEqual(self.snapshot(), before)

        code2, out2, err2 = run_cli('install', '--bundle', str(arr), '--db', str(self.folder))
        self.assertEqual(code2, 0, err2)
        self.assertIn('план установки пакета', out2)
        self.assertIn(f"--confirm-sha256 {plan['confirm_sha256']}", out2)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 0)

    def test_temp_storage_plan_and_confirmed_install_clean_up(self):
        f1 = self.entry_file('service-basic')
        f2 = self.entry_file('service-search')
        before = self.snapshot()

        code1, out1, err1 = run_cli('plan', str(f1), str(f2), '--temp', '--json')
        self.assertEqual(code1, 0, err1)
        plan = json.loads(out1)
        self.assertTrue(plan['storage']['ephemeral'])
        self.assertEqual(plan['storage']['mode'], 'temp')
        self.assertEqual(plan['local_revision'], bundle.EMPTY_STORE_REVISION)

        code2, out2, err2 = run_cli('install', str(f1), str(f2), '--temp',
                                    '--confirm-sha256', plan['confirm_sha256'], '--json')
        self.assertEqual(code2, 0, err2)
        result = json.loads(out2)
        self.assertTrue(result['applied'])
        self.assertEqual(result['created'], 2)
        self.assertEqual(result['reused'], 0)
        self.assertTrue(result['storage']['ephemeral'])
        self.assertTrue(result['storage']['cleaned_up'])
        self.assertNotEqual(result['local_revision_after'], result['local_revision_before'])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 0)

        # Confirmation from --temp must not work for --db.
        code3, _, err3 = run_cli('install', str(f1), str(f2), '--db', str(self.folder),
                                 '--confirm-sha256', plan['confirm_sha256'])
        self.assertEqual(code3, 2)
        self.assertIn(bundle.E_GALLERY_CONFIRM, err3)
        self.assertEqual(self.snapshot(), before)

    def test_missing_and_foreign_db_refused_untouched(self):
        arr = self.array_file(('service-basic',))
        for target in (self.database, self.folder):
            link = self.tmp / ('link-' + target.name)
            link.symlink_to(target, target_is_directory=target.is_dir())
            code, _, err = run_cli('plan', '--bundle', str(arr), '--db', str(link))
            self.assertEqual(code, 2)
            self.assertIn(bundle.E_GALLERY_IO, err)
        empty = self.tmp / 'empty-dir'
        empty.mkdir()
        code, _, err = run_cli('plan', '--bundle', str(arr), '--db', str(empty))
        self.assertEqual(code, 2)
        self.assertIn(bundle.E_GALLERY_IO, err)
        self.assertEqual(list(empty.iterdir()), [])

        foreign = self.tmp / 'foreign.sqlite3'
        conn = sqlite3.connect(foreign)
        conn.execute('CREATE TABLE notes(x)')
        conn.commit()
        conn.close()
        before = foreign.read_bytes()
        code, _, err = run_cli('plan', '--bundle', str(arr), '--db', str(foreign))
        self.assertEqual(code, 2)
        self.assertIn(profiles.E_DATA_DB_FOREIGN, err)
        self.assertEqual(foreign.read_bytes(), before)

        with self.assertRaises(SystemExit) as caught:
            run_cli('plan', '--bundle', str(arr), '--db', str(self.folder), '--temp')
        self.assertEqual(caught.exception.code, 2)


class MutationRevisionAndReimportTests(BundleCase):
    def test_modified_document_after_plan_is_refused(self):
        f1 = self.entry_file('service-basic')
        f2 = self.entry_file('service-search')
        code, out, err = run_cli('plan', str(f1), str(f2), '--db', str(self.folder), '--json')
        self.assertEqual(code, 0, err)
        confirm = json.loads(out)['confirm_sha256']

        edited = json.loads(f2.read_text(encoding='utf-8'))
        edited['title'] = edited['title'] + ' (правка)'
        f2.write_text(json.dumps(edited, ensure_ascii=False), encoding='utf-8')

        before = self.snapshot()
        code2, _, err2 = run_cli('install', str(f1), str(f2), '--db', str(self.folder),
                                 '--confirm-sha256', confirm)
        self.assertEqual(code2, 2)
        self.assertIn(bundle.E_GALLERY_CONFIRM, err2)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 0)

    def test_local_revision_change_in_db_invalidates_confirmation(self):
        arr = self.array_file(('service-basic', 'demo-status-page'))
        code, out, err = run_cli('plan', '--bundle', str(arr), '--db', str(self.folder), '--json')
        self.assertEqual(code, 0, err)
        confirm = json.loads(out)['confirm_sha256']

        # Someone adds an unrelated profile to the database after preview.
        self.writer().create('Сторонний профиль', profiles.ProfileSpec.create(targets=[{'id': 'own-a'}]))
        before = self.snapshot()

        code2, _, err2 = run_cli('install', '--bundle', str(arr), '--db', str(self.folder),
                                 '--confirm-sha256', confirm)
        self.assertEqual(code2, 2)
        self.assertIn(bundle.E_GALLERY_CONFIRM, err2)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 1)

    def test_reimport_fail_and_reuse_and_partial_expansion(self):
        f1 = self.entry_file('service-basic')
        f2 = self.entry_file('demo-status-page')
        source12 = bundle.read_bundle([f1, f2])
        plan1 = bundle.plan_bundle(source12, db_path=self.folder)
        res1 = bundle.apply_bundle(source12, confirm_sha256=plan1['confirm_sha256'], db_path=self.folder)
        self.assertEqual(res1['created'], 2)
        self.assertEqual(self.row_count(), 2)

        # Replay of old confirm hash fails because local revision changed.
        with self.assertRaises(bundle.BundleError) as caught:
            bundle.apply_bundle(source12, confirm_sha256=plan1['confirm_sha256'], db_path=self.folder)
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_CONFIRM)

        # Without --reuse, re-import is refused in plan and apply.
        refused_plan = bundle.plan_bundle(source12, db_path=self.folder, on_conflict='fail')
        self.assertFalse(refused_plan['can_apply'])
        self.assertEqual(refused_plan['status'], 'refused')
        self.assertIsNone(refused_plan['confirm_sha256'])
        self.assertEqual([item['action'] for item in refused_plan['items']], ['refused', 'refused'])

        # With --reuse, identical profiles are reused without adding rows.
        reuse_plan = bundle.plan_bundle(source12, db_path=self.folder, on_conflict='reuse')
        self.assertTrue(reuse_plan['can_apply'])
        self.assertEqual([item['action'] for item in reuse_plan['items']], ['reuse', 'reuse'])
        reuse_res = bundle.apply_bundle(source12, confirm_sha256=reuse_plan['confirm_sha256'],
                                        db_path=self.folder, on_conflict='reuse')
        self.assertFalse(reuse_res['applied'])
        self.assertEqual(reuse_res['created'], 0)
        self.assertEqual(reuse_res['reused'], 2)
        self.assertEqual(self.row_count(), 2)

        # Expanded bundle (2 existing + 1 new) with --reuse creates only the new one.
        f3 = self.entry_file('service-search')
        source123 = bundle.read_bundle([f1, f2, f3])
        exp_plan = bundle.plan_bundle(source123, db_path=self.folder, on_conflict='reuse')
        self.assertEqual([item['action'] for item in exp_plan['items']], ['reuse', 'reuse', 'create'])
        exp_res = bundle.apply_bundle(source123, confirm_sha256=exp_plan['confirm_sha256'],
                                      db_path=self.folder, on_conflict='reuse')
        self.assertTrue(exp_res['applied'])
        self.assertEqual(exp_res['created'], 1)
        self.assertEqual(exp_res['reused'], 2)
        self.assertEqual(self.row_count(), 3)

        # Verify all three profiles are readable through standard ProfileStore.
        with self.reader() as store:
            names = {rec.name for rec in store.list()}
            self.assertEqual(names, {item.entry.name for item in source123.items})


class AtomicityRollbackAndConcurrencyTests(BundleCase):
    def test_conflict_on_second_entry_refuses_first_entry_too(self):
        arr = self.array_file(('service-basic', 'service-search'))
        second = example_dict('service-search')
        self.writer().create(second['profile']['name'],
                             profiles.ProfileSpec.create(targets=[{'id': 'own-existing'}]))
        before = self.snapshot()

        code, out, _ = run_cli('plan', '--bundle', str(arr), '--db', str(self.folder), '--json')
        self.assertEqual(code, 2)
        plan = json.loads(out)
        self.assertFalse(plan['can_apply'])
        self.assertIsNone(plan['confirm_sha256'])
        self.assertEqual([item['action'] for item in plan['items']], ['create', 'refused'])
        self.assertEqual(plan['items'][1]['error']['code'], bundle.E_GALLERY_SHADOW)

        # Even with --reuse, different content on 2nd entry blocks the entire bundle.
        code2, out2, _ = run_cli('plan', '--bundle', str(arr), '--db', str(self.folder), '--reuse', '--json')
        self.assertEqual(code2, 2)
        self.assertFalse(json.loads(out2)['can_apply'])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 1)

    def test_error_after_first_insert_rolls_back_entire_bundle(self):
        source = bundle.read_bundle([self.entry_file('service-basic'), self.entry_file('service-search')])
        plan = bundle.plan_bundle(source, db_path=self.folder)
        real_install = gallery.install
        calls = 0

        def fail_on_second(store, entry, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError('сбой на второй записи')
            return real_install(store, entry, **kwargs)

        with mock.patch.object(gallery, 'install', fail_on_second):
            with self.assertRaises(RuntimeError):
                bundle.apply_bundle(source, confirm_sha256=plan['confirm_sha256'], db_path=self.folder)

        # First insert must have rolled back cleanly.
        self.assertEqual(self.row_count(), 0)
        # Same bundle still installs cleanly afterward.
        res = bundle.apply_bundle(source, confirm_sha256=plan['confirm_sha256'], db_path=self.folder)
        self.assertEqual(res['created'], 2)
        self.assertEqual(self.row_count(), 2)

    def test_read_back_mismatch_on_second_entry_rolls_back_all(self):
        source = bundle.read_bundle([self.entry_file('service-basic'), self.entry_file('service-search')])
        plan = bundle.plan_bundle(source, db_path=self.folder)
        real_get = profiles.ProfileStore.get
        calls = 0

        def corrupt_second(store, profile_id, revision=None):
            nonlocal calls
            calls += 1
            rec = real_get(store, profile_id, revision)
            if calls == 2:
                return profiles.ProfileRecord(rec.ref, rec.name, rec.parent_id, '0' * 64,
                                              rec.created_at, rec.archived_at, rec.is_default, rec.spec)
            return rec

        with mock.patch.object(bundle._HeldStore, 'get', corrupt_second):
            with self.assertRaises(bundle.BundleError) as caught:
                bundle.apply_bundle(source, confirm_sha256=plan['confirm_sha256'], db_path=self.folder)
        self.assertEqual(caught.exception.code, bundle.E_GALLERY_ROUNDTRIP)
        self.assertEqual(self.row_count(), 0)

    def test_busy_database_fails_cleanly_without_partial_writes(self):
        arr = self.array_file(('service-basic', 'service-search'))
        source = bundle.read_bundle(bundle_files=[arr])
        plan = bundle.plan_bundle(source, db_path=self.folder)

        holder = db.connect(self.database)
        self.addCleanup(holder.close)
        holder.execute('BEGIN IMMEDIATE')
        try:
            with mock.patch.object(bundle, 'INSTALL_BUSY_TIMEOUT_MS', 50):
                code, _, err = run_cli('install', '--bundle', str(arr), '--db', str(self.folder),
                                       '--confirm-sha256', plan['confirm_sha256'])
        finally:
            holder.execute('ROLLBACK')
        self.assertEqual(code, 2)
        self.assertIn(bundle.E_GALLERY_IO, err)
        self.assertEqual(self.row_count(), 0)

    def test_held_store_refuses_write_outside_transaction(self):
        conn = db.connect(self.database)
        self.addCleanup(conn.close)
        store = bundle._HeldStore(conn)
        with self.assertRaises(bundle.BundleError):
            store.create('вне транзакции', profiles.ProfileSpec.create(targets=[{'id': 'x'}]))
        self.assertEqual(self.row_count(), 0)

    def test_concurrent_apply_allows_exactly_one_bundle_winner(self):
        source = bundle.read_bundle([self.entry_file('service-basic'), self.entry_file('service-search')])
        plan = bundle.plan_bundle(source, db_path=self.folder)
        workers = 4
        barrier = threading.Barrier(workers)
        outcomes = []
        lock = threading.Lock()

        def worker():
            barrier.wait()
            try:
                res = bundle.apply_bundle(source, confirm_sha256=plan['confirm_sha256'],
                                          db_path=self.folder)
                outcome = ('ok', res['created'])
            except bundle.BundleError as exc:
                outcome = ('err', exc.code)
            with lock:
                outcomes.append(outcome)

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

        self.assertEqual(outcomes.count(('ok', 2)), 1, outcomes)
        self.assertEqual(len(outcomes), workers)
        self.assertTrue(all(code in (bundle.E_GALLERY_CONFIRM, bundle.E_GALLERY_SHADOW)
                            for status, code in outcomes if status == 'err'), outcomes)
        self.assertEqual(self.row_count(), 2)


class ParserContractTests(BundleCase):
    def test_parser_builds_cleanly_without_io_or_db_access(self):
        from proxy_workbench.base import paths
        with mock.patch.object(paths, 'default_data', side_effect=AssertionError), \
                mock.patch.object(sqlite3, 'connect', side_effect=AssertionError):
            parser = bundle._parser()
        subs = next(a.choices for a in parser._actions if hasattr(a, 'choices') and a.choices)
        self.assertEqual(set(subs), {'check', 'plan', 'install', 'sign',
                                     'signed-verify', 'signed-plan', 'signed-install'})
        for name in ('sign', 'signed-verify', 'signed-plan', 'signed-install'):
            self.assertIn('--public-key-file', subs[name]._option_string_actions)
            self.assertIn('--publisher', subs[name]._option_string_actions)
        self.assertIn('--confirm-sha256', subs['signed-install']._option_string_actions)
        self.assertIn('--confirm-sha256', subs['install']._option_string_actions)
        self.assertIn('--temp', subs['install']._option_string_actions)
        self.assertIn('--db', subs['install']._option_string_actions)
        self.assertIn('--bundle', subs['check']._option_string_actions)


if __name__ == '__main__':
    unittest.main()
