"""Offline tests for gallery PR moderation CLI, CI workflow, PR template and docs (H35)."""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_SPEC = importlib.util.spec_from_file_location('check_gallery', ROOT / 'packaging' / 'check_gallery.py')
assert _SPEC is not None and _SPEC.loader is not None
check_gallery = importlib.util.module_from_spec(_SPEC)
sys.modules['check_gallery'] = check_gallery
_SPEC.loader.exec_module(check_gallery)

from proxy_workbench.integrations.gallery import profiles as gallery  # noqa: E402
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog  # noqa: E402
from tests.support.offline_guard import offline_network  # noqa: E402

EXAMPLES = ROOT / 'examples' / 'gallery'
CATALOG = servicecatalog.load_catalog()


def example_dict(name: str) -> dict:
    return json.loads((EXAMPLES / f'{name}.json').read_text(encoding='utf-8'))


def resign(entry: dict) -> dict:
    spec = profiles.ProfileSpec.from_dict(entry['profile']['config'])
    entry['profile']['config'] = spec.as_dict()
    entry['profile']['digest'] = spec.digest
    return entry


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = check_gallery.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class ReviewCase(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pw-gallery-review-test-')))

    def write_text(self, rel_path: str, content: str) -> Path:
        path = self.tmp / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8', newline='\n')
        return path

    def write_bytes(self, rel_path: str, content: bytes) -> Path:
        path = self.tmp / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def write_entry(self, rel_path: str, entry: dict) -> Path:
        return self.write_text(rel_path, gallery._dumps(entry))


class ShippedAndCliTests(ReviewCase):
    def test_shipped_examples_pass_all_modes_without_leaking_host_paths(self):
        for args in ([str(EXAMPLES)], ['--summary', str(EXAMPLES)], ['--canonical', str(EXAMPLES)]):
            code, out, err = run_cli(*args)
            self.assertEqual(code, 0, out + err)
            self.assertEqual(err, '')
            self.assertIn('0 отклонено', out)

        code, out, err = run_cli('--json', str(EXAMPLES))
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertEqual(report['status'], 'passed')
        self.assertTrue(report['passed'])
        self.assertEqual(report['summary']['ok'], 4)
        self.assertEqual(report['summary']['rejected'], 0)
        self.assertTrue(report['bundle_check']['passed'])
        self.assertNotIn(str(ROOT), out)

    def test_isolated_python_subprocess_ignores_decoy_cwd_module(self):
        decoy_dir = self.tmp / 'untrusted-cwd'
        decoy_dir.mkdir()
        (decoy_dir / 'proxy_workbench.py').write_text(
            'raise RuntimeError("untrusted cwd module must never be imported")\n',
            encoding='utf-8',
        )
        env = dict(os.environ)
        env.pop('PYTHONPATH', None)
        proc = subprocess.run(
            [sys.executable, '-I', '-X', 'utf8', '-B', str(ROOT / 'packaging' / 'check_gallery.py'), '--json', str(EXAMPLES)],
            cwd=str(decoy_dir),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data['passed'])


class AllFilesAndSymlinksTests(ReviewCase):
    def test_checks_all_files_including_individually_rejected_items(self):
        folder = self.tmp / 'mixed'
        folder.mkdir()
        self.write_entry('mixed/service-basic.json', example_dict('service-basic'))
        self.write_text('mixed/notes.txt', 'hello')
        self.write_entry('mixed/.hidden.json', example_dict('service-search'))
        (folder / 'nested-dir').mkdir()
        self.write_text('mixed/evil.py', 'print(1)\n')
        self.write_entry('mixed/sneaky.py.json', example_dict('demo-public-api'))
        self.write_bytes('mixed/archive.zip', b'PK\x03\x04dummy')
        self.write_bytes('mixed/fake-zip.json', b'PK\x03\x04dummy')
        self.write_bytes('mixed/shebang.json', b'#!/bin/sh\necho hi\n')
        self.write_text('mixed/array.json', json.dumps([example_dict('service-search')]))
        self.write_text('mixed/bom.json', '\ufeff{}')
        self.write_text('mixed/dup-keys.json', '{"kind": "a", "kind": "b"}')
        self.write_text('mixed/nan.json', '{"version": NaN}')
        self.write_text('mixed/big.json', '{"x": "' + 'a' * (gallery.MAX_FILE_BYTES + 10) + '"}')

        code, out, err = run_cli('--json', str(folder))
        self.assertEqual(code, 1, err)
        report = json.loads(out)
        self.assertEqual(report['status'], 'failed')
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary']['ok'], 1)
        self.assertEqual(report['summary']['rejected'], 13)
        self.assertEqual(report['summary']['total'], 14)

        by_file = {item['file']: item for item in report['items']}
        self.assertEqual(by_file['service-basic.json']['status'], 'ok')
        for bad_name in (
            'notes.txt', '.hidden.json', 'nested-dir', 'evil.py', 'sneaky.py.json',
            'archive.zip', 'fake-zip.json', 'shebang.json', 'array.json',
            'bom.json', 'dup-keys.json', 'nan.json', 'big.json',
        ):
            self.assertEqual(by_file[bad_name]['status'], 'rejected', bad_name)
            self.assertTrue(by_file[bad_name]['errors'], bad_name)

    def test_empty_directory_fails_with_exit_1(self):
        empty = self.tmp / 'empty'
        empty.mkdir()
        code, out, _ = run_cli('--json', str(empty))
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary']['errors'], 1)

    def test_symlinks_are_rejected_in_dir_direct_and_base(self):
        target = self.write_entry('outside/service-basic.json', example_dict('service-basic'))
        subdir = self.tmp / 'outside-dir'
        subdir.mkdir()

        folder = self.tmp / 'links'
        folder.mkdir()
        self.write_entry('links/service-search.json', example_dict('service-search'))
        os.symlink(target, folder / 'service-basic.json')
        os.symlink(self.tmp / 'missing.json', folder / 'broken.json')
        os.symlink(subdir, folder / 'linked-dir')

        code, out, _ = run_cli('--json', str(folder))
        self.assertEqual(code, 1)
        report = json.loads(out)
        by_file = {item['file']: item for item in report['items']}
        self.assertEqual(by_file['service-search.json']['status'], 'ok')
        for link_name in ('service-basic.json', 'broken.json', 'linked-dir'):
            self.assertEqual(by_file[link_name]['status'], 'rejected', link_name)
            self.assertEqual(by_file[link_name]['errors'][0]['code'], gallery.E_GALLERY_IO)

        direct_code, direct_out, _ = run_cli('--json', str(folder / 'service-basic.json'))
        self.assertEqual(direct_code, 1)
        self.assertEqual(json.loads(direct_out)['items'][0]['errors'][0]['code'], gallery.E_GALLERY_IO)

        base_code, _, base_err = run_cli('--base', str(folder / 'service-basic.json'), str(EXAMPLES))
        self.assertEqual(base_code, 2, base_err)


class CollisionAndAssignmentTests(ReviewCase):
    def test_id_name_and_assignment_collisions_are_rejected(self):
        base = example_dict('service-basic')

        # 1. Duplicate stable ID (even with another filename, and even on an individually rejected entry)
        dup_id = copy.deepcopy(base)
        dup_id['profile']['name'] = 'Другое имя'
        dup_id['profile']['config']['targets'] = dup_id['profile']['config']['targets'][:1]
        dup_id['profile']['config']['optional_rule'] = {'mode': 'none', 'k': None}
        dup_id['presets'] = {'google-204': 1}
        resign(dup_id)

        rejected_dup = copy.deepcopy(base)
        rejected_dup['summary'] = 'Логин в сервис'

        # 2. Normalized NFKC/casefold/whitespace name collision on a distinct demo profile
        demo_one = example_dict('demo-public-api')
        demo_two = example_dict('demo-status-page')
        demo_two['profile']['name'] = '[demo]  публичный  ＡＰＩ'
        resign(demo_two)

        # 3. Duplicate assignment: reordered targets + reworded description
        reordered = copy.deepcopy(base)
        reordered['id'] = 'z-service-basic-reordered'
        reordered['profile']['name'] = 'Базовая передача вариант'
        reordered['profile']['config']['description'] = 'Переформулированное описание того же назначения.'
        reordered['profile']['config']['targets'] = list(reversed(reordered['profile']['config']['targets']))
        resign(reordered)

        folder = self.tmp / 'collisions'
        folder.mkdir()
        self.write_entry('collisions/service-basic.json', base)
        self.write_entry('collisions/other-file.json', dup_id)
        self.write_entry('collisions/rejected-dup.json', rejected_dup)
        self.write_entry('collisions/demo-public-api.json', demo_one)
        self.write_entry('collisions/demo-status-page.json', demo_two)
        self.write_entry('collisions/z-service-basic-reordered.json', reordered)

        code, out, _ = run_cli('--json', str(folder))
        self.assertEqual(code, 1)
        items = {item['file']: item for item in json.loads(out)['items']}
        for fname in ('other-file.json', 'rejected-dup.json', 'demo-status-page.json', 'z-service-basic-reordered.json'):
            self.assertEqual(items[fname]['status'], 'rejected', fname)
            codes = {err['code'] for err in items[fname]['errors']}
            self.assertIn(gallery.E_GALLERY_SHADOW, codes, f'{fname}: {items[fname]["errors"]}')

    def test_demo_destination_duplicates_and_reused_target_consistency(self):
        # Within-entry duplicate normalized URL (query order + explicit :443)
        within = example_dict('demo-public-api')
        within['probes']['demo.api-health'] = {
            'url': 'https://api.qa.example.invalid:443/v1/version?format=json',
            'method': 'GET',
            'statuses': [200],
            'headers': {'Accept': 'application/json'},
        }
        self.write_entry('within/demo-public-api.json', within)
        code, out, _ = run_cli('--json', str(self.tmp / 'within'))
        self.assertEqual(code, 1)
        self.assertIn(gallery.E_GALLERY_SHADOW, out)

        # Across-entry duplicate normalized destination under a different demo.* id
        first = example_dict('demo-status-page')
        second = example_dict('demo-public-api')
        second['probes']['demo.api-health'] = {
            'url': 'https://status.qa.example.invalid:443/healthz',
            'method': 'GET',
            'statuses': [200, 204],
            'headers': {'Accept': 'application/json'},
        }
        self.write_entry('cross/demo-status-page.json', first)
        self.write_entry('cross/demo-public-api.json', second)
        code, out, _ = run_cli('--json', str(self.tmp / 'cross'))
        self.assertEqual(code, 1)
        self.assertIn(gallery.E_GALLERY_SHADOW, out)

        # Positive case: sharing the exact same demo target definition across two distinct assignments passes
        shared = {
            'kind': gallery.ENTRY_KIND,
            'version': gallery.ENTRY_VERSION,
            'id': 'demo-status-single',
            'class': 'demo',
            'title': 'Демо: одна проверка здоровья',
            'summary': 'Минимальный демо-профиль только для обязательной проверки здоровья.',
            'maintainer': 'QA',
            'profile': {
                'name': '[demo] Проверка здоровья',
                'digest': '',
                'config': {
                    'version': 1,
                    'attempts': 1,
                    'description': 'Только одна обязательная демо-цель.',
                    'optional_rule': {'mode': 'none', 'k': None},
                    'budget': {'max_probes': None, 'max_duration_s': None},
                    'targets': [{
                        'id': 'demo.status-health',
                        'kind': 'required',
                        'enabled': True,
                        'min_success': 1.0,
                        'max_latency_ms': 1500.0,
                    }],
                },
            },
            'probes': {'demo.status-health': copy.deepcopy(first['probes']['demo.status-health'])},
        }
        resign(shared)
        self.write_entry('shared/demo-status-page.json', first)
        self.write_entry('shared/demo-status-single.json', shared)
        code, out, err = run_cli('--json', str(self.tmp / 'shared'))
        self.assertEqual(code, 0, out + err)
        self.assertTrue(json.loads(out)['passed'])

    def test_base_option_catches_collisions_and_accepts_distinct_proposal(self):
        distinct = {
            'kind': gallery.ENTRY_KIND,
            'version': gallery.ENTRY_VERSION,
            'id': 'service-single-204',
            'class': 'service',
            'title': 'Минимальная проверка 204',
            'summary': 'Один обязательный контрольный пресет из штатного каталога.',
            'maintainer': 'QA',
            'profile': {
                'name': 'Минимальная 204',
                'digest': '',
                'config': {
                    'version': 1,
                    'attempts': 1,
                    'description': 'Один обязательный эндпоинт 204.',
                    'optional_rule': {'mode': 'none', 'k': None},
                    'budget': {'max_probes': None, 'max_duration_s': None},
                    'targets': [{
                        'id': 'google-204',
                        'kind': 'required',
                        'enabled': True,
                        'min_success': 1.0,
                        'max_latency_ms': None,
                    }],
                },
            },
            'presets': {'google-204': 1},
        }
        resign(distinct)
        good_file = self.write_entry('proposal/service-single-204.json', distinct)
        code, out, err = run_cli('--base', str(EXAMPLES), '--canonical', '--json', str(good_file))
        self.assertEqual(code, 0, out + err)
        self.assertTrue(json.loads(out)['passed'])

        colliding = copy.deepcopy(example_dict('service-basic'))
        colliding['id'] = 'service-basic-duplicate'
        colliding_file = self.write_entry('proposal/service-basic-duplicate.json', colliding)
        code, out, _ = run_cli('--base', str(EXAMPLES), '--json', str(colliding_file))
        self.assertEqual(code, 1)
        self.assertIn(gallery.E_GALLERY_SHADOW, out)


class SecurityAndModerationTests(ReviewCase):
    def test_secrets_are_rejected_without_leaking_values(self):
        secrets = (
            'Bearer secret_marker_one',
            'Basic dXNlcjpzZWNyZXQ=',
            'pwk_' + 'A' * 12 + '_' + 'B' * 20,
            'pwg_' + 'C' * 43,
            '-----BEGIN PRIVATE KEY-----',
            'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAItest',
        )
        for idx, secret in enumerate(secrets):
            with self.subTest(idx=idx):
                entry = example_dict('service-basic')
                entry['summary'] = f'Проверка {secret}'
                path = self.write_entry(f'sec-{idx}/service-basic.json', entry)
                code, out, err = run_cli('--json', str(path))
                self.assertEqual(code, 1)
                self.assertIn(gallery.E_GALLERY_FORBIDDEN, out)
                self.assertNotIn(secret, out + err)

        for url in (
            'https://status.qa.example.invalid/healthz?token=secret_query_val',
            'https://user:secret_url_pw@status.qa.example.invalid/healthz',
        ):
            entry = example_dict('demo-status-page')
            entry['probes']['demo.status-health']['url'] = url
            path = self.write_entry('sec-url/demo-status-page.json', entry)
            code, out, err = run_cli('--json', str(path))
            self.assertEqual(code, 1)
            self.assertIn(gallery.E_GALLERY_FORBIDDEN, out)
            self.assertNotIn('secret_query_val', out + err)
            self.assertNotIn('secret_url_pw', out + err)

    def test_login_captcha_protected_targets_code_and_local_refs_are_rejected(self):
        bad_texts = (
            'Проверка login и oauth',
            'Обход cloudflare-challenge и anti-bot',
            'Тест waf и paywall на сайте',
            'Проверка 2fa / mfa / wp-admin',
            'eval("1+1") и subprocess',
            '__import__("os")',
            '<script>alert(1)</script>',
            '$(whoami) и `id`',
            'file:///etc/passwd',
            'Путь ../secrets/key.json',
            'Локально ~/private/key',
            'Файл /etc/hosts',
            'Путь C:\\Windows\\win.ini',
            'Сетевая папка \\\\fileserver\\share',
            'Хост localhost:8080',
            'Адрес ::1 в тексте',
            'Домен service.local',
        )
        for idx, text in enumerate(bad_texts):
            with self.subTest(text=text):
                entry = example_dict('demo-status-page')
                entry['summary'] = text
                path = self.write_entry(f'mod-{idx}/demo-status-page.json', entry)
                code, out, _ = run_cli('--json', str(path))
                self.assertEqual(code, 1, text)
                self.assertIn(gallery.E_GALLERY_FORBIDDEN, out, text)

    def test_post_method_forbidden_keys_and_oidc_catalog_preset_rejected(self):
        post_entry = example_dict('demo-status-page')
        post_entry['probes']['demo.status-health']['method'] = 'POST'
        p1 = self.write_entry('post/demo-status-page.json', post_entry)
        self.assertEqual(run_cli(str(p1))[0], 1)

        key_entry = example_dict('service-basic')
        key_entry['script'] = 'echo hi'
        p2 = self.write_entry('key/service-basic.json', key_entry)
        self.assertEqual(run_cli(str(p2))[0], 1)

        oidc_entry = example_dict('service-basic')
        oidc_entry['profile']['config']['targets'].append({
            'id': 'microsoft-oidc-discovery',
            'kind': 'optional',
            'enabled': True,
            'min_success': 1.0,
            'max_latency_ms': None,
        })
        oidc_entry['presets']['microsoft-oidc-discovery'] = 1
        p3 = self.write_entry('oidc/service-basic.json', resign(oidc_entry))
        code, out, _ = run_cli('--json', str(p3))
        self.assertEqual(code, 1)
        self.assertIn(gallery.E_GALLERY_FORBIDDEN, out)


class ExitCodesAndOfflineGuardTests(ReviewCase):
    def test_usage_errors_return_exit_2(self):
        self.assertEqual(run_cli(str(self.tmp / 'missing.json'))[0], 2)
        self.assertEqual(run_cli('https://example.invalid/evil.json')[0], 2)

        bad_base = self.write_entry('bad-base/service-basic.json', example_dict('service-basic'))
        bad_base.write_text('{bad json', encoding='utf-8')
        self.assertEqual(run_cli('--base', str(bad_base), str(EXAMPLES))[0], 2)

    def test_built_in_offline_guard_blocks_network_and_dns(self):
        with check_gallery.offline_guard():
            with self.assertRaises(check_gallery.OfflineViolationError):
                socket.getaddrinfo('example.invalid', 80)

        with mock.patch.object(
            check_gallery.servicecatalog,
            'load_catalog',
            side_effect=lambda: socket.getaddrinfo('example.invalid', 80),
        ):
            code, _, err = run_cli(str(EXAMPLES))
        self.assertEqual(code, 2, err)
        self.assertIn('E_GALLERY_FORBIDDEN', err)


class WorkflowTemplateAndDocsTests(ReviewCase):
    def test_ci_workflow_isolates_untrusted_pr_with_minimal_permissions(self):
        ci_text = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
        self.assertNotIn('pull_request_target', ci_text)
        self.assertIn('pull_request:', ci_text)
        self.assertIn('gallery-review:', ci_text)

        section = ci_text.split('gallery-review:', 1)[1]
        self.assertIn('contents: read', section)
        self.assertNotIn('contents: write', section)
        self.assertNotIn('pull-requests: write', section)
        self.assertNotIn('secrets.', section)
        self.assertNotIn('pip install', section)
        self.assertIn('github.event.pull_request.base.sha', section)
        self.assertIn('github.event.pull_request.head.sha', section)
        self.assertIn('sparse-checkout:', section)
        self.assertIn('examples/gallery', section)
        self.assertIn('persist-credentials: false', section)
        self.assertIn('base/packaging/check_gallery.py', section)
        self.assertIn('python -I -B base/packaging/check_gallery.py pr/examples/gallery', section)

    def test_pr_template_and_docs_present_and_complete(self):
        tpl = (ROOT / '.github' / 'PULL_REQUEST_TEMPLATE' / 'gallery.md').read_text(encoding='utf-8')
        for marker in ('examples/gallery/<id>.json', 'packaging/check_gallery.py', 'Ручная модерация', 'Gallery review'):
            self.assertIn(marker, tpl)

        docs = (ROOT / 'docs' / 'proxies/profile-gallery.md').read_text(encoding='utf-8')
        for marker in (
            'packaging/check_gallery.py',
            'pull_request_target',
            'contents: read',
            '.github/PULL_REQUEST_TEMPLATE/gallery.md',
            'tests/integrations/gallery/test_gallery_review.py',
            '`0`',
            '`1`',
            '`2`',
        ):
            self.assertIn(marker, docs)


if __name__ == '__main__':
    unittest.main()
