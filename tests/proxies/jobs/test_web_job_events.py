"""Authenticated, read-only event pages for the local jobs panel."""
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.proxies.jobs.test_jobs_support import FakeClock


class EventPageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        self.workbench = proxytool.Workbench(home)
        self.addCleanup(self.workbench.close)
        self.store = jobs.JobStore(self.workbench.conn, clock=FakeClock())
        self.job = self.store.submit('check', jobs.Scope('demo', 'profile', 1,
                                    filters={'note': 'PRIVATE_SCOPE'}), [], idempotency_key='PRIVATE_KEY')
        self.server = ws.ServerFixture(home)
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def request(self, **args):
        return self.client.get('/api/jobs', params={'timeline': 'page', 'id': self.job.id, **args})

    def read(self, **args):
        reply = self.request(**args)
        self.assertEqual(reply.status_code, 200, reply.text[:200])
        return reply.json()

    def test_paging_over_500_with_concurrent_append_and_legacy_cursor(self):
        for i in range(551):
            self.store.emit(self.job.id, 'job.progress', data={'n': i})
        latest = self.read(timeline='recent')
        self.assertEqual(latest['detail']['last_seq'], 553)
        self.assertNotIn('items', latest)
        page = latest['timeline']
        self.assertEqual(len(page['events']), 50)
        self.assertFalse(page['newer'])
        expected = list(range(553, 0, -1))
        self.store.emit(self.job.id, 'job.progress')
        seen = []
        while True:
            seen.extend(item['seq'] for item in page['events'])
            if not page['older']:
                break
            page = self.read(before=seen[-1])
            self.assertTrue(page['newer'])
        self.assertEqual(seen, expected)
        first = self.read(after=0)
        self.assertFalse(first['older'])
        self.assertEqual([x['seq'] for x in first['events']], list(range(50, 0, -1)))
        next_page = self.read(after=first['events'][0]['seq'])
        self.assertEqual(self.read(before=next_page['events'][-1]['seq']), first)
        self.assertEqual(self.read()['events'][0]['seq'], 554)
        legacy = self.read(timeline='', after=552)
        self.assertEqual([x['seq'] for x in legacy['events']], [553, 554])
        self.assertEqual(legacy['cursor'], 554)

    def test_filter_applies_before_paging_and_actions_are_not_leaked(self):
        for i in range(140):
            self.store.emit(self.job.id, 'item.verdict', code='OK' if i % 2 else 'HTTP_503',
                            item_id='PRIVATE_ITEM', data={'state':'done','note':'PRIVATE_NOTE'})
        self.store.emit(self.job.id, 'item.verdict', data={'state':'unreachable'})
        self.store.emit(self.job.id, 'PRIVATE_TYPE', code='PRIVATE_CODE', data={'to':'PRIVATE_STATE'})
        self.store.pause(self.job.id)
        states = self.read(event_filter='state')
        self.assertEqual([row['state'] for row in states['events']], ['paused', 'queued', 'created'])
        self.assertFalse(states['older'])
        self.assertTrue(all(r['type']=='item.verdict' for r in self.read(event_filter='verdict')['events']))
        one = self.read(event_filter='issues')
        two = self.read(event_filter='issues', before=one['events'][-1]['seq'])
        rows = one['events'] + two['events']
        self.assertEqual(len(rows), 73)
        self.assertEqual(len({r['seq'] for r in rows}), 73)
        self.assertEqual(rows[1]['type'], 'other')
        self.assertEqual(rows[1]['code'], 'UNKNOWN')
        self.assertEqual(rows[2]['state'], 'unreachable')
        self.assertTrue(all(r['code']=='HTTP_503' for r in rows[3:]))
        self.assertNotIn('PRIVATE_', json.dumps(self.read(timeline='recent')))
        self.assertNotIn('PRIVATE_', json.dumps(rows))
        self.assertEqual(self.store.job(self.job.id).state, 'paused')

    def test_bad_payloads_and_other_jobs_cannot_disclose_data(self):
        other = self.store.submit('check', jobs.Scope('other', 'profile', 1), [])
        self.store.emit(other.id, 'item.verdict', code='DNS_TIMEOUT', data={'state':'failed'})
        self.store.emit(self.job.id, 'item.verdict', data={'state': 'PRIVATE_STATE'})
        self.store.emit(self.job.id, 'item.verdict', data={'state': 'done'})
        self.workbench.conn.execute("UPDATE job_event SET data_json='bad' WHERE seq=4 AND job_id=?",
                                    (self.job.id,))
        self.workbench.conn.commit()
        data = self.read(event_filter='verdict')
        self.assertEqual([row['state'] for row in data['events']], [None, None])
        self.assertEqual(self.read(event_filter='issues')['events'], [])
        self.assertNotIn('PRIVATE_', json.dumps(data))

    def test_invalid_queries_and_missing_session(self):
        for query in ({'before': '-1'}, {'after': 'x'}, {'before': '9007199254740992'},
                      {'before': '1', 'after': '2'}, {'id': 'missing'}, {'event_filter': 'custom'},
                      {'timeline': 'invalid'}, {'id': [self.job.id, self.job.id]}, {'after': [1, 2]}):
            with self.subTest(query=query):
                self.assertEqual(self.request(**query).status_code, 400)
        reply = self.client.get('/api/jobs', params={'id': self.job.id, 'timeline':'page'},
                                headers={'X-Workbench-Token':''})
        self.assertEqual(reply.status_code, 403)
