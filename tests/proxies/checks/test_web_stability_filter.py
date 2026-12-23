"""Public stability belongs to a result snapshot, never to a user-supplied flag."""
from contextlib import closing
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import result_stability
from proxy_workbench.desktop.updates import version_notice
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
WEEK = 7 * 86400
ELIGIBLE = ('ok', 'ok', 'ok', 'ok', 'refused')
QUERY = dict(view='fresh', stable_only='1', sort='speed')


def address(number):
    return f'http://11.0.0.{number}:8123'


def observation(conn, row, when, response):
    sample = dict(target=0, attempt=1, ok=response == 'ok')
    if response == 'ok':
        sample.update(status=200)
    elif response == 'refused':
        sample.update(error='TCP_REFUSED')
    else:
        sample.update(error='HTTP_503', status=503)
    saved = dict(row, checked_at=when, samples=[sample], history=dict(last_ok=when if sample['ok'] else None))
    proxytool.record_observation(conn, saved, job_id=None, endpoint_id=db.endpoint_id(row['proxy']),
                                 access=proxytool.PUBLIC_ACCESS, profile=row['profile_id'], profile_revision=1)


class StabilityScope(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.clock = self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.rows = [ws.measurement(address(i), now=NOW, age=2, latency=i,
                                    country='DE' if i % 2 else 'NL', history=dict(checks=5, last_ok=NOW-2))
                     for i in range(1, 13)]
        self.rows[-1]['published'] = False
        self.rows[3]['stable'] = True
        self.rows[3]['stability'] = {'stable':True, 'score':100}
        self.home = ws.build_data(self.rows, now=NOW, case=self)
        self.conn = self.enterContext(closing(proxytool.open_db(self.home / 'proxies.sqlite3')))
        with self.conn:
            for i, row in enumerate(self.rows, 1):
                samples = {
                    2: ELIGIBLE[:4],
                    4: ('refused', 'ok', 'ok', 'ok', 'ok'),
                    5: ('ok', 'ok', 'ok', 'refused', 'refused'),
                    7: ('site', *ELIGIBLE)
                }.get(i, ELIGIBLE)
                for j, reply in enumerate(samples):
                    when = NOW - 2 - j
                    if i == 9 and j == 4:
                        when = NOW - WEEK + 5
                    observation(self.conn, row, when, reply)
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.server.app.personal._factory = lambda: None
        self.http = self.server.client
        self.expected = [address(i) for i in (1, 3, 6, 7, 8, 9, 10, 11)]

    def request(self, route, payload=None, code=200, **query):
        res = self.http.get(route, params=query or None) if payload is None else self.http.post(route, json=payload)
        self.assertEqual(res.status_code, code, res.text[:250])
        for private in ('stable_members', 'stable_status', str(self.home)):
            self.assertNotIn(private, res.text)
        if code == 200:
            return res.json()

    def page(self, **params):
        return self.request('/api/results', **dict(QUERY, **params))

    def test_scoped_before_paging_matrix_health_bulk_and_fresh_download(self):
        page = self.page(offset=1, limit=3, explain=1, matrix=1, detail_tokens=1, fresh_file=1, regions=1)
        self.assertEqual(page['total'], len(self.expected), page['filter_stats'])
        self.assertEqual(page['filter_stats']['hidden']['stable_only'], 3)
        self.assertEqual(page['fresh_file']['rows'], len(self.expected))
        self.assertEqual(sum(r['total'] for r in page['regions']), len(self.expected))
        for key in ('rows', 'matrix'):
            self.assertEqual([r['proxy'] for r in page[key]], self.expected[1:4])
        first = page['rows'][0]
        self.assertTrue(self.request('/api/result-detail', dict(query=QUERY, proxy=first['proxy'],
                        detail_token=first['detail_token']))['stability']['stable'])
        action = dict(query=dict(QUERY, offset=1, limit=3), scope_digest=page['scope_digest'])
        for scope, wanted in [('page', self.expected[1:4]), ('all_matching', self.expected)]:
            copy = self.request('/api/results/bulk', dict(action, scope=scope, op='copy'))
            self.assertEqual(copy['text'].splitlines(), wanted)
        self.assertEqual(self.request('/api/results/marks-preview',
                         dict(action, scope='all_matching', op='favorite'))['counts']['rows'], len(self.expected))
        records = self.request('/api/results/fresh-download', dict(action, format='json'))
        self.assertEqual([r['proxy'] for r in records], self.expected)
        health = self.request('/api/results/target-health', dict(action, query=QUERY, mode='view'))
        self.assertEqual(health['rows'], len(self.expected))

    def test_first_appearance_is_the_public_membership_not_another_list_or_a_later_addition(self):
        endpoint = db.endpoint_id(address(1))
        with self.conn:
            private = db.create_collection(self.conn, 'Local test')
            db.add_member(self.conn, private, endpoint, now=NOW - 9999)
            db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, endpoint, now=NOW - 500)
        detail = self.request('/api/result-detail', proxy=address(1))
        self.assertEqual(detail['first_seen_in_collection'], NOW - 500)
        self.assertEqual(detail['stability']['first_seen'], NOW - 6)
        with self.conn:
            db.remove_member(self.conn, db.PUBLIC_COLLECTION_ID, endpoint)
            db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, endpoint, now=NOW)
        self.assertIsNone(self.request('/api/result-detail', proxy=address(1))['first_seen_in_collection'])

    def test_expiry_and_edited_history_revoke_download_and_selected_action(self):
        first = self.page()
        original = dict(query=QUERY, scope_digest=first['scope_digest'])
        action = dict(original, op='copy', scope='selected', proxies=[address(1)])
        self.assertEqual(self.request('/api/results/bulk', action)['text'].strip(), address(1))
        self.request('/api/results/bulk', dict(action, proxies=[address(2)]), 400)
        self.request('/api/results/bulk', dict(action, scope_digest=''), 400)
        body = dict(original, op='favorite', scope='selected', proxies=[address(2)])
        self.assertNotEqual(self.http.post('/api/results/marks-preview', json=body).status_code, 200)
        self.clock.return_value = NOW + 5
        after = self.page()
        self.assertEqual(after['total'], 7)
        self.assertNotEqual(after['scope_digest'], first['scope_digest'])
        self.request('/api/results/fresh-download', dict(original, format='txt'), 409)
        self.request('/api/results/bulk', action, 400)
        with self.conn:
            self.conn.execute('DELETE FROM observations WHERE endpoint_id=?',(db.endpoint_id(address(1)),))
        self.request('/api/results/bulk', dict(action,scope_digest=after['scope_digest']),400)
        self.assertEqual(self.page()['total'], 6)

    def test_default_is_free_and_filters_compose_with_local_evidence(self):
        with patch.object(result_stability,'stable_addresses',side_effect=AssertionError('unexpected work')):
            plain = self.request('/api/results', view='fresh', sort='speed')
            self.assertEqual(plain['total'],11)
            self.assertEqual(self.page(stable_only=''),plain)
        facts = self.home/'local.csv'
        facts.write_text('network,asn,as_name,network_type,as_type\n11.0.0.0/29,AS64496,Fixture,residential,isp\n')
        with patch.dict(os.environ,{network_facts.ENV_NAME:str(facts)}):
            page = self.page(country='DE', network_type='residential', sort='recommended')
            self.assertCountEqual([row['proxy'] for row in page['rows']],[address(i) for i in (1,3,7)])
        self.assertNotEqual(plain['scope_digest'],self.page()['scope_digest'])

    def test_pages_reuse_a_closed_read_and_refresh_for_both_sides_of_the_cutoff(self):
        # Four passes and two failures. When the oldest failure ages out,
        # the remaining five qualify, even though no DB write occurred.
        sixth = self.rows[0]
        with self.conn:
            observation(self.conn, sixth, NOW - WEEK + 4, 'refused')
        original = result_stability.stable_addresses
        with patch.object(result_stability, 'stable_addresses', wraps=original) as reads:
            first = self.page(limit=2)
            self.assertEqual(first['total'], 7)
            second = self.page(offset=2, limit=2)
            self.assertEqual(first['scope_digest'], second['scope_digest'])
            self.assertEqual(reads.call_count, 1)
            reader = self.server.app._stability_pages
            self.assertFalse(reader.conn.in_transaction)
            self.clock.return_value = NOW + 4
            qualified = self.page()
            self.assertEqual(qualified['total'], 8)
            self.assertNotEqual(first['scope_digest'], qualified['scope_digest'])
            self.clock.return_value = NOW + 5
            self.assertEqual(self.page()['total'], 7)
            self.clock.return_value = NOW
            self.assertEqual(self.page()['scope_digest'], first['scope_digest'])
            self.assertEqual(reads.call_count, 4)
            self.assertFalse(reader.conn.in_transaction)
            with self.conn:
                self.conn.execute('DELETE FROM observations WHERE endpoint_id=?',(db.endpoint_id(address(3)),))
            self.assertEqual(self.page()['total'], 6)
            self.assertEqual(reads.call_count, 5)
            self.assertTrue(reader.lock.acquire(blocking=False))
            try:
                self.assertEqual(self.page()['total'], 6)
            finally:
                reader.lock.release()
            self.assertEqual(reads.call_count, 6)

    def test_views_compare_portable_filters_and_reject_bad_inputs(self):
        refs=[]
        for label, query in [('stable',QUERY),('all',dict(view='fresh',sort='speed'))]:
            body=dict(op='create',name=label,query=query,columns=['proxy'])
            view=self.request('/api/views/manage',body)['view']
            self.assertEqual(view['query'],query)
            refs.append({key:view[key] for key in ('id','revision')})
        exported=self.request('/api/views/export',{})
        self.assertEqual(exported['views'][0]['query']['stable_only'],'1')
        self.request('/api/views/import-preview',dict(document=exported))
        comparison=self.request('/api/views/compare',dict(left=refs[0],right=refs[1]))
        self.assertEqual(comparison['overlap'],dict(left_only=0,right_only=3,shared=8,union=11))
        for value in (True,False,0,1,'0','true',' ',None,['1']):
            self.request('/api/results/query',dict(query=dict(stable_only=value)),400)
        for query in ('stable_only=&stable_only=', 'stable_only=1&stable_only=','stable_only=1&stable_only=1','stable_only=false'):
            self.request('/api/results?'+query,code=400)
        for source in (dict(stable_only='1'),dict(query=QUERY),dict(settings=QUERY)):
            self.request('/api/start',dict(action='export',**source),400)
