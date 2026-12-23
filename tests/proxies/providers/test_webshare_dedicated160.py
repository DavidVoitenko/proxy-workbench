"""One private static plan. All provider responses are synthetic."""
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

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists, webshare_dedicated as adapter
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_sync as fixture
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_restart171 import PHRASE
from tests.proxies.own.test_provider_sync import page


PLAN = '8249671332574195'
FORM = dict(plan_id=PLAN, key=fixture.TOKEN)
BASE = 'https://proxy.webshare.io/api/v2/'
DETAIL = BASE + 'subscription/plan/' + PLAN + '/'
LIST = BASE + 'proxy/list/?mode=direct&plan_id=' + PLAN + '&page={}&page_size=100'
CONFIG = 'https://proxy.webshare.io/api/v3/proxy/config?plan_id=' + PLAN
SETTINGS = dict(auto_replace_invalid_proxies=False, auto_replace_low_country_confidence_proxies=False,
                auto_replace_out_of_rotation_proxies=False, proxy_list_download_token='private-download-token')
DEFAULT = BASE + 'proxy/list/?mode=direct&page=1&page_size=100'


def plan(count=1, **fields):
    return dict(dict(id=int(PLAN), status='active', proxy_type='dedicated', proxy_subtype='default',
                     automatic_refresh_frequency=0, proxy_count=count, updated_at='2026-03-01T10:00:00Z'), **fields)


def row(number=1, **fields):
    return dict(fixture.row(number, host=f'11.22.33.{number}'), **fields)


def complete(*rows):
    return [plan(len(rows)), SETTINGS, page(*rows), plan(len(rows))]


def wire(test, replies):
    calls = []

    def respond(request):
        url = str(request.url)
        test.assertTrue(url in {DETAIL, CONFIG, DEFAULT} or url == LIST.format(request.url.params.get('page')))
        test.assertEqual(request.method, 'GET')
        test.assertEqual(request.headers['authorization'], 'Token ' + fixture.TOKEN)
        test.assertFalse(set(request.headers) & {'cookie', 'referer', 'range', 'proxy-authorization'})
        test.assertEqual(request.headers['accept-encoding'], 'identity')
        test.assertFalse(request.content)
        calls.append(url)
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, httpx.Response):
            return item
        return httpx.Response(200, json=item, headers={'Set-Cookie': 'rejected=1; Path=/'})

    return httpx.MockTransport(respond), calls


def private(test, value):
    for marker in (fixture.TOKEN, fixture.USER, fixture.PASSWORD, SETTINGS['proxy_list_download_token'], PLAN):
        test.assertNotIn(marker, str(value))


