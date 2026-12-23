"""Public declaration bundles are local data. Exercise the real CLI in a scratch directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import bundle, catalog as source_catalog
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[3]
MARKER = 'private-path-canary'
ROW = dict(kind='http', url='https://lists.example/' + MARKER)


def document(*rows, **overrides):
    data = dict(schema_version=1, sources=list(rows))
    return json.dumps({**data, **overrides}).encode()


class SourceBundleTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.addCleanup(self.attempts.collect_children)

    def cli(self, *args):
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join((env['PYTHONPATH'], str(ROOT)))
        return subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.source_bundle', *args],
                              cwd=self.home, env=env, capture_output=True, text=True, timeout=30)

    def test_check_preview_convert_and_load_all_supported_kinds(self):
        rows = [dict(kind=kind, url=f'https://lists.example/{MARKER}/{kind}')
                for kind in source_catalog.USER_SOURCE_FORMATS]
        duplicate = dict(rows[0], url=f'https://LISTS.EXAMPLE.:443/{MARKER}/http')
        raw = document(*rows, duplicate)
        path = self.home / 'bundle.json'
        path.write_bytes(raw)
        summary = dict(unique=len(rows), duplicates=1)
        for action in ('check', 'preview', 'convert'):
            args = ['--output', 'lists.json'] if action == 'convert' else []
            result = self.cli(action, path.name, *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(MARKER, result.stdout + result.stderr)
            expected = summary.copy()
            if action == 'preview':
                expected['sources'] = [dict(host='lists.example', kind=row['kind']) for row in rows]
            self.assertEqual(json.loads(result.stdout), expected)
            if action != 'convert':
                self.assertEqual(list(self.home.iterdir()), [path])
        output = self.home / 'lists.json'
        self.assertEqual(set(self.home.iterdir()), {path, output})
        self.assertEqual(path.read_bytes(), raw)
        specs = proxytool.read_sources_file(output)
        self.assertEqual([proxytool.source_spec(spec) for spec in specs], [(r['kind'], r['url']) for r in rows])

    def test_invalid_last_record_leaves_no_output_and_no_raw_diagnostic(self):
        (self.home / 'bundle.json').write_bytes(document(ROW, dict(ROW, url=ROW['url'] + '?token=' + MARKER)))
        result = self.cli('convert', 'bundle.json', '--output', 'lists.json')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertIn('source 2', result.stderr)
        self.assertNotIn(MARKER, result.stderr)
        self.assertFalse((self.home / 'lists.json').exists())

    def test_no_overwrite_even_on_publication_failure(self):
        existing = self.home / 'original.json'
        existing.write_bytes(document(ROW))
        result = self.cli('convert', existing.name, '--output', existing.name)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(existing.read_bytes(), document(ROW))
        with patch.object(bundle.os, 'link', side_effect=OSError):
            with self.assertRaises(OSError):
                bundle._write_new(self.home / 'other.json', [ROW['url']])
        self.assertEqual(list(self.home.iterdir()), [existing])

    def test_closed_schema_and_limits_before_deduplication(self):
        invalid = [b'\xff', b'[]', b'{', b'[' * 5000 + b']' * 5000, document(), document(ROW, script=MARKER),
                   document(ROW, sources=None), document(None), document(ROW, ROW, schema_version=True),
                   document(ROW, schema_version=1.0), document(ROW, schema_version=2), document(dict(kind='http')),
                   document(dict(ROW, kind=MARKER)), document(dict(ROW, kind=[])), document(dict(ROW, url=None)),
                   document(ROW, dict(ROW, kind='text')), document(*[ROW] * (bundle.MAX_SOURCES + 1)),
                   document(ROW) + b' ' * bundle.MAX_BYTES, document(dict(ROW, url=ROW['url'] + 'x' * 4096)),
                   document(ROW).replace(b'"url":', b'"url":"duplicate", "url":'),
                   document(ROW).replace(b'"sources":', b'"sources": [], "sources":')]
        for key in ('headers', 'token', 'script', 'adapter', 'profile', 'allow_private', 'template', 'fallbacks'):
            invalid.append(document(dict(ROW, **{key: MARKER})))
        for raw in invalid:
            with self.assertRaises(bundle.BundleError) as error:
                bundle.parse_bundle(raw)
            self.assertNotIn(MARKER, str(error.exception))

    def test_reject_unsafe_and_ambiguous_destinations_without_dns(self):
        for url in ('file:///local', 'javascript:alert(1)', 'https://user:pass@lists.example/',
                    'https://lists.example/?', 'https://lists.example/#', 'https://lists.example/?key=x',
                    'https://lists.example/../x', 'https://lists.example//x', 'https://lists.example/{page}',
                    'https://lists.example/%2e%2e/', 'https://lists.example/a\rb', 'https://lists.example/<script>',
                    'https://lists.example/\u202e', 'https://lists.example:0/', 'https://lists.example:65536/',
                    'https://lists.example:/', 'https://user\\@lists.example/', 'https://lists.example/ ',
                    'https://host', 'https://localhost./', 'https://a.localhost', 'https://router.home.arpa/',
                    'https://a.local.', 'https://a.internal', 'https://a.lan', 'https://metadata.azure.com',
                    'https://a.localdomain', 'https://a.corp', 'https://a.home', 'https://a.private',
                    'http://169.254.169.254', 'http://10.2.3.4', 'http://0.0.0.0', 'http://224.0.0.1',
                    'http://127.0.0.1', 'http://127.1', 'http://0177.0.0.1', 'http://0x7f000001',
                    'http://2130706433', 'http://999.0.0.1', 'http://[::1]', 'http://[::ffff:127.0.0.1]',
                    'http://[fc00::1]', 'http://[fe80::1%25en0]', 'http://[v1.host]'):
            with self.subTest(url=url), self.assertRaises(bundle.BundleError):
                bundle.parse_bundle(document(dict(ROW, url=url)))

    def test_normalization_keeps_distinct_paths_and_ports(self):
        urls = ['http://lists.example', 'http://LISTS.example:80/', 'http://lists.example:8080/a',
                'http://lists.example:8080/A', 'https://lists.example/']
        specs, duplicates = bundle.parse_bundle(document(*(dict(ROW, url=url) for url in urls)))
        self.assertEqual(specs, [urls[0], *urls[2:]])
        self.assertEqual(duplicates, 1)
