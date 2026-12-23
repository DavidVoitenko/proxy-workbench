"""A reused worker publishes exactly the current collection, including saved attempts."""
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.workbench_support import add_candidate, store_profile


EDITED, REMOVED, EXPIRING, RECHECKED = (f'http://192.0.2.{i}:8080' for i in range(1, 5))
DETAIL = 'измерение "A" \\ path\n\t], "samples": [{"nested": true}]'


class WorkerSnapshotParityTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 1_800_000_000.0
        self.enterContext(patch.object(proxytool.time, 'time', lambda: self.now))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch.object(exportsvc, 'resolve_client_target',
                                       return_value=exportsvc.resolve_client_target(environ={})))
        self.enterContext(patch.object(proxytool, 'check_proxy', self.probe))
        self.wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.wb.conn
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)
        self.expected_proxies = {EDITED, REMOVED, EXPIRING, RECHECKED}
        with self.conn:
            store_profile(self.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}], 'attempts': 24})
            for proxy in sorted(self.expected_proxies):
                add_candidate(self.conn, proxy)
        self.worker = jobrunner.JobRunner(self.home)

    async def probe(self, proxy, config, limiter):
        samples = [dict(target=0, attempt=i, ok=True, status=200, ms=23, bytes=300,
                        trace={'steps': [DETAIL, {'detail': ['[{}]', DETAIL]}]})
                   for i in range(config['attempts'])]
        row = proxytool.summarize(proxy, samples, config)
        if proxy == EXPIRING:
            row['checked_at'] = self.now - proxytool.MIN_FRESHNESS_SECONDS + 5
        return row

    def publish(self, kind='quick_test'):
        items = ()
        if kind == 'check':
            items = jobrunner.queue_items(self.wb, self.scope.collection_id)
        elif kind == 'quick_test':
            items = [jobs.QueueItem(db.endpoint_id(RECHECKED), access_id=proxytool.PUBLIC_ACCESS_ID,
                                    access_revision=1)]
        job = self.wb.jobs().submit(kind, self.scope, items)
        root = self.home / 'exports'
        previous = proxytool.current_generation_name(root)
        report, = self.worker.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job.id, 'succeeded'), report)
        self.assertEqual(self.wb.jobs().job(job.id).state, 'succeeded')
        generation = proxytool.current_generation_name(root)
        self.assertIsNotNone(generation)
        self.assertNotEqual(generation, previous)
        actual = root / 'generations' / generation
        reference = proxytool.export(self.conn, self.scope.profile_id, self.home / 'reference',
                                     collection_id=self.scope.collection_id, profile_revision=1)
        expected = Path(reference['directory'])
        # These two files identify their own independently allocated generation.
        static = set(reference['files']) - {'status.json', 'snapshot.txt'}
        self.assertTrue({'ranked.json', 'ranked.csv'} <= static)
        for name in sorted(static):
            self.assertEqual((actual / name).read_bytes(), (expected / name).read_bytes(), name)
        rows = json.loads((actual / 'ranked.json').read_bytes())
        self.assertCountEqual([row['proxy'] for row in rows], self.expected_proxies)
        return next(row for row in rows if row['proxy'] == EDITED)

    def replace_payload_and_publish(self, payload, **encoding):
        with self.conn:
            self.conn.execute('UPDATE results SET payload=? WHERE proxy=?',
                              (json.dumps(payload, **encoding), EDITED))
        return self.publish()

    def test_queued_export_republishes_unchanged_results(self):
        original = self.publish('check')
        self.assertEqual(self.publish('export'), original)

    def test_republish_reloads_attempts_membership_and_expiry(self):
        original = self.publish('check')
        self.assertEqual(len(original['samples']), 24)
        self.assertEqual(self.publish(), original)

        # Keep the row, job, score and timestamp unchanged. Only a single
        # attempt in a different endpoint's stored measurement changes.
        raw, = self.conn.execute('SELECT payload FROM results WHERE proxy=?', (EDITED,)).fetchone()
        payload = json.loads(raw)
        payload['samples'][11]['ms'] = 97
        updated = self.replace_payload_and_publish(payload, ensure_ascii=False)
        self.assertEqual(updated['samples'], payload['samples'])

        # Move the array to the front while keeping the normal JSON encoding.
        reordered = {'samples': payload.pop('samples'), **payload}
        self.assertEqual(self.replace_payload_and_publish(reordered, ensure_ascii=False), updated)

        # Escaped Unicode, extra whitespace and another nested field with the same name.
        reordered['extra'] = {'samples': [DETAIL]}
        formatted = self.replace_payload_and_publish(reordered, indent=2, separators=(',', ' : '))
        self.assertEqual(formatted['samples'], updated['samples'])
        self.assertEqual(formatted['extra'], reordered['extra'])

        with self.conn:
            self.assertTrue(db.remove_member(self.conn, self.scope.collection_id, db.endpoint_id(REMOVED)))
        self.expected_proxies.remove(REMOVED)
        self.publish()
        self.now += 5
        self.expected_proxies.remove(EXPIRING)
        self.assertEqual(self.publish()['age_seconds'], 5)
