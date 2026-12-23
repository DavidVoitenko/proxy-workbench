"""Restart between an independent receiver commit and the sender's receipt."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


class InterruptedReceiptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.receiver = self.home / 'receiver.sqlite3'
        with closing(sqlite3.connect(self.receiver)) as db:
            db.execute('CREATE TABLE applied(event_id TEXT PRIMARY KEY, exported INTEGER)')
        self.requests = []
        self.enterContext(patch.object(events, '_endpoint', return_value=object()))
        self.enterContext(patch.object(events, '_post', self.receive))
        self.enterContext(patch.object(events, '_log'))
        self.enterContext(patch.object(events.time, 'sleep', side_effect=KeyboardInterrupt))

    def publish(self, count):
        artifact = exportsvc.write_snapshot(self.root, rows(count), scope=scope(), now=NOW,
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, self.root, confirm=True)
        return hashlib.sha256(artifact.generation.encode('ascii')).hexdigest()

    def receive(self, endpoint, body, key, reply):
        self.requests.append(key)
        with closing(sqlite3.connect(self.receiver)) as db, db:
            db.execute('INSERT INTO applied VALUES(?,?) ON CONFLICT(event_id) DO NOTHING',
                       (key, body['exported']))
            self.assertEqual(db.execute('SELECT exported FROM applied WHERE event_id=?',
                                        (key,)).fetchone(), (body['exported'],))
        return 204

    def send(self, *args):
        return events.main(['--data', str(self.home), '--send', *args])

    def interrupt_receipt(self):
        first = self.publish(1)
        with patch.object(events, '_record', side_effect=sqlite3.OperationalError('journal full')):
            self.assertEqual(self.send(), 2)
        self.assertEqual(self.requests, [first])
        self.assertIsNone(events._report(self.home, 10)['confirmed'])
        return first

    def test_interrupted_first_attempt_resumes_before_equal_time_successors(self):
        first = self.interrupt_receipt()
        second, third = self.publish(0), self.publish(1)
        self.assertEqual(self.send(), 130)
        self.assertEqual(self.requests, [first, first, second, third])
        with closing(sqlite3.connect(self.receiver)) as db:
            self.assertEqual(db.execute('SELECT * FROM applied ORDER BY rowid').fetchall(),
                             [(first, 1), (second, 0), (third, 1)])
        report = events._report(self.home, 10)
        self.assertEqual(report['confirmed']['event_id'], third)
        self.assertEqual([row['event_id'] for row in report['outcomes']], [first, second, third])
        self.assertEqual(self.send(), 130)
        self.assertEqual(len(self.requests), 4)

    def test_manual_delivery_of_newer_publication_prevents_old_replay(self):
        first = self.interrupt_receipt()
        newest = self.publish(0)
        self.assertEqual(self.send('--once'), 0)
        self.assertEqual(self.send(), 130)
        self.assertEqual(self.requests, [first, newest])
        self.assertEqual(events._report(self.home, 10)['confirmed']['event_id'], newest)

    def test_conflicting_pending_identity_stops_before_receiver(self):
        first = self.interrupt_receipt()
        with closing(sqlite3.connect(self.home / events.JOURNAL)) as db, db:
            db.execute('UPDATE delivery SET published_at=? WHERE event_id=?', (NOW + 1, first))
        self.assertEqual(self.send('--once'), 2)
        self.assertEqual(self.requests, [first])
        self.assertIsNone(events._report(self.home, 10)['confirmed'])
