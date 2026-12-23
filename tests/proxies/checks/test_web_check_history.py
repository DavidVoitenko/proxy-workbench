"""Saved checks in Results. Only the loopback UI and synthetic observations are used."""
from contextlib import closing
import shutil
import sqlite3
import time
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


class CheckHistoryTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.row = ws.measurement('socks5://[2001:db8::1]:8080', now=self.now, age=0)
        self.home = ws.build_data([self.row], now=self.now)
        self.addCleanup(shutil.rmtree, self.home)
        self.fixture = ws.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)

    def detail(self):
        response = self.fixture.client.get('/api/result-detail', params={'proxy': self.row['proxy']})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def save(self, conn, age, passed=True, **changes):
        now = self.now - age
        saved = dict(self.row, checked_at=now, history={
            'checks': 2, 'passes': 1, 'last_ok': now if passed else now - 60,
        }, note='not part of the chart', samples=[{'error': 'private history'}])
        saved.update(changes)
        return proxytool.record_observation(
            conn, saved, job_id=None, endpoint_id=db.endpoint_id(saved['proxy']),
            access=proxytool.PUBLIC_ACCESS, profile=saved['profile_id'],
            profile_revision=saved['profile_revision'])

    def test_scoped_recent_checks_keep_only_timings_and_recorded_outcomes(self):
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            self.save(conn, 60, latency_ms=0)
            self.save(conn, 0, passed=False, latency_ms=9999)
            for change in (dict(network_id='other'), dict(collection_id='other'),
                           dict(access_id='other'), dict(access_revision=2),
                           dict(profile_id='other'), dict(profile_revision=2)):
                self.save(conn, 30, **change)
            self.save(conn, -1)
            bad = self.save(conn, 20)
            conn.execute("UPDATE observations SET verdict='not json' WHERE id=?", (bad,))
        self.assertEqual(self.detail()['recent_checks'], [
            {'checked_at': self.now, 'passed': False, 'latency_ms': None},
            {'checked_at': self.now - 60, 'passed': True, 'latency_ms': 0},
        ])

    def test_empty_history_and_limit_are_independent_of_totals(self):
        self.assertEqual(self.detail()['recent_checks'], [])
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            for age in range(25):
                self.save(conn, age, latency_ms=None)
        result = self.detail()
        self.assertEqual([r['checked_at'] for r in result['recent_checks']],
                         [self.now - i for i in range(20)])
        self.assertEqual(result['history'], self.row['history'])
        rows = self.fixture.client.get('/api/results', params={'view': 'all'}).json()['rows']
        self.assertNotIn('recent_checks', rows[0])

    def test_legacy_database_has_no_timeline(self):
        with closing(sqlite3.connect(':memory:')) as legacy:
            self.assertEqual(gui.App.recent_checks(legacy, self.row), [])

    def test_missing_history_sorts_after_measured_rows(self):
        unknown = dict(ws.measurement('http://192.0.2.1:8080'), score=100)
        del unknown['history']
        home = ws.build_data([unknown, self.row])
        self.addCleanup(shutil.rmtree, home)
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        rows = server.client.get('/api/results', params={'sort': 'uptime', 'view': 'all'}).json()['rows']
        self.assertEqual([x['proxy'] for x in rows], [self.row['proxy'], unknown['proxy']])


class CheckHistoryBrowserTests(unittest.TestCase):
    def test_telegram_links_and_missing_totals(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const fmt = String;
""" + ws.js_slice('function splitGatewayAddress(', 'function renderGatewayRecipes(')
           + ws.js_slice('function telegramResultLink(', 'function renderResultsError(') + """
for (const [address, host] of [['[2001:db8::1]', '2001:db8::1'], ['192.0.2.1', '192.0.2.1']]) {
  const link = new URL(telegramResultLink('socks5://' + address + ':8080'));
  assert.equal(link.searchParams.get('server'), host);
  assert.equal(link.searchParams.get('port'), '8080');
}
assert.equal(telegramResultLink('socks5://192.0.2.3:invalid'), '');
assert.equal(telegramResultLink('http://192.0.2.3:8080'), '');
for (const missing of [null, {}, {checks:0,passes:0}, {checks:1,passes:2}]) {
  assert.equal(checkRatio(missing), '—');
}
assert.equal(checkRatio({checks:6,passes:0}), '0/6');
""")

    def test_history_renders_newest_first_and_median_of_successes_only(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const lang = 'en', esc = String, fmt = String, ms = n => n + ' ms';
const t = (k, args = {}) => k + (args.total ? ' ' + args.passed + '/' + args.total : '');
const latencyBadge = n => n == null ? '—' : ms(n);
""" + ws.js_slice('function checkRatio(', 'function renderResultsError(')
           + ws.js_slice('function renderCheckHistory(', 'function renderDetails(') + """
const empty = renderCheckHistory({});
assert.match(empty, /cat.noHistory/);
assert.doesNotMatch(empty, /NaN|1\\/1|1970|<table/);
const row = {history:{passes:9, checks:10}, recent_checks:[
  {checked_at:500, passed:true, latency_ms:150},
  {checked_at:400, passed:false, latency_ms:null},
  {checked_at:300, passed:true, latency_ms:50}
]};
const html = renderCheckHistory(row);
assert.match(html, /9\\/10/);
assert.match(html, /details.passedRatio 2\\/3/);
assert.match(html, /100 ms/);
assert.ok(html.indexOf('>150 ms</td>') < html.indexOf('>50 ms</td>'));
assert.deepEqual(row.recent_checks.map(x => x.checked_at), [500,400,300]);
assert.doesNotMatch(renderCheckHistory({recent_checks:[row.recent_checks[1]]}), /details.median|NaN/);
""")
