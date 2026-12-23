"""Authenticated Results filtering and exports on local synthetic network ranges."""
from contextlib import closing
import gzip
import json
import os
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.web import app as gui
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
DATA = """network,asn,as_name,network_type,as_type
11.0.0.0/25,64496,private-marker,residential,isp
11.0.0.128/26,64496,Residential Operator,,isp
11.0.0.192/27,64497,Example,hosting,
2001:db8::/64,64498,Example,mobile,
"""


def address(i):
    return f'http://11.0.0.{i}:8080'


def addresses(rows):
    return [row['proxy'] for row in rows]


class NetworkTypeResults(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        rows = [ws.measurement(address(i), now=NOW, age=15, latency=i, country='DE' if i % 2 else 'NL')
                for i in range(1, 227)]
        rows[0]['network_type'] = 'hosting'  # Never trust a label from a previous installation.
        rows[1]['published'] = False
        rows[2]['valid_until'] = NOW - 1
        rows.append(ws.measurement('socks5://[2001:db8::7]:1080', now=NOW, country='NL'))
        rows.append(ws.measurement('http://service.invalid:8000', now=NOW, country='NL'))
        self.home = ws.build_data(rows, now=NOW, case=self)
        self.file = self.home / 'private-marker.csv'
        self.file.write_text(DATA)
        self.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME: str(self.file)}))
        self.addCleanup(network_facts._cached.cache_clear)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            db.add_scope_exclusion(conn, address(4))
        server = self.enterContext(closing(ws.ServerFixture(self.home)))
        server.app.personal._factory = lambda: None
        self.app, self.client = server.app, server.client

    def request(self, path, body=None, status=200, **query):
        response = self.client.get(path, params=query or None) if body is None else self.client.post(path, json=body)
        self.assertEqual(response.status_code, status, response.text[:128])
        for marker in ('private-marker', str(self.home), 'network_revision', 'network_lookup'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def table(self, **params):
        return self.request('/api/results', **params)

    def test_exact_scope_before_paging_and_fresh_download(self):
        query = dict(view='fresh', sort='speed', network_type='residential', country='DE')
        expected = [address(i) for i in range(1,128,2) if i != 3]
        first = self.table(**query, limit=9, offset=0, regions=1, explain=1, fresh_file=1, matrix=1, detail_tokens=1)
        self.assertEqual(first['total'], len(expected))
        self.assertEqual(first['network_facts']['state'], 'ready')
        self.assertEqual(first['counts']['stale'], 1)
        self.assertEqual(first['fresh_file']['rows'], len(expected))
        self.assertEqual(first['regions'][0]['total'], len(expected))
        self.assertEqual(first['filter_stats']['hidden']['network_type'], 49)
        self.assertEqual(addresses(first['rows']), expected[:9])
        self.assertEqual(addresses(first['matrix']), expected[:9])
        self.assertEqual(self.request('/api/results/matrix', **query, limit=9)['rows'], first['matrix'])
        self.assertTrue(all(x['network_type'] == 'residential' for x in first['rows']))
        item = first['rows'][0]
        detail = self.request('/api/result-detail', dict(query=query, proxy=item['proxy'], detail_token=item['detail_token']))
        self.assertEqual(detail['network_type'], 'residential')
        window = dict(query, limit=9, offset=9)
        page = self.request('/api/results/query', dict(query=window))
        self.assertEqual(addresses(page['rows']), expected[9:18])
        self.assertEqual(page['scope_digest'], first['scope_digest'])
        body = dict(query=window, scope_digest=page['scope_digest'])
        for scope, wanted in [('page', expected[9:18]), ('all_matching', expected)]:
            copy = self.request('/api/results/bulk', dict(body, op='copy', scope=scope))
            self.assertEqual(copy['text'].splitlines(), wanted)
        self.assertEqual(addresses(self.request('/api/results/fresh-download', dict(body, format='json'))), expected)
        health = self.request('/api/results/target-health', dict(body, query=query, mode='view'))
        self.assertEqual(health['rows'], len(expected))
        marks = self.request('/api/results/marks-preview', dict(body, op='favorite', scope='all_matching'))
        self.assertEqual(marks['counts']['rows'], len(expected))

    def test_all_types_saved_views_and_comparison(self):
        counts = dict(residential=125, isp=64, hosting=32, mobile=1, unknown=4)
        for kind, count in counts.items():
            page = self.table(network_type=kind, view='all', sort='recommended', limit=200)
            self.assertEqual(page['total'], count, kind)
            self.assertTrue(all(row['network_type'] == kind for row in page['rows']))
        refs = []
        for kind in ('residential', 'isp'):
            body = dict(op='create', name=kind, columns=['proxy'], query=dict(network_type=kind, view='all'))
            saved = self.request('/api/views/manage', body)['view']
            self.assertEqual(saved['query'], body['query'])
            refs.append({k:saved[k] for k in ('id', 'revision')})
        exported = self.request('/api/views/export', {})
        self.assertEqual([x['query']['network_type'] for x in exported['views']], ['residential', 'isp'])
        self.request('/api/views/import-preview', dict(document=exported))
        result = self.request('/api/views/compare', dict(left=refs[0], right=refs[1]))
        self.assertEqual(result['overlap'], dict(left_only=125, right_only=64, shared=0, union=189))

    def test_disabled_source_bad_replacement_and_page_cost(self):
        with patch.dict(os.environ, {network_facts.ENV_NAME: ''}), \
                patch.object(network_facts, 'configured', side_effect=AssertionError('unexpected load')):
            original = self.table(sort='speed')
            self.assertNotIn('network_facts', original)
            self.assertNotIn('network_type', original['rows'][0])
            self.assertEqual(self.table(sort='speed', network_type=''), original)
        with patch.dict(os.environ, {network_facts.ENV_NAME: ''}):
            self.assertEqual(self.table(network_type='residential')['total'], 0)
            page = self.table(network_type='unknown')
            self.assertEqual(page['network_facts']['state'], 'disabled')
            self.assertEqual(page['total'], original['total'])
        index, _ = network_facts.configured()
        with patch.object(index, 'lookup', wraps=index.lookup) as read:
            self.assertEqual(len(self.table(limit=7)['rows']), 7)
            self.assertEqual(read.call_count, 7)
        self.file.write_text('broken')
        self.assertEqual(self.table(network_type='mobile')['total'], 0)
        self.assertEqual(self.table(network_type='unknown')['network_facts']['state'], 'error')

    def test_deep_recommended_page_and_exclusions(self):
        self.file.write_text('network,asn,as_name,is_residential\n11.0.0.0/24,64496,Example,1\n')
        query = dict(view='all', sort='recommended', network_type='residential', offset=201, limit=10)
        page = self.table(**query, detail_tokens=1, matrix=1)
        self.assertEqual((page['total'], len(page['rows'])), (224, 10))
        self.assertTrue(all(x['network_type'] == 'residential' and x['detail_token'] for x in page['rows']))
        self.assertEqual(addresses(page['matrix']), addresses(page['rows']))
        copied = self.request('/api/results/bulk', dict(scope_digest=page['scope_digest'], query=query,
                                                        op='copy', scope='all_matching'))['text'].splitlines()
        self.assertEqual(copied[201:211], addresses(page['rows']))
        self.assertNotIn(address(2), copied)
        self.assertNotIn(address(4), copied)

    def test_stale_queries_cannot_widen_selection_after_file_replacement(self):
        query = dict(network_type='residential', view='fresh')
        old = self.table(**query)['scope_digest']
        self.assertNotEqual(old, self.table(network_type='isp', view='fresh')['scope_digest'])
        self.assertNotEqual(old, self.table(view='fresh')['scope_digest'])
        self.request('/api/results/bulk', dict(scope='all_matching', op='copy', query=query), 400)
        self.request('/api/results/bulk', dict(scope='selected', op='copy', query=query,
                     scope_digest=old, proxies=[address(150)]), 400)
        self.request('/api/results/marks-preview', dict(scope='selected', op='favorite', query=query,
                     scope_digest=old, proxies=[address(150)]), 409)
        replacement = self.file.with_suffix('.next')
        replacement.write_text(DATA.replace('residential,isp', 'isp,isp').replace('Example,hosting,', 'Example,residential,'))
        os.utime(replacement, ns=(self.file.stat().st_atime_ns, self.file.stat().st_mtime_ns))
        replacement.replace(self.file)
        fresh = self.table(**query)
        self.assertEqual(fresh['total'], 32)
        self.assertNotEqual(fresh['scope_digest'], old)
        body = dict(query=query, scope_digest=old)
        self.request('/api/results/bulk', dict(body, scope='all_matching', op='copy'), 400)
        self.request('/api/results/fresh-download', dict(body, format='txt'), 409)
        self.request('/api/results/target-health', dict(body, mode='view'), 409)
        self.request('/api/results/marks-preview', dict(body, scope='all_matching', op='favorite'), 409)

    def test_conflicting_local_asn_changes_digest_and_classification(self):
        query = dict(network_type='residential')
        before = self.table(**query)
        path = geoip.asn_path(self.home)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(gzip.compress(b'11.0.0.0,11.0.0.127,64497,Other\n'))
        after = self.table(**query)
        self.assertNotEqual(after['scope_digest'], before['scope_digest'])
        self.assertEqual(after['total'], 0)
        self.assertEqual(self.table(sort='speed')['rows'][0]['network_type'], 'unknown')

    def test_export_receives_only_filtered_addresses(self):
        query = dict(network_type='hosting', view='fresh', sort='speed', offset=8, limit=3)
        scope = self.table(**query)['scope_digest']
        payload = dict(action='export', result_query=query, settings=dict(gui.defaults(), top=0))
        release = threading.Event()
        with patch.object(gui.subprocess, 'Popen') as process:
            process.return_value.poll.side_effect = lambda: 0 if release.is_set() else None
            process.return_value.wait.side_effect = lambda timeout=None: release.wait(5) and 0
            self.request('/api/start', dict(action='export', network_type='hosting'), 400)
            self.request('/api/start', dict(action='export', query=query), 400)
            self.request('/api/start', dict(action='export', settings=dict(network_type='hosting')), 400)
            self.request('/api/start', dict(payload, scope_digest='stale'), 400)
            process.assert_not_called()
            try:
                self.request('/api/start', dict(payload, scope_digest=scope))
                self.assertEqual(json.loads((self.home / 'gui-selection.json').read_text()),
                                 [address(i) for i in range(192,224)])
                self.assertIn('--selection-file', process.call_args.args[0])
            finally:
                release.set()

    def test_invalid_queries_are_not_silently_removed(self):
        for kind in ('wifi', 'Residential', ' ', False, 2, None, ['residential']):
            query = dict(network_type=kind)
            self.request('/api/results/query', dict(query=query), 400)
            self.request('/api/views', dict(name='test', query=query), 400)
        self.request('/api/results?network_type=isp&network_type=mobile', status=400)
        self.request('/api/results?network_type=&network_type=isp', status=400)
