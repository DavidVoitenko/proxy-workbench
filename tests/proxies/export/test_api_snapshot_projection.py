"""API summaries must agree with the complete, verified published measurements."""
import hashlib
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws


NOW = 1_800_000_000
TEXT = 'Проверка "samples": [{"proxy":"не адрес"}], скобки ]}, обратная черта \\\\ и перенос\n\u2028'


def measurement(i):
    proxy = f'http://192.0.2.1:{10000 + i}'
    samples = [dict(target=n % 2, attempt=n // 2 + 1, ok=n % 5 != 0, ms=i + n,
                    trace={'samples': [i, {'detail': TEXT * 2}], 'checked_at': [None, n]})
               for n in range(24)]
    row = ws.measurement(proxy, now=NOW, age=20, valid_for=5 if i % 29 == 0 else 600,
                         country='DE' if i % 2 else 'FR', samples=samples)
    row.update(endpoint_id=f'endpoint-{i}', source_keys=[f'источник-{i}', TEXT],
               provider=f'Провайдер {i} {TEXT}', speed={'mbps': i / 2},
               anonymity={'level': 'anonymous'}, history={'passes': i % 5, 'checks': 5},
               reputation={'status': 'clean', 'dnsbl': [{'status': 'listed', 'zone': 'zone.invalid'}]})
    if i % 3 == 0:
        return {'samples': samples, **row}
    if i % 3 == 1:
        row['samples'] = row.pop('samples')
    return row


class SnapshotProjectionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(api.time, 'time', lambda: NOW))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.reader = api.Exports(self.home)

    def publish(self, records):
        scope = exportsvc.ExportScope(identity=core.Scope('public-base', ws.profile_id(), 1))
        artifact = exportsvc.write_snapshot(self.home, records, scope=scope, now=NOW,
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, self.home, confirm=True)
        return artifact.directory

    def replace_ranked(self, directory, raw, *, update_manifest):
        (directory / 'ranked.json').write_bytes(raw)
        if update_manifest:
            entry = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            for path in (directory / 'status.json', self.home / 'current.json'):
                metadata = json.loads(path.read_bytes())
                metadata['manifest']['ranked.json'] = entry
                path.write_bytes(json.dumps(metadata).encode())

    def check_projection(self, records, directory):
        compact, status = self.reader.load()
        self.assertEqual(status['reader_state'], 'ok')
        self.assertEqual(status['generation'], directory.name)
        # Read the full snapshot *after* the API, to catch shared or mutated rows.
        snapshot = exportsvc.load_snapshot(self.home, now=NOW)
        self.assertEqual(len(snapshot.rows), len(records))
        for original, stored in zip(records, snapshot.rows):
            self.assertEqual(stored['samples'], original['samples'])
        fresh = [row for row in snapshot.rows if row['valid_until'] > NOW]
        self.assertEqual((len(compact), status['available']), (len(fresh), len(fresh)))
        for item, stored in zip(compact, fresh):
            self.assertEqual(item, api.public_row(stored, now=NOW))

    def test_large_publications_with_nested_attempts_and_different_json_layouts(self):
        records = [measurement(i) for i in range(320)]
        first = self.publish(records)
        self.check_projection(records, first)
        # The next generation deliberately reuses addresses but reverses the order,
        # changes public fields and puts several lines inside each JSON object.
        changed = [dict(row, provider='Новый ' + row['provider']) for row in reversed(records)]
        second = self.publish(changed)
        earlier_layout = json.dumps(json.loads((second / 'ranked.json').read_bytes()),
                                    ensure_ascii=True, indent=2, sort_keys=True).replace('\n', '\r\n')
        self.replace_ranked(second, earlier_layout.encode(), update_manifest=True)
        self.check_projection(changed, second)

    def test_omitted_attempts_still_require_valid_json_and_a_matching_manifest(self):
        directory = self.publish([measurement(i) for i in range(300)])
        self.assertTrue(self.reader.load()[0])
        raw = (directory / 'ranked.json').read_bytes()
        prefix, marker, suffix = raw.rpartition(b'"attempt": 12')
        self.assertTrue(marker)
        # A valid change to a non-public field must invalidate the cached generation.
        self.replace_ranked(directory, prefix + marker + b'3' + suffix, update_manifest=False)
        with self.assertRaises(exportsvc.ExportError) as caught:
            exportsvc.load_snapshot(self.home)
        self.assertEqual(caught.exception.code, 'E_STATE_SNAPSHOT_MANIFEST')
        self.check_refusal()

        # With matching checksums, neither an error inside a skipped array nor
        # a non-object after valid records may yield a partial page.
        for broken in (prefix + b'"attempt": ?' + suffix, raw.rstrip()[:-1] + b',null]'):
            self.replace_ranked(directory, raw, update_manifest=True)
            self.assertTrue(self.reader.load()[0])
            self.replace_ranked(directory, broken, update_manifest=True)
            with self.assertRaises((ValueError, exportsvc.ExportError)):
                exportsvc.load_snapshot(self.home)
            self.check_refusal()

    def check_refusal(self):
        rows, status = self.reader.load()
        self.assertEqual(rows, [])
        self.assertEqual((status['reader_state'], status['state'], status['available']), ('broken', 'error', 0))
