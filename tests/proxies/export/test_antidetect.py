"""Import files and API calls for antidetect browsers.

The live test needs an installed Mihomo core: set PROXY_WORKBENCH_TEST_CORE_DATA to
its data folder. Without the variable it is skipped. Only 127.0.0.1 is contacted.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
import httpx

from proxy_workbench.proxies.export import antidetect, antidetect_push
from proxy_workbench.base import tls
from proxy_workbench.proxies.export.antidetect import FORMATS, Row, export, group_rows, local_row, prepare, render, save
from proxy_workbench.proxies.export.antidetect_push import SERVICES, preview, push
from proxy_workbench.unblock.nodes.model import UnblockError


LINK = 'https://p.example/ip?key=k1'
SOCKS = dict(scheme='socks5h', host='192.0.2.10', port=1080, username='user', password='s3cret-pw', country='DE',
             label='Shop {1}: a', change_url=LINK)
HTTP = dict(scheme='http', host='Proxy.Example.com', port='8080', username='', password='', country='PL', label='')
SSH = dict(scheme='ssh', host='192.0.2.12', port=22, username='root', password='toor-pw')
ROWS = [SOCKS, HTTP, SSH]


def reasons(result):
    return {item['index']: item['reason'] for item in result.skipped}


class Formats(unittest.TestCase):
    maxDiff = None

    def test_bytes_of_every_format(self):
        expected = {
            'adspower': b'socks5://user:s3cret-pw@192.0.2.10:1080[https://p.example/ip?key=k1]{Shop 1 a}\n'
                        b'http://proxy.example.com:8080{PL}\n'
                        b'ssh://root:toor-pw@192.0.2.12:22\n',
            'dolphin': b'socks5://user:s3cret-pw@192.0.2.10:1080:Shop 1 a[https://p.example/ip?key=k1]\n'
                       b'http://proxy.example.com:8080\n',
            'gologin': b'socks5://user:s3cret-pw@192.0.2.10:1080[https://p.example/ip?key=k1]:Shop 1 a\n'
                       b'http://proxy.example.com:8080\n',
            'multilogin': b'192.0.2.10:1080:user:s3cret-pw\n',
            'octo': b'socks5://user:s3cret-pw@192.0.2.10:1080\n'
                    b'http://proxy.example.com:8080\n'
                    b'ssh://root:toor-pw@192.0.2.12:22\n',
            'undetectable': b'192.0.2.10:1080:user:s3cret-pw\n',
            'incogniton': b'192.0.2.10:1080:user:s3cret-pw\n',
            'incogniton_csv': b'192.0.2.10:1080:user:s3cret-pw\n',
            'morelogin': b'socks5://user:s3cret-pw@192.0.2.10:1080[https://p.example/ip?key=k1]\n'
                         b'http://proxy.example.com:8080\n'
                         b'ssh://root:toor-pw@192.0.2.12:22\n',
            'kameleo': b'user:s3cret-pw@192.0.2.10:1080\n',
        }
        self.assertEqual(expected.keys(), FORMATS.keys())
        for name, content in expected.items():
            with self.subTest(name):
                self.assertEqual(render(ROWS, name, include_credentials=True), content)

    def test_registry_describes_the_dialog(self):
        for fmt in FORMATS.values():
            with self.subTest(fmt.id):
                public = json.loads(json.dumps(fmt.public()))
                self.assertTrue(public['doc'].startswith('https://'))
                self.assertLessEqual(set(public['schemes']), set(antidetect.SCHEMES))
        self.assertEqual({fmt.id for fmt in FORMATS.values() if fmt.change_url},
                         {'adspower', 'dolphin', 'gologin', 'morelogin'})

    def test_one_type_per_file_when_the_text_does_not_carry_it(self):
        first = export(ROWS, 'multilogin', include_credentials=True)
        self.assertEqual((first.scheme, first.filename), ('socks5', 'proxies-multilogin-socks5.txt'))
        self.assertEqual(reasons(first), {1: 'other_scheme', 2: 'unsupported_scheme'})
        second = export(ROWS, 'multilogin', include_credentials=True, scheme='http')
        self.assertEqual((second.content, second.scheme), (b'proxy.example.com:8080\n', 'http'))
        with self.assertRaises(UnblockError) as caught:
            export(ROWS, 'multilogin', include_credentials=True, scheme='ssh')
        self.assertEqual(caught.exception.code, 'unsupported_scheme')

    def test_undetectable_keeps_one_layout(self):
        rows = [HTTP, dict(HTTP, port=81, username='u', password='p'), dict(HTTP, port=82)]
        result = export(rows, 'undetectable', include_credentials=True)
        self.assertEqual((result.content, result.layout),
                         (b'proxy.example.com:8080\nproxy.example.com:82\n', '{host}:{port}'))
        self.assertEqual(reasons(result), {1: 'other_layout'})

    def test_name_and_link_that_do_not_fit_are_reported(self):
        rows = [dict(HTTP, label='Name', change_url=LINK)]
        for name, content, fields in (
                ('gologin', b'http://proxy.example.com:8080\n', ['name', 'change_url']),
                ('dolphin', b'http://proxy.example.com:8080[https://p.example/ip?key=k1]\n', ['name']),
                ('octo', b'http://proxy.example.com:8080\n', ['name', 'change_url']),
                ('adspower', b'http://proxy.example.com:8080[https://p.example/ip?key=k1]{Name}\n', [])):
            with self.subTest(name):
                result = export(rows, name, include_credentials=True)
                self.assertEqual(result.content, content)
                self.assertEqual([item['field'] for item in result.omitted], fields)

    def test_separators_in_an_account_never_change_the_line(self):
        for password in ('a:b', 'a b', 'a@b', 'a/b', 'a#b'):
            for name in ('adspower', 'dolphin', 'gologin', 'octo', 'morelogin'):
                with self.subTest(name, password=password):
                    result = export([dict(SOCKS, password=password)], name, include_credentials=True)
                    self.assertEqual((result.content, reasons(result)), (b'', {0: 'reserved_character'}))
        self.assertEqual(render([dict(SOCKS, password='a:b@c/d é')], 'kameleo', include_credentials=True),
                         b'user:a%3Ab%40c%2Fd%20%C3%A9@192.0.2.10:1080\n')
        self.assertEqual(render([dict(SOCKS, password='a@b/c')], 'multilogin', include_credentials=True),
                         b'192.0.2.10:1080:user:a@b/c\n')

    def test_csv_has_no_formulas_or_broken_cells(self):
        for value in ('=1+1', '+1', '-1', '@SUM(A1)'):
            with self.subTest(value):
                result = export([dict(SOCKS, password=value)], 'incogniton_csv', include_credentials=True)
                self.assertEqual((result.content, reasons(result)), (b'', {0: 'formula'}))
        result = export([dict(SOCKS, username='a,b'), dict(SOCKS, username='a"b')], 'incogniton_csv',
                        include_credentials=True)
        self.assertEqual(reasons(result), {0: 'reserved_character', 1: 'reserved_character'})
        # A generated key may start with a minus. The text for pasting keeps it.
        self.assertEqual(render([dict(SOCKS, password='-key')], 'incogniton', include_credentials=True),
                         b'192.0.2.10:1080:user:-key\n')
        self.assertEqual(Row.of(dict(HTTP, label=' =cmd|x', country='@X')).title, 'cmd|x')

    def test_ipv6_only_where_the_vendor_documents_it(self):
        row = dict(HTTP, host='2001:DB8::1', country='')
        for name in FORMATS:
            result = export([row], name, include_credentials=True)
            with self.subTest(name):
                if FORMATS[name].ipv6:
                    self.assertIn(b'[2001:db8::1]:8080', result.content)
                else:
                    self.assertEqual(reasons(result), {0: 'ipv6_not_documented'})

    def test_parts_follow_the_import_limit_and_lose_nothing(self):
        rows = [dict(HTTP, port=port) for port in range(1, 61)]
        result = export(rows, 'multilogin', include_credentials=True)
        self.assertEqual([part.count(b'\n') for part in result.parts], [25, 25, 10])
        self.assertEqual(b''.join(result.parts), result.content)
        self.assertEqual(export([], 'octo', include_credentials=True).parts, ())

    def test_without_credentials_nothing_secret_leaves(self):
        for name in FORMATS:
            content = render(ROWS, name, include_credentials=False)
            with self.subTest(name):
                self.assertIn(b'192.0.2.10:1080', content)
                for secret in (b'user', b's3cret', b'k1', b'root', b'toor'):
                    self.assertNotIn(secret, content)

    def test_secrets_stay_out_of_repr_and_public(self):
        result = export(ROWS, 'adspower', include_credentials=True)
        text = repr(result) + repr(Row.of(SOCKS)) + json.dumps([result.public(), Row.of(SOCKS).public()])
        for secret in ('s3cret', 'k1', "'user'", 'toor'):
            self.assertNotIn(secret, text)

    def test_bad_rows_are_skipped_with_a_reason(self):
        rows = [SOCKS, dict(SOCKS, scheme='vless'), dict(SOCKS, host='a b'), dict(SOCKS, port=0),
                dict(SOCKS, password='a\nb'), dict(SOCKS, change_url='file:///x'), dict(SOCKS, label='copy'),
                dict(SOCKS, password=''), dict(SOCKS, host='fe80::1%eth0')]
        result = export(rows, 'octo', include_credentials=True)
        self.assertEqual(result.content, b'socks5://user:s3cret-pw@192.0.2.10:1080\n')
        self.assertEqual(reasons(result), {
            1: 'unsupported_scheme', 2: 'invalid_server', 3: 'invalid_port', 4: 'invalid_account',
            5: 'invalid_change_url', 6: 'duplicate', 7: 'incomplete_account', 8: 'invalid_server'})

    def test_names_and_links_from_the_caller(self):
        rows = [dict(HTTP, port=port) for port in (1, 2)]
        self.assertEqual(render(rows, 'adspower', include_credentials=True, names='Shop', change_url=LINK),
                         b'http://proxy.example.com:1[https://p.example/ip?key=k1]{Shop 1}\n'
                         b'http://proxy.example.com:2[https://p.example/ip?key=k1]{Shop 2}\n')
        self.assertEqual(render(rows, 'adspower', include_credentials=True, names=['a', None],
                                change_url=[None, 'https://p.example/[x]?{y}']),
                         b'http://proxy.example.com:1{a}\n'
                         b'http://proxy.example.com:2[https://p.example/%5Bx%5D?%7By%7D]{PL}\n')
        kept = [dict(HTTP, label='Mine')]
        for empty in ('', ' '):
            self.assertEqual(render(kept, 'adspower', include_credentials=True, names=empty, change_url=''),
                             b'http://proxy.example.com:8080{Mine}\n')
        labels = [row.label for _, row in prepare(rows, include_credentials=True, names='x' * 200)[0]]
        self.assertEqual([len(label) <= antidetect.MAX_LABEL and label[-2:] for label in labels], [' 1', ' 2'])
        for options in (dict(names=['one']), dict(change_url=[LINK] * 3)):
            with self.subTest(options), self.assertRaises(UnblockError) as caught:
                render(rows, 'adspower', include_credentials=True, **options)
            self.assertEqual(caught.exception.code, 'length_mismatch')

    def test_save_is_private_and_atomic(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, 'proxies.txt')
            path.write_bytes(b'old')
            save(path, b'new')
            self.assertEqual(path.read_bytes(), b'new')
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with mock.patch.object(antidetect.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
                save(path, b'broken')
            self.assertEqual((path.read_bytes(), os.listdir(folder)), (b'new', ['proxies.txt']))

    def test_local_ports(self):
        from proxy_workbench.gateway import group_ports
        self.assertLessEqual({'port', 'name', 'country'}, group_ports._FIELDS)
        group = dict(id='a' * 16, name='Work', host='127.0.0.1', port=8101, country='DE', running=True)
        status = dict(groups=[group, dict(group, id='b' * 16, port=8102, running=False),
                              dict(group, id='c' * 16, port=8103, country=None)])
        self.assertEqual([row.port for row in group_rows(status)], [8101, 8103])
        rows = [*group_rows(status, scheme='http', ids=['a' * 16]), local_row(8200, 'local-key', label='Mine')]
        self.assertEqual(render(rows, 'adspower', include_credentials=True),
                         b'http://127.0.0.1:8101{Work}\n'
                         b'socks5://workbench:local-key@127.0.0.1:8200{Mine}\n')
        with self.assertRaises(UnblockError):
            group_rows(status, scheme='ssh')


class Browser:
    """A local imitation of one vendor API. It keeps records and accepts only documented fields."""

    def __init__(self, vendor, proxies=(), profiles=None):
        self.vendor, self.profiles, self.requests = vendor, dict(profiles or {}), []
        self.proxies = {str(number): dict(item) for number, item in enumerate(proxies, 101)}
        self.next, self.before, self.after = 500, None, None
        self.release = threading.Event()
        browser = self

        class Handler(BaseHTTPRequestHandler):
            def serve(self):
                size = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(size)) if size else None
                path = urlsplit(self.path)
                request = (self.command, path.path, body)
                browser.requests.append(dict(request=request, headers=dict(self.headers), query=parse_qs(path.query)))
                answer = browser.before and browser.before(request)
                if not answer:
                    answer = getattr(browser, browser.vendor)(*request, parse_qs(path.query))
                    answer = browser.after and browser.after(request, answer) or answer
                if answer == 'drop':
                    self.close_connection = True
                    return
                status, value, *headers = answer
                raw = json.dumps(value).encode()
                self.send_response(status)
                for name, text in headers:
                    self.send_header(name, text)
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                try:
                    self.wfile.write(raw)
                except OSError:
                    pass

            do_GET = do_POST = do_PATCH = serve

            def do_CONNECT(self):
                browser.requests.append(dict(request=('CONNECT', self.path, None), headers=dict(self.headers)))
                self.send_response(502)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=.01), daemon=True).start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()

    @property
    def writes(self):
        """Requests that change data."""
        reading = ('/list', '/page', '/detail')
        return [item['request'] for item in self.requests
                if item['request'][0] != 'GET' and not item['request'][1].endswith(reading)]

    def add(self, item):
        self.next += 1
        self.proxies[str(self.next)] = dict(item)
        return str(self.next)

    def adspower(self, method, path, body, query):
        assert method == 'POST'
        if path == '/api/v2/proxy-list/list':
            chosen = [dict(item, proxy_id=key) for key, item in self.proxies.items()
                      if key in body.get('proxy_id', self.proxies)]
            assert len(body.get('proxy_id', ())) <= 100
            start = (body['page'] - 1) * body['limit']
            return 200, dict(code=0, msg='Success', data=dict(list=chosen[start:start + body['limit']],
                                                              total=len(chosen), page=body['page']))
        if path == '/api/v2/proxy-list/create':
            for item in body:
                assert not item.keys() - {'type', 'host', 'port', 'user', 'password', 'proxy_url', 'remark'}
                assert type(item['port']) is str
            ids = [self.add(dict({'user': '', 'password': ''}, **item)) for item in body]
            return 200, dict(code=0, msg='Success', data=dict(proxy_id=ids[::-1]))
        if path == '/api/v2/browser-profile/list':
            found = [key for key in body['profile_id'] if key in self.profiles]
            return 200, dict(code=0, data=dict(list=[dict(
                profile_id=key, fbcc_proxy_acc_id=self.profiles[key] or '',
                user_proxy_config=dict(proxy_soft='other' if self.profiles[key] else 'no_proxy')) for key in found]))
        assert path == '/api/v2/browser-profile/update' and body.keys() == {'profile_id', 'proxyid'}
        self.profiles[body['profile_id']] = body['proxyid']
        return 200, dict(code=0, data={}, msg='Success')

    def dolphin(self, method, path, body, query):
        if (method, path) == ('GET', '/proxy'):
            page, limit = int(query['page'][0]), int(query['limit'][0])
            assert limit <= 100
            chosen = [dict(item, id=int(key)) for key, item in self.proxies.items()]
            return 200, dict(data=chosen[(page - 1) * limit:page * limit], total=str(len(chosen)), current_page=page)
        if (method, path) == ('POST', '/proxy'):
            assert not body.keys() - {'type', 'host', 'port', 'login', 'password', 'name', 'changeIpUrl'}
            assert type(body['port']) is int
            return 200, dict(data=dict(body, id=int(self.add(body))))
        profile = path.removeprefix('/browser_profiles/')
        if profile not in self.profiles:
            return 404, dict(success=False, error=dict(code='E_NOT_FOUND'))
        if method == 'PATCH':
            assert type(body['proxy']['id']) is int and len(body) == 1
            self.profiles[profile] = str(body['proxy']['id'])
        proxy = self.profiles[profile]
        return 200, dict(data=dict(id=int(profile), name='x', proxyId=int(proxy or 0),
                                   **({'proxy': dict(id=int(proxy))} if proxy else {})))

    def undetectable(self, method, path, body, query):
        if path == '/proxies/list':
            return 200, dict(code=0, status='success', data=self.proxies)
        if path == '/proxies/add':
            assert type(body['port']) is str and body['type'] in ('http', 'socks5')
            return 200, dict(code=0, status='success', data=dict(proxy_id=self.add(body)))
        profile = path.rsplit('/', 1)[1]
        if profile not in self.profiles:
            return 500, dict(code=1, status='error', data=dict(error='Invalid profile id'))
        if path.startswith('/profile/update/'):
            self.profiles[profile] = body['proxy']
            return 200, dict(code=0, status='success', data={})
        return 200, dict(code=0, status='success', data=dict(name='x', proxy=self.profiles[profile] or ''))

    def octo(self, method, path, body, query):
        path = path.removeprefix('/api/v2/automation')
        if (method, path) == ('GET', '/proxies'):
            return 200, dict(success=True, msg='', code=None,
                             data=[dict(item, uuid=key) for key, item in self.proxies.items()])
        if (method, path) == ('POST', '/proxies'):
            assert not body.keys() - {'type', 'host', 'port', 'login', 'password', 'title', 'change_ip_url'}
            return 201, dict(success=True, msg='', code=None, data=dict(body, uuid=self.add(body)))
        profile = path.removeprefix('/profiles/')
        if profile not in self.profiles:
            return 404, dict(success=False, msg='Not Found', data='', code='not_found')
        if method == 'PATCH':
            self.profiles[profile] = body['proxy']['uuid']
        proxy = self.profiles[profile]
        return 200, dict(success=True, data=dict(uuid=profile, proxy=dict(uuid=proxy) if proxy else None), code=None)

    def morelogin(self, method, path, body, query):
        assert method == 'POST'
        if path == '/api/proxyInfo/page':
            # The password is withheld from ordinary team members.
            chosen = [dict(item, id=key, password=None) for key, item in self.proxies.items()]
            start = (body['pageNo'] - 1) * body['pageSize']
            return 200, dict(code=0, msg=None, data=dict(dataList=chosen[start:start + body['pageSize']],
                                                         total=str(len(chosen)), current='1', pages='1'))
        if path == '/api/proxyInfo/add':
            assert type(body['proxyPort']) is int and '{' not in body['proxyName']
            return 200, dict(code=0, msg='', data=int(self.add(body)), requestId='r')
        if path == '/api/env/detail':
            if body['envId'] not in self.profiles:
                return 200, dict(code=19106, msg='missing', data=None, requestId='r')
            return 200, dict(code=0, data=dict(id=body['envId'], proxyId=self.profiles[body['envId']] or '0'))
        assert path == '/api/env/setProxy/batch' and body['proxy'].keys() == {'proxyId'}
        self.profiles.update(dict.fromkeys(body['envIds'], body['proxy']['proxyId']))
        return 200, dict(code=0, msg=None, data=True, requestId='r')


KEY = 'api-key-0123456789'
#: vendor: an existing record equal to HTTP, the documented record for SOCKS, the key header.
VENDORS = {
    'adspower': (dict(type='http', host='proxy.example.com', port='8080', user='', password=''),
                 dict(type='socks5', host='192.0.2.10', port='1080', user='user', password='s3cret-pw',
                      proxy_url=LINK, remark='Shop {1}: a'), ('Authorization', 'Bearer ' + KEY)),
    'dolphin': (dict(type='http', host='proxy.example.com', port=8080, login=None, password=None),
                dict(type='socks5', host='192.0.2.10', port=1080, login='user', password='s3cret-pw',
                     changeIpUrl=LINK, name='Shop {1}: a'), ('Authorization', 'Bearer ' + KEY)),
    'undetectable': (dict(type='http', host='proxy.example.com', port=8080, login='', password=''),
                     dict(type='socks5', host='192.0.2.10', port='1080', login='user', password='s3cret-pw',
                          ipchangelink=LINK, name='Shop {1}: a'), None),
    'octo': (dict(type='http', host='proxy.example.com', port=8080, login='', password=''),
             dict(type='socks5', host='192.0.2.10', port=1080, login='user', password='s3cret-pw',
                  change_ip_url=LINK, title='Shop {1}: a'), ('X-Octo-Api-Token', KEY)),
    'morelogin': (dict(proxyProvider=0, proxyIp='proxy.example.com', proxyPort=8080, username='', password=''),
                  dict(proxyProvider=2, proxyIp='192.0.2.10', proxyPort=1080, username='user', password='s3cret-pw',
                       refreshUrl=LINK, proxyName='Shop 1 : a', skipDuplicateProxy=True), ('Authorization', KEY)),
}


class Push(unittest.IsolatedAsyncioTestCase):
    maxDiff = None

    def setUp(self):
        self.pauses = []

        async def pause(seconds):
            self.pauses.append(seconds)
            await asyncio.sleep(0)
        patch = mock.patch.object(antidetect_push, '_sleep', pause)
        patch.start()
        self.addCleanup(patch.stop)

    def browser(self, vendor, **options):
        browser = Browser(vendor, **options)
        self.addCleanup(browser.close)
        return browser

    async def listen(self, handler):
        """The port of a server that never waits for its clients, so a socket left open fails a test, not hangs it."""
        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1]

    async def refused(self, code, call):
        with self.assertRaises(UnblockError) as caught:
            await call
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn(KEY, repr(caught.exception))

    async def run_push(self, browser, rows, **options):
        options = dict(key=KEY, address=browser.port, **options)
        callback = options.pop('on_result', None)
        plan = await preview(rows, browser.vendor, **options)
        return await push(rows, browser.vendor, confirm=plan.confirm, on_result=callback, **options)

    async def test_every_service_adds_records_and_fills_only_free_profiles(self):
        for vendor, (existing, record, header) in VENDORS.items():
            with self.subTest(vendor):
                browser = self.browser(vendor, proxies=[existing], profiles={'11': None, '12': None, '13': '7'})
                before = json.dumps(browser.proxies)
                rows = [SOCKS, HTTP, dict(SOCKS, scheme='vmess')]
                options = dict(key=KEY, address=browser.port, profiles={'11': 0, '12': 1, '13': 0, '14': 0, '15': 2})
                plan = await preview(rows, vendor, **options)
                self.assertEqual(browser.writes, [])
                self.assertEqual([(item['action'], item['reason']) for item in plan.items],
                                 [('create', None), ('exists', None), ('skip', 'unsupported_scheme')])
                self.assertEqual({item['profile']: item['reason'] for item in plan.profiles},
                                 {'11': None, '12': None, '13': 'profile_has_proxy', '14': 'profile_unavailable',
                                  '15': 'row_skipped'})
                report = await push(rows, vendor, confirm=plan.confirm, **options)
                self.assertEqual([item['status'] for item in report.items], ['created', 'exists', 'skipped'])
                self.assertEqual([item['proxy_id'] for item in report.items], ['501', '101', None])
                self.assertEqual({item['profile']: item['status'] for item in report.profiles},
                                 {'11': 'assigned', '12': 'assigned', '13': 'skipped', '14': 'skipped',
                                  '15': 'skipped'})
                self.assertEqual(browser.proxies.pop('501'), record)
                self.assertEqual(json.dumps(browser.proxies), before)
                self.assertEqual(browser.profiles, {'11': '501', '12': '101', '13': '7'})
                self.assertEqual(len(browser.writes), 3)
                for item in browser.requests:
                    if header:
                        self.assertEqual(item['headers'][header[0]], header[1])
                    else:
                        self.assertNotIn(KEY, json.dumps(item['headers']))
                shown = json.dumps([plan.public(), report.public()]) + repr(plan) + repr(report)
                for secret in ('s3cret', 'k1', KEY, "'user'"):
                    self.assertNotIn(secret, shown)

    async def test_a_second_push_adds_nothing(self):
        for vendor in VENDORS:
            with self.subTest(vendor):
                browser = self.browser(vendor)
                await self.run_push(browser, [SOCKS])
                report = await self.run_push(browser, [SOCKS])
                self.assertEqual([item['status'] for item in report.items], ['exists'])
                self.assertEqual((len(browser.writes), len(browser.proxies)), (1, 1))

    async def test_record_with_an_old_password_stays_beside_the_new_one(self):
        old = dict(VENDORS['octo'][1], password='old-pw', title='Mine')
        browser = self.browser('octo', proxies=[old])
        report = await self.run_push(browser, [SOCKS])
        self.assertEqual(report.items[0]['status'], 'created')
        self.assertEqual(browser.proxies, {'101': old, '501': VENDORS['octo'][1]})

    async def test_confirmation_belongs_to_one_list_and_one_state(self):
        browser = self.browser('octo', profiles={'p1': None})
        options = dict(key=KEY, address=browser.port, profiles=['p1'])
        for confirm in (None, '', True, 'yes'):
            await self.refused('confirm_required', push([SOCKS], 'octo', confirm=confirm, **options))
        self.assertEqual(browser.requests, [])
        confirm = (await preview([SOCKS], 'octo', **options)).confirm
        for rows in ([dict(SOCKS, password='other')], [dict(SOCKS, label='x')], [SOCKS, HTTP]):
            await self.refused('confirm_changed', push(rows, 'octo', confirm=confirm, **options))
        browser.profiles['p1'] = '9'
        await self.refused('confirm_changed', push([SOCKS], 'octo', confirm=confirm, **options))
        self.assertEqual(browser.writes, [])
        browser.profiles['p1'] = None
        self.assertEqual((await push([SOCKS], 'octo', confirm=confirm, **options)).public()['assigned'], 1)

    async def test_confirmation_belongs_to_one_account_and_works_once_at_a_time(self):
        browser = self.browser('adspower')
        confirm = (await preview([SOCKS], 'adspower', key=KEY, address=browser.port)).confirm
        await self.refused('confirm_changed', push([SOCKS], 'adspower', confirm=confirm, key='another-account',
                                                   address=browser.port))
        results = await asyncio.gather(*(push([SOCKS], 'adspower', confirm=confirm, key=KEY, address=browser.port)
                                         for _ in range(3)), return_exceptions=True)
        self.assertEqual(sorted(getattr(item, 'code', 'done') for item in results),
                         ['already_running', 'already_running', 'done'])
        self.assertEqual((len(browser.proxies), antidetect_push._running), (1, set()))

    async def test_profile_without_a_word_about_its_proxy_is_never_touched(self):
        for vendor, reading, hidden in (
                ('adspower', '/browser-profile/list', ['fbcc_proxy_acc_id']),
                ('adspower', '/browser-profile/list', ['user_proxy_config']),
                ('dolphin', '/browser_profiles/11', ['proxy', 'proxyId']),
                ('undetectable', '/profile/getinfo/11', ['proxy']), ('octo', '/profiles/11', ['proxy']),
                ('morelogin', '/api/env/detail', ['proxyId'])):
            with self.subTest(vendor, hidden=hidden):
                browser = self.browser(vendor, profiles={'11': None})

                def strip(request, answer, reading=reading, hidden=hidden):
                    if request[1].endswith(reading):
                        data = answer[1]['data']
                        for name in hidden:
                            (data['list'][0] if 'list' in data else data).pop(name, None)
                browser.after = strip
                report = await self.run_push(browser, [SOCKS], profiles=['11'])
                self.assertEqual((report.items[0]['status'], report.profiles[0]['status'],
                                  report.profiles[0]['reason']), ('created', 'skipped', 'profile_unavailable'))
                self.assertEqual(browser.profiles, {'11': None})

    async def test_a_password_that_the_service_hides_is_mentioned(self):
        browser = self.browser('morelogin', proxies=[dict(VENDORS['morelogin'][1], password='old-pw'),
                                                     VENDORS['morelogin'][0]])
        report = await self.run_push(browser, [SOCKS, HTTP])
        self.assertEqual([(item['status'], item['reason']) for item in report.items],
                         [('exists', 'password_hidden'), ('exists', None)])
        self.assertEqual(browser.writes, [])

    async def test_a_long_list_does_not_block_the_application(self):
        rows = [Row('socks5', f'10.0.{number // 250}.{number % 250}', 1080, 'u', 'p') for number in range(5000)]
        records = {str(number): ('socks5', f'10.1.{number // 250}.{number % 250}', 1080, 'u', 'p')
                   for number in range(20000)}
        records['hidden'], records['last'] = (*rows[-1].identity[:4], None), rows[-1].identity
        started = time.process_time()
        index = antidetect_push._index(records)
        found = [antidetect_push._find(index, row) for row in rows]
        self.assertLess(time.process_time() - started, 2)
        self.assertEqual((found[-1], set(found[:-1])), ('last', {None}))
        # An exact record comes first, a record with a hidden password is the second choice.
        self.assertEqual(antidetect_push._find(index, rows[-1], {'last'}), 'hidden')

    async def test_profile_taken_during_the_push_is_left_alone(self):
        browser = self.browser('octo', profiles={'p1': None})

        def take(request, answer):
            if request[0] == 'POST':
                browser.profiles['p1'] = 'foreign'
        browser.after = take
        report = await self.run_push(browser, [SOCKS], profiles=['p1'])
        self.assertEqual((report.profiles[0]['status'], report.profiles[0]['reason']),
                         ('skipped', 'profile_has_proxy'))
        self.assertEqual(browser.profiles, {'p1': 'foreign'})

    async def test_adspower_sends_one_batch_and_matches_unordered_identifiers(self):
        browser = self.browser('adspower', profiles={'a': None, 'b': None})
        rows = [dict(SOCKS, port=port) for port in range(1001, 1151)]
        report = await self.run_push(browser, rows, profiles={'a': 0, 'b': 149})
        self.assertEqual(sum(path.endswith('/create') for _, path, _ in browser.writes), 1)
        for item in report.items:
            self.assertEqual(browser.proxies[item['proxy_id']]['port'], str(1001 + item['index']))
        self.assertEqual({browser.proxies[browser.profiles[name]]['port'] for name in 'ab'}, {'1001', '1150'})
        self.assertTrue(all(0 < pause <= 1 for pause in self.pauses) and self.pauses)

    async def test_adspower_reads_profiles_together_unless_one_is_refused(self):
        browser = self.browser('adspower', profiles={f'p{number}': None for number in range(120)})
        rows = [dict(SOCKS, port=port) for port in range(1, 122)]
        options = dict(key=KEY, address=browser.port, profiles=[*browser.profiles, 'zz'])
        plan = await preview(rows, 'adspower', **options)
        self.assertEqual([item['profile'] for item in plan.profiles if item['reason']], ['zz'])
        self.assertEqual([len(item['request'][2]['profile_id']) for item in browser.requests[1:]], [100, 21])

        def refuse(request):
            if request[1].endswith('browser-profile/list') and 'zz' in request[2]['profile_id']:
                return 200, dict(code=-1, msg='wrong id', data={})
        browser.before = refuse
        again = await preview(rows, 'adspower', **options)
        self.assertEqual(again.profiles, plan.profiles)

    async def test_refused_batch_is_checked_row_by_row(self):
        browser = self.browser('adspower')

        def partial(request, answer):
            if request[1].endswith('/create'):
                browser.proxies.pop('502')
                return 200, dict(code=-1, data={}, msg='failed')
        browser.after = partial
        report = await self.run_push(browser, [SOCKS, dict(SOCKS, port=1081)])
        self.assertEqual([(item['status'], item['reason'], item['proxy_id']) for item in report.items],
                         [('created', None, '501'), ('failed', 'rejected', None)])

    async def test_every_page_of_the_existing_list_is_read(self):
        for vendor in ('adspower', 'dolphin', 'morelogin'):
            with self.subTest(vendor):
                existing = VENDORS[vendor][0]
                port = 'proxyPort' if vendor == 'morelogin' else 'port'
                browser = self.browser(vendor, proxies=[dict(existing, **{port: number}) for number in range(1, 252)])
                plan = await preview([dict(HTTP, port=251), dict(HTTP, port=252)], vendor, key=KEY,
                                     address=browser.port)
                self.assertEqual([item['action'] for item in plan.items], ['exists', 'create'])

    async def test_one_refused_row_does_not_stop_the_rest_or_show_the_reply(self):
        browser = self.browser('octo')

        def refuse(request):
            if request[0] == 'POST' and request[2]['port'] == 2:
                return 400, dict(validation_error=dict(body_params=[dict(input=request[2]['password'])]))
        browser.before = refuse
        report = await self.run_push(browser, [dict(SOCKS, port=port) for port in (1, 2, 3)])
        self.assertEqual([(item['status'], item['reason']) for item in report.items],
                         [('created', None), ('failed', 'rejected'), ('created', None)])
        self.assertNotIn('s3cret', repr(report) + json.dumps(report.public()))

    async def test_a_lost_key_stops_the_push(self):
        for status, reason in ((401, 'bad_key'), (402, 'plan_required'), (403, 'forbidden')):
            with self.subTest(status):
                browser = self.browser('dolphin')

                def deny(request, browser=browser, status=status):
                    if request[0] == 'POST' and browser.proxies:
                        return status, dict(success=False)
                browser.before = deny
                report = await self.run_push(browser, [dict(SOCKS, port=port) for port in (1, 2, 3)])
                self.assertEqual([(item['status'], item['reason']) for item in report.items],
                                 [('created', None), ('failed', reason), ('not_sent', reason)])
                self.assertEqual(len(browser.writes), 2)

    async def test_unclear_end_is_settled_by_the_list_and_never_repeated(self):
        for stored, end in ((True, 'wait'), (False, 'wait'), (True, 'drop'), (False, 'drop')):
            # The service must have time to store the record before we give up on a busy computer.
            limit = .4 if end == 'wait' else 60
            with self.subTest(stored=stored, end=end), mock.patch.object(antidetect_push, 'WRITE_TIMEOUT', limit):
                browser = self.browser('octo')

                def hang(request, answer, browser=browser, stored=stored, end=end):
                    if request[0] == 'POST':
                        if not stored:
                            browser.proxies.clear()
                        if end == 'wait':
                            browser.release.wait(5)
                        return 'drop'
                browser.after = hang
                report = await self.run_push(browser, [SOCKS, HTTP])
                code = 'timeout' if end == 'wait' else 'connection_lost'
                self.assertEqual([(item['status'], item['reason']) for item in report.items],
                                 [('created', None) if stored else ('failed', code), ('not_sent', code)])
                self.assertEqual(len(browser.writes), 1)

    async def test_a_change_may_take_longer_than_a_question(self):
        browser, limits, stream = self.browser('octo'), [], httpx.AsyncClient.stream

        def spy(client, method, path, *, timeout, **options):
            limits.append((method, timeout.connect, timeout.read))
            return stream(client, method, path, timeout=timeout, **options)
        with mock.patch.object(httpx.AsyncClient, 'stream', spy):
            await self.run_push(browser, [SOCKS])
        self.assertEqual(limits, [('GET', 15, 15), ('GET', 15, 15), ('POST', 15, 60)])
        self.assertLess(antidetect_push.WRITE_TIMEOUT, antidetect_push.DEADLINE * 2)

    async def test_a_reply_that_never_ends_is_given_up(self):
        closed = asyncio.Event()

        async def drip(reader, writer):
            try:
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n')
                while not reader.at_eof():
                    writer.write(b' ')
                    await writer.drain()
                    await asyncio.sleep(.02)
            except (OSError, asyncio.IncompleteReadError):
                pass
            writer.close()
            closed.set()
        port = await self.listen(drip)
        with mock.patch.object(antidetect_push, 'DEADLINE', .3):
            await asyncio.wait_for(self.refused('timeout', preview([SOCKS], 'undetectable', address=port)), 5)
        await asyncio.wait_for(closed.wait(), 5)

    async def test_unclear_end_without_a_list_stays_unknown(self):
        browser = self.browser('undetectable')
        browser.after = lambda request, answer: 'drop' if request[0] == 'POST' or browser.writes else None
        report = await self.run_push(browser, [SOCKS])
        self.assertEqual((report.items[0]['status'], report.items[0]['reason']), ('unknown', 'connection_lost'))

    async def test_rate_limit_waits_as_asked_and_gives_up_on_a_long_ban(self):
        browser, answers = self.browser('octo'), [(429, {}, ('Retry-After', '3')), (429, {})]
        browser.before = lambda request: answers.pop() if request[0] == 'POST' and answers else None
        report = await self.run_push(browser, [SOCKS])
        self.assertEqual((report.items[0]['status'], self.pauses), ('created', [1, 3]))
        self.assertEqual(len(browser.proxies), 1)
        browser.before = lambda request: (429, {}, ('Retry-After', '3600')) if request[0] == 'POST' else None
        report = await self.run_push(browser, [HTTP])
        self.assertEqual((report.items[0]['status'], report.items[0]['reason']), ('failed', 'rate_limited'))
        self.assertNotIn(3600, self.pauses)
        browser.before = lambda request: (429, {}, ('Retry-After', '9' * 5000)) if request[0] == 'POST' else None
        self.assertEqual((await self.run_push(browser, [HTTP])).items[0]['reason'], 'rate_limited')

    async def test_morelogin_reports_a_limit_and_a_refusal_inside_a_normal_reply(self):
        browser, codes = self.browser('morelogin'), [35000, 99009]

        def limit(request):
            if request[1].endswith('/add') and codes:
                return 200, dict(code=codes.pop(), msg='API requests are too frequent.', data=None, requestId='r')
        browser.before = limit
        report = await self.run_push(browser, [SOCKS, HTTP])
        self.assertEqual([item['status'] for item in report.items], ['created', 'created'])
        self.assertEqual((self.pauses, len(browser.proxies)), ([1, 2], 2))
        for code, reason, calls in ((35000, 'rate_limited', 3), (99002, 'forbidden', 1)):
            with self.subTest(code):
                browser = self.browser('morelogin')
                browser.before = lambda request, code=code: (
                    200, dict(code=code, msg='', data=None)) if request[1].endswith('/add') else None
                report = await self.run_push(browser, [SOCKS, HTTP])
                self.assertEqual([(item['status'], item['reason']) for item in report.items],
                                 [('failed', reason), ('not_sent', reason)])
                self.assertEqual(len(browser.writes), calls)

    async def test_cancel_stops_requests_and_keeps_finished_rows(self):
        browser, seen, started = self.browser('octo'), [], threading.Event()

        def hold(request, answer):
            if request[0] == 'POST' and request[2]['port'] == 2:
                started.set()
                browser.release.wait(5)
        browser.after = hold
        rows = [dict(SOCKS, port=port) for port in (1, 2, 3)]
        task = asyncio.create_task(self.run_push(browser, rows, on_result=seen.append))
        self.assertTrue(await asyncio.to_thread(started.wait, 5))
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        browser.release.set()
        self.assertEqual([(item['index'], item['status'], item['reason']) for item in seen],
                         [(0, 'created', None), (1, 'unknown', 'cancelled')])
        self.assertEqual([body['port'] for _, _, body in browser.writes], [1, 2])
        self.assertEqual(antidetect_push._running, set())

    async def test_cancel_during_a_batch_or_an_assignment_names_what_was_sent(self):
        for vendor, path, options, expected in (
                ('adspower', '/create', {}, [(0, 'unknown'), (1, 'unknown')]),
                ('octo', '/profiles/p1', dict(profiles=['p1']), [(0, 'created'), (1, 'created'), (0, 'unknown')])):
            with self.subTest(vendor):
                browser, seen, started = self.browser(vendor, profiles={'p1': None}), [], threading.Event()

                def hold(request, answer, browser=browser, path=path, started=started):
                    if request in browser.writes and request[1].endswith(path):
                        started.set()
                        browser.release.wait(5)
                browser.after = hold
                task = asyncio.create_task(self.run_push(browser, [SOCKS, HTTP], on_result=seen.append, **options))
                self.assertTrue(await asyncio.to_thread(started.wait, 5))
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                browser.release.set()
                self.assertEqual([(item['index'], item['status']) for item in seen], expected)

    async def test_closed_browser_old_version_and_strange_replies(self):
        with socket.socket() as closed:
            closed.bind(('127.0.0.1', 0))
            port = closed.getsockname()[1]
        await self.refused('not_running', preview([SOCKS], 'undetectable', address=port))
        browser = self.browser('adspower')
        for answer, code in (((404, {}), 'api_missing'), ((200, []), 'bad_response'), ((502, {}), 'service_error'),
                             ((200, dict(code=0, data=dict(list='x'))), 'bad_response'),
                             ((302, {}, ('Location', 'http://192.0.2.1/')), 'bad_response'),
                             ((200, dict(code=-1, msg=KEY)), 'rejected')):
            with self.subTest(code=code):
                browser.before = lambda request, answer=answer: answer
                await self.refused(code, preview([SOCKS], 'adspower', key=KEY, address=browser.port))
        for total in ('\u00b2', '9' * 5000, -1, []):
            browser.before = lambda request, total=total: (200, dict(code=0, data=dict(list=[], total=total)))
            plan = await preview([SOCKS], 'adspower', key=KEY, address=browser.port)
            self.assertEqual(plan.items[0]['action'], 'create')
        odd = dict(id=[1], type=[1], host=[1], port={}, proxyProvider=[1], proxyIp={}, username=[], profile_id=[1])
        for vendor, data in (('adspower', dict(list=[odd])), ('dolphin', [odd]), ('undetectable', {'1': odd}),
                             ('octo', [odd]), ('morelogin', dict(dataList=[odd]))):
            with self.subTest(vendor):
                browser = self.browser(vendor)
                browser.before = lambda request, data=data: (200, dict(data=data))
                plan = await preview([SOCKS], vendor, key=KEY, address=browser.port, profiles=['11'])
                self.assertEqual((plan.items[0]['action'], plan.profiles[0]['reason']),
                                 ('create', 'profile_unavailable'))

    async def test_addresses_keys_and_profiles_are_checked_before_any_request(self):
        for service, address in (('adspower', 'http://192.0.2.1:50325'), ('adspower', 'https://dolphin-anty-api.com'),
                                 ('octo', 'https://octo.example'), ('octo', 'http://app.octobrowser.net'),
                                 ('octo', 'https://app.octobrowser.net@192.0.2.1'), ('octo', 'http://127.0.0.1')):
            with self.subTest(address):
                await self.refused('address_not_allowed', preview([SOCKS], service, key=KEY, address=address))
        self.assertEqual(antidetect_push._base(SERVICES['octo'], 'app.octobrowser-mirror1.com'),
                         'https://app.octobrowser-mirror1.com')
        self.assertEqual(antidetect_push._base(SERVICES['undetectable'], '[::1]:25326'), 'http://[::1]:25326')
        # The window of the browser shows only the number of its port.
        self.assertEqual(antidetect_push._base(SERVICES['adspower'], ' 50326'), 'http://127.0.0.1:50326')
        browser = self.browser('octo')
        options = dict(address=browser.port)
        await self.refused('key_required', preview([SOCKS], 'octo', **options))
        await self.refused('invalid_key', preview([SOCKS], 'octo', key='a\r\nX: y', **options))
        await self.refused('unknown_service', preview([SOCKS], 'other'))
        for profiles, code in ((['a/b'], 'invalid_profile'), ([None], 'invalid_profile'),
                               (['a', 'a'], 'duplicate_profile'), ({11: 0, '11': 0}, 'duplicate_profile'),
                               ('12', 'invalid_profile'), ({'a': 1}, 'profile_without_proxy')):
            with self.subTest(code=code):
                await self.refused(code, preview([SOCKS], 'octo', key=KEY, profiles=profiles, **options))
        self.assertEqual(browser.requests, [])

    async def test_cloud_api_can_go_through_a_local_port(self):
        port = self.browser('octo')
        await self.refused('unreachable', preview([SOCKS], 'octo', key=KEY, address='app.octobrowser-mirror1.com',
                                                  via=f'http://127.0.0.1:{port.port}'))
        self.assertEqual([item['request'][:2] for item in port.requests],
                         [('CONNECT', 'app.octobrowser-mirror1.com:443')])
        self.assertNotIn(KEY, json.dumps(port.requests))
        await self.refused('invalid_via', preview([SOCKS], 'octo', key=KEY, via='ftp://127.0.0.1:1'))

    async def test_logs_hold_no_key_and_no_account(self):
        browser = self.browser('dolphin')
        with self.assertLogs(level=logging.DEBUG) as logs:
            await self.run_push(browser, [SOCKS])
        for secret in (KEY, 's3cret', 'k1'):
            self.assertNotIn(secret, '\n'.join(logs.output))


    async def test_broken_socks_port_is_reported_and_its_key_is_not_logged(self):
        async def answer(reader, writer):
            await reader.read(100)
            writer.write(replies.pop())
            await writer.drain()
            writer.write_eof()
            asked.append(await reader.read())
            writer.close()
            if len(asked) == count:
                closed.set()
        asked, replies, closed = [], [b'', b'junk', b'\x05', b'\x05\xff', b'\x05\x02'], asyncio.Event()
        count = len(replies)
        via = f'socks5://workbench:local-port-key@127.0.0.1:{await self.listen(answer)}'
        with self.assertLogs(level=logging.DEBUG) as logs:
            for _ in range(count):
                await self.refused('unreachable', preview([SOCKS], 'octo', key=KEY, via=via))
        await asyncio.wait_for(closed.wait(), 5)    # Every socket is closed without waiting for the garbage collector.
        self.assertEqual(replies, [])
        self.assertIn('httpcore.', ''.join(logs.output))
        self.assertNotIn('local-port-key', ''.join(logs.output))
        self.assertNotIn(KEY.encode(), b''.join(asked))

    async def test_silent_socks_port_does_not_hold_the_preview(self):
        closed = asyncio.Event()

        async def silent(reader, writer):
            await reader.read()
            writer.close()
            closed.set()
        via = f'socks5://127.0.0.1:{await self.listen(silent)}'
        with mock.patch.object(antidetect_push, 'DEADLINE', .3):
            await asyncio.wait_for(self.refused('timeout', preview([SOCKS], 'octo', key=KEY, via=via)), 5)
        await asyncio.wait_for(closed.wait(), 5)


class Cloud:
    """An HTTP proxy in front of a TLS server that answers like the Octo API with an empty list."""

    def __init__(self, folder, name='app.octobrowser.net'):
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        now = datetime.now(timezone.utc)
        certificate = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                       .public_key(key.public_key()).serial_number(x509.random_serial_number())
                       .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
                       .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), False)
                       .sign(key, hashes.SHA256()))
        self.root = Path(folder, 'root.pem')
        self.root.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        pair = Path(folder, 'pair.pem')
        pair.write_bytes(self.root.read_bytes() + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(pair)
        self.connects, self.requests = [], []

    async def __aenter__(self):
        self.server = await asyncio.start_server(self.serve, '127.0.0.1', 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *error):
        self.server.close()

    async def serve(self, reader, writer):
        try:
            self.connects.append(await reader.readuntil(b'\r\n\r\n'))
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            await writer.start_tls(self.context)
            while True:
                self.requests.append(await reader.readuntil(b'\r\n\r\n'))
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 26\r\n\r\n{"success":true,"data":[]}')
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async def check(self, case, via):
        """The key leaves only inside TLS to the real host, never to a server with a foreign certificate."""
        with self.trusted(None):
            await case.refused('unreachable', preview([SOCKS], 'octo', key=KEY, via=via))
        case.assertEqual((len(self.connects), self.requests), (1, []))
        with self.trusted(self.root):
            plan = await preview([SOCKS], 'octo', key=KEY, via=via)
        case.assertEqual([item['action'] for item in plan.items], ['create'])
        case.assertIn(KEY.encode(), b''.join(self.requests))
        case.assertTrue(all(item.startswith(b'CONNECT app.octobrowser.net:443 ') for item in self.connects))
        case.assertNotIn(KEY.encode(), b''.join(self.connects))

    def trusted(self, root):
        context = ssl.create_default_context(cafile=root)
        return mock.patch.object(tls, 'default_context', return_value=context)


class Ports(unittest.IsolatedAsyncioTestCase):
    refused = Push.refused

    async def test_key_reaches_only_the_verified_cloud_host(self):
        with tempfile.TemporaryDirectory() as folder:
            async with Cloud(folder) as cloud:
                await cloud.check(self, f'http://127.0.0.1:{cloud.port}')

    async def test_exported_local_port_opens_the_real_gateway(self):
        from proxy_workbench.gateway import server as gateway

        async def ask(port, *messages):
            reader, writer = await asyncio.open_connection('127.0.0.1', port)
            try:
                replies = []
                for message in messages:
                    writer.write(message)
                    replies.append(await asyncio.wait_for(reader.read(100), 5))
                return replies
            finally:
                writer.close()

        with tempfile.TemporaryDirectory() as folder:
            listener = await asyncio.to_thread(gateway.Background, Path(folder), port=0, token='port-key_1')
            try:
                line = render([local_row(listener.port, listener.token)], 'octo', include_credentials=True)
                address = urlsplit(line.decode().strip())
                self.assertEqual((address.scheme, address.hostname, address.port),
                                 ('socks5', '127.0.0.1', listener.port))
                for password, status in ((address.password, 0), ('other', 1)):
                    user, secret = address.username.encode(), password.encode()
                    login = bytes([1, len(user)]) + user + bytes([len(secret)]) + secret
                    method, answer = await ask(address.port, b'\x05\x01\x02', login)
                    self.assertEqual((method, bool(answer[1])), (b'\x05\x02', bool(status)))
            finally:
                await asyncio.to_thread(listener.close)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA'), 'no Mihomo core')
    async def test_exported_lines_and_a_cloud_api_work_through_the_real_core(self):
        """Mihomo plays the local port: an account with every separator, then SOCKS5 and HTTP with a plain one."""
        from proxy_workbench.vpn.distribution import resolve_pinned

        binary = (await asyncio.to_thread(resolve_pinned, Path(os.environ['PROXY_WORKBENCH_TEST_CORE_DATA'])))[0]
        with tempfile.TemporaryDirectory() as folder:
            async with Cloud(folder) as cloud:
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1', 0))
                    port = sock.getsockname()[1]
                hard = 'a:b@c/d#[1]{2} \u00e9%41'
                config = {'mode': 'rule', 'log-level': 'warning', 'ipv6': False, 'dns': {'enable': False},
                          'proxies': [{'name': 'stub', 'type': 'http', 'server': '127.0.0.1', 'port': cloud.port}],
                          'listeners': [{'name': 'local', 'type': 'mixed', 'listen': '127.0.0.1', 'port': port,
                                         'users': [{'username': 'workbench', 'password': 'port-key_1'},
                                                   {'username': 'hard', 'password': hard}]}],
                          'rules': ['MATCH,stub']}
                path = Path(folder, 'config.json')
                path.write_text(json.dumps(config))
                process = subprocess.Popen([str(binary), '-d', folder, '-f', str(path)], stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL)
                try:
                    deadline = time.monotonic() + 10
                    while True:
                        try:
                            (await asyncio.open_connection('127.0.0.1', port))[1].close()
                            break
                        except OSError:
                            self.assertIsNone(process.poll())
                            self.assertLess(time.monotonic(), deadline)
                            await asyncio.sleep(.05)
                    for scheme in ('socks5', 'http'):
                        line = render([local_row(port, 'port-key_1', scheme=scheme)], 'octo',
                                      include_credentials=True).decode().strip()
                        with self.subTest(scheme):
                            cloud.connects.clear()
                            cloud.requests.clear()
                            await cloud.check(self, line)
                            await self.refused('unreachable', preview([SOCKS], 'octo', key=KEY,
                                                                      via=line.replace('port-key_1', 'wrong')))
                    row = dict(scheme='socks5', host='127.0.0.1', port=port, username='hard', password=hard)
                    self.assertEqual(reasons(export([row], 'octo', include_credentials=True)),
                                     {0: 'reserved_character'})
                    line = render([row], 'kameleo', include_credentials=True).decode().strip()
                    self.assertEqual(unquote(urlsplit('//' + line).password), hard)
                    with cloud.trusted(cloud.root):
                        plan = await preview([SOCKS], 'octo', key=KEY, via='socks5://' + line)
                    self.assertEqual(plan.items[0]['action'], 'create')
                finally:
                    process.terminate()
                    process.wait(5)


class Prepare(unittest.TestCase):
    def test_limit_and_order(self):
        with self.assertRaises(UnblockError) as caught:
            prepare([HTTP] * (antidetect.MAX_ROWS + 1), include_credentials=True)
        self.assertEqual(caught.exception.code, 'too_many_rows')
        usable, skipped = prepare([dict(HTTP, port=0), HTTP, SOCKS], include_credentials=True)
        self.assertEqual(([index for index, _ in usable], skipped),
                         ([1, 2], [dict(index=0, reason='invalid_port')]))


if __name__ == '__main__':
    unittest.main()
