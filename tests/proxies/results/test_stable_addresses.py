"""Public stability uses one local SQLite snapshot and no live measurements."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality, result_stability as stability
from tests.support import web_support as ws, workbench_support as fixture
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
DAY = quality.DAY
WEEK = 7 * DAY
ACCESS = proxytool.PUBLIC_ACCESS
PROFILE = ws.profile_id()
PASS = dict(target=0, attempt=1, ok=True, status=200)
FAIL = dict(target=0, attempt=1, ok=False, error='HTTP_407', status=407)
SITE = dict(target=0, attempt=1, ok=False, error='HTTP_503', status=503)
DNS = dict(target=0, attempt=1, ok=False, error_code='DNS_TIMEOUT')


def address(number):
    return f'http://192.0.2.{number}:8123'


class StableAddresses(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = ws.build_data([], now=NOW, case=self)
        self.conn = self.enterContext(closing(proxytool.open_db(self.home / 'proxies.sqlite3')))
        self.status = dict(published=True, generation='generation-a', profile=PROFILE, profile_revision=1,
                           collection_id=db.PUBLIC_COLLECTION_ID, network_id='default', visible=set())
        self.selected = {}

    def add(self, n, events, *, checked=NOW, lifetime=None, **changes):
        proxy = address(n)
        row = ws.measurement(proxy, now=NOW, checked_at=checked, history=dict(
            checks=len(events) if lifetime is None else lifetime, last_ok=checked))
        row.update(changes)
        self.status['visible'].add(proxy)
        self.selected[proxy] = row
        fixture.store_result(self.conn, (PROFILE, proxy, row))
        for age, sample in events:
            at = NOW - age
            saved = dict(row, checked_at=at, samples=[sample], history=dict(last_ok=at if sample['ok'] else None))
            self.record(proxy, saved)
        return proxy

    def record(self, proxy, row, *, profile=PROFILE, revision=1):
        proxytool.record_observation(self.conn, row, job_id=None, endpoint_id=db.endpoint_id(proxy),
                                     access=ACCESS, profile=profile, profile_revision=revision)

    def verify(self, expected, *, status=None, now=NOW, config=ws.PROFILE_CONFIG, access=ACCESS):
        status = self.status if status is None else status
        result = stability.stable_addresses(self.conn, config, status, access, now)
        self.assertEqual(result, expected)
        for proxy, selected in self.selected.items():
            _, detail = stability.detail(self.conn, selected, config, status, access, now)
            self.assertEqual(detail is not None and detail['stable'], proxy in result, proxy)

    def test_exact_threshold_last_success_and_strict_window_expiry(self):
        four = [(n, PASS) for n in range(1, 5)]
        with self.conn:
            eligible = self.add(1, four + [(5, FAIL)])
            self.add(2, four)
            self.add(3, four + [(5, FAIL), (6, FAIL)])
            self.add(4, four + [(0, FAIL)])
            self.add(5, [(DAY+n, PASS) for n in range(5)])
            self.add(6, four + [(WEEK, PASS)])
            edge = self.add(7, four + [(WEEK-1, PASS)])
            neutral = self.add(8, four + [(5, PASS), (0, SITE), (0, DNS)])
            self.add(9, four + [(5, PASS), (1, FAIL)])
            self.add(10, four + [(1, PASS)])
            old = self.add(11, [(n, PASS) for n in range(10)] + [(n, FAIL) for n in range(10, 15)])
            self.add(12, [(n, PASS) for n in range(1, 6)], lifetime=6)
        expected = {key: (NOW, NOW+DAY-1) for key in (eligible, neutral)}
        expected[old] = NOW, NOW + DAY
        self.verify({**expected, edge: (NOW, NOW + 1)})
        self.verify(expected, now=NOW+1)
        self.verify({old:(NOW, NOW+DAY)}, now=NOW+DAY-1)
        self.verify({}, now=NOW+DAY)

    def test_selected_timestamp_public_identity_and_visibility(self):
        with self.conn:
            accepted = self.add(1, [(n, PASS) for n in range(5, 10)] + [(1, FAIL)], checked=NOW-5, lifetime=5)
            self.add(2, [(n, PASS) for n in range(1, 6)], checked=NOW-2)
            events = [(n, PASS) for n in range(5)]
            hidden = self.add(3, events)
            self.status['visible'].remove(hidden)
            self.add(4, events, generation='other')
            self.add(5, events, access_ref='private-marker')
            self.add(6, events, credentials_state='reference')
            self.add(7, events, checked=NOW+1)
            self.add(8, events, network_id='other')
        self.verify({accepted:(NOW - 5, NOW - 5 + DAY)})
        for change in (dict(visible=None), dict(published=False), dict(profile='other'), dict(profile_revision=True),
                       dict(profile=None), dict(profile_revision=[]), dict(state='error'),
                       dict(profile_revision=2), dict(collection_id='other'), dict(request_profile_digest='other')):
            with self.subTest(change=change):
                self.verify({}, status=dict(self.status, **change))
        self.verify({}, config=dict(ws.PROFILE_CONFIG, mode='tcp'))
        self.verify({}, access=core.Access('private-marker', 1))

    def test_retention_and_rating_cutoff_are_independent_of_older_score(self):
        with self.conn:
            five = [(n, PASS) for n in range(5)]
            current = self.add(1, five + [(WEEK+n, FAIL) for n in range(5)])
            complete = self.add(2, [(n, PASS) for n in range(10)], lifetime=100)
            self.add(3, five + [(5, SITE)], lifetime=100)
            self.add(4, five + [(n, FAIL) for n in range(5, 8)])
        self.verify({current: (NOW, NOW+DAY), complete: (NOW, NOW+DAY)})
        _, detail = stability.detail(self.conn, self.selected[current], ws.PROFILE_CONFIG, self.status, ACCESS, NOW)
        self.assertEqual((detail['score'], detail['stable']), (50, True))

    def test_standalone_scope_helper_accepts_compact_rows_and_rejects_private_references(self):
        proxy = self.add(1, [(i, PASS) for i in range(5)])
        compact = dict(self.selected[proxy])
        del compact['samples']
        self.assertTrue(stability.public_scope_matches(compact, self.status, ACCESS, NOW))
        for change in (dict(access_revision=True), dict(profile_revision=1.0), dict(access_id='private-marker'),
                       dict(access_ref='private-marker'), dict(network_id='other'), dict(generation='other'),
                       dict(checked_at=NOW+1), dict(endpoint_id='other'), dict(last_observation_state='preserved')):
            with self.subTest(change=change):
                self.assertFalse(stability.public_scope_matches(dict(compact, **change), self.status, ACCESS, NOW))
        unsafe = 'http://user:private-marker@fixture.invalid:8123'
        self.assertFalse(stability.public_scope_matches(dict(compact, proxy=unsafe),
                                                       dict(self.status, visible={unsafe}), ACCESS, NOW))

    def test_ambiguous_mixed_or_unverified_rows_cannot_supply_a_fifth_success(self):
        with self.conn:
            proxy = self.add(1, [(n, PASS) for n in range(4)])
            for change in (dict(access_id='private-marker'), dict(access_revision=True), dict(profile_revision=2),
                           dict(network_id='other'), dict(collection_id='other'), dict(generation='other'),
                           dict(confirmed=False), dict(aborted=True), dict(check_passed=False),
                           dict(access_ref='private-marker'),
                           dict(samples=[PASS, PASS]), dict(samples=[dict(PASS, attempt=10)]),
                           dict(samples=[dict(PASS, status=403)]), dict(evidence='tcp_open')):
                saved = dict(self.selected[proxy], checked_at=NOW-7, samples=[PASS], history=dict(last_ok=NOW-7))
                self.record(proxy, dict(saved, **change))
            self.record(proxy, saved, profile='other')
            self.record(proxy, saved, revision=2)
            self.conn.execute("INSERT INTO observations (id,job_id,endpoint_id,access_id,access_revision,"
                              "profile_id,profile_revision,started_at,finished_at,verdict,error_code,error_stage) "
                              "SELECT 'malformed',job_id,endpoint_id,access_id,"
                              "access_revision,profile_id,profile_revision,started_at,finished_at,'{',error_code,"
                              'error_stage FROM observations LIMIT 1')
        self.verify({})

    def test_read_limits_exclude_incomplete_history_and_missing_table_has_no_fallback(self):
        with self.conn:
            self.add(1, [(n, PASS) for n in range(7)])
        for name, value in [('HISTORY_CANDIDATES', 5), ('BYTE_LIMIT', 8), ('VERDICT_LIMIT', 15)]:
            with self.subTest(limit=name), patch.object(quality, name, value):
                self.verify({})
        self.conn.execute('DROP TABLE observations')
        self.verify({})

    def test_selected_row_and_history_revision_are_both_required(self):
        proxy = self.add(1, [(i, PASS) for i in range(5)])
        self.verify({proxy: (NOW, NOW+DAY)})
        with self.conn:
            self.conn.execute("UPDATE observations SET profile_revision=2 WHERE started_at=?", (NOW - 3,))
        self.verify({})
        with self.conn:
            self.conn.execute("UPDATE observations SET profile_revision=1")
            self.conn.execute("UPDATE results SET access_revision=2, payload=json_set(payload,'$.access_revision',2)")
        self.selected[proxy]['access_revision'] = 2
        self.verify({})

    def test_selected_results_have_no_implicit_expiry_or_publication_fallback(self):
        proxy = self.add(1, [(i, PASS) for i in range(5)], valid_until=NOW-1)
        # Stability is a separate filter, not an admission or Fresh verdict.
        self.verify({proxy: (NOW, NOW+DAY)})
        unpublished = dict(self.status)
        del unpublished['visible']
        self.verify({}, status=unpublished)
        self.assertEqual(stability.stable_addresses(None, ws.PROFILE_CONFIG, self.status, ACCESS, NOW), {})

    def test_constant_sql_and_indexed_stream_for_many_addresses(self):
        with self.conn:
            for n in range(1, 121):
                self.add(n, [(i, PASS) for i in range(6)])
        self.conn.execute('PRAGMA query_only=ON')
        statements = []
        self.conn.set_trace_callback(statements.append)
        try:
            result = stability.stable_addresses(self.conn, ws.PROFILE_CONFIG, self.status, ACCESS, NOW)
        finally:
            self.conn.set_trace_callback(None)
        self.assertEqual(len(result), 120)
        self.assertEqual(list(result), sorted(self.selected, key=db.endpoint_id))
        self.assertEqual(len(statements), 2)
        for sql in statements:
            plan = ' '.join(row[-1] for row in self.conn.execute('EXPLAIN QUERY PLAN ' + sql))
            self.assertIn('observations_endpoint_started', plan)
            self.assertNotIn('TEMP B-TREE FOR ORDER BY', plan)

    def test_real_jobrunner_and_published_result(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        bench = self.enterContext(proxytool.Workbench(home))
        config = proxytool.validate_targets([dict(url='https://service.invalid/fixture')],
                                            SimpleNamespace(attempts=1, timeout=2, max_bytes=2048))
        profile = 'fixture-stable'
        fixture.store_profile(bench.conn, profile, config)
        fixture.add_candidate(bench.conn, address(1))
        bench.conn.commit()
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers':1})
        items = jobrunner.queue_items(bench, db.PUBLIC_COLLECTION_ID)
        transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b'ok'))
        with patch.object(proxytool, 'proxy_client', side_effect=lambda *a: httpx.AsyncClient(
                transport=transport, trust_env=False)) as client:
            for _ in range(5):
                bench.jobs().submit('check', scope, items)
                result, = jobrunner.JobRunner(home).run_pending()
                self.assertEqual(result['state'], 'succeeded')
            self.assertEqual(client.call_count, 5)
        app = gui.App(home)
        self.addCleanup(app.close)
        plan = app.result_plan({})
        status = dict(plan['status'], visible=plan['visible'])
        with closing(app.read_connection()) as conn:
            config = app.profile_config(conn, plan['profile'], required=True)
            selected = json.loads(conn.execute('SELECT payload FROM results').fetchone()[0])
            now = time.time()
            result = stability.stable_addresses(conn, config, status, app.snapshot_access(), now)
            at = selected['checked_at']
            self.assertEqual(result, {address(1): (at, at + DAY)})
            _, detail = stability.detail(conn, selected, config, status, app.snapshot_access(), now)
            self.assertTrue(detail['stable'])
            self.assertEqual((detail['recent_checks'], detail['recent_passed']), (5,5))
