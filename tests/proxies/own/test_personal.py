"""Exercise the actual local GUI with synthetic credentials and non-forwarding fixtures."""
import asyncio
import base64
import gzip
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
from socketserver import StreamRequestHandler, TCPServer
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.base import secrets
from tests.support.web_support import ServerFixture


LOGIN = 'synthetic-login'
PASSWORD = 'non-secret-marker'
HOST = 'owned.invalid:8412'
LINE = f'{HOST}:{LOGIN}:{PASSWORD}'
TARGET = 'https://service.invalid/ok'


class PersonalTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.start()

    def start(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)

    def call(self, operation, **body):
        return self.desk.handle(operation, body)

    def add(self, text=LINE, storage='session', **meta):
        plan = self.call('preview', text=text)
        self.masked(plan)
        result = self.call('import', ticket=plan['ticket'], storage=storage, **meta)
        self.masked(result)
        return result

    def masked(self, value):
        for marker in (LOGIN, PASSWORD):
            self.assertNotIn(marker, str(value))

    def test_format_preview_and_conflicts(self):
        batch = '\n'.join(['\ufeff# header', LINE, f'http://{LOGIN}:{PASSWORD}@{HOST}',
                           f'{LOGIN}:other@{HOST}', f'{LOGIN}2:1%40%3A@{HOST}',
                           f'socks5://{LOGIN}:{PASSWORD}@[2001:db8::1]:8100',
                           f'socks5h://{LOGIN}:{PASSWORD}@{HOST}', 'http://example.invalid:80',
                           f'http://{LOGIN}@{HOST}', f'ftp://{LOGIN}:{PASSWORD}@{HOST}',
                           f'https://{LOGIN}:%00@{HOST}', f'{LOGIN}3:123:pass@{HOST}'])
        entries, plan = personal.parse_list(batch)
        self.masked(entries)
        self.masked(plan)
        self.assertEqual((plan['valid'], plan['authenticated'], plan['duplicates'], plan['rejected']), (6, 5, 1, 4))
        self.assertEqual([x['line'] for x in plan['issues']], [4, 9, 10, 11])
        self.assertEqual(entries[1].password, '1@:')
        self.assertEqual(entries[-1].endpoint.canonical, 'http://' + HOST)
        self.assertEqual(entries[-1].password, '123:pass')
        self.assertEqual(self.call('preview', text='broken')['ticket'], None)
        with self.assertRaisesRegex(personal.PersonalError, 'too_many_rows'):
            personal.parse_list('\n'.join([LINE] * 1001))

    def test_preview_expiration_and_explicit_storage(self):
        self.vault = None
        plan = self.call('preview', text=LINE)
        self.assertFalse(plan['system_available'])
        ticket = plan['ticket']
        with self.assertRaisesRegex(personal.PersonalError, 'vault_unavailable'):
            self.call('import', ticket=ticket, storage='system')
        self.call('discard', ticket=ticket)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('import', ticket=ticket, storage='session')
        again = self.call('preview', text=LINE)['ticket']
        self.desk._expire(ticket)
        with patch.object(personal.time, 'monotonic', return_value=10**14):
            with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
                self.call('import', ticket=again, storage='session')
        self.assertFalse(self.desk.path.exists())

    def test_private_index_restart_and_one_hundred_accounts_one_address(self):
        batch = '\n'.join(f'{HOST}:{LOGIN}{i}:{PASSWORD}' for i in range(100))
        result = self.add(batch, 'system')
        self.assertEqual(result['added'], 100)
        self.assertEqual(len(set(x['id'] for x in result['items'])), 100)
        self.assertEqual(len(self.vault.refs()), 100)
        with patch.object(self.vault, 'get', wraps=self.vault.get) as read:
            self.assertEqual(self.add(batch, 'system')['skipped'], 100)
            self.assertLessEqual(read.call_count, 100)
        self.add()
        self.assertEqual(self.call('list')['summary']['total'], 101)
        self.desk.close()
        for file in self.home.iterdir():
            self.assertEqual(file.name, personal.PRIVATE_DB)
            self.masked(file.read_bytes())
        self.start()
        self.assertEqual(self.call('list')['summary']['total'], 100)

    def test_os_vault_failure_rolls_back_whole_batch(self):
        first = self.vault.mark_ready
        def fail_second(ref):
            if len([r for r in self.vault.refs() if self.vault.state(r) == 'ready']):
                raise secrets.SecretVaultLocked(PASSWORD)
            first(ref)
        with patch.object(self.vault, 'mark_ready', side_effect=fail_second):
            with self.assertRaises(secrets.SecretVaultLocked):
                self.add(LINE + '\n' + LINE.replace(LOGIN, 'another'), 'system')
        self.assertFalse(self.vault.refs())
        self.assertEqual(self.call('list')['items'], [])

    def test_update_expiry_rotate_delete_and_retry(self):
        tomorrow = (date.today() + timedelta(days=3)).isoformat()
        result = self.add(LINE + '\n' + LINE.replace(LOGIN, 'another'), 'system',
                          provider='Fixture', note='note', expires=tomorrow, limit_mb=3000)
        self.assertEqual(result['summary']['expiring'], 2)
        ids = [row['id'] for row in result['items']]
        self.assertEqual(self.call('rotate', ids=ids, password='updated')['changed'], ids)
        self.assertTrue(all(self.vault.get(ref).password == 'updated' for ref in self.vault.refs()))
        expired = self.call('update', ids=ids, expires='2000-01-01')
        self.assertEqual(expired['items'][0]['status'], 'expired')
        self.assertEqual(self.call('export', ids=ids)['skipped'], 2)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
            self.call('check', ids=ids, target=TARGET)
        with patch.object(self.vault, 'delete', return_value=False):
            failed = self.call('delete', ids=ids)
            self.assertEqual(failed['failed'], ids)
            self.assertTrue(all(row['status'] == 'delete_pending' for row in failed['items']))
        self.assertFalse(self.call('delete', ids=ids)['items'])
        self.assertFalse(self.vault.refs())

    def test_exports_require_confirmation_and_use_escaped_values(self):
        rows = self.add(f'https://{LOGIN}:{PASSWORD}%40%23%3A@{HOST}\nsocks5h://u:p@{HOST}')['items']
        ids = [row['id'] for row in rows]
        for fmt in ('txt', 'clash', 'sing-box'):
            self.masked(self.call('export', ids=ids, format=fmt))
            with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                self.call('export', ids=ids, format=fmt, include_credentials=True)
            data = self.call('export', ids=ids, format=fmt, include_credentials=True, confirm=True)['content']
            if fmt == 'txt':
                self.assertIn(PASSWORD + '%40%23%3A@', data)
            else:
                records = json.loads(data)['proxies' if fmt == 'clash' else 'outbounds']
                self.assertEqual(records[0]['password'], PASSWORD + '@#:')
                self.assertTrue(records[0]['tls'])
                self.assertEqual(records[1]['password'], 'p')
        self.assertFalse(self.desk.path.exists())

    def test_selection_rejected_on_partial_or_malformed_id_list(self):
        item = self.add()['items'][0]
        for ids in ([], [item['id'], 'missing'], [item['id']] * 2, None):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
                self.call('delete', ids=ids)
        self.assertEqual(self.call('list')['summary']['total'], 1)
        self.masked(self.desk._session.get(self.desk._session.refs()[0]))
        with self.desk._store('session').resolve(item['id']) as resolved:
            self.masked(resolved)
        self.assertEqual(resolved.auth, ('', ''))

    def check(self, ids, target=TARGET):
        self.call('check', ids=ids, target=target)
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        return self.call('list')

    def test_proxy_http_handshake_real_loopback_non_forwarding(self):
        seen = []
        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_CONNECT(self):
                seen.append((self.path, self.headers.get('Proxy-Authorization'), self.headers.get('Authorization')))
                self.send_response(407)
                self.end_headers()

        stub = ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        self.addCleanup(stub.server_close)
        thread = threading.Thread(target=stub.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(stub.shutdown)
        item = self.add(LINE.replace('8412', str(stub.server_port)))['items'][0]
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            data = self.check([item['id']])
        token = base64.b64encode(f'{LOGIN}:{PASSWORD}'.encode()).decode()
        self.assertEqual(seen, [('service.invalid:443', 'Basic ' + token, None)])
        self.assertEqual(data['items'][0]['status'], 'auth_failed')
        self.masked(data)

    def test_socks_login_rejection_stays_distinct_from_unreachable_endpoint(self):
        offers = []

        class Fixture(StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(3)
                greeting = self.rfile.read(3)
                self.wfile.write(b'\x05\x02')
                version = self.rfile.read(1)
                login = self.rfile.read(self.rfile.read(1)[0])
                password = self.rfile.read(self.rfile.read(1)[0])
                offers.append((greeting, version, login == LOGIN.encode(), password == PASSWORD.encode()))
                self.wfile.write(b'\x01\x01')

        server = self.enterContext(TCPServer(('127.0.0.1', 0), Fixture))
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(server.shutdown)
        line = f'socks5h://{LOGIN}:{PASSWORD}@owned.invalid:{server.server_address[1]}'
        item = self.add(line)['items'][0]
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            data = self.check([item['id']])
        self.assertEqual(offers, [(b'\x05\x01\x02', b'\x01', True, True)])
        self.assertEqual(data['items'][0]['status'], 'auth_failed')
        self.masked(data)

    def test_independent_status_and_target_cooldown(self):
        names = ['pass', 'wrong', 'refused', 'timeout', 'dns', 'fail']
        ids = [row['id'] for row in self.add('\n'.join(
            f'{name}.invalid:8123:{name}:{PASSWORD}' for name in names))['items']]

        async def resolve(endpoint, *, dual=False):
            if endpoint.host == 'dns.invalid':
                raise socket.gaierror(PASSWORD)
            return '192.0.2.1'

        def client(endpoint, address, auth, settings):
            def respond(request):
                self.assertEqual(auth, (endpoint.host.split('.')[0], PASSWORD))
                self.assertEqual(str(request.url), TARGET)
                self.assertNotIn('proxy-authorization', request.headers)
                if auth[0] == 'timeout':
                    raise httpx.ConnectTimeout(PASSWORD)
                return httpx.Response({'pass': 200, 'wrong': 407, 'refused': 403, 'fail': 502}[auth[0]])
            return httpx.AsyncClient(transport=httpx.MockTransport(respond))

        with patch.object(personal_check, 'resolve_address', side_effect=resolve), \
                patch.object(personal_check, 'private_client', side_effect=client):
            result = self.check(ids)
        self.masked(result)
        self.assertEqual([x['status'] for x in result['items']],
                         ['passed', 'auth_failed', 'blocked', 'timeout', 'dns_error', 'failed'])
        with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
                patch.object(personal_check, 'private_client', return_value=httpx.AsyncClient(
                    transport=httpx.MockTransport(lambda req: httpx.Response(429)))) as transport:
            stopped = self.check(ids)
        self.assertEqual(transport.call_count, 1)
        self.assertEqual(stopped['progress']['error'], 'target_unavailable')
        self.assertEqual(stopped['items'], result['items'])

    def test_opt_in_exit_country_uses_existing_response_and_only_local_data(self):
        country_db = geoip.default_path(self.home)
        country_db.parent.mkdir()
        with gzip.open(country_db, 'wt') as stream:
            stream.write('11.22.33.44,11.22.33.44,DE\n')
        item = self.add(storage='system')['items'][0]
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_echo'):
            self.call('check', ids=[item['id']], target='http://service.invalid/', exit_lookup=True)
        for payload, enabled, expected in (
                (b'{"ip":"11.22.33.44"}', False, None),
                (b'{"origin":"11.22.33.44"}', True, 'DE'),
                (b'11.22.33.44\n', True, 'DE'),
                (b'{"ip":"11.22.33.44","origin":"11.22.33.44"}', True, None),
                (b'{"ip":"11.22.33.44","ip":"11.22.33.44"}', True, None),
                (b'<div>11.22.33.44</div>', True, None)):
            calls = []

            def echo(request):
                calls.append(str(request.url))
                return httpx.Response(200, content=payload)

            with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
                    patch.object(personal_check, 'private_client', return_value=httpx.AsyncClient(
                        transport=httpx.MockTransport(echo))):
                self.call('check', ids=[item['id']], target=TARGET, exit_lookup=enabled)
                self.desk.worker.join(3)
            self.assertEqual(calls, [TARGET])
            result = self.call('list')['items'][0]
            self.assertEqual((result['status'], result['country']), ('passed', expected))
            self.assertNotIn('11.22.33.44', str(result))
            self.assertNotIn(b'11.22.33.44', self.desk.path.read_bytes())

    def test_no_local_egress_denylist_and_mixed_resolution(self):
        for url in ('file:///etc/hosts', 'https://u:p@some.invalid', 'http://localhost', 'http://127.1',
                    'http://[::1]:8000/', 'https://a.invalid/#abc', 'https://a.invalid:0/'):
            with self.assertRaises(ValueError):
                personal_check.check_config(url)
        item = self.add()['items'][0]
        self.home.joinpath('denylist.txt').write_text('192.0.2.0/24\n')
        with patch.object(personal_check, 'resolve_address', return_value='192.0.2.2'), \
                patch.object(personal_check, 'private_client') as transport:
            self.assertEqual(self.check([item['id']])['items'][0]['status'], 'blocked')
            transport.assert_not_called()
        answers = [(0, 0, 0, '', (address, 8412)) for address in ('1.1.1.1', '127.0.0.1')]
        with patch.object(socket, 'getaddrinfo', return_value=answers):
            with self.assertRaises(ValueError):
                asyncio.run(personal_check.resolve_address(personal.parse_entry(LINE).endpoint))

    def test_cancel_does_not_destroy_last_observation(self):
        started = threading.Event()
        async def pending(*args):
            started.set()
            await asyncio.sleep(10)
        item = self.add()['items'][0]
        with patch.object(personal_check, 'check_one', side_effect=pending):
            self.call('check', ids=[item['id']], target=TARGET)
            self.assertTrue(started.wait(2))
            with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                self.call('delete', ids=[item['id']])
            self.call('stop')
            self.desk.worker.join(2)
        self.assertFalse(self.desk.running)
        self.assertEqual(self.call('list')['items'], [item])

    def test_gateway_one_selected_login_loopback_only_and_no_fallback(self):
        seen = []

        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get('Proxy-Authorization')))
                self.send_response(200)
                self.send_header('Content-Length', '2')
                self.end_headers()
                self.wfile.write(b'ok')

        stub = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        self.addCleanup(stub.server_close)
        thread = threading.Thread(target=stub.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(stub.shutdown)
        line = LINE.replace('8412', str(stub.server_port))
        ids = [row['id'] for row in self.add(line + '\n' + line.replace(LOGIN, 'chosen'), 'system')['items']]
        selected = [ids[1]]
        self.assertIsNone(self.call('list')['listener'])
        with self.assertRaisesRegex(personal.PersonalError, 'check_first'):
            self.call('connect', ids=selected, confirm=True)
        target = 'http://web.invalid/fixture'
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            self.assertEqual(self.check(selected, target)['summary']['passed'], 1)
            for body in (dict(ids=selected), dict(ids=ids, confirm=True)):
                with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                    self.call('connect', **body)
            state = self.call('connect', ids=selected, confirm=True)
            self.masked(state)
            listener = self.desk.listener
            self.assertFalse(listener.lan)
            self.assertEqual(listener.server.sockets[0].getsockname()[0], '127.0.0.1')
            local = state['listener']['url']
            self.assertEqual(local, f'http://127.0.0.1:{listener.port}')
            with self.assertRaisesRegex(personal.PersonalError, 'disconnect_first'):
                self.call('delete', ids=selected)
            with httpx.Client(proxy=local, timeout=4, trust_env=False) as client:
                self.assertEqual(client.get(target).text, 'ok')
                self.assertEqual(len(seen), 2)
                token = base64.b64encode(f'chosen:{PASSWORD}'.encode()).decode()
                self.assertEqual(seen, [(target, 'Basic ' + token)] * 2)
                response = httpx.get(local + '/status', trust_env=False)
                self.assertNotIn('owned.invalid', response.text)
                self.assertEqual(response.json()['proxies'], 1)
                self.vault.lock()
                refused = client.get(target)
                self.assertEqual(refused.status_code, 502)
                self.assertEqual(refused.headers.get_list('connection'), ['close'])
                self.vault.unlock()
                self.home.joinpath('denylist.txt').write_text('127.0.0.1\n')
                self.assertEqual(client.get(target).status_code, 502)
                self.assertEqual(len(seen), 2)
            live = self.call('list')['items'][1]['traffic_bytes']
            self.assertGreater(live, 0)
            self.assertIsNone(self.call('disconnect')['listener'])
            self.assertFalse(listener.thread.is_alive())
            self.desk.close()
            self.start()
            stopped = self.call('list')['items']
            self.assertEqual(stopped[1]['traffic_bytes'], live)
            self.assertEqual(stopped[0]['traffic_bytes'], 0)
            self.assertFalse(self.call('delete', ids=selected)['failed'])


class PersonalHTTP(unittest.TestCase):
    def test_authenticated_ui_import_no_store_no_echo(self):
        fixture = ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(fixture.close)
        fixture.app.personal._factory = lambda: None
        client = fixture.client
        self.assertIn('personal-proxies', client.get('/').text)
        self.assertEqual(client.get('/personal.js').status_code, 200)
        base = '/api/personal/'
        url = f'http://127.0.0.1:{fixture.server.server_port}'
        with httpx.Client(base_url=url, trust_env=False) as other:
            self.assertEqual(other.post(base + 'list', json={}).status_code, 403)
        replies = [client.post(base + 'preview', json={'text': LINE})]
        ticket = replies[0].json()['ticket']
        replies.append(client.post(base + 'import', json={'ticket': ticket, 'storage': 'session'}))
        self.assertEqual(replies[-1].json()['added'], 1)
        replies.append(client.post(base + 'import', json={'ticket': ticket, 'storage': 'session'}))
        self.assertEqual(replies[-1].status_code, 409)
        replies.append(client.post(base + 'list', json={}))
        self.assertEqual(replies[-1].json()['summary']['total'], 1)
        replies.append(client.post(base + 'list?foo', json={}))
        self.assertEqual(replies[-1].status_code, 400)
        replies.append(client.post(base + 'export', content=b'{"confirm":false,"confirm":true}'))
        self.assertEqual(replies[-1].status_code, 400)
        with patch.object(fixture.app.personal, 'handle', side_effect=RuntimeError(PASSWORD)):
            replies.append(client.post(base + 'list', json={}))
            self.assertEqual(replies[-1].status_code, 409)
        for response in replies:
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertNotIn(LOGIN, response.text)
            self.assertNotIn(PASSWORD, response.text)
