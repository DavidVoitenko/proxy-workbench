"""Offline change tracking from collection through the source catalog views."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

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

    def test_unchanged_set_crosses_threshold_and_change_resets_age(self):
        for day in (0, 10, 29, 30, 45):
            now = START + day * DAY
            values = [ADDRESS, 'other'] if day == 0 else ['other ', ADDRESS, ADDRESS, '']
            abandoned.record_change(self.data, 'one', values=values, body_sha256=f'{day:064x}',
                                    delivered=True, now=now)
            entry = abandoned.load_local_state(self.data)['one']
            self.assertEqual(entry, {'fingerprint': hashlib.sha256(f'{ADDRESS}\nother'.encode()).hexdigest(),
                                     'last_changed_at': START, 'last_changed_day': '2026-01-01',
                                     'last_checked_at': now})
            self.assertEqual(abandoned.assess_source({}, local_entry=entry, now=now), {
                'last_changed_day': '2026-01-01', 'unchanged_days': day, 'abandoned': day >= 30,
                'freshness_source': 'local',
            })
        self.assertNotIn(ADDRESS, self.state.read_text())
        now = START + 46 * DAY
        abandoned.record_change(self.data, 'one', values=[ADDRESS], delivered=True, now=now)
        entry = abandoned.load_local_state(self.data)['one']
        self.assertEqual(entry['last_changed_at'], now)
        self.assertEqual(abandoned.assess_source({}, local_entry=entry, now=now), {
            'last_changed_day': '2026-02-16', 'unchanged_days': 0, 'abandoned': False,
            'freshness_source': 'local',
        })

    def test_body_fallback_304_and_missing_fingerprint_preserve_change_time(self):
        self.assertIsNone(abandoned.content_fingerprint([], 'invalid'))
        self.assertEqual(abandoned.content_fingerprint(iter(()), 'F' * 16), 'f' * 16)
        abandoned.record_change(self.data, 'one', body_sha256='A' * 64, now=START)
        for day, kwargs in enumerate((dict(not_modified=True, body_sha256='b' * 64),
                                      dict(delivered=True, values=[])), 1):
            abandoned.record_change(self.data, 'one', now=START + day * DAY, **kwargs)
            self.assertEqual(abandoned.load_local_state(self.data)['one'], {
                'fingerprint': 'a' * 64, 'last_changed_at': START, 'last_changed_day': '2026-01-01',
                'last_checked_at': START + day * DAY,
            })

    def test_age_uses_utc_midnight_and_ignores_invalid_dates(self):
        entry = {'last_changed_day': '2026-01-01'}
        result = abandoned.assess_source({}, local_entry=entry, github_entry={'last_changed': '2026-02-29'},
                                         now=START + 300)
        self.assertEqual(result['unchanged_days'], 1)
        self.assertEqual(result['freshness_source'], 'local')
        self.assertEqual(abandoned.assess_source({}, local_entry=entry, now=0)['unchanged_days'], 0)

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
            abandoned.record_change(self.data, 'two', body_sha256='f' * 64, now=START)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(list(self.data.iterdir()), [self.state])
        target = self.state.rename(self.data / 'target')
        self.state.symlink_to(target)
        self.assertEqual(abandoned.load_local_state(self.data), {})
        abandoned.record_change(self.data, 'two', body_sha256='f' * 64, now=START)
        self.assertEqual(target.read_bytes(), before)

    def test_github_and_local_use_newest_day_for_catalog_and_custom_lists(self):
        catalog = {'sources': [
            {'id': 'local-newer', 'homepage': 'https://github.com/Owner/List.git'},
            {'id': 'github-newer', 'endpoints': [{'url': 'https://raw.githubusercontent.com/owner/list/main/p'}]},
            {'id': 'local-only'}, {'id': 'unknown'},
        ]}
        settings = {'source_selection': {'custom_sources': [{'id': 'custom', 'url': 'https://github.com/OWNER/LIST'}]}}
        for sid, day in (('local-newer', 44), ('github-newer', 0), ('local-only', 0)):
            abandoned.record_change(self.data, sid, body_sha256='c' * 64, now=START + day * DAY)
        doc = {'schema': 1, 'checked_at': '2026-02-15T10:00:00Z', 'lists': [
            {'repo': 'Owner/List', 'last_changed': '2026-02-01', 'fingerprint': 'a' * 64},
            {'repo': 'Owner/Invalid', 'last_changed': '2026-02-29'},
            {'repo': '../other', 'last_changed': '2026-01-01'},
        ]}
        fresh = self.data / 'fresh'
        fresh.mkdir()
        (fresh / 'proxy-lists.json').write_text(json.dumps(doc))
        primary = self.data / 'proxy-lists.json'
        primary.write_text(' ' * abandoned.MAX_LIST_FILE_BYTES + '{"schema":1,"lists":[]}')
        self.assertEqual(abandoned.load_github_dates(self.data), {
            'owner/list': {'last_changed': '2026-02-01', 'checked_at': doc['checked_at'], 'fingerprint': 'a' * 64},
        })
        primary.write_text('{"schema":1,"lists":{}}')
        result = abandoned.build_freshness_map(catalog, settings, self.data, now=START + 45 * DAY)
        for sid, origin, age in (('local-newer', 'both', 1), ('github-newer', 'both', 14),
                                 ('custom', 'github', 14), ('local-only', 'local', 45)):
            self.assertEqual(result[sid]['freshness_source'], origin)
            self.assertEqual(result[sid]['unchanged_days'], age)
            self.assertEqual(result[sid]['abandoned'], age >= 30)
        self.assertEqual(result['unknown'], {'last_changed_day': None, 'unchanged_days': None,
                                             'abandoned': False, 'freshness_source': None})
        primary.write_text(json.dumps(doc))
        (fresh / 'proxy-lists.json').unlink()
        linked = primary.rename(self.data / 'target')
        primary.symlink_to(linked)
        self.assertEqual(abandoned.load_github_dates(self.data), {})

    def test_db_fallback_stops_at_previous_body_and_skips_checks_without_a_body(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.assertEqual(abandoned.db_change_fallback(db), {})
            db.execute('CREATE TABLE source_observation(id INTEGER PRIMARY KEY, source_id, body_sha256, ended_at)')
            db.executemany('INSERT INTO source_observation(source_id,body_sha256,ended_at) VALUES (?,?,?)',
                           [('one', 'a' * 64, START), ('one', 'b' * 64, START + DAY),
                            ('one', 'a' * 64, START + 2 * DAY), ('one', None, START + 3 * DAY),
                            ('two', 'b' * 64, START + 4 * DAY), ('one', 'a' * 64, START + 5 * DAY),
                            ('one', None, START + 6 * DAY)])
            result = abandoned.db_change_fallback(db)
            self.assertEqual(result['one']['last_changed_day'], '2026-01-03')
            self.assertEqual(result['two']['last_changed_at'], START + 4 * DAY)
            self.assertEqual(abandoned.db_change_fallback(db, ['one']), {'one': result['one']})
            self.assertEqual(abandoned.db_change_fallback(db, []), {})
            abandoned.record_change(self.data, 'two', not_modified=True, now=START + 7 * DAY)
            catalog = {'sources': [{'id': 'one'}, {'id': 'two'}]}
            view = abandoned.build_freshness_map(catalog, {}, self.data, db, now=START + 33 * DAY)
            self.assertTrue(view['one']['abandoned'])
            self.assertEqual(view['two']['unchanged_days'], 29)
            self.assertNotIn('one', abandoned.load_local_state(self.data))
            db.execute('INSERT INTO source_observation(source_id,body_sha256) VALUES (?,?)', ('one', 'c' * 64))
            self.assertNotIn('one', abandoned.db_change_fallback(db))
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE source_observation(id INTEGER PRIMARY KEY, source_id, body_sha256, ended_at, outcome)')
            db.executemany(
                'INSERT INTO source_observation(source_id,body_sha256,ended_at,outcome) VALUES (?,?,?,?)',
                [('one', 'a' * 64, START, 'delivered'),
                 ('one', 'b' * 64, START + 10 * DAY, 'failed'),
                 ('one', 'c' * 64, START + 20 * DAY, 'empty')])
            self.assertEqual(abandoned.db_change_fallback(db)['one']['last_changed_day'], '2026-01-01')

    def test_concurrent_record_change_keeps_every_source(self):
        import concurrent.futures
        names = [f's{i}' for i in range(24)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda name: abandoned.record_change(
                self.data, name, values=[f'http://192.0.2.1:{8000 + int(name[1:])}'],
                delivered=True, now=START), names))
        state = abandoned.load_local_state(self.data)
        self.assertEqual(set(state), set(names))

    def test_failed_http_body_does_not_reset_change_day(self):
        with closing(engine.open_db(self.data / 'proxies.sqlite3')) as db:
            provenance._write_source_provenance(
                db, 'run-1', SimpleNamespace(source_id='one'), 'https://example.org/list',
                started_at=START - 1, clock=lambda: START, http_state='http_2xx_nonempty',
                parse_state='complete', outcome='delivered', status=200, attempts=1, pages=1,
                nbytes=20, received=1, recognized=1, accepted=1, rejected=0, duplicate=0,
                blocked=0, new_endpoints=1, partial=False, error=None, body_sha256='a' * 64,
                delivered=True, values={ADDRESS}, previous=None, final_url=None, not_modified=False)
            provenance._write_source_provenance(
                db, 'run-2', SimpleNamespace(source_id='one'), 'https://example.org/list',
                started_at=START + 40 * DAY - 1, clock=lambda: START + 40 * DAY,
                http_state='http_2xx_nonempty', parse_state='unreadable', outcome='failed',
                status=200, attempts=1, pages=1, nbytes=200, received=200, recognized=0,
                accepted=0, rejected=0, duplicate=0, blocked=0, new_endpoints=0, partial=False,
                error='SOURCE_BAD_FORMAT', body_sha256='e' * 64, delivered=False, values=set(),
                previous=None, final_url=None, not_modified=False)
            db.commit()
        entry = abandoned.load_local_state(self.data)['one']
        self.assertEqual(entry['last_changed_day'], '2026-01-01')
        self.assertEqual(abandoned.assess_source({}, local_entry=entry, now=START + 40 * DAY)['unchanged_days'], 40)

    def test_summary_is_independent_of_filters_and_selection_is_untouched(self):
        catalog = {'sources': [{'id': sid} for sid in ('enabled', 'paused', 'unselected', 'no-observation')]}
        settings = {'selected_ids': ['enabled', 'paused', 'custom', 'no-observation'],
                    'download_disabled_ids': ['paused'],
                    'custom_sources': [{'id': 'custom', 'url': 'https://example.org/list'}]}
        before = deepcopy(settings)
        old = abandoned.assess_source({}, local_entry={'last_changed_day': '2026-01-01'},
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


if __name__ == '__main__':
    unittest.main()
