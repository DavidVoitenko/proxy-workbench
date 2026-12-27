"""Addresses that failed are in Results with the reason, and an own list is checked without sources."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import itertools
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web import result_pages as pages
from tests.support import web_support as ws

GOOD, DEAD, SLOW, OTHER = (f'http://192.0.2.{n}:80' for n in range(1, 5))


class Site(BaseHTTPRequestHandler):
    """The checked page, and also a proxy that opens it."""

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'ok')

    def log_message(self, *args):
        pass


class OwnList(unittest.TestCase):
    def serve(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
        threading.Thread(target=server.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f'http://127.0.0.1:{server.server_port}'

    def dead(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            return f'http://127.0.0.1:{sock.getsockname()[1]}'

    def test_find_and_check_reads_the_chosen_list_and_shows_what_failed(self):
        fixture = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(fixture.close)
        client = fixture.client
        client.timeout = 60
        works, dead = [self.serve() for _ in range(2)], self.dead()
        chosen = client.post('/api/collections', json=dict(name='Mine')).json()['collection']
        settings = client.get('/api/settings').json()
        settings.update(collection=chosen, use_sources=False, proxies='', attempts=1, timeout=5, targets=[dict(
            settings['targets'][0], name='Local', url=self.serve() + '/', contains=None)])
        # An empty list has nothing to check, and the answer is still a clear one.
        refused = client.post('/api/start', json=dict(action='run', settings=settings))
        self.assertEqual((refused.status_code, refused.json()['error']),
                         (400, 'Включите источники или добавьте свой список прокси.'))
        client.post('/api/collections/members', json=dict(collection=chosen, proxies=[*works, dead])).raise_for_status()
        started = client.post('/api/start', json=dict(action='run', settings=settings))
        self.assertEqual(started.status_code, 200, started.text)
        deadline = time.monotonic() + 90
        while client.get('/api/state').json()['running'] and time.monotonic() < deadline:
            time.sleep(.2)
        failed = client.get('/api/results', params=dict(view='failed')).json()
        self.assertEqual([(row['proxy'], row['error']) for row in failed['rows']], [(dead, 'UNREACHABLE')])
        self.assertEqual({key: value for key, value in failed['counts'].items() if value}, dict(all=3, fresh=2, failed=1))
        every = client.get('/api/results', params=dict(view='all')).json()
        self.assertCountEqual([row['proxy'] for row in every['rows']], [*works, dead])


class FailedRows(unittest.TestCase):
    def setUp(self):
        rows = [ws.measurement(GOOD, country='DE'),
                dict(ws.measurement(DEAD, error='UNREACHABLE', country='DE'), published=False),
                dict(ws.measurement(SLOW, error='TIMEOUT', country='US'), published=False),
                dict(ws.measurement(OTHER, reliability=.4), published=False)]
        self.home = ws.build_data(rows, case=self)
        self.fixture = ws.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)
        self.app, self.client = self.fixture.app, self.fixture.client

    def table(self, **query):
        reply = self.client.get('/api/results', params=query)
        self.assertEqual(reply.status_code, 200, reply.text)
        return reply.json()

    def test_counts_are_the_same_on_every_tab_and_only_failures_are_added(self):
        for view, addresses in (('fresh', [GOOD]), ('failed', [DEAD, SLOW]), ('all', [GOOD, DEAD, SLOW]), ('rejected', [])):
            with self.subTest(view):
                page = self.table(view=view, explain=1)
                self.assertCountEqual([row['proxy'] for row in page['rows']], addresses)
                self.assertEqual({key: value for key, value in page['counts'].items() if value}, dict(all=3, fresh=1, failed=2))
                self.assertEqual(page['filter_stats']['in_scope'], 3)

    def test_filters_apply_to_failures_too(self):
        for query, addresses in ((dict(country='DE'), [DEAD]), (dict(q='2.3'), [SLOW]), (dict(protocol='socks5'), []),
                                 (dict(protocol='http'), [DEAD, SLOW]), (dict(collection='none'), None)):
            with self.subTest(query):
                if addresses is None:
                    self.assertEqual(self.client.get('/api/results', params=dict(query, view='failed')).status_code, 400)
                    continue
                for view in ('failed', 'fresh'):
                    self.assertEqual(self.table(view=view, **query)['counts']['failed'], len(addresses), view)
                self.assertCountEqual([row['proxy'] for row in self.table(view='failed', **query)['rows']], addresses)

    def test_the_next_page_does_not_look_at_every_failed_address_again(self):
        with closing(sqlite3.connect(self.home / 'proxies.sqlite3')) as conn, conn:
            for number in range(1500):
                ws.support.store_result(conn, (ws.profile_id(), address := f'socks5://198.51.100.{number % 250}:{number + 1}',
                                               json.dumps(ws.measurement(address, error='TIMEOUT'))))
        queries = [dict(explain=1, regions=1, view=view, **more) for view in ('fresh', 'stale', 'rejected')
                   for more in ({}, dict(sort='quality'), dict(protocol='http'), dict(protocol='socks5'), dict(q='2.1'),
                                dict(country='DE'), dict(collection='public-base'), dict(detail_tokens=1))]

        def tables():
            return [dict({key: page[key] for key in ('counts', 'total', 'regions', 'filter_stats')},
                         rows=[row['proxy'] for row in page['rows']])
                    for page in (self.table(**query) for query in queries)]
        plain = tables()
        with patch.object(self.app._failure_pages, 'minimum', 1):
            for turn in ('first', 'again'):
                self.assertEqual(tables(), plain, turn)
            reader, steps = self.app._failure_pages, []
            reader.saved = None
            for _ in range(2):
                seen = []
                reader.conn.set_progress_handler(lambda: seen.append(1) and None, 100)
                self.assertEqual(self.table()['counts']['failed'], 1502)
                steps.append(len(seen))
            self.assertLess(steps[1] * 10, steps[0])
            with closing(sqlite3.connect(self.home / 'proxies.sqlite3')) as conn, conn:
                conn.execute('DELETE FROM results WHERE proxy=?', (DEAD,))
            self.assertEqual(self.table()['counts']['failed'], 1501)

    def test_a_cleanup_closes_the_table_before_it_deletes_the_file(self):
        """Windows does not delete a file that is still open."""
        from proxy_workbench.base.storage import db as schema
        with patch.object(self.app._failure_pages, 'minimum', 1):
            self.table()
        reader, delete = self.app._failure_pages, schema.cleanup
        self.assertIsNotNone(reader.conn)

        def cleanup(*args, **options):
            self.assertIsNone(reader.conn)
            return delete(*args, **options)
        with patch.object(schema, 'cleanup', cleanup):
            reply = self.client.post('/api/maintenance/cleanup', json={})
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertIn('proxies.sqlite3', reply.json()['removed'])
        self.assertEqual(self.table()['rows'], [])

    def test_a_failure_of_another_list_stays_out(self):
        with closing(sqlite3.connect(self.home / 'proxies.sqlite3')) as conn, conn:
            conn.execute("UPDATE results SET payload=json_set(payload,'$.collection_id','other') WHERE proxy=?", (DEAD,))
        self.assertEqual([row['proxy'] for row in self.table(view='failed')['rows']], [SLOW])
        self.assertEqual(self.table(view='fresh')['counts']['failed'], 1)

    def test_details_and_marks_work_and_a_hidden_address_stays_hidden(self):
        page = self.table(view='failed', detail_tokens=1)
        row = next(row for row in page['rows'] if row['proxy'] == DEAD)
        reply = self.client.post('/api/result-detail', json=dict(proxy=DEAD, detail_token=row['detail_token'], query={}))
        self.assertEqual((reply.status_code, reply.json()['error']), (200, 'UNREACHABLE'), reply.text)
        with self.assertRaises(ValueError):
            self.app.detail(OTHER)
        self.assertEqual(self.app.resolve_scope(dict(scope='all_matching', query=dict(view='failed', sort='quality'),
                                                     scope_digest=self.table(view='failed', sort='quality')['scope_digest'])),
                         [row['proxy'] for row in self.table(view='failed', sort='quality')['rows']])

    def test_the_fast_count_agrees_with_the_full_decision(self):
        values = dict(check_passed=(None, True, False, 1), error=(None, '', 'TIMEOUT'), error_code=(None, 'X'),
                      min_target_reliability=(None, 0, 0.0, .5, '0', False), collection_id=(None, 'other', 'mine'))
        with closing(sqlite3.connect(':memory:')) as conn:
            sql = f'SELECT {pages._FAILED_SQL} FROM (SELECT ? AS payload, ? AS proxy)'
            for choice in itertools.product(*values.values()):
                for present in (lambda value: value is not None, lambda value: True):
                    row = dict({key: value for key, value in zip(values, choice) if present(value)}, proxy=DEAD)
                    found = conn.execute(sql, ('mine', 'mine', json.dumps(row), DEAD)).fetchone()[0]
                    if row.get('min_target_reliability') == '0':
                        continue        # A number written as text is decided by the full path only.
                    self.assertEqual(bool(found), pages.failed_check(row, 'mine'), row)
                    # A payload of another address says nothing about this one.
                    self.assertFalse(conn.execute(sql, ('mine', 'mine', json.dumps(row), GOOD)).fetchone()[0])


if __name__ == '__main__':
    unittest.main()
