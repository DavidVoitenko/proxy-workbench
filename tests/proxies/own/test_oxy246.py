"""Private Oxylabs list, local owner API and Desktop. Only loopback is reachable."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists, oxylabs as oxy
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.checks import test_personal_browser as browser
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_restart171 import PHRASE
from tests.support.web_support import ServerFixture


UUID = 'dda5a6f2-5c49-4d21-bea7-3c1ff85d7327'
OTHER = '32d740ec-1550-477a-ac2a-e0c83094d8b0'
FORM = dict(api_username='fixture-api-username', api_password='test-api:password', list_uuid=UUID,
            proxy_username='fixture-proxy-login', proxy_password='test-proxy:password')
BASIC = 'Basic ' + base64.b64encode(f"{FORM['api_username']}:{FORM['api_password']}".encode()).decode()
LISTS = '/v1/proxies/lists'
PATHS = [LISTS, LISTS + '/' + UUID]
KEY = 'private-list-key'


def index(size=1, **overrides):
    return [dict(uuid=OTHER, ips_count=1500), dict(dict(uuid=UUID, key=KEY, ips_count=size,
            href='http://untrusted.invalid/' + OTHER), **overrides)]


def row(number=1, **overrides):
    return dict(dict(ip=f'11.55.77.{number}', port='60000', country='BE', city='Brussels'), **overrides)


def private(test, value):
    for marker in (*FORM.values(), OTHER, KEY, BASIC, UUID.upper()):
        test.assertNotIn(marker, str(value))


class Adapter(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.replies, self.calls = [], []
        self.open_desk()

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.respond)

    def respond(self, request):
        self.assertIn(str(request.url), ['https://api.oxylabs.io' + path for path in PATHS])
        self.assertEqual(request.method, 'GET')
        self.assertEqual(request.headers['authorization'], BASIC)
        self.assertEqual(request.headers['accept-encoding'], 'identity')
        self.assertFalse(set(request.headers) & {'range', 'if-range', 'cookie', 'referer', 'proxy-authorization'})
        self.assertFalse(request.content)
        self.calls.append(request.url.path)
        data = self.replies.pop(0)
        if isinstance(data, Exception):
            raise data
        if isinstance(data, httpx.Response):
            return data
        return httpx.Response(200, json=data, headers={'Set-Cookie': 'private=fixture'})

    def call(self, action, storage='session', **params):
        reply = self.desk.handle('provider-' + action, dict(source='oxylabs', storage=storage, **params))
        private(self, reply)
        return reply

    def connect(self, storage='session', automatic=False):
        self.replies.extend([index(), [row(username=KEY, password=FORM['api_password'])]])
        preview = self.call('preview', storage, **dict(FORM, list_uuid=UUID.upper()))
        self.assertEqual(preview['added'], 1)
        self.assertFalse(self.desk.listing()['items'])
        self.call('connect', storage, ticket=preview['ticket'], confirm=True, automatic=automatic, interval_minutes=15)
        self.assertEqual(self.calls, PATHS)
        item, = self.desk.listing()['items']
        self.assertEqual((item['proxy'], item['managed_by'], item['provider_country'], item['status']),
                         ('http://11.55.77.1:60000', 'Oxylabs', 'BE', 'unchecked'))
        with self.desk._store(storage).resolve(item['id']) as access:
            self.assertEqual(access.auth, (FORM['proxy_username'], FORM['proxy_password']))
        return item

    def test_secrets_are_separate_and_uuid_is_only_accepted_during_preview(self):
        for field in FORM:
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.call('preview', **{k: v for k, v in FORM.items() if k != field})
        for changes in (dict(key=KEY), dict(protocol='socks5'), dict(url='https://unused.invalid/')):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.call('preview', **FORM, **changes)
        for changes in (dict(list_uuid=UUID + '/..'), dict(list_uuid=None), dict(list_uuid='0' * 36),
                        dict(api_username='a:b'), dict(api_password='bad\nheader'), dict(proxy_username='a:b'),
                        dict(proxy_password=' '), dict(proxy_password=FORM['api_password']),
                        dict(proxy_username=FORM['api_username']), dict(proxy_password=BASIC),
                        dict(proxy_password=UUID.upper()), dict(proxy_password='not valid\ud800')):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_key$'):
                self.call('preview', **dict(FORM, **changes))
        self.assertFalse(self.calls)
        self.replies.extend([index(), [row()]])
        ticket = self.call('preview', **FORM)['ticket']
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
            self.call('connect', ticket=ticket, confirm=True, list_uuid=OTHER)
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('connect', ticket=ticket, confirm=True)
        self.assertFalse(self.desk.listing()['items'])

    def test_incomplete_or_unsafe_account_and_detail_leave_saved_rows_untouched(self):
        original = self.connect()
        for code, requests in (
            ('provider_key', [[index()[0]]]), ('provider_key', [httpx.Response(401)]),
            ('provider_format', [index() + index()]), ('provider_format', [index(True)]),
            ('provider_limit', [index(1001)]), ('provider_empty', [index(0)]),
            ('provider_format', [index(has_more=True)]), ('provider_format', [index(uuid=UUID[:-1])]),
            ('provider_unavailable', [httpx.Response(302, headers={'Location': oxy.LISTS + '/' + OTHER})]),
            ('provider_format', [httpx.Response(200, json=index(), headers={'Link': '<more>; rel=next'})]),
            ('provider_format', [index(), httpx.Response(206, json=[row()])]),
            ('provider_format', [index(), httpx.Response(200, json=[row()], headers={'Content-Range': 'bytes 0-3/4'})]),
            ('provider_format', [index(), httpx.Response(200, content=b'[{"ip":"11.1.1.1","port":60000,"port":60000}]')]),
            ('provider_unavailable', [index(), httpx.ReadError(UUID)]),
            ('provider_key', [index(), httpx.Response(403)]),
            ('provider_unavailable', [index(), httpx.Response(307, headers={'Location': oxy.LISTS})]),
            ('provider_format', [index(2), [row()]]), ('provider_format', [index(), [row(), row(2)]]),
            ('provider_format', [index(2), [row(), row(port=60000)]]),
            *(('provider_format', [index(2), [row(), row(2, **fields)]]) for fields in (
                dict(ip='localhost'), dict(ip='::1'), dict(ip='10.0.0.1'), dict(ip='::ffff:11.55.77.1'),
                dict(ip='example.invalid'), dict(ip=123456789), dict(port=65432), dict(port=60000.0),
                dict(port='060000'), dict(country='ZZx'), dict(pagination=True))),
        ):
            self.calls.clear()
            self.replies.extend(requests)
            with self.subTest(code=code, requests=len(requests)):
                with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
                    self.call('refresh')
                self.assertEqual(self.calls, PATHS[:len(requests)])
                self.assertFalse(self.replies)
                self.assertEqual(self.desk.listing()['items'], [original])

    def test_combined_transfer_budget_and_cancellation(self):
        token = oxy.credentials(**FORM)
        mock = httpx.MockTransport(self.respond)
        self.replies.append(index())
        with self.assertRaisesRegex(personal.PersonalError, '^unavailable$'):
            oxy.oxylabs(token, transport=mock, cancelled=lambda: bool(self.calls))
        self.assertEqual(self.calls, PATHS[:1])
        self.replies.extend([index(), [row()]])
        with patch.object(provider_lists, '_LIMIT', len(httpx.Response(200, json=index()).content) + 1):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_limit$'):
                oxy.oxylabs(token, transport=mock)
        self.assertFalse(self.replies)

    def test_pause_on_second_request_is_shared_across_lists_and_stores(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.replies.extend([index(), httpx.Response(503, headers={'Retry-After': '1800'})])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as first:
            self.call('preview', **FORM)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as second:
            self.call('preview', 'file', **dict(FORM, list_uuid=OTHER, proxy_username='another-user'))
        self.assertEqual(first.exception.retry_at, second.exception.retry_at)
        self.assertEqual(self.calls, PATHS)
        private(self, self.desk.handle('provider-calendar', {}))

    def test_scheduled_addition_country_and_replacement_require_approval_after_restart(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        original = self.connect('file', automatic=True)
        self.desk.close()
        self.open_desk()
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.assertTrue(self.call('status', 'file')['automatic'])
        self.assertEqual(self.call('status', 'file')['interval_minutes'], 15)
        conn = self.desk._db['file']
        conn.execute('UPDATE provider_account SET next_sync=1')
        self.replies.extend([index(2), [row(), row(2)]])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_reduced$'):
            self.desk.sync._fetch('file', None, source='oxylabs', scheduled=True)
        self.assertEqual(self.call('status', 'file')['error'], 'provider_reduced')
        for rows, changed in (([row(), row(2)], 'added'), ([row(country='DE')], 'country_only'), ([row(2)], 'missing')):
            self.replies.extend([index(len(rows)), rows])
            plan = self.call('refresh', 'file')
            self.assertTrue(plan['review'])
            self.assertEqual((plan if changed == 'added' else plan['review_counts'])[changed], 1)
            self.assertEqual(self.desk.listing()['items'], [original])
            if changed != 'missing':
                self.call('discard', 'file', ticket=plan['ticket'])
        self.assertEqual(self.call('apply', 'file', ticket=plan['ticket'], confirm=True)['added'], 1)
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('apply', 'file', ticket=plan['ticket'], confirm=True)
        self.replies.extend([index(), [row(2)]])
        self.assertEqual(self.call('refresh', 'file')['unchanged'], 1)
        private(self, self.desk.listing())
        private(self, conn.serialize())
        private(self, (self.home / 'personal.pwv').read_bytes())
        self.call('disconnect', 'file', confirm=True)
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.assertFalse(self.call('status', 'file')['connected'])
        saved, = self.desk.listing()['items']
        self.assertFalse(saved.get('managed'))
        self.assertEqual(saved['proxy'], 'http://11.55.77.2:60000')

    def test_manual_login_collision_and_active_listener_block_replacement(self):
        login = FORM['proxy_username']
        ticket = self.desk.handle('preview', dict(text=f'11.55.77.1:60000:{login}:private'))['ticket']
        self.desk.handle('import', dict(storage='session', ticket=ticket))
        self.replies.extend([index(2), [row(), row(2)]])
        plan = self.call('preview', **FORM)
        self.assertEqual((plan['skipped'], plan['added']), (1, 1))
        self.call('connect', ticket=plan['ticket'], confirm=True)
        entries = self.desk.listing()['items']
        managed, = [item for item in entries if item.get('managed')]
        self.assertEqual(managed['proxy'], 'http://11.55.77.2:60000')
        self.desk._db['session'].execute("UPDATE personal SET status='passed'")
        self.desk.handle('connect', dict(ids=[managed['id']], confirm=True))
        self.replies.extend([index(), [row(3)]])
        with self.assertRaisesRegex(personal.PersonalError, '^disconnect_first$'):
            self.call('refresh')
        self.desk.handle('disconnect', {})
        self.assertEqual({entry['id'] for entry in self.desk.listing()['items']}, {entry['id'] for entry in entries})

    def test_backup_guard_recognizes_private_list_selectors(self):
        for value in (dict(list_uuid=UUID), dict(source='oxylabs', key=KEY), oxy.LISTS + '/' + UUID):
            self.assertTrue(backup_guard.contains_credential(value))


def local_tls(test, documents):
    """Use the normal wire and TLS verifier with a private CA on a loopback socket."""
    ca = tls.issue('Loopback only')
    leaf = tls._leaf_cert(ca, 'localhost')
    path = test.home / 'server.pem'
    path.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(path)
    trust = ssl.create_default_context(cadata=tls.pem(ca).decode())
    calls = []

    class Reply(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def do_GET(self):
            accepted = (self.headers.get('Host') == 'api.oxylabs.io'
                        and self.headers.get('Authorization') == BASIC
                        and not any(name in self.headers for name in ('Cookie', 'Referer', 'Proxy-Authorization')))
            calls.append(self.path if accepted else 'wrong headers')
            doc = documents.pop(0)
            raw = json.dumps(doc if doc is not None else [row()]).encode()
            self.send_response(200)
            self.send_header('Set-Cookie', 'attempt=ignored; Path=/')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(raw if doc is not None else raw[:-5])
            self.close_connection = True

    server = ThreadingHTTPServer(('127.0.0.1', 0), Reply)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
    worker.start()
    test.addCleanup(worker.join, 2)
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)

    class Wire(httpx.HTTPTransport):
        def handle_request(self, request):
            if str(request.url) not in ['https://api.oxylabs.io' + path for path in PATHS]:
                raise AssertionError('wrong destination')
            request.url = request.url.copy_with(host='localhost', port=server.server_port)
            return super().handle_request(request)

    wire = Wire(verify=trust, trust_env=False)
    test.addCleanup(wire.close)
    test.server.app.personal.sync.transport = wire
    return calls


class OwnerAPI(unittest.TestCase):
    def test_authenticated_desktop_api_keeps_private_login_and_rejects_torn_list(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.server.app.personal._factory = lambda: None
        calls = local_tls(self, [index(), [row()], index(), None, index(2), [row(), row(2)]])

        def send(name, status=200, **args):
            payload = dict(source='oxylabs', storage='file', **args)
            res = self.server.client.post('/api/personal/provider-' + name, json=payload)
            self.assertEqual(res.status_code, status)
            private(self, res.text)
            return res.json()

        with self.assertLogs('httpx', level='INFO') as logs:
            self.assertEqual(send('preview', 400, **FORM)['code'], 'vault_unavailable')
            self.assertFalse(calls)
            self.server.client.post('/api/personal/vault-create', json=dict(password=PHRASE, confirm=True)).raise_for_status()
            preview = send('preview', **FORM)
            self.assertFalse(send('status')['connected'])
            saved = send('connect', ticket=preview['ticket'], automatic=True, interval_minutes=27, confirm=True)
            self.assertEqual(saved['count'], 1)
            self.assertEqual(send('refresh', 400)['code'], 'provider_unavailable')
            self.assertEqual(send('status')['count'], 1)
            plan = send('refresh')
            self.assertTrue(plan['review'])
            self.assertEqual(plan['added'], 1)
            self.assertEqual(send('status')['count'], 1)
            self.assertEqual(send('apply', ticket=plan['ticket'], confirm=True)['count'], 2)
            self.assertFalse(send('configure', automatic=False, confirm=True)['automatic'])
            self.assertFalse(send('disconnect', confirm=True)['connected'])
        private(self, logs.output)
        self.assertEqual(calls, PATHS * 3)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_connect_schedule_review_disconnect_and_localization(self):
        from playwright.sync_api import expect
        calls = local_tls(self, [index(), [row()], index(), [row(2)]])
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=oxylabs])').select_option('oxylabs')
        expect(panel).to_contain_text('Dedicated Datacenter Enterprise')
        labels = ('Oxylabs API username', 'Oxylabs API password', 'List UUID', 'HTTP proxy username', 'HTTP proxy password')
        for name, value in zip(labels, FORM.values(), strict=True):
            field = panel.get_by_label(name, exact=True)
            self.assertEqual(field.get_attribute('type'), 'password')
            self.assertEqual(field.get_attribute('autocomplete'), 'off')
            field.fill(value)
        panel.get_by_role('button', name='Preview list').click()
        expect(panel).to_contain_text('HTTP on port 60000')
        for name in labels:
            expect(panel.get_by_label(name, exact=True)).to_have_value('')
        private(self, self.page.content())
        self.assertFalse(self.server.app.personal.listing()['items'])
        panel.get_by_label('Refresh interval in minutes').fill('27')
        panel.get_by_role('checkbox').check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        panel.get_by_role('button', name='Connect and import').click()
        expect(panel).to_contain_text('Managed entries 1')
        expect(panel.get_by_role('checkbox')).to_be_checked()
        expect(panel.get_by_label('Refresh interval in minutes')).to_have_value('27')
        panel.get_by_role('button', name='Refresh Oxylabs').click()
        expect(panel).to_contain_text('added 1 · removed 1')
        apply = panel.get_by_role('button', name='Apply changes')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        apply.click()
        self.assertEqual(self.server.app.personal.listing()['items'][0]['proxy'], 'http://11.55.77.1:60000')
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(apply).to_have_count(0)
        self.assertEqual(self.server.app.personal.listing()['items'][0]['proxy'], 'http://11.55.77.2:60000')
        self.page.once('dialog', lambda dialog: dialog.accept())
        panel.get_by_role('button', name='Disconnect account').click()
        expect(panel.get_by_label('List UUID')).to_be_visible()
        self.assertFalse(self.server.app.personal.listing()['items'][0].get('managed'))
        self.page.locator('#lang-toggle').click()
        self.page.locator('#lang-menu [data-code=ru]').click()
        panel.get_by_role('button', name='Провайдеры · Webshare').click()
        expect(panel.get_by_label('UUID списка')).to_be_visible()
        expect(panel).to_contain_text('Для прокси нужны отдельные логин и пароль')
        private(self, self.page.content())
        self.assertEqual(calls, PATHS * 2)
