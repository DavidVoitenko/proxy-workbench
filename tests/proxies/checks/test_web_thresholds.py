"""Opt-in threshold analysis on the same saved rows as target health."""
from contextlib import closing
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


ROUTE = '/api/results/target-health'
NOW = 1_800_000_000
OUTCOMES = ('passed', 'failed', 'unknown')


def row(index, *patterns, **fields):
    # Each pattern describes one target. Question marks leave numbered holes.
    samples = [dict(target=i, attempt=j, ok=mark == '+', error='PRIVATE-details')
               for i, pattern in enumerate(patterns) for j, mark in enumerate(pattern, 1) if mark != '?']
    record = ws.measurement(f'http://item{index:03}.invalid:8080', now=NOW, samples=samples)
    return dict(record, note='PRIVATE-note', **fields)


def level(k, overall, first, second, *, gained=0, lost=0):
    targets = [dict(target=i, **dict(zip(OUTCOMES, values))) for i, values in enumerate((first, second))]
    return dict(required=k, **dict(zip(OUTCOMES, overall)), gained=gained, lost=lost, targets=targets)


class WebThresholdTests(unittest.TestCase):
    def start(self, rows):
        self.home = ws.build_data(rows, now=NOW)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app
        self.enterContext(patch.object(gui.time, 'time', return_value=NOW))

    def ticket(self, mode='all', view='all', **filters):
        query = dict(view=view, **filters)
        response = self.client.post('/api/results/query', json=dict(query=query))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return dict(mode=mode, query=query, scope_digest=response.json()['scope_digest'], thresholds=True)

    def health(self, body, status=200, **options):
        response = self.client.post(ROUTE, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', '.invalid', 'example.com', 'example.org', ws.profile_id(),
                        body['scope_digest'], str(self.home), 'Traceback', 'sqlite3.'):
            self.assertNotIn(private, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            self.assertNotIn('thresholds', data)
            return data
        keys = {'mode', 'rows', 'addresses', 'aborted_rows', 'invalid_samples', 'targets'}
        if body.get('thresholds'):
            keys.add('thresholds')
        self.assertEqual(set(data), keys)
        stats = data.get('thresholds')
        if stats is not None:
            self.assertEqual(set(stats), {'attempts', 'required', 'complete', 'partial', 'empty',
                                          'invalid', 'unnumbered', 'levels'})
            for key in stats.keys() - {'levels'}:
                self.assertIs(type(stats[key]), int)
                self.assertGreaterEqual(stats[key], 0)
            self.assertEqual(stats['complete'] + stats['partial'] + stats['empty'], data['rows'])
            self.assertEqual(len(stats['levels']), stats['attempts'])
            for k, item in enumerate(stats['levels'], 1):
                self.assertEqual(set(item), {'required', 'gained', 'lost', 'targets', *OUTCOMES})
                self.assertEqual(item['required'], k)
                for key in ('gained', 'lost'):
                    self.assertIs(type(item[key]), int)
                    self.assertTrue(0 <= item[key] <= data['rows'])
                self.assertEqual(len(item['targets']), len(data['targets']))
                for index, target in enumerate(item['targets']):
                    self.assertEqual(set(target), {'target', *OUTCOMES})
                    self.assertEqual(target['target'], index)
                for counts in [item, *item['targets']]:
                    self.assertTrue(all(type(counts[key]) is int and counts[key] >= 0 for key in OUTCOMES))
                    self.assertEqual(sum(counts[key] for key in OUTCOMES), data['rows'])
        return data

    def test_only_certain_transitions_count_even_after_early_stop(self):
        self.start([
            row(1, '+++', '+++'), row(2, '++-', '++-'), row(3, '+--', '+++'),
            row(4, '---', '++?', aborted=True), row(5, '++?', '++?'),
            row(6, '+??', '+?-'), row(7, '--?', '???', aborted=True),
            row(8, '???', '???'), row(9, '?++', '??+'),
        ])
        result = self.health(self.ticket(min_success='0.6666666667'))
        self.assertEqual(result['aborted_rows'], 2)
        self.assertEqual(result['thresholds'], dict(
            attempts=3, required=2, complete=3, partial=5, empty=1, invalid=0, unnumbered=0,
            levels=[
                level(1, (6, 1, 2), (6, 1, 2), (7, 0, 2), gained=1),
                level(2, (3, 3, 3), (4, 3, 2), (5, 0, 4)),
                level(3, (1, 5, 3), (1, 4, 4), (2, 2, 5), lost=1),
            ]))
        for minimum, required, gains, losses in (
                (0, 1, [0, 0, 0], [0, 1, 3]), (1, 3, [3, 1, 0], [0, 0, 0])):
            stats = self.health(self.ticket(min_success=minimum))['thresholds']
            self.assertEqual(stats['required'], required)
            self.assertEqual([item['gained'] for item in stats['levels']], gains)
            self.assertEqual([item['lost'] for item in stats['levels']], losses)

    def test_discarded_attempts_and_legacy_samples_do_not_fill_slots_or_change_old_counts(self):
        first = dict(target=0, attempt=1, ok=True)
        invalid = [first, dict(first, ok=False), first,  # All three copies conflict.
                   dict(first, attempt=2), dict(first, attempt=2, ok=1),
                   dict(first, attempt=True), dict(first, attempt=0), dict(first, target=True),
                   dict(first, target=2), dict(first, attempt=3, evidence='tcp_open'), None]
        legacy = [dict(target=0, ok=True), dict(target=1, ok=False)]
        self.start([
            row(1, samples=invalid + legacy + [dict(first, attempt=4)]),
            row(2, '+++', '+++', mode='tcp'), row(3, samples={'PRIVATE-key': 1}),
            row(4, samples=None, aborted=True), row(5, samples=[dict(first, target=1, attempt=3)]),
        ])
        ticket = self.ticket()
        result = self.health(ticket)
        stats = result.pop('thresholds')
        self.assertEqual(result, self.health(dict(ticket, thresholds=False)))
        del ticket['thresholds']
        self.assertEqual(result, self.health(ticket))
        self.assertEqual(result['invalid_samples'], len(invalid) + 6 + 1)
        self.assertEqual([item['attempts'] for item in result['targets']], [2, 2])
        self.assertEqual(stats, dict(
            attempts=3, required=2, complete=0, partial=1, empty=4, invalid=len(invalid) + 6 + 1 + 1,
            unnumbered=2, levels=[
                level(1, (0, 0, 5), (0, 0, 5), (1, 0, 4)),
                level(2, (0, 0, 5), (0, 0, 5), (0, 0, 5)),
                level(3, (0, 0, 5), (0, 0, 5), (0, 0, 5)),
            ]))

    def test_same_address_revisions_never_supply_each_others_missing_attempts(self):
        first = row(1, '+++', '???')
        self.start([first])
        with closing(sqlite3.connect(self.path)) as conn, conn:
            fixture.store_result(conn, (ws.profile_id(), first['proxy'], row(1, '???', '+++')), access_revision=2)
        data = self.health(self.ticket())
        self.assertEqual((data['rows'], data['addresses']), (2, 1))
        self.assertEqual(data['thresholds']['partial'], 2)
        for k, item in enumerate(data['thresholds']['levels'], 1):
            self.assertEqual(item, level(k, (0, 0, 2), (1, 0, 1), (1, 0, 1)))

    def test_authenticated_strict_flag_and_scoped_table_rows_across_pages(self):
        rows = [row(i, '+++', '+++') for i in range(1, 65)]
        rows.append(row(65, '---', '+++', valid_until=NOW - 1))
        self.start(rows)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            group = db.create_collection(conn, 'PRIVATE-collection')
            for record in rows[1:]:
                db.add_member(conn, group, db.endpoint_id(record['proxy']))
            db.add_scope_exclusion(conn, rows[1]['proxy'])
        ticket = self.ticket(mode='view', view='fresh', collection=group)
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.health(ticket, 403, headers=headers)
        for invalid in (0, 1, 'true', 'false', None, [], {}):
            self.health(dict(ticket, thresholds=invalid), 400)
        self.health(dict(ticket, extra=True), 400)
        stale = dict(ticket, query=dict(ticket['query'], min_success=1))
        self.assertEqual(self.health(stale, 409)['code'], 'scope_changed')
        for mode, failed in (('view', 0), ('all', 1)):
            data = self.health(dict(ticket, mode=mode))
            self.assertEqual(data['thresholds']['complete'], 62 + failed)
            for item in data['thresholds']['levels']:
                self.assertEqual((item['passed'], item['failed'], item['unknown']), (62, failed, 0))
        empty = self.health(self.ticket(q='PRIVATE-no-match'))
        self.assertEqual(empty['rows'], 0)
        self.assertEqual(len(empty['thresholds']['levels']), 3)

    def test_unsupported_profiles_keep_ordinary_health_while_maximum_supported_shape_is_bounded(self):
        self.start([row(1, '+++', '+++')])
        ticket = self.ticket()
        targets = [dict(name=f'PRIVATE-{i}', url=f'https://item{i}.invalid/') for i in range(21)]
        with closing(sqlite3.connect(self.path)) as conn:
            def configure(**fields):
                with conn:
                    conn.execute('UPDATE profiles SET config=?', (json.dumps(fields),))

            for fields in ([dict(targets=targets[:2], attempts=n) for n in (False, True, 0, 3.0, '3', 101)] +
                           [dict(targets=targets[:2]), dict(targets=targets, attempts=3)]):
                with self.subTest(attempts=fields.get('attempts'), targets=len(fields['targets'])):
                    configure(**fields)
                    result = self.health(ticket)
                    self.assertIsNone(result.pop('thresholds'))
                    self.assertEqual(result, self.health(dict(ticket, thresholds=False)))
                    self.assertEqual(result['targets'][0]['successes'], 3)
            configure(targets=targets[:20], attempts=100)
            stats = self.health(ticket)['thresholds']
            self.assertEqual((stats['attempts'], stats['required'], stats['partial']), (100, 67, 1))
            self.assertEqual(len(stats['levels'][-1]['targets']), 20)
            self.assertLess(len(json.dumps(stats)), 200_000)
            configure(targets=targets[:1], attempts=1)
            single = self.health(ticket)['thresholds']
            self.assertEqual((single['required'], single['complete'], single['invalid']), (1, 1, 5))
            self.assertEqual(single['levels'], [dict(required=1, passed=1, failed=0, unknown=0,
                             gained=0, lost=0, targets=[dict(target=0, passed=1, failed=0, unknown=0)])])
            configure(targets=targets[:2], attempts=3, mode='tcp')
            self.assertEqual(self.health(ticket, 409)['code'], 'no_transfer')

    def test_one_unordered_read_without_writes_or_probes(self):
        self.start([row(i, '+++', '+--') for i in range(30)])
        ticket = self.ticket()
        read = self.app.read_connection
        statements = []

        def observe():
            conn = read()
            self.assertTrue(conn.in_transaction)
            conn.set_trace_callback(statements.append)
            return conn

        def files():
            return {p.relative_to(self.home): ws.file_snapshot(p)
                    for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer, \
                patch.object(self.app, 'read_connection', side_effect=observe) as opened, \
                patch.object(self.app, 'start', side_effect=AssertionError('unexpected job')) as start, \
                patch.object(proxytool, 'request_once', side_effect=AssertionError('unexpected probe')) as probe:
            before = files()
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            self.assertEqual(self.health(ticket)['thresholds']['complete'], 30)
            opened.assert_called_once_with()
            reads = [sql.upper() for sql in statements if ' FROM RESULTS ' in sql.upper()]
            self.assertEqual(len(reads), 1)
            self.assertNotIn('ORDER BY', reads[0])
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(files(), before)
            start.assert_not_called()
            probe.assert_not_called()
