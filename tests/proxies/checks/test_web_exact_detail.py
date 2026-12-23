"""Read the exact saved measurement selected in the loopback results table."""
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


DETAIL = '/api/result-detail'
NOW = 1_800_000_000
ADDRESS = 'http://192.0.2.1:8080'
OTHER = 'socks5://[2001:db8::1]:1080'
CONFIG = dict(ws.PROFILE_CONFIG, anonymity=dict(judge_url='https://judge.invalid/'))
PROFILE = ws.profile_id(CONFIG)


def ticket(summary, **query):
    return dict(proxy=summary['proxy'], detail_token=summary['detail_token'], query=query)


class ExactDetailTests(unittest.TestCase):
    def start(self, extra=0):
        first = dict(ws.measurement(ADDRESS, now=NOW, age=20, country='DE', reliability=0.8, latency=100),
                     profile_id=PROFILE, hosting=True, anonymity=dict(level='anonymous'), exit_country='NL',
                     samples=[dict(target=0, attempt=1, ok=True, status=200, ms=100, detail='PRIVATE-first')])
        second = dict(first, access_revision=2, latency_ms=30, score=40,
                      samples=[dict(target=0, attempt=1, ok=False, status=407, error='PRIVATE-second'),
                               dict(target=1, attempt=1, ok=False, status=503),
                               dict(target=1, attempt=1, ok=True, status=200)])
        other = dict(ws.measurement(OTHER, now=NOW), profile_id=PROFILE)
        self.rows = [first, second]
        self.published = [first, other] + [
            dict(ws.measurement(f'http://item{i:03}.invalid:8000', now=NOW, latency=i), profile_id=PROFILE)
            for i in range(extra)]
        self.home = ws.build_data(self.published, config=CONFIG, now=NOW)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        with closing(proxytool.open_db(self.path)) as conn, conn:
            fixture.store_result(conn, (PROFILE, ADDRESS, second), access_revision=2)
            self.group = db.create_collection(conn, 'Group')
            db.add_member(conn, self.group, db.endpoint_id(ADDRESS))
            for revision, record in enumerate(self.rows, 1):
                at = NOW - 100 - revision
                observation = dict(record, checked_at=at, history=dict(checks=1, passes=1, last_ok=at),
                                   latency_ms=revision * 11)
                proxytool.record_observation(conn, observation, job_id=None, endpoint_id=db.endpoint_id(ADDRESS),
                                             access=proxytool.PUBLIC_ACCESS, profile=PROFILE, profile_revision=1)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.app, self.client = server.app, server.client
        clock = patch.object(gui.time, 'time', return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def page(self, *, post=False, **query):
        params = dict(view='all', sort='quality', q=ADDRESS, detail_tokens=1)
        params.update(query)
        response = (self.client.post('/api/results/query', json=dict(query=params)) if post
                    else self.client.get('/api/results', params=params))
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertNotIn('PRIVATE-first', response.text)
        self.assertNotIn('PRIVATE-second', response.text)
        page = response.json()
        for row in page['rows']:
            self.assertNotIn('samples', row)
            self.assertNotIn('payload', row)
            self.assertNotIn('recent_checks', row)
            if params['detail_tokens']:
                token = row['detail_token']
                self.assertTrue(isinstance(token, str) and token)
                self.assertNotIn(row['proxy'], token)
                self.assertNotIn(PROFILE, token)
            else:
                self.assertNotIn('detail_token', row)
        return page

    def detail(self, body, status=200, **options):
        response = self.client.post(DETAIL, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            for private in (ADDRESS, OTHER, 'PRIVATE-', PROFILE, 'Traceback', 'sqlite3.', str(self.home)):
                self.assertNotIn(private, response.text)
            if status == 409:
                self.assertEqual(data['code'], 'measurement_changed')
        else:
            self.assertEqual(data['proxy'], body['proxy'])
            self.assertEqual(data['detail_token'], body['detail_token'])
        return data

    def test_revision_specific_samples_outcomes_and_observations_across_sort_and_page(self):
        self.start()
        rows = self.page()['rows']
        self.assertEqual([r['access_revision'] for r in rows], [1, 2])
        self.assertNotEqual(rows[0]['detail_token'], rows[1]['detail_token'])
        for offset, revision in enumerate((2, 1)):
            page = self.page(post=True, sort='speed', limit=1, offset=offset)
            selected, = page['rows']
            self.assertEqual(selected['detail_token'], rows[revision - 1]['detail_token'])
            result = self.detail(ticket(selected, sort='speed', q=ADDRESS, view='all'))
            self.assertEqual(result['generation'], page['generation'])
            self.assertEqual(result['access_revision'], revision)
            self.assertEqual(result['samples'], self.rows[revision - 1]['samples'])
            self.assertEqual(result['attempt_outcomes'], ['passed'] if revision == 1 else ['proxy_auth', None, None])
            self.assertEqual(result['recent_checks'], [dict(checked_at=NOW - 100 - revision,
                                                            passed=True, latency_ms=revision * 11)])
            self.assertEqual(set(result['annotation_versions']), {'favorite', 'note', 'tags'})
            self.assertEqual(result['admission_reason'], selected['admission_reason'])
        legacy = self.client.get(DETAIL, params=dict(proxy=ADDRESS))
        self.assertEqual(legacy.status_code, 200)
        self.assertIn(legacy.json()['samples'], [row['samples'] for row in self.rows])
        self.assertNotIn('detail_token', legacy.json())

    def test_detail_applies_live_policy_without_replacing_the_measurement(self):
        self.start()
        first = self.page()['rows'][0]
        self.assertTrue(self.detail(ticket(first))['admitted'])
        for filters, reason in [
            (dict(min_success=1), 'E_STATE_MIN_SUCCESS'), (dict(max_latency=90), 'E_STATE_LATENCY'),
            (dict(protocol='socks5'), 'E_SCOPE_PROTOCOL'), (dict(hosting='hide'), 'E_SCOPE_HOSTING'),
            (dict(min_anonymity='elite'), 'E_STATE_ANONYMITY'),
        ]:
            with self.subTest(filters=filters):
                summary = self.page(**filters)['rows'][0]
                self.assertEqual(summary['admission_reason'], reason)
                result = self.detail(ticket(first, view='all', **filters))
                self.assertEqual((result['admitted'], result['freshness'], result['admission_reason']),
                                 (False, 'rejected', reason))
        exit_query = dict(country='NL', country_basis='exit', country_unknown='exclude')
        self.assertTrue(self.detail(ticket(first, **exit_query))['admitted'])
        rejected = self.detail(ticket(first, country='NL', country_basis='endpoint'))
        self.assertEqual(rejected['admission_reason'], 'E_SCOPE_COUNTRY')
        self.clock.return_value += 1000
        self.assertEqual(self.detail(ticket(first))['freshness'], 'stale')

    def test_personal_edits_and_collection_changes_do_not_invalidate_a_measurement(self):
        self.start()
        self.app.annotations.write(dict(entries={ADDRESS: dict(tags=['Desk'], note='PRIVATE-before', favorite=True)}))
        query = dict(view='all', sort='recommended', mark='favorite', tag='desk', note_q='PRIVATE-before',
                     collection=self.group, country='NL', country_basis='either', country_unknown='exclude',
                     protocol='http', min_success='0.7', min_anonymity='anonymous', max_latency=200,
                     hosting='any', q=ADDRESS, quick='http')
        first = next(r for r in self.page(post=True, **query)['rows'] if r['access_revision'] == 1)
        body = ticket(first, **query)
        detail = self.detail(body)
        self.assertEqual(detail['note'], 'PRIVATE-before')
        self.assertTrue(detail['admitted'])
        edit = dict(proxy=ADDRESS, annotation_versions=detail['annotation_versions'],
                    changes=dict(tags=['New'], note='PRIVATE-after', favorite=False))
        self.client.post('/api/annotations/edit', json=edit).raise_for_status()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            db.remove_member(conn, self.group, db.endpoint_id(ADDRESS))
        self.assertEqual(self.page(**query)['rows'], [])
        latest = self.detail(body)
        self.assertEqual((latest['tags'], latest['note'], latest['favorite']), (['New'], 'PRIVATE-after', False))
        self.assertNotEqual(detail['annotation_versions'], latest['annotation_versions'])
        self.assertEqual(latest['samples'], detail['samples'])

    def test_changed_sample_then_deleted_or_corrupt_row_never_falls_back_to_first_revision(self):
        self.start()
        first, second = self.page()['rows']
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE results SET payload=json_set(payload,'$.samples[0].status',429) "
                         "WHERE proxy=? AND access_revision=2", (ADDRESS,))
        self.detail(ticket(second), 409)
        self.detail(ticket(first))
        updated = self.page()['rows'][1]
        for field in ('proxy', 'checked_at', 'latency_ms', 'access_revision', 'score'):
            self.assertEqual(updated[field], second[field])
        self.assertNotEqual(updated['detail_token'], second['detail_token'])
        self.assertEqual(self.detail(ticket(updated))['samples'][0]['status'], 429)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE results SET payload='{PRIVATE-corrupt' WHERE proxy=? AND access_revision=2",
                         (ADDRESS,))
        self.detail(ticket(updated), 409)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('DELETE FROM results WHERE proxy=? AND access_revision=2', (ADDRESS,))
        self.detail(ticket(updated), 409)
        self.assertEqual(self.detail(ticket(first))['access_revision'], 1)

    def test_publication_profile_and_snapshot_failures_require_reselection(self):
        self.start()
        original = self.page()['rows'][0]
        generation = ws.publish_generation(self.home, self.published, PROFILE, name='.generation-new', now=NOW)
        self.detail(ticket(original), 409)
        current = self.page()['rows'][0]
        self.assertNotEqual(current['detail_token'], original['detail_token'])
        alternate = dict(CONFIG, attempts=1)
        profile = ws.profile_id(alternate)
        with closing(proxytool.open_db(self.path)) as conn, conn:
            fixture.store_profile(conn, profile, alternate)
            changed = fixture.store_result(conn, (profile, ADDRESS, self.rows[0]))
        status = json.loads((generation / 'status.json').read_text(encoding='utf-8'))
        status.update(profile=profile, checked=1, scope_candidates=1, exported=1)
        (generation / 'status.json').write_text(json.dumps(status), encoding='utf-8')
        (generation / 'ranked.json').write_text(json.dumps([changed]), encoding='utf-8')
        self.detail(ticket(current), 409)
        selected = self.page()['rows'][0]
        self.assertEqual(self.detail(ticket(selected))['profile_id'], profile)
        (generation / 'ranked.json').write_text('{PRIVATE-broken', encoding='utf-8')
        self.detail(ticket(selected), 409)

    def test_invalid_requests_authentication_wrong_proxy_and_token(self):
        self.start()
        first = self.page()['rows'][0]
        body = ticket(first)
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.detail(body, 403, headers=headers)
        for field in body:
            self.detail({k: v for k, v in body.items() if k != field}, 400)
        for invalid in ([], {}, dict(body, extra=1), dict(body, detail_token='  '), dict(body, detail_token=True),
                        dict(body, proxy=None), dict(body, query=[]), dict(body, query=dict(offset=0)),
                        dict(body, query=dict(limit=1)), dict(body, query=dict(filter_chip='all')),
                        dict(body, query=dict(country=['DE'])), dict(body, query=dict(view='PRIVATE-invalid'))):
            self.detail(invalid, 400)
        self.detail(dict(body, detail_token='PRIVATE-forged'), 409)
        self.detail(dict(body, proxy=OTHER), 409)
        # A separate GUI session can have exactly the same profile,
        # generation, proxy and payload but cannot reuse this capability.
        other_home = ws.build_data(self.published, config=CONFIG, now=NOW)
        self.addCleanup(shutil.rmtree, other_home)
        with closing(ws.ServerFixture(other_home)) as other:
            response = other.client.post(DETAIL, json=body)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()['code'], 'measurement_changed')
            self.assertNotIn('PRIVATE-', response.text)

    def test_profile_content_is_part_of_the_measurement_even_if_profile_id_did_not_change(self):
        self.start()
        original = self.page()['rows'][0]
        changed = dict(CONFIG, targets=list(reversed(CONFIG['targets'])))
        # A target index in a saved sample no longer refers to the same URL.
        for config in (json.dumps(changed), '{}', '{PRIVATE-broken'):
            with self.subTest(length=len(config)):
                with closing(sqlite3.connect(self.path)) as conn, conn:
                    conn.execute('UPDATE profiles SET config=? WHERE id=?', (config, PROFILE))
                self.detail(ticket(original), 409)

    def test_old_schema_and_opt_in_tokens_do_not_change_unrelated_responses(self):
        self.start()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('ALTER TABLE results RENAME TO original_results')
            conn.execute('CREATE TABLE results(profile TEXT,proxy TEXT,payload TEXT,'
                         'PRIMARY KEY(profile,proxy)) WITHOUT ROWID')
            conn.execute('INSERT INTO results SELECT profile,proxy,payload FROM original_results WHERE access_revision=1')
        legacy = self.client.get('/api/results', params=dict(view='all', sort='quality', q=ADDRESS)).json()
        self.assertEqual(legacy, self.page(detail_tokens=0))
        page = self.page()
        summary, = page['rows']
        detail = self.detail(ticket(summary))
        self.assertEqual(detail['samples'], self.rows[0]['samples'])
        token = summary.pop('detail_token')
        self.assertEqual(page, legacy)
        fresh = self.page(view='fresh', q='', matrix=1)
        self.assertNotIn('detail_token', json.dumps(fresh['matrix']))
        download = self.client.post('/api/results/fresh-download', json=dict(
            format='json', scope_digest=fresh['scope_digest'], query=dict(view='fresh', sort='quality')))
        self.assertEqual(download.status_code, 200, download.text[:200])
        self.assertNotIn('detail_token', download.text)
        self.assertNotIn(token, download.text)

    def test_paged_tokens_use_bounded_reads_and_do_not_write(self):
        self.start(extra=240)
        statements = []
        connect = self.app.read_connection

        def traced():
            conn = connect()
            conn.set_trace_callback(statements.append)
            return conn

        def files():
            return {p.relative_to(self.home): ws.file_snapshot(p)
                    for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer, \
                patch.object(self.app, 'read_connection', side_effect=traced):
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = files()
            for sort in ('speed', 'recommended'):
                statements.clear()
                with patch.object(self.app, '_detail_token', wraps=self.app._detail_token) as sign:
                    page = self.page(q='', limit=100, offset=110, sort=sort)
                self.assertEqual(sign.call_count, 100)
                self.assertEqual(len(page['rows']), 100)
                self.assertEqual(len({r['detail_token'] for r in page['rows']}), 100)
                self.assertLess(len(statements), 30)
                chosen = page['rows'][45]
                self.assertEqual(self.detail(ticket(chosen, sort=sort))['latency_ms'], chosen['latency_ms'])
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(files(), before)
