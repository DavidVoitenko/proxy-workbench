"""Offline change tracking from collection through the source catalog views."""
from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
from contextlib import closing
from copy import deepcopy
import datetime
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import maintenance
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.sources import abandoned, management, provenance
from proxy_workbench.web.sources import SourceCatalogMixin


START = datetime.datetime(2026, 1, 1, 23, 55, tzinfo=datetime.timezone.utc).timestamp()
DAY = 86400
ADDRESS = 'http://192.0.2.1:8080'


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.state = self.data / abandoned.STATE_FILE

    def assess(self, day, *, github=None, sid='one', **kwargs):
        entry = abandoned.load_local_state(self.data).get(sid)
        return abandoned.assess_source({}, local_entry=entry, github_entry=github, now=START + day * DAY, **kwargs)

    def test_unchanged_set_crosses_threshold_and_change_resets_age(self):
        for day in (0, 10, 29, 30, 45):
            now = START + day * DAY
            values = [ADDRESS, 'other'] if day == 0 else ['other ', ADDRESS, ADDRESS, '']
            abandoned.record_change(self.data, 'one', values=values, body_sha256=f'{day:064x}',
                                    delivered=True, now=now)
            entry = abandoned.load_local_state(self.data)['one']
            self.assertEqual(entry, {'fingerprint': hashlib.sha256(f'{ADDRESS}\nother'.encode()).hexdigest(),
                                     'body': f'{day:064x}', 'changed': False,
                                     'last_changed_at': START, 'last_changed_day': '2026-01-01',
                                     'last_checked_at': now})
            self.assertEqual(self.assess(day), {
                'last_changed_day': '2026-01-01', 'unchanged_days': day, 'abandoned': day >= 30,
                'last_checked_day': abandoned.utc_day(now), 'freshness_source': 'local',
            })
        self.assertNotIn(ADDRESS, self.state.read_text())
        now = START + 46 * DAY
        abandoned.record_change(self.data, 'one', values=[ADDRESS], delivered=True, now=now)
        entry = abandoned.load_local_state(self.data)['one']
        self.assertEqual(entry['last_changed_at'], now)
        self.assertTrue(entry['changed'])
        self.assertEqual(self.assess(46), {
            'last_changed_day': '2026-02-16', 'unchanged_days': 0, 'abandoned': False,
            'last_checked_day': '2026-02-16', 'freshness_source': 'local',
        })

    def test_days_without_a_look_are_not_counted(self):
        # A computer that was off for months knows nothing about those months.
        for day in (0, 5):
            abandoned.record_change(self.data, 'one', values=[ADDRESS], delivered=True, now=START + day * DAY)
        for day in (5, 40, 200):
            self.assertEqual(self.assess(day)['unchanged_days'], 5)
            self.assertFalse(self.assess(day)['abandoned'])
        # A failed download and a cut list are no look at the list either.
        for kwargs in (dict(), dict(body_sha256='e' * 64), dict(delivered=True, values=[])):
            abandoned.record_change(self.data, 'one', now=START + 90 * DAY, **kwargs)
            self.assertEqual(self.assess(90)['unchanged_days'], 5, kwargs)
        # The server says "not modified", and that is a look.
        abandoned.record_change(self.data, 'one', not_modified=True, now=START + 90 * DAY)
        self.assertEqual(self.assess(200)['unchanged_days'], 90)
        self.assertTrue(self.assess(200)['abandoned'])

    def test_a_cut_download_between_two_whole_ones_is_no_change(self):
        for day, kwargs in enumerate((dict(delivered=True, values=[ADDRESS, 'two'], body_sha256='a' * 64),
                                      dict(body_sha256='b' * 64),
                                      dict(delivered=True, values=[ADDRESS, 'two'], body_sha256='a' * 64))):
            abandoned.record_change(self.data, 'one', now=START + day * DAY, **kwargs)
        self.assertEqual(self.assess(2)['unchanged_days'], 2)
        # Another rule of the person leaves other addresses of the same file.
        abandoned.record_change(self.data, 'one', delivered=True, values=[ADDRESS], body_sha256='a' * 64,
                                now=START + 3 * DAY)
        self.assertEqual(self.assess(3)['unchanged_days'], 3)

    def test_an_older_database_gives_the_first_day(self):
        before = {'fingerprint': 'a' * 64, 'last_changed_at': START, 'last_changed_day': '2026-01-01', 'changed': False}
        for sid, body, days in (('same', 'a' * 64, 40), ('other', 'b' * 64, 0)):
            abandoned.record_change(self.data, sid, values=[ADDRESS], body_sha256=body, delivered=True, before=before,
                                    now=START + 40 * DAY)
            self.assertEqual(self.assess(40, sid=sid)['unchanged_days'], days)
        abandoned.record_change(self.data, 'confirmed', not_modified=True, before=before, now=START + 41 * DAY)
        self.assertEqual(self.assess(41, sid='confirmed')['unchanged_days'], 41)

    def test_two_observers_are_joined_only_where_they_saw_the_same_days(self):
        def github(first, last):
            return {'last_changed': abandoned.utc_day(START + first * DAY),
                    'checked_at': abandoned.utc_day(START + last * DAY) + 'T10:00:00Z'}

        abandoned.record_change(self.data, 'one', values=[ADDRESS], delivered=True, now=START + 50 * DAY)
        # A new computer that sees the list for the first time takes the longer memory of GitHub.
        for first, last, days, origin in ((10, 50, 40, 'both'), (10, 49, 0, 'both'), (10, 55, 45, 'both'),
                                          (51, 60, 9, 'both')):
            with self.subTest(github=(first, last)):
                result = self.assess(60, github=github(first, last))
                self.assertEqual((result['unchanged_days'], result['freshness_source']), (days, origin))
        self.assertEqual(abandoned.assess_source({}, github_entry=github(10, 55), now=START + 90 * DAY), {
            'last_changed_day': '2026-01-11', 'unchanged_days': 45, 'last_checked_day': '2026-02-25',
            'abandoned': True, 'freshness_source': 'github'})
        # This computer saw the change of this very list, the table on GitHub speaks of the whole repository.
        abandoned.record_change(self.data, 'one', values=['new'], delivered=True, now=START + 52 * DAY)
        self.assertEqual(self.assess(60, github=github(10, 55))['unchanged_days'], 3)

    def test_age_uses_utc_midnight_and_ignores_invalid_dates(self):
        entry = {'last_changed_day': '2026-01-01', 'last_checked_at': START + 300}
        result = abandoned.assess_source({}, local_entry=entry, github_entry={'last_changed': '2026-02-29'},
                                         now=START + 300)
        self.assertEqual(result['unchanged_days'], 1)
        self.assertEqual(result['freshness_source'], 'local')
        self.assertEqual(abandoned.assess_source({}, local_entry=entry, now=0)['unchanged_days'], 0)
        for bad in (None, 'x', float('nan'), 1e30):
            self.assertIsNone(abandoned.assess_source({}, local_entry=dict(entry, last_checked_at=bad))['unchanged_days'])

    def test_state_is_bounded_and_write_failures_leave_previous_file_intact(self):
        for raw in (b'{', b'{"schema":true,"sources":{"bad":{}}}', b' ' * abandoned.MAX_STATE_BYTES +
                    b'{"schema":1,"sources":{"bad":{}}}'):
            self.state.write_bytes(raw)
            self.assertEqual(abandoned.load_local_state(self.data), {})
        self.state.write_bytes(b'{')
        abandoned.record_change(self.data, 'one', delivered=True, values=[ADDRESS], now=START)
        before = self.state.read_bytes()
        self.assertEqual(json.loads(before)['schema'], 1)
        with mock.patch.object(abandoned.os, 'replace', side_effect=PermissionError):
            abandoned.record_change(self.data, 'two', delivered=True, body_sha256='f' * 64, now=START)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(list(self.data.iterdir()), [self.state])
        target = self.state.rename(self.data / 'target')
        self.state.symlink_to(target)
        self.assertEqual(abandoned.load_local_state(self.data), {})
        abandoned.record_change(self.data, 'two', delivered=True, body_sha256='f' * 64, now=START)
        self.assertEqual(target.read_bytes(), before)

    def test_github_dates_reach_catalog_and_custom_lists(self):
        catalog = {'sources': [
            {'id': 'local-newer', 'homepage': 'https://github.com/Owner/List.git'},
            {'id': 'github-newer', 'endpoints': [{'url': 'https://raw.githubusercontent.com/owner/list/main/p'}]},
            {'id': 'local-only'}, {'id': 'unknown'},
        ]}
        settings = {'source_selection': {'custom_sources': [{'id': 'custom', 'url': 'https://github.com/OWNER/LIST'}]}}
        for sid, days in (('local-newer', (44,)), ('github-newer', (0,)), ('local-only', (0, 45))):
            for day in days:
                abandoned.record_change(self.data, sid, delivered=True, body_sha256='c' * 64, now=START + day * DAY)
        doc = {'schema': 1, 'checked_at': '2026-02-15T10:00:00Z', 'lists': [
            {'repo': 'Owner/List', 'last_changed': '2026-02-01', 'checked_at': '2026-02-14T10:00:00Z',
             'fingerprint': 'a' * 64},
            {'repo': 'Owner/Invalid', 'last_changed': '2026-02-29'},
            {'repo': '../other', 'last_changed': '2026-01-01'},
        ]}
        fresh = self.data / 'fresh'
        fresh.mkdir()
        (fresh / 'proxy-lists.json').write_text(json.dumps(doc))
        primary = self.data / 'proxy-lists.json'
        primary.write_text(' ' * abandoned.MAX_LIST_FILE_BYTES + '{"schema":1,"lists":[]}')
        self.assertEqual(abandoned.load_github_dates(self.data), {
            'owner/list': {'last_changed': '2026-02-01', 'checked_at': '2026-02-14T10:00:00Z', 'fingerprint': 'a' * 64},
        })
        primary.write_text('{"schema":1,"lists":{}}')
        result = abandoned.build_freshness_map(catalog, settings, self.data, now=START + 45 * DAY)
        for sid, origin, age in (('local-newer', 'both', 13), ('github-newer', 'both', 13),
                                 ('custom', 'github', 13), ('local-only', 'local', 45)):
            self.assertEqual(result[sid]['freshness_source'], origin)
            self.assertEqual(result[sid]['unchanged_days'], age)
            self.assertEqual(result[sid]['abandoned'], age >= 30)
        self.assertEqual(result['unknown'], {'last_changed_day': None, 'unchanged_days': None, 'last_checked_day': None,
                                             'abandoned': False, 'freshness_source': None})
        primary.write_text(json.dumps(doc))
        (fresh / 'proxy-lists.json').unlink()
        linked = primary.rename(self.data / 'target')
        primary.symlink_to(linked)
        self.assertEqual(abandoned.load_github_dates(self.data), {})

    def test_db_fallback_stops_at_previous_body_and_skips_checks_without_a_body(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.assertEqual(abandoned.db_change_fallback(db), {})
            db.execute('CREATE TABLE source_observation(id INTEGER PRIMARY KEY, source_id, body_sha256, ended_at, '
                       "outcome DEFAULT 'delivered')")
            db.executemany('INSERT INTO source_observation(source_id,body_sha256,ended_at) VALUES (?,?,?)',
                           [('one', 'a' * 64, START), ('one', 'b' * 64, START + DAY),
                            ('one', 'a' * 64, START + 2 * DAY), ('one', None, START + 3 * DAY),
                            ('two', 'b' * 64, START + 4 * DAY), ('one', 'a' * 64, START + 5 * DAY),
                            ('one', None, START + 6 * DAY)])
            # A cut list and the page of an error have a body too, and say nothing about the list.
            db.executemany('INSERT INTO source_observation(source_id,body_sha256,ended_at,outcome) VALUES (?,?,?,?)',
                           [('one', 'd' * 64, START + 6 * DAY, 'failed'), ('one', 'e' * 64, START + 6 * DAY, 'partial')])
            result = abandoned.db_change_fallback(db)
            self.assertEqual(result['one']['last_changed_day'], '2026-01-03')
            self.assertEqual(result['two']['last_changed_at'], START + 4 * DAY)
            self.assertEqual(abandoned.db_change_fallback(db, ['one']), {'one': result['one']})
            self.assertEqual(abandoned.db_change_fallback(db, []), {})
            abandoned.record_change(self.data, 'two', not_modified=True, now=START + 7 * DAY)
            catalog = {'sources': [{'id': 'one'}, {'id': 'two'}]}
            view = abandoned.build_freshness_map(catalog, {}, self.data, db, now=START + 33 * DAY)
            self.assertEqual(view['one']['unchanged_days'], 3)
            self.assertEqual(view['two']['unchanged_days'], 0)
            self.assertIs(result['one']['changed'], True)
            self.assertIs(result['two']['changed'], False)
            self.assertNotIn('one', abandoned.load_local_state(self.data))
            db.execute('INSERT INTO source_observation(source_id,body_sha256) VALUES (?,?)', ('one', 'c' * 64))
            self.assertNotIn('one', abandoned.db_change_fallback(db))

    def test_clearing_the_results_clears_the_memory_of_the_lists(self):
        abandoned.record_change(self.data, 'one', values=[ADDRESS], delivered=True, now=START)
        (self.data / abandoned.DATES_FILE).write_text('{}')
        (self.data / 'denylist.txt').write_text('')
        maintenance.clear_runtime(self.data)
        self.assertEqual([path.name for path in self.data.iterdir()], ['denylist.txt'])

    def test_two_threads_lose_no_source(self):
        names = [f's{i}' for i in range(24)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda name: abandoned.record_change(self.data, name, values=[name], delivered=True, now=START),
                          names))
        self.assertEqual(set(abandoned.load_local_state(self.data)), set(names))

    def test_summary_is_independent_of_filters_and_selection_is_untouched(self):
        catalog = {'sources': [{'id': sid} for sid in ('enabled', 'paused', 'unselected', 'no-observation')]}
        settings = {'selected_ids': ['enabled', 'paused', 'custom', 'no-observation'],
                    'download_disabled_ids': ['paused'],
                    'custom_sources': [{'id': 'custom', 'url': 'https://example.org/list'}]}
        before = deepcopy(settings)
        old = abandoned.assess_source({}, local_entry={'last_changed_day': '2026-01-01',
                                                       'last_checked_at': START + 20 * DAY},
                                      now=START + 20 * DAY, threshold_days=20)
        freshness = dict.fromkeys(('enabled', 'paused', 'custom', 'unselected'), old)
        view = management.build_view(catalog, settings, query='state=abandoned', freshness=freshness,
                                     abandoned_threshold_days=20)
        self.assertEqual({row['id'] for row in view['sources']}, set(freshness))
        self.assertEqual(view['abandoned_summary'], {'threshold_days': 20, 'count': 1, 'ids': ['enabled']})
        filtered = management.build_view(catalog, settings, query='q=no-observation', freshness=freshness,
                                         abandoned_threshold_days=20)
        self.assertEqual([row['id'] for row in filtered['sources']], ['no-observation'])
        self.assertEqual(filtered['abandoned_summary'], view['abandoned_summary'])
        for key, value in abandoned.assess_source({}).items():
            self.assertEqual(filtered['sources'][0][key], value)
        self.assertEqual(settings, before)

    def test_provenance_and_web_list_and_detail_use_the_same_real_database_directory(self):
        with closing(engine.open_db(self.data / 'proxies.sqlite3')) as db:
            report = provenance._write_source_provenance(
                db, 'run', SimpleNamespace(source_id='one'), 'https://example.org/list',
                started_at=START - 1, clock=lambda: START, http_state='http_2xx_nonempty',
                parse_state='complete', outcome='delivered', status=200, attempts=1, pages=1,
                nbytes=20, received=1, recognized=1, accepted=1, rejected=0, duplicate=0,
                blocked=0, new_endpoints=1, partial=False, error=None, body_sha256='a' * 64,
                delivered=True, values={ADDRESS}, previous=None, final_url=None, not_modified=False)
            db.commit()
            self.assertIsNotNone(report['generation_id'])
        entry = abandoned.load_local_state(self.data)['one']
        self.assertEqual(entry['fingerprint'], hashlib.sha256(ADDRESS.encode()).hexdigest())
        self.assertEqual(entry['last_changed_at'], START)
        abandoned.record_change(self.data, 'one', not_modified=True, now=START + 30 * DAY)
        app = SourceCatalogMixin()
        app.data = self.data
        app._catalog_cache = {'sources': [{'id': 'one', 'payload_role': 'proxy_list', 'adapter': {'kind': 'line'}}]}
        app.settings = lambda: {'source_selection': {'selected_ids': ['one']}}
        with mock.patch.object(abandoned.time, 'time', return_value=START + 30 * DAY):
            page = app.source_view({'state': ['abandoned']})
            supported = app.source_view({'support': ['supported']})
            detail = app.source_row('one')
        self.assertEqual(page['abandoned_summary'], {'threshold_days': 30, 'count': 1, 'ids': ['one']})
        for row in (page['sources'][0], supported['sources'][0], detail):
            self.assertEqual(row['last_changed_day'], '2026-01-01')
            self.assertEqual(row['unchanged_days'], 30)
            self.assertTrue(row['abandoned'])
            self.assertFalse(row['download_disabled'])
            self.assertEqual(row['freshness_source'], 'local')

    def test_provenance_takes_the_day_from_the_observations_of_older_versions(self):
        with closing(engine.open_db(self.data / 'proxies.sqlite3')) as db:
            def read(run, day, body, delivered=True):
                provenance._write_source_provenance(
                    db, run, SimpleNamespace(source_id='one'), 'https://example.org/list', started_at=START,
                    clock=lambda: START + day * DAY, http_state='http_2xx_nonempty', parse_state='complete',
                    outcome='delivered', status=200, attempts=1, pages=1, nbytes=20, received=1, recognized=1,
                    accepted=1, rejected=0, duplicate=0, blocked=0, new_endpoints=1, partial=False, error=None,
                    body_sha256=body, delivered=delivered, values={ADDRESS}, previous=None, final_url=None,
                    not_modified=False)
                db.commit()

            with mock.patch.object(abandoned, 'record_change'):  # Version 4.7 wrote no file of its own.
                read('first', 0, 'a' * 64)
            self.assertFalse(self.state.exists())
            read('second', 31, 'a' * 64)
        self.assertEqual(self.assess(31)['unchanged_days'], 31)


class GithubDatesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.data / abandoned.DATES_FILE
        self.raw = b'{"schema": 1, "lists": []}'
        self.asked = 0

    async def download(self):
        self.asked += 1
        if isinstance(self.raw, BaseException):
            raise self.raw
        return self.raw

    async def refresh(self, *urls, error=None, **kwargs):
        report = {'sources': [{'endpoint_url': url, 'error': error} for url in urls]}
        return await abandoned.refresh_github_dates(self.data, report, download=self.download, **kwargs)

    async def test_only_a_collection_that_has_read_from_github_asks_github(self):
        raw = 'https://raw.githubusercontent.com/owner/list/main/http.txt'
        self.assertFalse(await self.refresh())
        self.assertFalse(await self.refresh('https://example.org/list', 'https://github.com.example.org/a/b', None))
        self.assertFalse(await self.refresh(raw, error='SOURCE_HTTP_ERROR'))
        self.assertEqual(self.asked, 0)
        self.assertTrue(await self.refresh('https://example.org/list', raw))
        self.assertEqual(self.file.read_bytes(), self.raw)
        self.assertFalse(await self.refresh(raw))
        self.assertEqual(self.asked, 1)
        self.assertTrue(await self.refresh(raw, now=self.file.stat().st_mtime + abandoned.DATES_EVERY_S))

    async def test_a_collection_asks_for_the_dates_unless_it_has_limits_of_its_own(self):
        from proxy_workbench import __main__
        own = self.data / 'list.txt'
        own.write_text(ADDRESS + '\n', encoding='utf-8')
        for options, asked in (((), 1), (('--collect-max-requests', '5'), 0), (('--collect-max-bytes', '5000'), 0)):
            with (self.subTest(options=options), mock.patch.object(abandoned, 'refresh_github_dates') as refresh,
                  contextlib.redirect_stdout(io.StringIO())):
                arguments = ['collect', '--data', str(self.data / 'run'), '--no-sources', '--input', str(own),
                             '--allow-private-endpoints', *options]
                self.assertEqual(await asyncio.to_thread(__main__.main, arguments), 0)
                self.assertEqual(refresh.await_count, asked)
                if asked:
                    folder, report = refresh.await_args.args
                    self.assertEqual(folder, self.data / 'run')
                    self.assertEqual(report['collection_size'], 1)

    async def test_a_bad_answer_keeps_the_last_table_and_never_stops_a_collection(self):
        raw = 'https://raw.githubusercontent.com/owner/list/main/http.txt'
        self.file.write_bytes(b'old')
        later = self.file.stat().st_mtime + 2 * abandoned.DATES_EVERY_S
        for answer in (b'', b'<html>', b'[]', b'{"schema": 2, "lists": []}', b'{"schema": 1}', b'\xff', OSError(),
                       TimeoutError(), b'{"schema": 1, "lists": []' + b' ' * abandoned.MAX_LIST_FILE_BYTES + b'}'):
            self.raw = answer
            self.assertFalse(await self.refresh(raw, now=later))
            self.assertEqual(self.file.read_bytes(), b'old')
        self.assertEqual(list(self.data.iterdir()), [self.file])
        self.raw = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.refresh(raw, now=later)


if __name__ == '__main__':
    unittest.main()
