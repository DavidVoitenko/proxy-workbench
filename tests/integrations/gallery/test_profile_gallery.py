"""Local profile gallery: strict schema, safety rules, shadowing and the import round trip.

Everything is synthetic and offline: temporary folders on the internal disk, a
fresh database produced by ``db.migrate``, ``.invalid`` hosts only, and the socket
guard from ``tests.support.offline_guard`` around every test.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from proxy_workbench.base.storage import db  # noqa: E402
from proxy_workbench.integrations.gallery import profiles as gallery  # noqa: E402
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog  # noqa: E402
from tests.support.offline_guard import offline_network  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / 'examples' / 'gallery'
CATALOG = servicecatalog.load_catalog()


def example(name):
    return json.loads((EXAMPLES / f'{name}.json').read_text(encoding='utf-8'))


def resign(entry):
    """Recompute the digest after a deliberate edit of the config."""
    spec = profiles.ProfileSpec.from_dict(entry['profile']['config'])
    entry['profile']['config'] = spec.as_dict()
    entry['profile']['digest'] = spec.digest
    return entry


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = gallery.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class GalleryCase(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pw-gallery-test-')))

    def store(self, name='data'):
        folder = self.tmp / name
        folder.mkdir()
        store = profiles.open_store(folder)
        self.addCleanup(store.close)
        return store, folder

    def write(self, name, payload):
        path = self.tmp / name
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False),
                        encoding='utf-8')
        return path

    def refused(self, code, data, **kwargs):
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.validate_entry(data, catalog=kwargs.pop('catalog', CATALOG), **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return caught.exception


class ShippedExamples(GalleryCase):
    def test_examples_pass_the_pr_check_with_real_import(self):
        report = gallery.check_gallery([EXAMPLES], catalog=CATALOG)
        self.assertEqual(report.errors, [])
        self.assertEqual({item['class'] for item in report.ok}, {'demo', 'service'})
        self.assertGreaterEqual(len(report.ok), 4)

    def test_cli_check_exit_code(self):
        code, out, _ = run_cli('check', str(EXAMPLES))
        self.assertEqual(code, 0, out)
        self.assertIn('0 ошибок', out)
        bad = example('demo-status-page')
        bad['profile']['digest'] = '0' * 64
        self.write('demo-status-page.json', bad)
        code, out, _ = run_cli('check', '--json', str(self.tmp))
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)['passed'])

    def test_examples_are_canonical_files(self):
        for path in sorted(EXAMPLES.glob('*.json')):
            entry = gallery.validate_entry(gallery.load_entry(path), catalog=CATALOG)
            self.assertEqual(path.read_text(encoding='utf-8'), gallery._dumps(entry.as_dict()), path.name)

    def test_demo_examples_point_only_at_invalid_hosts(self):
        for path in sorted(EXAMPLES.glob('demo-*.json')):
            entry = gallery.validate_entry(gallery.load_entry(path), catalog=CATALOG)
            self.assertTrue(entry.name.startswith(gallery.DEMO_PREFIX))
            for probe in entry.probes.values():
                host = probe['url'].split('/')[2]
                self.assertTrue(host.endswith('.invalid'), host)


class RoundTrip(GalleryCase):
    def test_build_file_goes_through_standard_import_and_back(self):
        """Gallery file -> build -> profiles.import_profile -> export_profile -> export -> same bytes."""
        store, folder = self.store()
        for name in ('service-search', 'demo-status-page'):
            document_path = self.tmp / f'{name}.import.json'
            code, out, err = run_cli('build', str(EXAMPLES / f'{name}.json'), '--out', str(document_path))
            self.assertEqual(code, 0, err)
            raw = document_path.read_text(encoding='utf-8')
            # The standard import, called the way any surface calls it, on the raw text.
            ref = profiles.import_profile(store, raw)
            record = store.head(ref.profile_id)
            original = example(name)
            self.assertEqual(record.name, original['profile']['name'])
            self.assertEqual(record.digest, original['profile']['digest'])
            self.assertEqual(record.spec.as_dict(), original['profile']['config'])

            exported = profiles.export_profile(store, ref.profile_id)
            exported_path = self.write(f'{name}.exported.json', exported)
            out_dir = self.tmp / f'out-{name}'
            out_dir.mkdir()
            target = out_dir / f'{name}.json'
            args = ['export', '--document', str(exported_path), '--id', original['id'],
                    '--title', original['title'], '--summary', original['summary'],
                    '--maintainer', original['maintainer'], '--out', str(target)]
            if original['class'] == 'demo':
                args += ['--gallery', str(EXAMPLES)]
            code, out, err = run_cli(*args)
            self.assertEqual(code, 0, err)
            self.assertEqual(target.read_bytes(), (EXAMPLES / f'{name}.json').read_bytes())

    def test_export_from_database_is_read_only(self):
        store, folder = self.store()
        entry = gallery.validate_entry(example('service-basic'), catalog=CATALOG)
        gallery.install(store, entry)
        database = folder / db.DB_FILENAME
        before = database.read_bytes()
        target = self.tmp / 'service-basic.json'
        code, out, err = run_cli('export', '--db', str(folder), '--name', entry.name,
                                 '--id', entry.entry_id, '--title', entry.title,
                                 '--summary', entry.summary, '--maintainer', entry.maintainer,
                                 '--out', str(target))
        self.assertEqual(code, 0, err)
        self.assertEqual(target.read_bytes(), (EXAMPLES / 'service-basic.json').read_bytes())
        self.assertEqual(database.read_bytes(), before)

    def test_roundtrip_function_reports_digest(self):
        entry = gallery.validate_entry(example('demo-public-api'), catalog=CATALOG)
        result = gallery.roundtrip(entry, catalog=CATALOG)
        self.assertEqual(result['digest'], entry.digest)
        self.assertEqual(result['profile_revision'], 1)

    def test_real_data_is_not_exported(self):
        store, _ = self.store()
        spec = profiles.ProfileSpec.create(targets=[{'id': 'my-own-backend'}])
        ref = store.create('Мой сервис', spec)
        document = profiles.export_profile(store, ref.profile_id)
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.entry_from_export(document, entry_id='mine', title='Мой', summary='Мой',
                                      maintainer='Я', catalog=CATALOG)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_CATALOG)
        mixed = store.create('Смесь', profiles.ProfileSpec.create(
            targets=[{'id': 'google-204'}, {'id': 'demo.status-health', 'kind': 'optional'}],
            optional_rule='any'))
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.entry_from_export(profiles.export_profile(store, mixed.profile_id),
                                      entry_id='mixed', title='Смесь', summary='Смесь',
                                      maintainer='Я', catalog=CATALOG)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_SHADOW)

    def test_demo_export_needs_gallery_definitions(self):
        store, _ = self.store()
        ref = gallery.install(store, example('demo-public-api'), catalog=CATALOG)
        document = profiles.export_profile(store, ref.profile_id)
        with self.assertRaises(gallery.GalleryError):
            gallery.entry_from_export(document, entry_id='demo-public-api', title='Демо: API',
                                      summary='Демо', maintainer='QA', catalog=CATALOG)


class SafetyRules(GalleryCase):
    def demo(self):
        return example('demo-status-page')

    def probe(self, entry):
        return entry['probes']['demo.status-health']

    def test_post_is_refused(self):
        entry = self.demo()
        self.probe(entry)['method'] = 'POST'
        self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_login_captcha_and_bypass_endpoints_are_refused(self):
        for url in ('https://status.qa.example.invalid/login', 'https://sso.qa.example.invalid/',
                    'https://status.qa.example.invalid/oauth/authorize',
                    'https://status.qa.example.invalid/recaptcha', 'https://bypass.qa.example.invalid/',
                    'https://status.qa.example.invalid/account/settings'):
            entry = self.demo()
            self.probe(entry)['url'] = url
            self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_forbidden_topics_in_text(self):
        for text in ('Проверка входа в аккаунт', 'Обход капчи', 'Sign-in smoke test',
                     'DPI bypass', 'Пароль администратора'):
            entry = self.demo()
            entry['summary'] = text
            self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_secret_query_and_credentials_are_refused(self):
        for url in ('https://status.qa.example.invalid/healthz?token=abc',
                    'https://status.qa.example.invalid/healthz?api_key=abc',
                    'https://status.qa.example.invalid/healthz?x=' + 'a' * 40,
                    'https://user:pw@status.qa.example.invalid/healthz',
                    'https://status.qa.example.invalid/healthz#frag'):
            entry = self.demo()
            self.probe(entry)['url'] = url
            self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_secret_header_is_refused(self):
        entry = self.demo()
        self.probe(entry)['headers'] = {'Authorization': 'Bearer x'}
        self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_ip_and_local_hosts_are_refused(self):
        for url in ('https://10.0.0.5/healthz', 'https://192.168.1.1/', 'http://[fd00::1]/',
                    'https://127.0.0.1/', 'https://status.qa.example.com/healthz',
                    'https://10.0.0.5.invalid/'):
            entry = self.demo()
            self.probe(entry)['url'] = url
            self.refused(gallery.E_GALLERY_FORBIDDEN, entry)
        entry = self.demo()
        entry['summary'] = 'Сервер 192.168.0.10 в офисе'
        self.refused(gallery.E_GALLERY_FORBIDDEN, entry)
        entry = self.demo()
        entry['summary'] = 'Пишите на qa@example.invalid'
        self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_hidden_characters_are_refused(self):
        entry = self.demo()
        entry['profile']['name'] = '[demo] Статус‮-страница'
        self.refused(gallery.E_GALLERY_FORBIDDEN, entry)

    def test_catalog_login_preset_is_refused(self):
        entry = example('service-basic')
        config = entry['profile']['config']
        config['targets'].append({'id': 'microsoft-oidc-discovery', 'kind': 'optional', 'enabled': True,
                                  'min_success': 1.0, 'max_latency_ms': None})
        entry['presets']['microsoft-oidc-discovery'] = 1
        self.refused(gallery.E_GALLERY_FORBIDDEN, resign(entry))


class StrictSchema(GalleryCase):
    def test_unknown_fields_are_refused(self):
        entry = example('service-basic')
        entry['run'] = 'python -c 1'
        self.refused(gallery.E_GALLERY_SCHEMA, entry)
        entry = example('service-basic')
        entry['profile']['config']['targets'][0]['password'] = 'x'
        self.refused(gallery.E_GALLERY_PROFILE, entry)
        entry = example('demo-status-page')
        entry['probes']['demo.status-health']['body'] = '{}'
        self.refused(gallery.E_GALLERY_SCHEMA, entry)

    def test_digest_and_canonical_form_are_required(self):
        entry = example('service-basic')
        entry['profile']['digest'] = 'f' * 64
        self.refused(gallery.E_GALLERY_SCHEMA, entry)
        entry = example('service-basic')
        del entry['profile']['config']['targets'][0]['max_latency_ms']
        self.refused(gallery.E_GALLERY_SCHEMA, entry)

    def test_invalid_profile_rule_is_refused(self):
        entry = example('service-basic')
        entry['profile']['config']['optional_rule'] = {'mode': 'at_least', 'k': 5}
        self.refused(gallery.E_GALLERY_PROFILE, entry)

    def test_wrong_kind_and_version(self):
        for key, value in (('kind', 'proxy-workbench/profile'), ('version', 2), ('version', True),
                           ('class', 'real'), ('id', '../evil')):
            entry = example('service-basic')
            entry[key] = value
            self.refused(gallery.E_GALLERY_SCHEMA, entry)

    def test_demo_and_service_are_kept_apart(self):
        entry = example('demo-status-page')
        entry['profile']['name'] = 'Статус-страница'
        self.refused(gallery.E_GALLERY_SCHEMA, entry)
        entry = example('service-basic')
        entry['profile']['name'] = '[demo] Базовая'
        self.refused(gallery.E_GALLERY_SCHEMA, entry)
        entry = example('service-basic')
        entry['probes'] = {'google-204': {'url': 'https://x.example.invalid/', 'method': 'GET',
                                          'statuses': [200], 'headers': {}}}
        self.refused(gallery.E_GALLERY_FORBIDDEN, entry)
        entry = example('demo-status-page')
        entry['profile']['config']['targets'][0]['id'] = 'google-204'
        entry['probes']['google-204'] = entry['probes'].pop('demo.status-health')
        self.refused(gallery.E_GALLERY_SHADOW, resign(entry))

    def test_service_targets_must_be_pinned_catalog_presets(self):
        entry = example('service-basic')
        entry['presets']['google-204'] = 99
        self.refused(gallery.E_GALLERY_CATALOG, entry)
        entry = example('service-basic')
        entry['profile']['config']['targets'][0]['id'] = 'my-backend'
        entry['presets'] = {'my-backend': 1, 'cloudflare-trace': 1}
        self.refused(gallery.E_GALLERY_CATALOG, resign(entry))

    def test_demo_id_cannot_shadow_a_catalog_preset(self):
        index = dict(CATALOG.preset_index)
        index['demo.status-health'] = CATALOG.preset('google-204')
        fake = types.SimpleNamespace(preset_index=index)
        self.refused(gallery.E_GALLERY_SHADOW, example('demo-status-page'), catalog=fake)

    def test_strict_json_reader(self):
        cases = {
            'dup.json': '{"kind": "a", "kind": "b"}',
            'nan.json': '{"version": NaN}',
            'code.json': "__import__('os').system('true')",
            'bom.json': '﻿{}',
        }
        for name, text in cases.items():
            with self.assertRaises(gallery.GalleryError, msg=name) as caught:
                gallery.load_entry(self.write(name, text))
            self.assertIn(caught.exception.code, (gallery.E_GALLERY_JSON, gallery.E_GALLERY_IO), name)
        # Deep nesting is bounded by the file size and never reaches an entry.
        with self.assertRaises(gallery.GalleryError):
            gallery.validate_entry(gallery.load_entry(self.write('deep.json', '[' * 30000 + ']' * 30000)),
                                   catalog=CATALOG)
        big = self.write('big.json', '{"x": "' + 'a' * gallery.MAX_FILE_BYTES + '"}')
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.load_entry(big)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_IO)

    def test_symlink_is_not_followed(self):
        real = self.write('real.json', example('service-basic'))
        link = self.tmp / 'service-basic.json'
        os.symlink(real, link)
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.load_entry(link)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_IO)


class Shadowing(GalleryCase):
    def folder(self, *entries):
        folder = self.tmp / 'g'
        folder.mkdir(exist_ok=True)
        for name, data in entries:
            (folder / name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return folder

    def test_duplicate_name_in_other_case_is_refused(self):
        first = example('service-basic')
        second = example('service-search')
        second['profile']['name'] = 'БАЗОВАЯ  передача'
        report = gallery.check_gallery([self.folder(('service-basic.json', first),
                                                    ('service-search.json', second))],
                                       catalog=CATALOG, roundtrip_import=False)
        self.assertEqual([item['code'] for item in report.errors], [gallery.E_GALLERY_SHADOW])

    def test_duplicate_content_and_file_name_mismatch(self):
        copy_entry = example('service-basic')
        copy_entry['id'] = 'service-basic-copy'
        copy_entry['profile']['name'] = 'Базовая передача 2'
        report = gallery.check_gallery([self.folder(('service-basic.json', example('service-basic')),
                                                    ('service-basic-copy.json', copy_entry),
                                                    ('renamed.json', example('service-search')))],
                                       catalog=CATALOG, roundtrip_import=False)
        codes = sorted(item['code'] for item in report.errors)
        self.assertEqual(codes, [gallery.E_GALLERY_SCHEMA, gallery.E_GALLERY_SHADOW])
        self.assertFalse(report.passed)

    def test_demo_target_redefinition_is_refused(self):
        first = example('demo-status-page')
        second = example('demo-public-api')
        config = second['profile']['config']
        config['targets'][1]['id'] = 'demo.status-health'
        second['probes']['demo.status-health'] = second['probes'].pop('demo.api-health')
        report = gallery.check_gallery([self.folder(('demo-public-api.json', resign(second)),
                                                    ('demo-status-page.json', first))],
                                       catalog=CATALOG, roundtrip_import=False)
        self.assertEqual([item['code'] for item in report.errors], [gallery.E_GALLERY_SHADOW])

    def test_install_never_replaces_an_existing_profile(self):
        store, _ = self.store()
        entry = gallery.validate_entry(example('service-basic'), catalog=CATALOG)
        theirs = store.create(entry.name, profiles.ProfileSpec.create(targets=[{'id': 'own-check'}]))
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.install(store, entry)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_SHADOW)
        with self.assertRaises(gallery.GalleryError):
            gallery.install(store, entry, on_conflict='reuse')
        with self.assertRaises(gallery.GalleryError):
            gallery.install(store, entry, on_conflict='rename')
        self.assertEqual(store.head(theirs.profile_id).spec.targets[0].id, 'own-check')
        self.assertEqual(len(store.list()), 1)

    def test_install_refuses_lookalike_and_archived_names(self):
        store, _ = self.store()
        entry = gallery.validate_entry(example('service-search'), catalog=CATALOG)
        store.create('поисковые сервисы', entry.spec)
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.install(store, entry, on_conflict='reuse')
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_SHADOW)
        other, _ = self.store('other')
        archived = other.create(entry.name, entry.spec)
        other.archive(archived.profile_id)
        with self.assertRaises(gallery.GalleryError):
            gallery.install(other, entry)

    def test_install_reuse_is_idempotent(self):
        store, _ = self.store()
        first = gallery.install(store, example('service-search'), catalog=CATALOG)
        again = gallery.install(store, example('service-search'), on_conflict='reuse', catalog=CATALOG)
        self.assertEqual(first, again)
        self.assertEqual(len(store.list()), 1)


class Writing(GalleryCase):
    def test_existing_file_is_never_overwritten(self):
        target = self.write('out.json', 'keep me')
        code, _, err = run_cli('build', str(EXAMPLES / 'service-basic.json'), '--out', str(target))
        self.assertEqual(code, 2)
        self.assertIn(gallery.E_GALLERY_EXISTS, err)
        self.assertEqual(target.read_text(encoding='utf-8'), 'keep me')

    def test_symlink_target_is_not_followed(self):
        victim = self.write('victim.txt', 'keep me')
        link = self.tmp / 'out.json'
        os.symlink(victim, link)
        with self.assertRaises(gallery.GalleryError):
            gallery.write_new_file(link, {'a': 1})
        self.assertEqual(victim.read_text(encoding='utf-8'), 'keep me')

    def test_invalid_entry_writes_nothing(self):
        bad = example('demo-status-page')
        bad['probes']['demo.status-health']['method'] = 'POST'
        source = self.write('demo-status-page.json', bad)
        target = self.tmp / 'never.json'
        code, _, err = run_cli('build', str(source), '--out', str(target))
        self.assertEqual(code, 2)
        self.assertIn(gallery.E_GALLERY_FORBIDDEN, err)
        self.assertFalse(target.exists())

    def test_export_file_name_must_match_id(self):
        store, folder = self.store()
        gallery.install(store, example('service-basic'), catalog=CATALOG)
        target = self.tmp / 'other-name.json'
        code, _, err = run_cli('export', '--db', str(folder), '--name', 'Базовая передача',
                               '--id', 'service-basic', '--title', 'Базовая', '--summary', 'Базовая',
                               '--maintainer', 'QA', '--out', str(target))
        self.assertEqual(code, 2, err)
        self.assertFalse(target.exists())

    def test_import_document_is_secret_free_and_standard(self):
        document = gallery.to_import_document(example('service-search'))
        profiles.assert_secret_free(document)
        self.assertEqual(document['kind'], profiles.EXPORT_KIND)
        self.assertEqual(document['version'], profiles.EXPORT_VERSION)
        self.assertNotIn('"url"', json.dumps(document))
        self.assertNotIn('presets', json.dumps(document))
        mutated = copy.deepcopy(document)
        mutated['revisions'][0]['config']['targets'][0]['id'] = 'Bad Id'
        store, _ = self.store()
        with self.assertRaises(profiles.ProfileError):
            profiles.import_profile(store, mutated)


if __name__ == '__main__':
    unittest.main()