class Dedicated(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.replies = []
        self.restart()

    def restart(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport, self.calls = wire(self, self.replies)

    def call(self, action, storage='session', source=adapter.SOURCE, **body):
        result = self.desk.handle('provider-' + action, dict(storage=storage, source=source, **body))
        private(self, result)
        return result

    def connect(self, storage='session', auto=False):
        self.replies.extend(complete(row()))
        ticket = self.call('preview', storage, **FORM)['ticket']
        self.call('connect', storage, ticket=ticket, automatic=auto, confirm=True, interval_minutes=17)
        self.assertEqual(self.calls, [DETAIL, CONFIG, LIST.format(1), DETAIL])
        item, = self.desk.listing()['items']
        self.assertEqual((item['managed_by'], item['provider_country'], item['country']),
                         ('Webshare Dedicated', 'DE', None))
        return item

    def test_strict_selector_and_one_use_approval(self):
        for selector in (None, '', '0', 2, '01', '2 ', '+3', '１', '3/..', '2?x=3', str(2**63), '4\n5'):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_key$'):
                self.call('preview', key=fixture.TOKEN, plan_id=selector)
        for extra in ({}, dict(**FORM, url='https://invalid.invalid'), dict(**FORM, source='webshare')):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.call('preview', **extra)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_key$'):
            self.call('preview', key='abc\n123', plan_id=PLAN)
        self.assertFalse(self.calls)
        self.replies.extend([plan(2), SETTINGS, page(row(), more='https://never.invalid/', count=2),
                             page(row(2), count=2), plan(2)])
        with self.assertNoLogs('httpx', 'INFO'):
            preview = self.call('preview', **FORM)
        self.assertEqual(self.calls, [DETAIL, CONFIG, LIST.format(1), LIST.format(2), DETAIL])
        self.assertEqual(preview['added'], 2)
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
            self.call('connect', ticket=preview['ticket'], confirm=True, plan_id='2')
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('connect', ticket=preview['ticket'], confirm=True)
        self.assertFalse(self.desk.listing()['items'])

    def test_incomplete_or_changed_plan_never_replaces_the_saved_list(self):
        saved = self.connect()
        first = page(row(), more='ignored', count=2)
        for code, responses in (
            *(('provider_key', [plan(**changes)]) for changes in (
                dict(proxy_type='shared'), dict(proxy_type='semidedicated'), dict(proxy_type='free'),
                dict(proxy_subtype='isp'), dict(proxy_subtype='residential'), dict(status='cancelled'),
                dict(automatic_refresh_frequency=60), dict(automatic_refresh_next_at='tomorrow'))),
            ('provider_key', [httpx.Response(401)]), ('provider_key', [plan(), SETTINGS, httpx.Response(403)]),
            *(('provider_key', [plan(), dict(SETTINGS, **{k: True})])
              for k in SETTINGS if k.startswith('auto_replace_')),
            ('provider_format', [plan(), {}]),
            ('provider_format', [plan(), dict(SETTINGS, state='processing')]),
            ('provider_format', [plan(), dict(SETTINGS, auto_replace_invalid_proxies=0)]),
            ('provider_empty', [plan(0)]), ('provider_limit', [plan(1001)]),
            ('provider_format', [plan(id=23)]), ('provider_format', [plan(True)]),
            ('provider_format', [plan(automatic_refresh_frequency=False)]),
            ('provider_format', [plan(), SETTINGS, page(row()), plan(updated_at='changed')]),
            ('provider_format', [plan(), SETTINGS, page(row()), plan(2)]),
            ('provider_format', [plan(), SETTINGS, page(row(), more='extra')]),
            ('provider_format', [plan(2), SETTINGS, page(row(), count=2)]),
            ('provider_format', [plan(2), SETTINGS, first, page(row(2))]),
            ('provider_format', [plan(2), SETTINGS, first, page(row(2, id=row()['id']), count=2)]),
            ('provider_format', [plan(2), SETTINGS, first, page(row(2, proxy_address=row()['proxy_address']), count=2)]),
            ('provider_unavailable', [plan(2), SETTINGS, first, httpx.ReadError(fixture.TOKEN)]),
            ('provider_unavailable', [plan(), SETTINGS, httpx.Response(307, headers={'Location': 'https://never.invalid/'})]),
            ('provider_format', [plan(), SETTINGS, httpx.Response(206, json=page(row()))]),
            ('provider_format', [plan(), SETTINGS, httpx.Response(200, content=b'{"count":1,"count":1}')]),
            ('provider_format', [plan(), SETTINGS, httpx.Response(200, json=page(row()), headers={'Content-Range': 'bytes 0-1/2'})]),
            *(('provider_format', [plan(), SETTINGS, page(row(**changes))]) for changes in (
                dict(valid=False), dict(username=''), dict(password=SETTINGS['proxy_list_download_token']),
                dict(password='abc' + fixture.TOKEN), dict(username=PLAN),
                dict(proxy_address='10.1.1.1'), dict(proxy_address='::1'), dict(proxy_address='::ffff:11.22.33.55'),
                dict(proxy_address='invalid.invalid'), dict(port=True), dict(country_code='invalid'))),
        ):
            with self.subTest(code=code, responses=responses):
                self.replies.extend(responses)
                with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
                    self.call('refresh')
                self.assertFalse(self.replies)
                self.assertEqual(self.desk.listing()['items'], [saved])

    def test_shared_time_and_size_budgets_and_cancellation(self):
        token = adapter.credentials(**FORM)
        mock = self.desk.sync.transport
        self.replies.append(plan())
        with self.assertRaisesRegex(personal.PersonalError, '^unavailable$'):
            adapter.dedicated(token, transport=mock, cancelled=lambda: bool(self.calls))
        self.assertEqual(self.calls, [DETAIL])
        with patch.object(adapter.time, 'monotonic', side_effect=[0, 31]):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_limit$'):
                adapter.dedicated(token, transport=mock)
        self.replies.extend(complete(row()))
        limit = sum(len(httpx.Response(200, json=doc).content) for doc in self.replies) - 1
        with patch.object(provider_lists, '_LIMIT', limit):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_limit$'):
                adapter.dedicated(token, transport=mock)
        self.assertFalse(self.replies)

    def test_default_and_selected_plan_keep_separate_rows_and_share_server_pause(self):
        original = self.connect(auto=True)
        self.replies.append(page(row(proxy_address='11.22.33.44')))
        preview = self.call('preview', source='webshare', key=fixture.TOKEN)
        self.call('connect', source='webshare', ticket=preview['ticket'], automatic=True, confirm=True)
        self.assertEqual(self.calls[-1], DEFAULT)
        self.assertEqual(len(self.desk.listing()['items']), 2)
        self.assertIsNone(self.desk.sync._begin_parallel([('session', source, None)
                                                         for source in ('webshare', adapter.SOURCE)]))
        self.replies.extend([plan(), SETTINGS, httpx.Response(429, headers={'Retry-After': '7200'})])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as first:
            self.call('refresh')
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as second:
            self.call('refresh', source='webshare')
        self.assertEqual(first.exception.retry_at, second.exception.retry_at)
        self.assertEqual(len(self.calls), 8)
        self.call('disconnect', source='webshare', confirm=True)
        self.assertIn(original, self.desk.listing()['items'])
        self.assertEqual(self.call('status')['count'], 1)
        private(self, self.desk.handle('provider-calendar', {}))

    def test_preview_pause_keeps_original_selector_type_and_skips_retry(self):
        self.replies.append(httpx.Response(503, headers={'Retry-After': '500'}))
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as first:
            self.call('preview', **FORM)
        for kwargs in (dict(source='webshare', key=fixture.TOKEN), dict(key=fixture.TOKEN, plan_id='2')):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as second:
                self.call('preview', **kwargs)
            self.assertEqual(second.exception.retry_at, first.exception.retry_at)
        self.assertEqual(self.calls, [DETAIL])
        calendar = self.desk.handle('provider-calendar', {})
        private(self, calendar)
        paused, = calendar['items']
        self.assertFalse(paused['connected'])
        self.assertEqual(paused['source'], adapter.SOURCE)

    def test_encrypted_schedule_and_password_review_after_restart(self):
        with self.assertRaisesRegex(personal.PersonalError, '^vault_unavailable$'):
            self.call('preview', 'file', **FORM)
        self.assertFalse(self.calls)
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        item = self.connect('file', auto=True)
        self.desk.handle('update', dict(ids=[item['id']], note='keep', limit_mb=10))
        self.desk.close()
        self.restart()
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.assertEqual(self.call('status', 'file')['interval_minutes'], 17)
        saved = self.desk.listing()['items']
        conn = self.desk._db['file']
        conn.execute('UPDATE provider_account SET next_sync=1')
        self.replies.extend(complete(row(), row(2)))
        with self.assertRaisesRegex(personal.PersonalError, '^provider_reduced$'):
            self.desk.sync._fetch('file', None, source=adapter.SOURCE, scheduled=True)
        self.assertEqual(self.call('status', 'file')['error'], 'provider_reduced')
        for change, fields in (('country_only', dict(country_code='US')), ('password_only', dict(password='updated'))):
            self.replies.extend(complete(row(**fields)))
            preview = self.call('refresh', 'file')
            self.assertTrue(preview['review'])
            self.assertEqual(preview['review_counts'][change], 1)
            self.assertEqual(self.desk.listing()['items'], saved)
            if change == 'country_only':
                self.call('discard', 'file', ticket=preview['ticket'])
        self.call('apply', 'file', ticket=preview['ticket'], confirm=True)
        updated, = self.desk.listing()['items']
        self.assertEqual((updated['note'], updated['limit_mb'], updated['status']), ('keep', 10, 'unchecked'))
        with self.desk._store('file').resolve(updated['id']) as access:
            self.assertEqual(access.auth[1], 'updated')
        self.replies.extend(complete(row(password='updated')))
        self.assertEqual(self.call('refresh', 'file')['unchanged'], 1)
        private(self, conn.serialize())
        private(self, (self.home / 'personal.pwv').read_bytes())

    def test_loopback_tls_rejects_truncated_final_plan_check(self):
        ca = tls.issue('Dedicated test CA')
        leaf = tls._leaf_cert(ca, 'localhost')
        path = self.home / 'tls.pem'
        path.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)
        trust = ssl.create_default_context(cadata=tls.pem(ca).decode())
        replies = complete(row()) + complete(row(2))
        calls = []

        class Reply(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                accepted = (self.headers.get('Host') == 'proxy.webshare.io'
                            and self.headers.get('Authorization') == 'Token ' + fixture.TOKEN
                            and not self.headers.get('Cookie'))
                calls.append('https://proxy.webshare.io' + self.path if accepted else 'unexpected')
                body = json.dumps(replies.pop(0)).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Set-Cookie', 'private=ignored; Path=/')
                self.end_headers()
                self.wfile.write(body if replies else body[:-1])
                self.close_connection = not replies

        server = ThreadingHTTPServer(('127.0.0.1', 0), Reply)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        class Wire(httpx.HTTPTransport):
            def handle_request(self, request):
                if str(request.url) not in (DETAIL, CONFIG, LIST.format(1)):
                    raise AssertionError('unexpected request')
                request.url = request.url.copy_with(host='localhost', port=server.server_port)
                return super().handle_request(request)

        self.desk.sync.transport = self.enterContext(Wire(verify=trust, trust_env=False))
        self.calls = calls
        saved = self.connect()
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.assertEqual(self.desk.listing()['items'], [saved])
        self.assertEqual(calls, [DETAIL, CONFIG, LIST.format(1), DETAIL] * 2)

    def test_manual_collision_and_active_listener(self):
        ticket = self.desk.handle('preview', dict(text=f'11.22.33.1:8500:{fixture.USER}-1:private'))['ticket']
        self.desk.handle('import', dict(storage='session', ticket=ticket))
        self.replies.extend(complete(row(), row(2)))
        preview = self.call('preview', **FORM)
        self.assertEqual((preview['added'], preview['skipped']), (1, 1))
        self.call('connect', ticket=preview['ticket'], confirm=True)
        entries = self.desk.listing()['items']
        managed, = [item for item in entries if item.get('managed')]
        self.desk._db['session'].execute("UPDATE personal SET status='passed'")
        self.desk.handle('connect', dict(ids=[managed['id']], confirm=True))
        self.replies.extend(complete(row(2, password='updated')))
        with self.assertRaisesRegex(personal.PersonalError, '^disconnect_first$'):
            self.call('refresh')
        self.desk.handle('disconnect', {})
        self.assertEqual({e['id'] for e in entries}, {e['id'] for e in self.desk.listing()['items']})


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_connect_review_disconnect_and_localization(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        desk.sync.transport, calls = wire(self, complete(row()) + complete(row(2)))
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=websharededicated])').select_option(adapter.SOURCE)
        expect(panel).to_contain_text('default subtype')
        fields = [panel.get_by_label(name, exact=True) for name in ('Webshare Dedicated API key', 'Plan ID')]
        for field, value in zip(fields, (fixture.TOKEN, PLAN), strict=True):
            self.assertEqual(field.get_attribute('type'), 'password')
            self.assertEqual(field.get_attribute('autocomplete'), 'off')
            field.fill(value)
        panel.get_by_role('button', name='Preview list').click()
        expect(panel).to_contain_text('All list changes need your approval')
        for field in fields:
            expect(field).to_have_value('')
        private(self, self.page.content())
        self.assertFalse(desk.listing()['items'])
        panel.get_by_role('button', name='Connect and import').click()
        expect(panel).to_contain_text('Managed entries 1')
        panel.get_by_role('button', name='Refresh Webshare Dedicated').click()
        expect(panel).to_contain_text('added 1 · removed 1')
        apply = panel.get_by_role('button', name='Apply changes')
        self.page.once('dialog', lambda d: d.dismiss())
        apply.click()
        self.assertEqual(desk.listing()['items'][0]['proxy'], 'http://11.22.33.1:8500')
        self.page.once('dialog', lambda d: d.accept())
        apply.click()
        expect(apply).to_have_count(0)
        self.assertEqual(desk.listing()['items'][0]['proxy'], 'http://11.22.33.2:8500')
        self.page.once('dialog', lambda d: d.accept())
        panel.get_by_role('button', name='Disconnect account').click()
        expect(fields[1]).to_be_visible()
        self.assertFalse(desk.listing()['items'][0].get('managed'))
        self.page.locator('#lang-toggle').click()
        self.page.locator('#lang-menu [data-code=ru]').click()
        panel.get_by_role('button', name='Провайдеры · Webshare').click()
        expect(panel.get_by_label('ID тарифа', exact=True)).to_be_visible()
        self.assertEqual(calls, [DETAIL, CONFIG, LIST.format(1), DETAIL] * 2)
        private(self, self.page.content())
