"""The public wire record is independent of every preceding measurement."""
import json
import unittest

from proxy_workbench.web.api import server as api
from tests.web.api import test_api_expiry_windows as windows
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


def records(prefix):
    for i in range(600):
        item = ws.measurement(f'http://{prefix}-{i}.invalid:8080', now=windows.NOW,
                              age=10 + i / 1000, latency=10.0 + i % 227,
                              valid_for=20, country='DE' if i % 2 == 0 else 'FR')
        item.update(source_keys=[f'feed-{i}'], provider={'name': prefix, 'region': {'code': i}})
        if i == 0:
            item.update(speed={'mbps': 0.0}, anonymity={'level': 'anonymous'}, hosting=False,
                        history={'checks': 3, 'passes': 2},
                        reputation={'status': 'listed', 'dnsbl': [
                            {'zone': 'a.invalid', 'status': 'listed'}, {'zone': 'b.invalid', 'status': 'clean'}]})
        if i == 4:
            item.update(history={'checks': 0, 'passes': 0}, access_revision=True)
        yield item


class PublicProjectionTests(unittest.TestCase):
    publish = windows.ExpiryWindowTests.publish
    get = windows.ExpiryWindowTests.get

    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        windows.ExpiryWindowTests.setUp(self)

    def test_complete_replacement_preserves_order_types_defaults_and_expiry(self):
        for prefix in ('amber', 'blue'):
            generation = self.publish(records(prefix))
            response = self.get('/proxies', country='DE', limit=16)
            self.assertEqual(response['generation'], generation)
            first, second, third = response['proxies'][:3]
            self.assertEqual((first['mbps'], first['anonymity'], first['uptime'],
                              first['reputation_status'], first['reputation_sources']),
                             (0.0, 'anonymous', 0.6667, 'listed', 'a.invalid'))
            self.assertIs(first['hosting'], False)
            self.assertIsNone(third['uptime'])
            # Specify the pre-existing wire order independently of public_row.
            expected = dict(
                proxy=f'http://{prefix}-2.invalid:8080', endpoint_id=None, protocol='http',
                host=f'{prefix}-2.invalid', port=8080, country='DE', anonymity=None,
                exit_ip=None, exit_country=None, asn=None, provider={'name': prefix, 'region': {'code': 2}},
                hosting=None, latency_ms=12.0, mbps=None, jitter_ms=8.0, source_keys=['feed-2'],
                reliability=1.0, uptime=1.0, checks=2, score=70.0, checked_at=windows.NOW - 10.002,
                valid_until=windows.NOW - 10.002 + 20, collection_id='mine', profile_id=ws.profile_id(),
                profile_revision=1, age_seconds=windows.NOW - (windows.NOW - 10.002), admission_reason=None,
                time_state=None, max_age_seconds=api.READ_POLICY.max_age_seconds, ttl_backfilled=False,
                freshness='fresh', reputation_status='unknown', reputation_sources='')
            self.assertEqual(json.dumps(second), json.dumps(expected))
            view = self.server.exports._view()
            self.assertGreater(len(self.server.exports._block_index), 1)
            self.assertEqual(view.stability_candidates.count(0), 1)
            self.assertFalse(view.stability_candidates[4])
            self.assertEqual(self.get(key='mine', limit=3)['items'][2], expected)
        self.now += 10
        self.assertEqual(self.get('/proxies')['proxies'], [])
        self.now -= 10
        self.assertEqual(self.get('/proxies', country='DE', limit=16), response)

    def test_invalid_last_history_cannot_leave_an_earlier_page_visible(self):
        self.publish(records('before'))
        self.assertEqual(self.get('/status')['available'], 600)
        broken = list(records('broken'))
        broken[-1]['history'] = {'checks': 2}
        self.publish(broken)
        self.assertEqual(self.get('/status')['reader_state'], 'broken')
        self.assertEqual(self.get('/proxies')['proxies'], [])
        self.publish(records('repaired'))
        self.assertEqual(self.get('/proxies', limit=1)['proxies'][0]['host'], 'repaired-0.invalid')


class ProjectionOwnershipTests(unittest.TestCase):
    def test_only_known_protocol_names_are_shared(self):
        row = next(records('source'))
        known = dict(api._PUBLIC_PROTOCOLS)
        for scheme in ('http', 'https', 'socks4', 'socks5', 'socks5h', 'legacy', 'HTTP'):
            row['proxy'] = f'{scheme}://test.invalid:8080'
            protocol = api.public_row(row, windows.NOW)['protocol']
            self.assertEqual(protocol, 'socks5' if scheme == 'socks5h' else scheme)
            if scheme in known:
                self.assertIs(protocol, known[scheme])
        self.assertEqual(api._PUBLIC_PROTOCOLS, known)

    def test_source_lists_are_detached_and_uptime_keeps_numeric_semantics(self):
        row = next(records('source'))
        for source, expected in ((['a'], ['a']), (('b',), ['b']), ('c', ['c']), ({'d'}, ['d']), (2, [])):
            row['source_keys'] = source
            api.public_row(row, windows.NOW)['source_keys'].append('other')
            self.assertEqual(api.public_row(row, windows.NOW)['source_keys'], expected)
        row['history'] = {'passes': 0, 'checks': 2}
        self.assertEqual(api.public_row(row, windows.NOW)['uptime'], 0.0)
        row['history'] = {'passes': '2', 'checks': '2'}
        with self.assertRaises(TypeError):
            api.public_row(row, windows.NOW)
