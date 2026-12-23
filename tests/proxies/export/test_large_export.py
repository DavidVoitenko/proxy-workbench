"""Saved-result publication keeps row order and never stages an entire second ranking."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as es
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
SCOPE = es.ExportScope(core.Scope('fixture', 'profile', 1))


class LargeExport(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.client = es.ResolvedClientTarget(es.singbox_target('1.10.0'), source='options')

    def write(self, rows, **options):
        return es.write_snapshot(self.home, rows, scope=SCOPE, client=self.client, now=NOW,
                                 options=es.ExportOptions(readonly=False, **options))

    @staticmethod
    def rows(count):
        for i in range(count):
            protocol = ('http', 'https', 'socks5', 'socks4')[i % 4]
            # Each adjacent pair shares a host and port. Only hostport.txt coalesces them.
            yield dict(proxy=f'{protocol}://192.0.2.1:{10000 + i // 2}', country='DE', score=count - i,
                       provider='Тест, "сеть"\nline', checked_at=NOW - 20, valid_until=NOW + 200,
                       samples=[dict(attempt=1, target=0, ok=True, status=200, detail='sample' * 40)],
                       password='PRIVATE', direct_auth_uri='http://PRIVATE@192.0.2.1:8080')

    def test_both_rankings_are_written_before_last_input_and_match_public_renderers(self):
        count = 5000

        def source():
            for i, row in enumerate(self.rows(count)):
                if i == count - 1:
                    generation, = (self.home / 'generations').iterdir()
                    for name in ('ranked.json', 'ranked.csv'):
                        self.assertGreater((generation / name).stat().st_size, 0)
                    self.assertFalse((generation / 'status.json').exists())
                    self.assertIsNone(es.read_pointer(self.home))
                yield row

        artifact = self.write(source())
        expected = es.attach_admission(self.rows(count), None)
        files = {'ranked.json': es.render_json(expected), 'ranked.csv': es.render_csv(expected),
                 'hostport.txt': es.render_hostport(expected), 'proxies.txt': es.render_txt(expected)}
        self.assertEqual(len(files['hostport.txt'].splitlines()), count // 2)
        for name, text in files.items():
            raw = (artifact.directory / name).read_bytes()
            self.assertEqual(raw, text.encode('utf-8'), name)
            self.assertEqual(artifact.manifest[name], dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        for name in artifact.files:
            self.assertNotIn(b'PRIVATE', (artifact.directory / name).read_bytes(), name)
        es.publish(artifact, self.home, confirm=True)
        self.assertEqual([row['proxy'] for row in es.load_snapshot(self.home, now=NOW).rows],
                         [row['proxy'] for row in expected])

    def test_limited_compatibility_counts_unique_pairs_once(self):
        rows = list(self.rows(100))
        rows += rows[:80]
        for row in rows:
            row['access_id'] = 'fixture'
        expected = {}
        for fmt in ('txt', 'json', 'csv', 'protocol', 'proxychains', 'pac', 'clash', 'singbox'):
            for item in es.compat_report(rows, fmt).unsupported:
                expected.setdefault((fmt, item.proxy), item.as_dict())
        for limit in (0, 7, len(expected) + 1):
            report = self.write(rows, unsupported_limit=limit).status.as_dict()['compat']
            self.assertEqual(report['unsupported_total'], len(expected))
            self.assertEqual(report['unsupported'], list(expected.values())[:limit])

    def test_empty_iterator_preserves_empty_error_policy(self):
        with self.assertRaises(es.ExportError) as caught:
            self.write(iter(()), empty_policy=es.EMPTY_ERROR)
        self.assertEqual(caught.exception.code, 'E_STATE_NO_PROXIES')
        self.assertEqual(list((self.home / 'generations').iterdir()), [])

    def test_top_does_not_consume_the_tail(self):
        def source():
            yield from self.rows(4)
            self.fail('input beyond top was consumed')
        artifact = self.write(source(), top=4)
        self.assertEqual(len(json.loads((artifact.directory / 'ranked.json').read_bytes())), 4)

    def test_incomplete_stream_and_name_collision_preserve_active_generation(self):
        original = self.write(list(self.rows(2)))
        es.publish(original, self.home, confirm=True)
        previous = (self.home / es.POINTER_NAME).read_bytes()

        def invalid():
            yield from self.rows(1200)
            yield {'proxy': 'http://user:PRIVATE@192.0.2.1:bad-port'}

        with self.assertRaises(es.ExportError) as caught:
            self.write(invalid())
        self.assertNotIn('PRIVATE', str(caught.exception))
        with patch.object(es, 'generation_name', return_value=original.generation):
            with self.assertRaises(FileExistsError):
                self.write(list(self.rows(1)))
        self.assertEqual(list((self.home / 'generations').iterdir()), [original.directory])
        self.assertEqual((self.home / es.POINTER_NAME).read_bytes(), previous)
        self.assertEqual(es.load_snapshot(self.home, now=NOW).generation, original.generation)
