"""Replace only part of a verified ranking. Compare against an independent cold reader."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, ranked_chunks as api_ranked_chunks
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000


class PartialPublication(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = NOW
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))
        self.reader = api.Exports(self.root)

    def publish(self, changes=(), *, collection='public-base'):
        rows = (dict(ws.measurement(f'http://item-{i}.invalid:8080', now=NOW, age=1,
                                    valid_for=20 if i % 4 else 6, country='DE' if i % 2 else 'FR'),
                     provider={'name': 'changed' if i in changes else 'initial', 'nested': [i, None]},
                     source_keys=['test'], network_id='private' if i in changes else 'default')
                for i in range(720))
        generated = exportsvc.write_snapshot(
            self.root, rows, scope=exportsvc.ExportScope(core.Scope(collection, ws.profile_id(), 1)),
            now=self.now, options=exportsvc.ExportOptions(readonly=False),
            client=exportsvc.resolve_client_target(environ={}))
        exportsvc.publish(generated, self.root, confirm=True)
        return generated.directory / 'ranked.json'

    def replace(self, path, raw):
        path.write_bytes(raw)
        for meta in (path.parent / 'status.json', self.root / 'current.json'):
            body = json.loads(meta.read_bytes())
            body['manifest'][path.name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            meta.write_text(json.dumps(body), encoding='utf-8')

    def check_projection(self):
        cold = api.Exports(self.root)
        self.assertEqual(self.reader.load(), cold.load())
        warm, reference = self.reader._view(), cold._view()
        self.assertEqual(warm.stability_candidates, reference.stability_candidates)
        self.assertEqual((warm.since, warm.until), (reference.since, reference.until))
        self.assertEqual([r['freshness'] for r in warm.rows], [r['freshness'] for r in reference.rows])
        self.assertEqual(self.reader._deadlines, cold._deadlines)
        self.assertEqual(self.reader._eligible, cold._eligible)
        return warm

    def test_scattered_changes_and_no_identity_or_clock_bleed(self):
        self.publish()
        first = self.check_projection()
        self.assertGreater(len(self.reader._block_index), 10)
        before = self.reader.load()
        before[0][10]['provider']['nested'].clear()
        before[0][10]['source_keys'].clear()
        first.by_country(first.fresh, ['DE'])
        original = self.reader.revision
        self.now += 3
        self.publish({2, 346, 710})
        with patch.object(api, 'public_row', wraps=api.public_row) as project:
            second = self.reader._view()
        self.assertGreater(project.call_count, 0)
        self.assertLess(project.call_count, 200)
        self.assertEqual(self.reader.revision, original + 1)
        self.assertIsNot(first._by_name, second._by_name)
        self.assertIsNone(second._countries)
        self.assertIsNot(first.rows[2], second.rows[2])
        self.assertIs(first.rows[280], second.rows[280])
        self.assertEqual(first.rows[2]['provider']['name'], 'initial')
        self.assertEqual(second.rows[2]['provider']['name'], 'changed')
        self.assertEqual(second.stability_candidates.count(0), 3)
        self.assertEqual(self.reader.load()[0][280]['age_seconds'], 4)
        self.check_projection()
        # The next publication crosses a deadline, then the clock rolls back.
        for when, changes, available in ((NOW + 5, {400}, 540), (NOW, {110}, 720), (NOW + 30, {3}, 0)):
            self.now = when
            self.publish(changes)
            current = self.check_projection()
            self.assertEqual(len(current.fresh), available)
        self.assertEqual(len(first.fresh), 720)

    def test_scope_and_explicit_generation_block_cross_publication_reuse(self):
        self.publish()
        self.reader.load()
        self.publish({200}, collection='different')
        with patch.object(api, 'public_row', wraps=api.public_row) as build:
            self.reader.load()
        self.assertEqual(build.call_count, 720)
        self.check_projection()
        path = self.publish({300})
        self.replace(path, path.read_bytes().replace(b'{"proxy":', b'{"generation":"old","proxy":', 1))
        self.check_projection()
        self.assertFalse(self.reader._block_index)
        self.assertIsNone(self.reader._verified_ranking)

    def test_every_manifest_member_checked_even_when_some_rows_match(self):
        for name in ('ranked.json', 'proxies.txt'):
            self.publish()
            self.reader.load()
            path = self.publish({711}).with_name(name)
            raw = path.read_bytes()
            self.assertIn(b'item-710.', raw)
            path.write_bytes(raw.replace(b'item-710.', b'item-bad.'))
            rows, status = self.reader.load()
            self.assertEqual((rows, status['reader_detail']), ([], 'E_STATE_SNAPSHOT_MANIFEST'))
            self.assertFalse(self.reader._block_index)
            with patch.object(exportsvc, 'load_snapshot', side_effect=AssertionError('reloaded unchanged files')):
                self.assertEqual(self.reader.load()[0], [])
            path.write_bytes(raw)
            self.check_projection()

    def test_exact_reissue_repairs_missing_companion_and_rechecks_every_member(self):
        self.publish()
        self.reader.load()
        folder = self.publish().parent
        first, second = folder / 'proxies.txt', folder / 'ranked.csv'
        original, table = first.read_bytes(), second.read_bytes()
        first.unlink()
        self.assertEqual(self.reader.load()[1]['reader_detail'], 'E_STATE_SNAPSHOT_MANIFEST')
        second.write_bytes(b'changed')
        first.write_bytes(original)
        self.assertEqual(self.reader.load()[1]['reader_detail'], 'E_STATE_SNAPSHOT_MANIFEST')
        second.write_bytes(table)
        self.check_projection()

    def test_stream_fallback_after_a_match_does_not_skip_projection(self):
        self.publish()
        self.reader.load()
        path = self.publish({710})
        raw = path.read_bytes()
        # Valid JSON, outside the streaming writer's framing.
        self.replace(path, raw.rstrip(b'\n'))
        with patch.object(api, 'public_row', wraps=api.public_row) as project:
            rows, _ = self.reader.load()
        self.assertEqual(project.call_count, 720)
        self.assertFalse(self.reader._block_index)
        self.assertEqual(len(rows), 720)
        self.check_projection()
        path = self.publish({5})
        self.reader.load()
        path = self.publish({700})
        raw = path.read_bytes()
        self.replace(path, raw[:-5] + b'???]\n')
        rows, status = self.reader.load()
        self.assertEqual((rows, status['reader_state']), ([], 'broken'))
        self.assertFalse(self.reader._block_index)

    def test_bounded_index_never_loses_the_unindexed_tail(self):
        with patch.object(api_ranked_chunks, '_MAX_BLOCKS', 3):
            self.publish()
            self.reader.load()
            self.assertEqual(len(self.reader._block_index), 3)
            self.publish({700})
            self.assertEqual(self.check_projection().rows[700]['provider']['name'], 'changed')
            self.assertEqual(len(self.reader._block_index), 3)
