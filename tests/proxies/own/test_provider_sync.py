"""Provider account boundaries. Never open a live account or the OS vault."""
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets
from tests.support.web_support import ServerFixture


TOKEN = 'key-never-visible'
USER = 'provider-account-canary'
PASSWORD = 'provider-password-canary'


def row(index, *, password=PASSWORD, user=USER, host='11.22.33.44'):
    return dict(id=f'entry-{index}', username=f'{user}-{index}', password=password,
                proxy_address=host, port=8500, valid=True, country_code='DE')


def page(*items, more=None, count=None):
    return dict(results=list(items), count=len(items) if count is None else count, next=more)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.requests = []
        self.pages = []
        self.restart()

    def restart(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.response)
        self.desk.sync.start()

    def response(self, request):
        self.requests.append((request.method, request.url.host, request.url.path, dict(request.url.params)))
        self.assertEqual(request.headers.get('Authorization'), 'Token ' + TOKEN)
        self.assertNotIn(TOKEN, str(request.url))
        item = self.pages.pop(0)
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, httpx.Response) else httpx.Response(200, json=item)

    def redacted(self, value):
        for marker in (TOKEN, USER, PASSWORD):
            self.assertNotIn(marker, str(value))

    def call(self, operation, **options):
        options.setdefault('storage', 'system')
        result = self.desk.handle('provider-' + operation, options)
        self.redacted(result)
        return result

    def listing(self):
        state = self.desk.handle('list', {})
        self.redacted(state)
        return state['items']

    def connect(self, *items, auto=False):
        self.pages.append(page(*items))
        plan = self.call('preview', key=TOKEN)
        return self.call('connect', ticket=plan['ticket'], automatic=auto, confirm=True)

    def test_paginated_preview_and_refresh_only_touches_managed_accounts(self):
        manual = self.desk.handle('preview', {'text': '11.22.33.44:8500:mine:canary'})
        self.desk.handle('import', {'ticket': manual['ticket'], 'storage': 'system'})
        self.pages += [page(row(1), count=3, more='https://invalid.invalid/never-follow'),
                       page(row(2), row(3), count=3)]
        pending = self.call('preview', key=TOKEN)
        self.assertEqual(len(self.listing()), 1)
        self.assertEqual(len(self.vault.refs()), 1)
        self.assertEqual(pending['added'], 3)
        for i, req in enumerate(self.requests, 1):
            self.assertEqual(req, ('GET', 'proxy.webshare.io', '/api/v2/proxy/list/',
                                   {'mode': 'direct', 'page': str(i), 'page_size': '100'}))
        self.call('connect', ticket=pending['ticket'], confirm=True)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', ticket=pending['ticket'], confirm=True)
        manual, changed, removed, stable = self.listing()
        self.assertEqual(changed['provider_country'], 'DE')
        self.assertIsNone(changed['country'])
        self.desk.handle('update', dict(ids=[changed['id']], provider='Custom', note='Keep', limit_mb=10))
        self.desk._db['system'].execute("UPDATE personal SET status='passed',checked_at=1")
        self.pages.append(page(row(1, password='updated'), row(3), row(4)))
        report = self.call('refresh')
        self.assertEqual([report[k] for k in ('added', 'removed', 'unchanged', 'changed')], [1, 1, 1, 1])
        new = {item['id']:item for item in self.listing()}
        self.assertIn(manual['id'], new)
        self.assertEqual(new[stable['id']]['status'], 'passed')
        self.assertNotIn(removed['id'], new)
        self.assertNotIn(changed['id'], new)
        replacement = next(item for item in new.values() if item['note'] == 'Keep')
        self.assertEqual((replacement['status'], replacement['limit_mb']), ('unchecked', 10))
        for action in ('check', 'export', 'connect'):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
                self.desk.handle(action, dict(ids=[removed['id']]))
        self.assertEqual(len(self.vault.refs()), 5)
        self.desk.close()
        self.redacted((self.home / personal.PRIVATE_DB).read_bytes())
        self.restart()
        self.assertTrue(self.call('status')['connected'])
        self.assertIsNone(self.desk.sync.timer)
        self.assertFalse(self.call('disconnect', confirm=True)['connected'])
        self.assertEqual(len(self.vault.refs()), 4)
        self.assertFalse(any(item.get('managed') for item in self.listing()))

    def test_refuse_tickets_across_store_purpose_expiry_and_intervening_changes(self):
        ticket = self.desk.handle('preview', {'text':'owner.invalid:8123'})['ticket']
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', ticket=ticket, confirm=True)
        self.pages.append(page(row(1)))
        provider = self.call('preview', key=TOKEN)['ticket']
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', storage='session', ticket=provider, confirm=True)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.desk.handle('import', dict(ticket=provider, storage='system'))
        self.desk.handle('import', dict(ticket=ticket, storage='system'))
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', ticket=provider, confirm=True)
        self.pages.append(page(row(1)))
        provider = self.call('preview', key=TOKEN)['ticket']
        with patch.object(time, 'monotonic', return_value=10**14):
            with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
                self.call('connect', ticket=provider, confirm=True)
        self.assertFalse(self.call('status')['connected'])
        self.assertFalse(self.vault.refs())

    def test_bad_reply_never_overwrites_last_valid_list(self):
        self.connect(row(1), row(2))
        saved = self.listing()
        refs = set(self.vault.refs())
        for replies, expected in (
                ([page(row(1), count=2)], 'provider_format'),
                ([page(row(1), count=2, more='next'), httpx.ReadTimeout(PASSWORD)], 'provider_unavailable'),
                ([page(row(1), row(1))], 'provider_format'),
                ([page(row(3), dict(row(1), proxy_address='127.0.0.1'))], 'provider_format'),
                ([page(row(3), dict(row(1), valid=None))], 'provider_format'),
                ([page(row(3), dict(row(1), password=''))], 'invalid_credentials'),
                ([page()], 'provider_empty'), ([page(count=1001)], 'provider_limit'),
                ([httpx.Response(302, headers={'location':'https://untrusted.invalid/'})], 'provider_unavailable'),
                ([httpx.Response(401, text=TOKEN)], 'provider_key'),
                ([httpx.Response(403)], 'provider_key'),
                ([httpx.Response(429)], 'provider_rate')):
            with self.subTest(expected=expected):
                self.pages.extend(replies)
                with self.assertRaisesRegex(personal.PersonalError, expected):
                    self.call('refresh')
                self.assertEqual(self.listing(), saved)
                self.assertEqual(set(self.vault.refs()), refs)
                self.assertEqual(self.call('status')['error'], expected)
        count = len(self.requests)
        with self.assertRaisesRegex(personal.PersonalError, 'provider_rate'):
            self.call('refresh')
        self.assertEqual(len(self.requests), count)

    def test_failure_after_keychain_staging_preserves_old_login_and_preview_boundary(self):
        self.connect(row(1), row(2))
        before = self.listing()
        references = set(self.vault.refs())
        self.pages.append(page(row(1, password='replacement'), row(3)))
        with patch.object(self.vault, 'mark_ready', side_effect=secrets.SecretVaultLocked(TOKEN)):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_unavailable'):
                self.call('refresh')
        self.assertEqual(set(self.vault.refs()), references)
        self.assertEqual(self.listing(), before)
        with self.desk._store('system').resolve(before[0]['id']) as resolved:
            self.assertEqual(resolved.password, PASSWORD)

    def test_manual_login_collision_and_active_listener(self):
        ticket = self.desk.handle('preview', dict(text=f'11.22.33.44:8500:{USER}-1:private'))['ticket']
        self.desk.handle('import', dict(ticket=ticket, storage='system'))
        self.assertEqual(self.connect(row(1), row(2))['skipped'], 1)
        manual, managed = self.listing()
        self.assertNotIn('managed', manual)
        self.desk._db['system'].execute("UPDATE personal SET status='passed'")
        self.desk.handle('connect', dict(ids=[managed['id']], confirm=True))
        self.pages.append(page(row(3)))
        with self.assertRaisesRegex(personal.PersonalError, 'disconnect_first'):
            self.call('refresh')
        self.assertEqual(len(self.listing()), 2)
        self.desk.handle('disconnect', {})
        with self.assertRaisesRegex(personal.PersonalError, 'provider_conflict'):
            self.desk.handle('rotate', dict(ids=[managed['id']], password='changed'))

    def test_cleanup_retries_without_deleting_live_secrets(self):
        self.connect(row(1))
        with patch.object(self.vault, 'delete', return_value=False):
            self.pages.append(page(row(2)))
            self.assertEqual(self.call('refresh')['pending_cleanup'], 1)
        self.assertEqual(len(self.vault.refs()), 3)
        self.assertEqual(self.call('cleanup', confirm=True)['pending_cleanup'], 0)
        self.assertEqual(len(self.vault.refs()), 2)
        self.assertTrue(self.call('status')['connected'])

    def test_schedule_opt_in_restart_and_sync_without_network_lock(self):
        self.connect(row(1), auto=True)
        self.assertTrue(self.call('status')['automatic'])
        self.desk.close()
        self.restart()
        self.assertIsNotNone(self.desk.sync.timer)
        self.assertEqual(len(self.requests), 1)
        self.desk._db['system'].execute('UPDATE provider_account SET next_sync=0')
        entered = threading.Event()
        resume = threading.Event()

        def wait(request):
            entered.set()
            resume.wait(2)
            return self.response(request)

        self.pages.append(page(row(2)))
        previous = self.listing()
        self.desk.sync.transport = httpx.MockTransport(wait)
        refresh = threading.Thread(target=self.desk.sync._fetch, args=('system', None), kwargs={'scheduled':True})
        refresh.start()
        self.addCleanup(refresh.join, 4)
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.listing(), previous)
            with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                self.desk.handle('check', dict(ids=[previous[0]['id']], target='https://service.invalid/'))
        finally:
            resume.set()
            refresh.join(4)
        self.assertNotEqual(self.listing()[0]['id'], previous[0]['id'])
        self.call('configure', automatic=False, confirm=True)
        self.assertIsNone(self.desk.sync.timer)

    def test_session_only_through_authenticated_gui_never_returns_key(self):
        server = ServerFixture(self.home / 'fixture')
        self.addCleanup(server.close)
        server.app.personal._factory = lambda:None
        server.app.personal.sync.transport = httpx.MockTransport(self.response)
        self.pages.append(page(row(1)))
        client = server.client
        route = '/api/personal/provider-'
        plan = client.post(route+'preview', json=dict(storage='session', key=TOKEN))
        self.assertEqual(plan.status_code, 200)
        result = client.post(route+'connect', json=dict(storage='session', ticket=plan.json()['ticket'], confirm=True))
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()['connected'])
        self.assertFalse(server.app.personal.path.exists())
        for reply in (plan, result, client.post('/api/personal/list', json={})):
            self.assertEqual(reply.headers['cache-control'], 'no-store')
            self.redacted(reply.text)
        self.assertEqual(client.get('/api/gateway/traffic').json(), {'pool':None, 'private':None})
        self.assertEqual(client.post(route+'refresh', headers={'X-Workbench-Token':''},
                                     json=dict(storage='session')).status_code, 403)
