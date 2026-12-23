"""Desktop Jobs reads committed TXT positions without opening input files."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.proxies.jobs import store as jobs, run_inputs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_stream322 as streams
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture


ROUTE = '/api/jobs/forecast'


class DesktopForecast(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(desktop_updates.DesktopUpdates, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def running(self, legacy=False):
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.store = wb.jobs()
        filters = dict(local_inputs=[('private-input', 240, 'a' * 64, False)],
                       check_as_collected=True, collect_budget=dict(max_bytes=300))
        prefix = dict(index=1, offset=120, digest='b' * 64)
        if not legacy:
            prefix['rows'] = 5
            filters['staged_candidates'] = [10]
        scope = jobs.Scope('public-base', 'fixture', 1, filters=filters)
        key = self.store.start(self.store.submit('run', scope).id).id
        self.sample = dict(seconds=4, bytes=180, raw_rows=9, budget_remaining=dict(bytes=120), input_prefix=prefix)
        self.store.save_checkpoint(key, 'collection', self.sample, emit=False)
        return key

    def test_explicit_comparison_one_snapshot_order_and_redaction(self):
        key = self.running()
        other = self.store.submit('run', jobs.Scope('public-base', 'fixture', 1)).id
        client = self.enterContext(closing(ServerFixture(self.home))).client
        self.enterContext(patch.object(run_inputs, '_read', side_effect=AssertionError('unexpected TXT access')))
        ids = [('ids', other), ('ids', key)]
        before = self.store.run_eta(key)
        self.assertEqual(client.get(ROUTE, params={'id': key}).json()['forecast'], before)
        progress = jobs.JobStore.progress_many

        def race(store, selected):
            rows = progress(store, selected)
            with closing(sqlite3.connect(self.home / 'proxies.sqlite3')) as writer:
                jobs.JobStore(writer).pause(key)
            return rows

        with patch.object(jobs.JobStore, 'progress_many', race):
            response = client.get(ROUTE, params=ids)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), dict(items=[dict(id=other, forecast=self.store.run_eta(other)),
                                                     dict(id=key, forecast=before)]))
        for marker in ('private-input', 'a' * 64, 'b' * 64, 'input_prefix', 'scope', 'events', 'by_state'):
            self.assertNotIn(marker, response.text)
        paused = client.get(ROUTE, params=ids).json()['items'][1]['forecast']
        self.assertEqual(paused['staged']['eta_read_reason'], 'paused')
        self.assertEqual(paused['staged']['bytes_per_s'], 30)
        self.assertEqual(self.store.run_eta(key), paused)

    def test_no_default_selection_or_partial_comparison(self):
        client = self.enterContext(closing(ServerFixture(self.home))).client
        self.assertEqual(client.get(ROUTE + '?ids=a&ids=b').status_code, 404)
        self.assertFalse((self.home / 'proxies.sqlite3').exists())
        key = self.running()
        check = self.store.submit('check', jobs.Scope('public-base', 'fixture', 1)).id
        pair = f'ids={key}&ids={check}'
        self.assertEqual(client.get(ROUTE + '?' + pair, headers={'X-Workbench-Token': ''}).status_code, 403)
        for query in ('', 'id=a&id=b', 'ids=a', 'id=a&ids=b', 'ids=a&ids=', 'ids=a&ids=a',
                      'ids=a&ids=' + 'x' * 129, pair + '&extra=', '&'.join(f'ids={i}' for i in range(9))):
            self.assertEqual(client.get(ROUTE + '?' + query).status_code, 400, query)
        for query in (pair, f'ids={key}&ids=missing'):
            self.assertEqual(client.get(ROUTE + '?' + query).json(), {'code': 'not_found'})

    def test_legacy_and_invalid_positions(self):
        key = self.running(legacy=True)
        client = self.enterContext(closing(ServerFixture(self.home))).client
        view = client.get('/api/jobs', params=dict(timeline='recent', id=key)).json()
        read = view['forecast']['staged']
        self.assertNotIn('candidates_saved', read)
        self.assertNotIn('candidates_total', read)
        self.assertIsNone(read['eta_read_s'])
        self.assertEqual(read['bytes_saved'], 120)
        self.store.save_checkpoint(key, 'collection', dict(self.sample, bytes=100), emit=False)
        self.assertNotIn('staged', client.get(ROUTE, params={'id': key}).json()['forecast'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_live_forecast_updates_without_events_and_handles_missing_counts(self):
        from playwright.sync_api import expect
        key = self.running(legacy=True)
        page = chrome(self, 'pools')
        page.locator(f'[data-job-select="{key}"]').click()
        box = page.locator('#jobs-forecast')
        expect(box).to_contain_text('Waiting for measurements')
        expect(box).to_contain_text('— / —')
        expect(box).to_contain_text('120 / 240')
        expect(box).to_contain_text('Current file 1')
        seq = self.store.last_seq(key)
        sample = dict(self.sample, input_prefix=dict(self.sample['input_prefix'], rows=5))
        self.store.save_checkpoint(key, 'collection', sample, emit=False)
        expect(box).to_contain_text('4 sec', timeout=10000)
        expect(box).to_contain_text('5 / —')
        self.assertEqual(self.store.last_seq(key), seq)
        sample.update(bytes=181, budget_remaining=dict(bytes=119))
        self.store.save_checkpoint(key, 'collection', sample, emit=False)
        expect(box).to_contain_text('Byte limit too low', timeout=10000)
        expect(box.locator('dd.warn')).to_have_text('1')
        self.store.pause(key)
        expect(page.locator('#jobs-progress')).to_contain_text('paused', timeout=10000)
        expect(box).to_contain_text('Byte limit too low')
        expect(box).not_to_contain_text('All files read')
        # A later checkpoint confirms EOF. No candidate count is invented
        # for the legacy file, and the previous partial position disappears.
        self.store.save_checkpoint(key, 'collection', dict(
            seconds=8, bytes=300, inputs_done=1, inputs_total=1, completed_inputs={'1':[240, 'a' * 64]}),
            emit=False)
        page.locator('#jobs-refresh').click()
        expect(box).to_contain_text('All files read')
        expect(box).to_contain_text('— / —')
        expect(box).not_to_contain_text('Current file 1')
        expect(box.locator('dd.warn')).to_have_count(0)

    @unittest.skipUnless(os.name == 'posix' and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                         'Opt-in Chrome and descriptor-relative input staging required')
    def test_reopened_api_history_early_goal_exhaustion_pause_and_comparison(self):
        from playwright.sync_api import expect
        # Run the real API and worker with the existing offline proxy transport.
        fixture = streams.StagedResume()
        try:
            fixture.setUp()
            case = fixture.case
            rows = [streams.A, *map(streams.socks, range(10000, 22000))]
            fixture.submit(rows, [streams.B], key='early', want=1, cancel_on_goal=True, budget=dict(max_items=1))
            goal = case.job_id
            case.execute('succeeded')
            first = len(streams.A) + len(streams.B) + 2
            fixture.submit([streams.A, streams.B], [streams.C], key='cap', check_as_collected=False,
                           collect_budget=dict(max_bytes=first + 1))
            cap = case.job_id
            case.execute('succeeded')
            fixture.pause_after_admission_error([streams.A, *map(streams.socks, range(10000, 10127)), streams.B])
            paused = case.job_id
            # Reopen just the journal. No input files or API credentials are copied.
            with closing(sqlite3.connect(self.home / 'proxies.sqlite3')) as target:
                case.conn.backup(target)
        finally:
            fixture.doCleanups()
        self.enterContext(patch.object(run_inputs, '_read', side_effect=AssertionError('unexpected TXT access')))
        page = chrome(self, 'pools')
        requests = []
        page.on('request', lambda req: requests.append((req.method, req.url)) if '/api/jobs' in req.url else None)
        box = page.locator('#jobs-forecast')
        page.locator(f'[data-job-select="{goal}"]').click()
        expect(box).to_contain_text('Goal reached')
        expect(box).to_contain_text('Run inactive, unread data')
        expect(box).not_to_contain_text('All files read')
        page.locator(f'[data-job-select="{cap}"]').click()
        expect(box).to_contain_text('Byte limit too low')
        expect(box.locator('dd.warn')).to_have_text(str(len(streams.C) + 1))
        expect(box.locator('dt', has_text='Bytes left in budget').locator('..').locator('dd')).to_have_text('0')
        page.locator(f'[data-job-select="{paused}"]').click()
        expect(box).to_contain_text('Paused')
        expect(box).to_contain_text('128 / 129')
        compare = page.locator('#jobs-compare')
        for key in (goal, cap, paused):
            page.locator(f'[data-compare-run="{key}"]').check()
            if key == goal:
                expect(compare).to_be_disabled()
        compare.click()
        result = page.locator('#jobs-comparison')
        expect(result.locator('section')).to_have_count(3)
        for key, text in ((goal, 'Goal reached'), (cap, 'Byte limit too low'), (paused, 'Paused')):
            expect(result.locator('section').filter(has_text=key)).to_contain_text(text)
        expect(box).to_contain_text('128 / 129')
        self.assertEqual(len([url for _,url in requests if 'forecast?ids=' in url]), 1)
        self.assertTrue(all(method == 'GET' for method,_ in requests))
        page.locator(f'[data-compare-run="{cap}"]').uncheck()
        expect(result).to_be_empty()
