"""Provider account isolation and data loss prevention on synthetic lists."""
import json
from pathlib import Path
import tempfile
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_sync import page, row
from tests.support.web_support import ServerFixture


KEY = 'local-key-marker'
SECRET = 'local-secret-marker'
WEB = 'local-webshare-marker'
LOGIN = 'local-login-marker'
PASSWORD = 'local-password-marker'


def cheap(i, *, protocol='HTTP', login=LOGIN, host='11.22.33.44', password=PASSWORD):
    return dict(id=i, status='ACTIVE', countryCode='DE', proxyType=protocol,
                authentication=dict(username=login, password=password),
                connection=dict(connectIp=host, httpPort=8000+i, httpsPort=9000+i, socks5Port=10000+i))


class ProviderListTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.pages, self.requests = [], []
        self.vault = secrets.MemoryVault()
        self.start()

    def start(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.response)
        self.desk.sync.start()

    def response(self, request):
        self.requests.append((request.method, request.url.host))
        self.assertEqual(request.method, 'GET')
        self.private(str(request.url))
        if request.url.host == 'api.proxy-cheap.com':
            self.assertEqual(str(request.url), provider_lists.CHEAP_LIST)
            self.assertEqual(request.headers.get('X-Api-Key'), KEY)
            self.assertEqual(request.headers.get('X-Api-Secret'), SECRET)
            self.assertNotIn('Authorization', request.headers)
        else:
            self.assertEqual(request.url.host, 'proxy.webshare.io')
            self.assertEqual(request.headers['Authorization'], 'Token '+WEB)
            self.assertNotIn('X-Api-Key', request.headers)
            self.assertNotIn('X-Api-Secret', request.headers)
        result = self.pages.pop(0)
        return result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)

    def private(self, data):
        for secret in (KEY, SECRET, WEB, LOGIN, PASSWORD):
            self.assertNotIn(secret, str(data))

    def call(self, operation, source='proxycheap', storage='system', **fields):
        result = self.desk.handle('provider-' + operation, dict(source=source, storage=storage, **fields))
        self.private(result)
        return result

    def connect(self, items, source='proxycheap', storage='system', auto=False):
        self.pages.append(items)
        keys = dict(key=KEY, secret=SECRET) if source=='proxycheap' else dict(key=WEB)
        ticket = self.call('preview', source, storage, **keys)['ticket']
        return self.call('connect', source, storage, ticket=ticket, confirm=True, automatic=auto)

    def records(self):
        data = self.desk.handle('list', {})
        self.private(data)
        return data['items']

    def test_isolated_accounts_and_legacy_links_survive_restart_and_disconnect(self):
        self.connect(page(dict(row(1), id='1')), source='webshare', auto=True)
        self.connect([cheap(1)])
        self.assertEqual(len(self.vault.refs()), 4)
        self.assertEqual({i['provider'] for i in self.records()}, {'Webshare', 'Proxy-Cheap'})
        self.assertEqual({i['managed_by'] for i in self.records()}, {'Webshare', 'Proxy-Cheap'})
        before = next(x for x in self.records() if x['provider']=='Webshare')
        self.desk.close()
        self.private((self.home / personal.PRIVATE_DB).read_bytes())
        self.start()
        self.assertEqual(self.call('status')['count'], 1)
        self.assertEqual(self.call('status','webshare')['count'], 1)
        self.assertTrue(self.call('status','webshare')['automatic'])
        self.assertFalse(self.call('status')['automatic'])
        self.pages.append([cheap(1, password='updated-secret')])
        self.assertEqual(self.call('refresh')['changed'], 1)
        self.assertIn(before, self.records())
        self.call('disconnect', confirm=True)
        self.assertEqual(len(self.vault.refs()), 3)
        self.assertEqual([x['id'] for x in self.records() if x.get('managed')], [before['id']])
        self.assertTrue(self.call('status','webshare')['automatic'])
        self.pages.append(page(dict(row(1), id='1')))
        self.assertEqual(self.call('refresh', 'webshare')['unchanged'], 1)
        self.assertEqual(len(self.records()), 2)
        self.assertFalse(self.pages)

    def test_replacing_credentials_keeps_usage_and_unreconciled_reservations(self):
        self.connect([cheap(1)])
        old = self.records()[0]['id']
        self.desk.handle('update',dict(ids=[old],provider='Custom',limit_mb=2))
        self.assertEqual(self.records()[0]['managed_by'], 'Proxy-Cheap')
        conn = self.desk._db['system']
        for table, field, value in [('private_traffic','bytes',175),('private_holds','ceiling',2000000)]:
            conn.execute(f'CREATE TABLE {table}(id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, '
                         f'{field} INTEGER NOT NULL)')
            conn.execute(f'INSERT INTO {table} VALUES(?,?)',(old,value))
        self.pages.append([cheap(1,password='rotated')])
        self.assertEqual(self.call('refresh')['changed'],1)
        new = self.records()[0]
        self.assertNotEqual(new['id'],old)
        self.assertEqual((new['provider'],new['traffic_bytes'],new['reserved_bytes']),('Custom',175,2000000))
        self.assertTrue(new['over_limit'])
        self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_reduced_list_requires_its_own_ticket_no_second_fetch(self):
        self.connect([cheap(1), cheap(2)],auto=True)
        conn = self.desk._db['system']
        conn.execute('UPDATE provider_account SET next_sync=0')
        before = self.records()
        self.pages += [[cheap(1)], [cheap(1)]]
        with self.assertRaisesRegex(personal.PersonalError, 'provider_reduced'):
            self.desk.sync._fetch('system',None,source='proxycheap',scheduled=True)
        self.assertEqual(self.records(), before)
        self.assertEqual(self.call('status')['error'], 'provider_reduced')
        decision = self.call('refresh')
        self.assertTrue(decision['review'])
        self.assertEqual(decision['removed'], 1)
        self.assertEqual(self.records(), before)
        ticket = decision['ticket']
        for op, source in [('connect','proxycheap'), ('apply','webshare')]:
            with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
                self.call(op, source, confirm=True, ticket=ticket)
        self.assertEqual(self.call('apply', ticket=ticket, confirm=True)['count'], 1)
        self.assertEqual(len(self.requests), 3)
        self.assertTrue(self.call('status')['automatic'])
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('apply', ticket=ticket, confirm=True)

    def test_intervening_user_edit_aborts_reduction(self):
        self.connect([cheap(1), cheap(2)])
        self.pages.append([cheap(1)])
        ticket = self.call('refresh')['ticket']
        self.desk.handle('update',dict(ids=[self.records()[1]['id']], note='do not lose'))
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('apply', ticket=ticket, confirm=True)
        self.assertEqual(len(self.records()),2)
        self.assertEqual(self.records()[1]['note'], 'do not lose')

    def test_incomplete_or_corrupt_responses_keep_existing_records(self):
        self.connect([cheap(1), cheap(2)])
        before = self.records()
        for bad in ([], [cheap(3),dict(cheap(4),status='UNKNOWN')], [cheap(3),cheap(3)],
                    [cheap(3,host='127.0.0.1')], [cheap(3,login=SECRET)], [cheap(4,password=KEY)],
                    [cheap(3,protocol='invalid')], [dict(cheap(3),id=True)], {'items':[cheap(1)]},
                    httpx.Response(200, content=b'[{"id":1,"id":2}]'),
                    httpx.Response(200, json=[cheap(2)],headers={'content-length':'5'}),
                    httpx.Response(302, headers={'location':'https://elsewhere.invalid'}),
                    httpx.Response(403,text=SECRET), httpx.Response(206,json=[cheap(1)])):
            self.pages.append(bad)
            with self.assertRaises(personal.PersonalError) as error:
                self.call('refresh')
            self.private(error.exception)
            self.assertEqual(self.records(), before)
            self.assertFalse(self.pages)
        self.pages.append(httpx.Response(429))
        for _ in range(2):
            with self.assertRaisesRegex(personal.PersonalError,'provider_rate'):
                self.call('refresh')
        self.assertEqual(self.records(),before)

    def test_pending_orders_do_not_block_active_refresh_or_permit_silent_removal(self):
        self.connect([cheap(1), cheap(2)])
        self.pages.append([cheap(1), cheap(2, password='updated'), dict(id=3,status='PENDING')])
        self.assertEqual(self.call('refresh')['changed'],1)
        self.pages.append([cheap(1),dict(id=2,status='EXPIRED')])
        self.assertTrue(self.call('refresh')['review'])
        self.assertEqual(len(self.records()),2)
        self.pages.append([dict(id=1,status='PENDING')])
        with self.assertRaisesRegex(personal.PersonalError, 'provider_empty'):
            self.call('refresh')
        self.assertEqual(len(self.records()),2)

    def test_keys_and_tickets_cannot_cross_accounts_or_network_destinations(self):
        for params in (dict(source='https://untrusted.invalid', key=KEY), dict(key=KEY),
                       dict(key=KEY,secret='bad\nsecret'),dict(source='webshare',key=KEY,secret=SECRET)):
            with self.assertRaises(personal.PersonalError):
                self.call('preview',**params)
        self.assertFalse(self.requests)
        self.pages.append([cheap(4)])
        ticket = self.call('preview', key=KEY, secret=SECRET)['ticket']
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect','webshare',confirm=True,ticket=ticket)
        self.assertFalse(self.records())
        self.assertEqual(self.call('connect',confirm=True,ticket=ticket)['count'],1)

    def test_import_seller_and_cheap_json_through_local_desktop(self):
        server = ServerFixture(self.home/'local')
        self.addCleanup(server.close)
        server.app.personal._factory = lambda: None
        seller = dict(ip='11.22.33.44',port_http='8066',status='Active',login=LOGIN,password=PASSWORD,
                      rotation='https://example.invalid/never-fetch')
        def post(op, body, code=200):
            reply = server.client.post('/api/personal/'+op, json=body)
            self.assertEqual(reply.status_code,code,reply.text[:128])
            self.private(reply.text)
            self.assertEqual(reply.headers['cache-control'],'no-store')
            return reply.json()
        for doc, name in [(dict(status='success', errors=[], data={'items':[seller]}),'Proxy-Seller'),
                          ([cheap(3,protocol='SOCKS5')],'Proxy-Cheap')]:
            result=post('preview',dict(text=json.dumps(doc)))
            self.assertEqual(result['provider'], name)
            self.assertEqual(result['authenticated'], 1)
            imported=post('import',dict(ticket=result['ticket'],storage='session',provider=name))
            self.assertEqual(imported['added'],1)
            post('import',dict(ticket=result['ticket'],storage='session'),409)
        records=post('list',{})['items']
        self.assertEqual({x['proxy'] for x in records}, {'http://11.22.33.44:8066','socks5://11.22.33.44:10003'})
        self.assertFalse(any(x.get('managed') for x in records))
        for bad in [dict(status='success',errors=[{'message':KEY}],data={'items':[seller]}),
                    dict(status='success',errors=[],data={'items':[seller,{}]}),[cheap(1),{}]]:
            post('preview',dict(text=json.dumps(bad)),400)
        self.assertEqual(post('list',{})['items'],records)
        self.assertFalse(self.requests)

    def test_file_storage_round_trip_shares_neither_key_nor_rows(self):
        phrase = 'local-only-passphrase-for-dummy-file'
        self.desk.handle('vault-create',dict(password=phrase,confirm=True))
        self.connect([cheap(1)],storage='file')
        self.connect(page(row(2)),source='webshare',storage='file')
        self.desk.handle('vault-lock',{})
        self.assertEqual(self.records(),[])
        self.private((self.home/'personal.pwv').read_bytes())
        self.desk.handle('vault-unlock',dict(password=phrase))
        self.pages.extend([[cheap(1)],page(row(2))])
        for source in ('proxycheap','webshare'):
            self.assertEqual(self.call('refresh',source,storage='file')['unchanged'],1)
        self.assertEqual(len(self.records()),2)
