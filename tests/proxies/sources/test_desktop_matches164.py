"""Read completed and paused personal searches using the actual Desktop handler."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_private_api162 as fixture


class SavedResults(unittest.TestCase):
    now = fixture.PrivateJobMatches.now
    setUp = fixture.PrivateJobMatches.setUp
    read_connection = gui.App.read_connection

    def prepare(self, count, reused_from=0, *, paused=False):
        fixture.PrivateJobMatches.prepare(self, count, reused_from, desktop=True)
        self.data = self.work.data
        self._collection_find_job = self.job.id
        store = self.work.jobs()
        if paused:
            self.job = store.pause(self.job.id)
        else:
            store.start(self.job.id)
            self.job = store.finish(self.job.id)

    def report(self, action='result'):
        with patch.object(collection_find.time, 'time', return_value=self.now):
            return collection_find.handler(self, dict(action=action, job_id=self.job.id))

    def test_limit_applies_after_freshness_and_access_checks(self):
        self.prepare(500)
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            current = self.report()
        self.assertTrue(current['ok'], current)
        self.assertLessEqual(decode.call_count, 64)
        self.assertEqual([x['proxy'] for x in current['items']], self.addresses[:3])
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id="
                          "(SELECT id FROM endpoints WHERE canonical=?)", (self.addresses[0],))
        self.conn.commit()
        self.assertEqual([x['proxy'] for x in self.report()['items']], self.addresses[1:4])
        self.now += 600
        self.assertEqual(self.report()['items'], [])

    def test_paused_search_must_consider_late_reused_records(self):
        self.prepare(195, reused_from=193, paused=True)
        report = self.report()
        self.assertTrue(report['ok'], report)
        self.assertEqual([x['proxy'] for x in report['items']], self.addresses[-2:] + self.addresses[:1])
        self.assertEqual(report['reused'], 2)
        original = collection_find._results(self.work, self.conn, self.job, now=self.now)
        self.assertEqual({key: report[key] for key in original}, original)
        self.conn.execute("UPDATE profiles SET config='{}' WHERE id='personal'")
        self.conn.commit()
        self.assertEqual(self.report(), {'ok': False, 'code': 'changed'})
