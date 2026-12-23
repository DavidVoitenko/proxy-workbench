"""Small provider reports over synthetic read-only private stores."""
from contextlib import closing
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.proxies.providers import report as provider_report
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


SITE = 'https://service.invalid/fixture'
PROFILE = history.profile_id(SITE)
FIRST = "Київ  O'Brien"
SECOND = '東京'


class HistoryLookup(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.now = int(time.time())
        self.conn = self.store()
        self.request = dict(providers=[FIRST, SECOND], profiles=[PROFILE], sample=4)

    def store(self):
        conn = self.enterContext(closing(personal._connect(':memory:')))
        conn.execute("INSERT INTO endpoints VALUES('fixture','http://example.invalid:8000')")
        return conn

    def add(self, key, label, status='passed', *, conn=None, revision=1):
        conn = conn or self.conn
        conn.execute("INSERT INTO accesses VALUES(?,'fixture','none',NULL,?,?,NULL)",
                     (key, revision, self.now - 100))
        conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,?,?,'','',0)",
                     (key, revision, label))
        self.assertTrue(history.record(conn, key, revision, SITE, status, 21, self.now - 30, traffic_bytes=17))

    def test_select_and_decode_only_the_requested_histories_per_open_store(self):
        self.add('a', FIRST)
        self.add('b', SECOND)
        self.add('c', FIRST, 'auth_failed')
        with self.conn:
            self.conn.execute('BEGIN')
            for n in range(2000):
                self.add(f'other-{n}', f'Unrelated {n % 23}')
        self.conn.execute('PRAGMA query_only=ON')
        queries = []
        self.conn.set_trace_callback(queries.append)
        with patch.object(history, '_events', wraps=history._events) as decode:
            result = provider_report.build({'session': self.conn, 'same': self.conn}, self.request, self.now)
        self.assertEqual(decode.call_count, 3)
        self.assertEqual([r['observations'] for r in result['rows']], [2, 1])
        self.assertEqual(result['rows'][0]['errors']['proxy'], 1)
        self.assertEqual(len(queries), 2)  # schema check, then one bounded SELECT
        self.assertIn('FROM sqlite_master', queries[0])
        self.assertIn('FROM personal p', queries[1])
        self.assertIn(FIRST.replace("'", "''"), queries[1])
        self.assertIn(SECOND, queries[1])

    def test_filter_matches_unfiltered_reader_without_folding_unicode_or_internal_spaces(self):
        second = self.store()
        self.add('shared', '\u3000 ' + FIRST + '\u202f')
        self.add('shared', FIRST, 'blocked', conn=second)
        self.add('beta', '\u00a0' + SECOND + '\u2009')
        for n, label in enumerate((FIRST.lower(), FIRST.replace('  ', ' '), FIRST + '!', FIRST + '\t',
                                   ' ' * 80 + FIRST, FIRST.encode(), 'secret@example.invalid')):
            self.add(f'skip-{n}', label)
        request = dict(self.request, providers=['\u2002' + FIRST, SECOND + '\u205f'])
        stores = [self.conn, second]
        full = {c: list(history._rows(c, self.now)) for c in stores}
        with patch.object(history, '_rows', side_effect=lambda c, now, **kwargs: iter(full[c])):
            reference = provider_report.build(stores, request, self.now)
        with patch.object(history, '_events', wraps=history._events) as decode:
            result = provider_report.build(stores, request, self.now)
        self.assertEqual(result, reference)
        self.assertEqual(decode.call_count, 3)
        self.assertEqual(result['providers'], [FIRST, SECOND])
        self.assertEqual(result['rows'][0]['accesses'], 2)

    def test_unrelated_damage_is_not_decoded_and_replaced_credentials_cannot_contribute(self):
        self.add('ok', FIRST, revision=2)
        self.add('stale', SECOND)
        self.add('mismatch', SECOND)
        self.add('deleted', FIRST)
        self.add('unrelated', 'Other')
        self.conn.execute("UPDATE accesses SET access_revision=2 WHERE id IN ('mismatch','stale')")
        self.conn.execute("UPDATE personal SET revision=2 WHERE id='stale'")
        self.conn.execute("UPDATE personal SET status='delete_pending' WHERE id='deleted'")
        self.conn.execute("UPDATE personal_history SET events='broken' WHERE id!='ok'")
        result = provider_report.build([self.conn], self.request, self.now)
        self.assertEqual([row['observations'] for row in result['rows']], [1, 0])
        self.conn.execute("UPDATE personal_history SET events='broken' WHERE id='ok'")
        with self.assertRaises(ValueError):
            provider_report.build([self.conn], self.request, self.now)

    def test_provider_and_purchase_filters_intersect_without_widening_either(self):
        self.add('a', FIRST)
        self.add('b', FIRST)
        self.add('c', SECOND)
        for ids, providers, expected in ((['a', 'c'], [FIRST], ['a']), ([], [FIRST], []),
                                          (['a'], [], []), (['b'], None, ['b'])):
            with self.subTest(ids=ids, providers=providers):
                rows = history._rows(self.conn, self.now, access_ids=ids, providers=providers)
                self.assertEqual([row[0] for row in rows], expected)

    def test_invalid_provider_rejected_before_select(self):
        queries = []
        self.conn.set_trace_callback(queries.append)
        for label in ('', FIRST, 'name@secret', 'https://secret.invalid', '192.0.2.3', 'bad\x01name',
                      'bad\ud800name', 'x' * 81, None):
            with self.subTest(label=label), self.assertRaises(provider_report.ReportError) as error:
                provider_report.build([self.conn], dict(self.request, providers=[FIRST, label]), self.now)
            self.assertEqual(error.exception.code, 'invalid_providers')
        self.assertFalse(queries)

    def test_authenticated_report_reads_selected_labels_without_a_history_preload(self):
        self.add('wanted', FIRST)
        self.add('other', 'Other')
        self.conn.execute("UPDATE personal_history SET events='broken' WHERE id='other'")
        self.conn.execute('PRAGMA query_only=ON')
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            server = ServerFixture(home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: self.fail('unexpected system vault access')
        desk._db['session'] = self.conn
        with patch.object(history, '_events', wraps=history._events) as decode:
            response = server.client.post('/api/personal/provider-report', json=self.request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.json()['rows'][0]['passed'], 1)
        self.assertEqual(decode.call_count, 1)
        failure = server.client.post('/api/personal/provider-report',
                                     json=dict(self.request, providers=[FIRST, 'https://secret.invalid']))
        self.assertEqual(failure.status_code, 400)
        self.assertEqual(failure.json()['code'], 'invalid_providers')
        self.assertNotIn('secret.invalid', failure.text)
