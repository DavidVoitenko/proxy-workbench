"""The active account list, its desktop route and storage use synthetic data only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


KEY = 'fixture-seller-api-token'
LOGIN = 'internal-fixture-user'
PASSWORD = 'internal-fixture-password'


def record(index, **changes):
    return dict(dict(id=f'00{index}', status='Active', status_type='ACTIVE',
                     ip='11.22.33.44', port_http=8000 + index, login=LOGIN, password=PASSWORD,
                     rotation='https://never-follow.invalid/', country_alpha3='DEU'), **changes)


def account(*rows):
    data = dict(ipv4=list(rows), ipv6=[], mobile=[], isp=[], mix=[], mix_isp=[], resident=[])
    return dict(status='success', errors=[], data=data)


class SellerTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.responses = []
        self.vault = secrets.MemoryVault()
        self.requests = 0
        self.transport = httpx.MockTransport(self.respond)

    def respond(self, request):
        self.requests += 1
        self.assertEqual(request.method, 'GET')
        self.assertEqual(str(request.url), provider_lists.SELLER_BASE + KEY + '/proxy/list')
        self.assertNotIn('Authorization', request.headers)
        self.assertNotIn('Cookie', request.headers)
        self.assertEqual(request.headers['Accept-Encoding'], 'identity')
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)

    def desk(self):
        desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(desk.close)
        desk.sync.transport = self.transport
        desk.sync.start()
        return desk

    def call(self, desk, action, **opts):
        reply = desk.handle('provider-' + action, dict(storage='system', source='proxyseller', **opts))
        self.private(reply)
        return reply

    def private(self, data):
        for marker in (KEY, LOGIN, PASSWORD, 'never-follow.invalid'):
            self.assertNotIn(marker, str(data))

    def test_account_reopens_scheduled_replacement_requires_explicit_review(self):
        desk = self.desk()
        self.responses.append(account(record(1), record(2)))
        ticket = self.call(desk, 'preview', key=KEY)['ticket']
        self.assertFalse(desk.handle('list', {})['items'])
        self.assertEqual(self.call(desk, 'connect', ticket=ticket, automatic=True, confirm=True)['count'], 2)
        desk.close()
        self.private((self.home / personal.PRIVATE_DB).read_bytes())
        desk = self.desk()
        self.assertTrue(self.call(desk, 'status')['automatic'])
        entries = desk.handle('list', {})['items']
        self.assertEqual([row['provider'] for row in entries], ['Proxy-Seller'] * 2)
        self.assertEqual([row['managed_by'] for row in entries], ['Proxy-Seller'] * 2)
        self.private(entries)
        conn = desk._db['system']
        conn.execute('UPDATE provider_account SET next_sync=0')
        self.responses.extend([account(record(1), record(3)) for _ in range(2)])
        with self.assertRaisesRegex(personal.PersonalError, 'provider_reduced'):
            desk.sync._fetch('system', None, scheduled=True, source='proxyseller')
        review = self.call(desk, 'refresh')
        self.assertTrue(review['review'])
        self.assertEqual((review['removed'], review['added']), (1, 1))
        self.assertEqual(desk.handle('list', {})['items'], entries)
        self.call(desk, 'apply', ticket=review['ticket'], confirm=True)
        self.assertEqual(self.requests, 3)
        self.responses.append(account(record(1, password='updated-secret'), record(3)))
        self.assertEqual(self.call(desk, 'refresh')['changed'], 1)
        self.assertEqual(self.call(desk, 'disconnect', confirm=True)['connected'], False)
        self.assertTrue(all(not row.get('managed') for row in desk.handle('list', {})['items']))

    def test_malformed_or_truncated_list_never_wipes_the_previous_account(self):
        desk = self.desk()
        self.responses.append(account(record(1)))
        ticket = self.call(desk, 'preview', key=KEY)['ticket']
        self.call(desk, 'connect', ticket=ticket, confirm=True)
        original = desk.handle('list', {})['items']
        partial = account(record(2))
        del partial['data']['isp']
        one_page = account()
        one_page['data'] = {'items': [record(2)]}
        for data in (partial, one_page, account(record(1), record(2, id='001')),
                     account(record(2, id=None)), account(record(2, status_type='EXPIRED')),
                     account(record(2, password=KEY)), account(record(2, login='echo-'+KEY)),
                     account(record(2, ip='127.0.0.1')), account(record(2), record(2, id='other')),
                     dict(status='error', errors=[{'message': KEY}], data=None), account()):
            self.responses.append(data)
            with self.assertRaises(personal.PersonalError) as caught:
                self.call(desk, 'refresh')
            self.private(caught.exception)
            self.assertEqual(desk.handle('list', {})['items'], original)

    def test_key_cannot_change_url_or_reach_http_logging_or_error_details(self):
        for bad in (None, '', '/', 'a/../b', 'a?query', '%0a', 'user:pass', 'a b', 'a'*1025):
            with self.assertRaisesRegex(personal.PersonalError, 'provider_key'):
                provider_lists.proxyseller(bad, transport=self.transport)
        self.assertEqual(self.requests, 0)
        cases = [
            (httpx.Response(302, headers={'Location': 'https://never-follow.invalid/'}), 'provider_unavailable'),
            (httpx.Response(401), 'provider_key'), (httpx.Response(403), 'provider_key'),
            (httpx.Response(429), 'provider_rate'), (httpx.Response(503), 'provider_unavailable'),
            (httpx.ReadTimeout(KEY), 'provider_unavailable'),
            (httpx.Response(200, content=b'{"data":[],"data":[]}', headers={'content-length':'0'}), 'provider_format'),
            (httpx.Response(200, headers={'content-length':str(5*1024*1024)}), 'provider_limit'),
        ]
        with self.assertNoLogs('httpx', level='INFO'):
            for response, code in cases:
                self.responses.append(response)
                with self.assertRaisesRegex(personal.PersonalError, code) as caught:
                    provider_lists.proxyseller(KEY, transport=self.transport)
                self.private(caught.exception)
            self.responses.append(account(record(1)))
            with patch('httpx.HTTPTransport', return_value=self.transport) as default:
                result = provider_lists.proxyseller(KEY)
            default.assert_called_once_with(trust_env=False)
            self.private(result)
        self.assertEqual(self.requests, len(cases) + 1)

    def test_stop_after_headers_cannot_apply_a_list(self):
        self.responses.append(account(record(1)))
        with self.assertRaisesRegex(personal.PersonalError, 'unavailable'):
            provider_lists.proxyseller(KEY, transport=self.transport, cancelled=lambda: self.requests > 0)

    def test_local_api_consumes_confirmed_ticket_and_disallows_key_changes(self):
        server = ServerFixture(self.home)
        self.addCleanup(server.close)
        server.app.personal.sync.transport = self.transport
        self.responses.append(account(record(1)))

        def post(op, **payload):
            reply = server.client.post('/api/personal/provider-' + op,
                                       json=dict(source='proxyseller', storage='session', **payload))
            self.private(reply.text)
            self.assertIn('no-store', reply.headers['cache-control'])
            return reply

        ticket = post('preview', key=KEY).json()['ticket']
        self.assertEqual(post('connect', ticket=ticket, key='replacement', confirm=True).status_code, 400)
        self.assertNotEqual(post('connect', ticket=ticket, confirm=True).status_code, 200)
        self.responses.append(account(record(1)))
        ticket = post('preview', key=KEY).json()['ticket']
        self.assertEqual(post('connect', ticket=ticket, confirm=True).status_code, 200)
        self.assertEqual(post('status').json()['count'], 1)
        self.assertEqual(self.requests, 2)

    def test_key_and_key_bearing_path_are_private(self):
        for value in (dict(source='proxyseller', key=KEY), {'Proxy-Seller': {'key': KEY}},
                      'proxyseller_key=' + KEY, '/personal/api/v2/' + KEY + '/proxy/list',
                      provider_lists.SELLER_BASE + KEY + '/proxy/list'):
            self.assertTrue(backup_guard.contains_credential(value))
            self.assertTrue(backup_guard.contains_credential(json.dumps(value)))
        self.assertFalse(backup_guard.contains_credential('https://proxy-seller.com/'))
