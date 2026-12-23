"""Read-only local delivery diagnostics, with no receiver or network."""
from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


class DeliveryDiagnosis(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.journal = self.home / events.JOURNAL
        self.enterContext(patch.object(events.time, 'time', return_value=NOW))
        self.enterContext(patch.object(events, '_endpoint', side_effect=AssertionError('endpoint lookup')))
        self.enterContext(patch.object(events, '_post', side_effect=AssertionError('network')))

    def publish(self, keep=3, stopped=False):
        root = self.home / 'exports'
        artifact = exportsvc.write_snapshot(
            root, rows(), scope=scope(), now=NOW,
            run_state=dict(stop_reason='stopped') if stopped else None,
            options=exportsvc.ExportOptions(readonly=False, keep_generations=keep))
        exportsvc.publish(artifact, root, confirm=True)
        return events._event_id(artifact.generation)

    def confirm(self, key):
        with closing(sqlite3.connect(self.journal)) as db, db:
            events._open_journal(db)
            db.execute('INSERT INTO delivery VALUES(?,?,?,1,204,?)', (key, NOW, NOW, NOW))
            db.execute('INSERT INTO confirmed VALUES(1,?,?,204,NULL)', (key, NOW))

    def inspect(self, code=0, mode='--diagnose'):
        def files():
            return {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        before = files()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(events.main(['--data', str(self.home), mode]), code)
        self.assertEqual(files(), before)
        for marker in ('203.0.113.', 'http://', str(self.home), '.generation-', 'CANARY'):
            self.assertNotIn(marker, out.getvalue())
        return json.loads(out.getvalue())

    def test_no_journal_uses_only_active_publication(self):
        self.assertEqual(self.inspect()['queue']['pending'], 0)
        self.publish()
        self.publish()
        report = self.inspect()
        self.assertEqual(report['journal'], 'missing')
        self.assertEqual(report['queue'], dict(retained=2, newer=None, pending=1, window_gap=None,
                                               retry_at=None, gap_recorded=False))

    def test_equal_times_pending_retry_and_missing_anchor(self):
        first = self.publish()
        self.confirm(first)
        self.assertEqual(self.inspect()['queue']['pending'], 0)
        second = self.publish()
        self.publish(stopped=True)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute('INSERT INTO delivery VALUES(?,?,?,1,NULL,NULL)', (second, NOW, NOW))
            db.execute('INSERT INTO backoff VALUES(1,1,?,503)', (NOW + 90,))
        report = self.inspect()
        self.assertEqual(report['confirmed']['event_id'], first)
        self.assertEqual(report['queue'], dict(retained=3, newer=2, pending=1, window_gap=False,
                                               retry_at=NOW + 90, gap_recorded=False))
        self.publish(keep=1)
        with closing(sqlite3.connect(self.journal)) as db, db:
            events._record(db, 'superseded', second)
        with patch.object(events.time, 'time', return_value=NOW + 100):
            self.assertEqual(self.inspect()['queue'], dict(retained=1, newer=None, pending=1,
                                                          window_gap=True, retry_at=None, gap_recorded=True))

    def test_corruption_and_untrusted_id_are_never_echoed(self):
        self.confirm('http://CANARY')
        expected = dict(result='diagnose', journal='journal_corrupt')
        self.assertEqual(self.inspect(2), expected)
        self.assertIsNone(self.inspect(mode='--status')['confirmed']['event_id'])
        self.journal.write_bytes(b'CANARY' * 40)
        self.assertEqual(self.inspect(2), expected)

    def test_legacy_journal_and_expired_cursor_are_not_migrated(self):
        first = self.publish()
        self.publish()
        self.publish()
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute(events._CREATE[0])
            db.execute('INSERT INTO delivery VALUES(?,?,?,1,204,?)', (first, NOW, NOW-3610, NOW-3610))
        report = self.inspect()
        self.assertEqual(report['journal'], 'legacy')
        self.assertEqual((report['queue']['newer'], report['queue']['pending']), (2, 1))
