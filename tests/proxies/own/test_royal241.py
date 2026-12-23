"""Private Residential sub-users: bounded API reads, transactional changes and real Desktop actions."""
import os
from pathlib import Path
import tempfile
import unittest

import httpx

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import iproyal_residential as service
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_restart171 as encrypted
from tests.support.offline_guard import offline_network


TOKEN = 'fixture-iproyal-residential-bearer'
NAME = 'test-sub-login-'
SECRET = 'sample-private-settings-'
HASH = 'fixture-subuser-hash-'


def row(i, **overrides):
    return dict(dict(hash=HASH + str(i), username=NAME + str(i), password=SECRET + str(i),
                     traffic_available=0.75, traffic_used=1.125), **overrides)


def page(*rows, number=1, size=20, total=None, **extra):
    count = len(rows) if total is None else total
    start = (number - 1) * size
    meta = {'current_page': number, 'per_page': size, 'from': start + 1 if count else None,
            'to': start + len(rows) if count else None, 'total': count,
            'last_page': max(1, (count + size - 1) // size), 'path': service.LIST}
    return dict(data=rows, meta=meta, **extra)


def redacted(test, value):
    for marker in (TOKEN, NAME, SECRET, HASH):
        test.assertNotIn(marker, str(value))


class Adapter(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.calls, self.pages = [], []
        self.open_desk()

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.respond)

    def respond(self, request):
        self.assertEqual(request.method, 'GET')
        self.assertEqual(str(request.url).partition('?')[0], service.LIST)
        self.assertEqual(request.headers['Authorization'], 'Bearer ' + TOKEN)
        self.assertEqual(request.headers['accept-encoding'], 'identity')
        for key in ('cookie', 'referer', 'proxy-authorization'):
            self.assertNotIn(key, request.headers)
        self.assertEqual(set(request.url.params), {'page', 'per_page'})
        self.assertEqual(request.url.params['per_page'], '20')
        self.calls.append(int(request.url.params['page']))
        value = self.pages.pop(0)
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, httpx.Response) else httpx.Response(
            200, json=value, headers={'Set-Cookie': 'fixture=private'})

    def call(self, action, *, storage='session', **fields):
        result = self.desk.handle('provider-' + action, dict(storage=storage, source=service.SOURCE, **fields))
        redacted(self, result)
        return result

    def connect(self, storage='session', protocol='http', auto=False):
        self.pages.append(page(row(1)))
        plan = self.call('preview', storage=storage, key=TOKEN, protocol=protocol)
        return self.call('connect', storage=storage, ticket=plan['ticket'], confirm=True, automatic=auto)

    def test_only_saved_login_fields_and_no_redirects_from_the_provider(self):
        self.pages.extend([page(row(1, id=5), row(2, id=5, traffic_available=0), total=3,
                                size=2, links={'next': 'https://unused.invalid/'}),
                           page(row(3), number=2, size=2, total=3)])
        pending = self.call('preview', key=TOKEN, protocol='socks5')
        self.assertEqual(self.calls, [1, 2])
        self.assertEqual(pending['residential'], {'count': 2, 'empty': 1})
        self.assertFalse(self.desk.listing()['items'])
        result = self.call('connect', ticket=pending['ticket'], confirm=True)
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['gateway'], 'socks5://geo.iproyal.com:32325')
        entries = self.desk.listing()['items']
        redacted(self, entries)
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(r['auth'] and r['managed'] and r['status'] == 'unchecked' and
                            r['proxy'] == result['gateway'] for r in entries))
        self.assertFalse(self.call('status')['automatic'])
        self.assertFalse(self.desk.handle('provider-status', dict(source='iproyal', storage='session'))['connected'])
        self.call('disconnect', confirm=True)
        self.assertFalse(self.call('status')['connected'])
        self.assertEqual(len(self.desk.listing()['items']), 2)
        self.assertFalse(any(r.get('managed') for r in self.desk.listing()['items']))

    def test_bad_response_or_incomplete_snapshot_keeps_all_saved_rows(self):
        self.connect()
        previous = self.desk.listing()['items']
        first = page(row(2), number=1, total=2, size=1)
        for replies, expected in (
            ([httpx.Response(301, headers={'location': 'https://unused.invalid/'})], 'provider_unavailable'),
            ([httpx.Response(401)], 'provider_key'),
            ([httpx.Response(403)], 'provider_key'),
            ([first, httpx.ReadError(TOKEN)], 'provider_unavailable'),
            ([first, page(number=2, total=2, size=1)], 'provider_format'),
            ([first, page(row(2), number=2, total=2, size=1)], 'provider_format'),
            ([first, page(row(4), number=2, total=3, size=1)], 'provider_format'),
            ([first, page(row(3, username=NAME + '2'), number=2, total=2, size=1)], 'provider_format'),
            ([page(row(1, password='prefix' + TOKEN))], 'provider_format'),
            ([page(row(1, hash=None))], 'provider_format'),
            ([page(row(1, traffic_available=False))], 'provider_format'),
            ([page(row(1, traffic_available=0))], 'provider_empty'),
            ([page()], 'provider_empty'),
            ([page(total=1001)], 'provider_limit'),
            ([httpx.Response(200, content=b'{"data":[],"data":[],"meta":{}}')], 'provider_format'),
            ([httpx.Response(200, headers={'Content-Range': 'bytes 0-5/10'}, json=page(row(1)))], 'provider_format'),
        ):
            self.pages.extend(replies)
            with self.subTest(code=expected, attempt=len(self.calls)):
                with self.assertRaisesRegex(personal.PersonalError, '^' + expected + '$'):
                    self.call('refresh')
                self.assertEqual(self.desk.listing()['items'], previous)
                self.assertFalse(self.pages)

    def test_reopen_encrypted_and_approve_password_change_separately(self):
        self.desk.handle('vault-create', dict(password=encrypted.PHRASE, confirm=True))
        self.assertEqual(self.connect('file', auto=True)['gateway'], 'http://geo.iproyal.com:12321')
        row_before, = self.desk.listing()['items']
        self.desk.close()
        self.open_desk()
        self.desk.handle('vault-unlock', dict(password=encrypted.PHRASE))
        self.assertTrue(self.call('status', storage='file')['automatic'])
        changed = page(row(1, password=SECRET + 'updated'))
        self.pages.append(changed)
        conn = self.desk._db['file']
        conn.execute('UPDATE provider_account SET next_sync=1')
        with self.assertRaisesRegex(personal.PersonalError, '^provider_reduced$'):
            self.desk.sync._fetch('file', None, source=service.SOURCE, scheduled=True)
        self.assertEqual(self.call('status', storage='file')['error'], 'provider_reduced')
        self.pages.append(changed)
        plan = self.call('refresh', storage='file')
        self.assertTrue(plan['review'])
        self.assertEqual(plan['review_counts']['password_only'], 1)
        self.assertEqual(self.desk.listing()['items'], [row_before])
        self.assertEqual(self.call('apply', storage='file', ticket=plan['ticket'], confirm=True)['changed'], 1)
        self.pages.append(changed)
        self.assertEqual(self.call('refresh', storage='file')['unchanged'], 1)
        redacted(self, self.desk.listing())
        redacted(self, conn.serialize())
        redacted(self, (self.home / 'personal.pwv').read_bytes())

    def test_pause_is_shared_between_protocols_and_stores(self):
        self.desk.handle('vault-create', dict(password=encrypted.PHRASE, confirm=True))
        self.pages.append(httpx.Response(429, headers={'Retry-After': '3601'}))
        with self.assertRaisesRegex(personal.PersonalError, 'provider_rate'):
            self.call('preview', key=TOKEN, protocol='http')
        with self.assertRaisesRegex(personal.PersonalError, 'provider_rate'):
            self.call('preview', key=TOKEN, protocol='socks5', storage='file')
        self.assertEqual(self.calls, [1])

    def test_input_errors_and_unexpected_auth_fields_are_offline(self):
        for opts in (dict(protocol='http', username='owner'), {'protocol': 'https'},
                     {'protocol': 123}, {'protocol': 'http', 'path': 'https://unused.invalid/'}, {}):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
                self.call('preview', key=TOKEN, **opts)
        with self.assertRaisesRegex(personal.PersonalError, 'provider_key'):
            self.call('preview', key=TOKEN + '\nhttp', protocol='http')
        with self.assertRaisesRegex(personal.PersonalError, 'unavailable'):
            service.residential(service.credentials(TOKEN, 'http'), cancelled=lambda: True,
                                transport=httpx.MockTransport(self.respond))
        self.assertFalse(self.calls)
        self.assertTrue(backup_guard.contains_credential({'source': service.SOURCE, 'key': TOKEN}))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    respond = Adapter.respond

    def test_connect_review_change_and_disconnect(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        desk.sync.transport = httpx.MockTransport(self.respond)
        self.calls = []
        self.pages = [page(row(1), row(2, traffic_available=0)), page(row(1, password=SECRET + 'changed'))]
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=iproyalresi])').select_option('iproyalresi')
        token = panel.get_by_label('IPRoyal Residential API token')
        token.fill(TOKEN)
        protocol = panel.get_by_label('Protocol for imported sub-users')
        protocol.select_option('socks5')
        panel.get_by_role('button', name='Preview list').click()
        expect(panel).to_contain_text('Without traffic · 1')
        expect(token).to_have_value('')
        panel.get_by_role('button', name='Connect and import').click()
        expect(panel).to_contain_text('socks5://geo.iproyal.com:32325')
        panel.get_by_role('button', name='Refresh IPRoyal Residential').click()
        approve = panel.get_by_role('button', name='Apply changes')
        expect(approve).to_be_visible()
        self.page.once('dialog', lambda message: message.accept())
        approve.click()
        expect(approve).to_have_count(0)
        redacted(self, panel.inner_text())
        self.page.once('dialog', lambda message: message.accept())
        panel.get_by_role('button', name='Disconnect account').click()
        expect(panel.get_by_label('IPRoyal Residential API token')).to_be_visible()
        self.assertEqual(self.calls, [1, 1])
        self.assertFalse(desk.handle('provider-status', dict(storage='session', source=service.SOURCE))['connected'])
