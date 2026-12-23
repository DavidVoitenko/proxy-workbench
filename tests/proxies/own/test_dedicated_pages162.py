"""Private Webshare Dedicated recovery against synthetic HTTP responses only."""
from dataclasses import replace
from contextlib import nullcontext
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_webshare_dedicated160 as case
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_restart171 import ETAG, PHRASE, unchanged
from tests.proxies.own.test_provider_sync import TOKEN, page
from tests.proxies.providers.test_webshare_dedicated160 import CONFIG, DETAIL, FORM, LIST, PLAN, SETTINGS, plan, row


SOURCE = case.adapter.SOURCE
SECOND = '"second-page"'
FIRST = LIST.format(1)
LAST = LIST.format(2)


def part(number=1, tag=ETAG, **changes):
    more = 'https://unused.invalid/never' if number == 1 else None
    data = page(row(number, **changes), count=2, more=more)
    return httpx.Response(200, json=data, headers={'ETag': tag} if tag else {})


class DedicatedPages(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.requests, self.replies = [], []
        self.open()
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.replies.extend(case.complete(row()))
        ticket = self.call('preview', **FORM)['ticket']
        self.call('connect', ticket=ticket, confirm=True)
        self.original = self.desk.listing()['items']
        self.last = self.call('status')['last_sync']
        self.requests.clear()

    def open(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.respond)

    def restart(self):
        self.desk.close()
        self.open()
        self.assertNotIn('sync_progress', self.call('status'))
        self.desk.handle('vault-unlock', dict(password=PHRASE))

    def respond(self, request):
        url = str(request.url)
        self.assertIn(url, (DETAIL, CONFIG, FIRST, LAST, case.DEFAULT, case.DEFAULT.replace('page=1', 'page=2')))
        self.assertEqual(request.method, 'GET')
        self.assertEqual(request.headers['authorization'], 'Token ' + TOKEN)
        self.assertEqual(request.headers['accept-encoding'], 'identity')
        self.assertFalse(set(request.headers) & {'cookie', 'referer', 'range', 'proxy-authorization'})
        item = self.replies.pop(0)
        if callable(item):
            item = item()
        if isinstance(item, Exception):
            self.requests.append((url, request.headers.get('if-none-match'), 0))
            raise item
        reply = item if isinstance(item, httpx.Response) else httpx.Response(200, json=item)
        reply.headers['Set-Cookie'] = 'private=ignored; Path=/'
        self.requests.append((url, request.headers.get('if-none-match'), len(reply.content)))
        return reply

    def call(self, operation, source=SOURCE, **options):
        with self.assertNoLogs('httpx', 'INFO') if source == SOURCE else nullcontext():
            result = self.desk.handle('provider-' + operation, dict(source=source, storage='file', **options))
        case.private(self, result)
        return result

    def failed(self, *responses, code='provider_unavailable', **options):
        self.replies.extend(responses)
        with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
            self.call('refresh', **options)
        self.assertFalse(self.replies)
        self.assertEqual(self.desk.listing()['items'], self.original)
        self.assertEqual(self.call('status')['last_sync'], self.last)

    def interrupt(self, tag=ETAG):
        self.failed(plan(2), SETTINGS, part(tag=tag), httpx.ReadError(TOKEN))
        return self.call('status')['sync_progress']

    def test_restart_revalidates_prefix_and_uses_less_data_before_explicit_approval(self):
        old = self.interrupt()
        self.assertEqual((old['page'], old['pages'], old['records'], old['expected']), (2, 1, 1, 2))
        for blob in (self.desk._db['file'].serialize(), (self.home / 'personal.pwv').read_bytes()):
            case.private(self, blob)
            self.assertNotIn(ETAG.encode(), blob)
            self.assertNotIn(b'unused.invalid', blob)
        self.restart()
        current, = self.desk.handle('provider-calendar', {})['items']
        case.private(self, current)
        progress = current['sync_progress']
        self.assertEqual(progress, self.call('status')['sync_progress'])
        self.failed(code='preview_expired', progress_id=old['progress_id'], confirm=True)
        self.requests.clear()
        self.replies.extend([plan(2), SETTINGS, part(2, SECOND), unchanged(), SETTINGS, plan(2)])
        preview = self.call('refresh', progress_id=progress['progress_id'], confirm=True)
        self.assertTrue(preview['review'])
        self.assertEqual(self.desk.listing()['items'], self.original)
        self.assertEqual([(url, tag) for url, tag, _ in self.requests],
                         [(DETAIL, None), (CONFIG, None), (LAST, None), (FIRST, ETAG), (CONFIG, None), (DETAIL, None)])
        resumed_bytes = sum(size for _, _, size in self.requests)
        self.assertEqual(self.call('apply', ticket=preview['ticket'], confirm=True)['added'], 1)
        self.assertNotIn('sync_progress', self.call('status'))
        self.requests.clear()
        self.replies.extend([plan(2), SETTINGS, part(), part(2, SECOND), SETTINGS, plan(2)])
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual(sum(size for _, _, size in self.requests) - resumed_bytes, len(part().content))

    def test_lost_final_response_and_ambiguous_validator(self):
        self.failed(plan(2), SETTINGS, part(), part(2, SECOND), SETTINGS, httpx.ReadError(TOKEN))
        self.restart()
        self.failed(plan(2), SETTINGS, unchanged(SECOND), unchanged('"wrong"'), httpx.Response(503))
        self.assertEqual([(url, tag) for url, tag, _ in self.requests[-3:]],
                         [(LAST, SECOND), (FIRST, ETAG), (FIRST, None)])
        self.restart()
        self.failed(plan(2), SETTINGS, part(password='different'), code='provider_format')
        self.assertEqual(self.requests[-1][:2], (FIRST, None))
        self.assertNotIn('sync_progress', self.call('status'))

    def test_missing_weak_or_private_tags_require_full_bodies(self):
        for tag in (None, 'W/"weak"', f'"{TOKEN}"', f'"{PLAN}"', f'"{SETTINGS["proxy_list_download_token"]}"'):
            with self.subTest(tag=tag):
                self.interrupt(tag)
                self.replies.extend([plan(2), SETTINGS, part(2, SECOND), part(), SETTINGS, plan(2)])
                preview = self.call('refresh')
                self.assertEqual(self.requests[-3], (FIRST, None, len(part().content)))
                self.assertTrue(preview['review'])
                self.call('discard', ticket=preview['ticket'])
                self.assertEqual(self.desk.listing()['items'], self.original)

    def test_policy_plan_and_assignment_drift_fail_closed(self):
        changed = dict(SETTINGS, auto_replace_invalid_proxies=True)
        for code, responses in (
                ('provider_key', [plan(2), changed]),
                ('provider_format', [plan(2, updated_at='later'), SETTINGS]),
                ('provider_format', [plan(2, id=1)]),
                ('provider_format', [plan(2), dict(SETTINGS, proxy_list_download_token='updated')]),
                ('provider_key', [plan(2), SETTINGS, part(2), unchanged(), changed]),
                ('provider_format', [plan(2), SETTINGS, part(2), unchanged(), SETTINGS, plan(2, updated_at='later')]),
                ('provider_format', [plan(2), SETTINGS, part(2, proxy_address=row()['proxy_address']), unchanged()]),
                ('provider_format', [plan(2), SETTINGS, part(2, id=row()['id']), unchanged()])):
            with self.subTest(code=code):
                self.interrupt()
                self.failed(*responses, code=code)
                self.assertNotIn('sync_progress', self.call('status'))

    def test_revision_change_or_damaged_checkpoint_stops_before_request(self):
        for change in ('key', 'selector', 'verifier', 'managed', 'corrupt'):
            self.interrupt()
            conn = self.desk._db['file']
            if change == 'managed':
                conn.execute('UPDATE personal SET revision=revision+1')
                self.original = self.desk.listing()['items']
            elif change == 'corrupt':
                conn.execute('UPDATE provider_webshare_pages SET sealed=zeroblob(20)')
            else:
                ref, = conn.execute('SELECT ref FROM provider_account').fetchone()
                vault = self.desk._file
                prior = vault.get(ref)
                value = case.adapter.credentials('another-key', PLAN) if change == 'key' else TOKEN + '\n32'
                verifier = prior.verifier if change == 'verifier' else secrets.make_verifier(value)
                vault.stage(ref, replace(prior, password=value, verifier=verifier))
                vault.mark_ready(ref)
            before = len(self.requests)
            self.failed(code='provider_conflict')
            self.assertEqual(before, len(self.requests))
            self.assertNotIn('sync_progress', self.call('status'))
            if change in ('key', 'selector', 'verifier'):
                vault.stage(ref, prior)
                vault.mark_ready(ref)

    def test_intervention_during_download_blocks_next_request_and_save(self):
        def intervene():
            self.desk._db['file'].execute('UPDATE personal SET revision=revision+1')
            self.original = self.desk.listing()['items']
            return part(2)

        self.interrupt()
        self.failed(plan(2), SETTINGS, intervene, code='preview_expired')
        self.assertEqual(self.requests[-1][0], LAST)
        self.assertNotIn('sync_progress', self.call('status'))

    def test_stop_during_download_preserves_server_hold(self):
        def stop():
            progress = self.call('status')['sync_progress']
            self.call('reset-pages', progress_id=progress['progress_id'], confirm=True)
            return httpx.Response(429, headers={'Retry-After': '9900'})

        self.failed(plan(2), SETTINGS, part(), stop, code='provider_rate')
        self.restart()
        self.assertNotIn('sync_progress', self.call('status'))
        self.failed(code='provider_rate')

    def test_expired_pause_allows_scheduled_resume_but_no_automatic_change(self):
        now = time.time()
        self.enterContext(patch.object(time, 'time', lambda: now))
        self.call('configure', automatic=True, interval_minutes=15, confirm=True)
        self.failed(plan(2), SETTINGS, part(), httpx.Response(429), code='provider_rate')
        self.restart()
        now += 3599
        self.failed(code='provider_rate')
        now += 1
        self.replies.extend([plan(2), SETTINGS, part(2), unchanged(), SETTINGS, plan(2)])
        with self.assertRaisesRegex(personal.PersonalError, 'provider_reduced'):
            self.desk.sync._fetch('file', None, source=SOURCE, scheduled=True)
        self.assertEqual(self.requests[-3], (FIRST, ETAG, 0))
        self.assertEqual(self.desk.listing()['items'], self.original)
        self.assertEqual(self.call('status')['last_sync'], self.last)
        self.assertNotIn('sync_progress', self.call('status'))

    def test_second_plan_cannot_bypass_existing_hold_after_restart(self):
        self.replies.append(page(row(5)))
        ticket = self.call('preview', source='webshare', key=TOKEN)['ticket']
        self.call('connect', source='webshare', ticket=ticket, confirm=True)
        self.original = self.desk.listing()['items']
        self.interrupt()
        self.failed(httpx.Response(429), source='webshare', code='provider_rate')
        self.restart()
        prior = len(self.requests)
        self.failed(code='provider_rate')
        self.assertEqual(len(self.requests), prior)
        self.assertEqual(self.call('status')['rate_limited_until'],
                         self.call('status', source='webshare')['rate_limited_until'])
        self.assertFalse(self.call('status')['sync_progress']['can_resume'])

    def test_shared_hold_separate_checkpoints_and_discard(self):
        self.replies.append(page(row(5)))
        ticket = self.call('preview', source='webshare', key=TOKEN)['ticket']
        self.call('connect', source='webshare', ticket=ticket, confirm=True)
        self.original = self.desk.listing()['items']
        self.failed(part(), httpx.Response(503), source='webshare')
        default = self.call('status', source='webshare')['sync_progress']
        self.failed(plan(2), SETTINGS, part(), httpx.Response(429, headers={'Retry-After': '9900'}),
                    code='provider_rate')
        self.failed(code='provider_rate', source='webshare')
        self.assertEqual(self.call('status', source='webshare')['sync_progress']['progress_id'], default['progress_id'])
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('reset-pages', progress_id=default['progress_id'], confirm=True)
        pause = self.call('status')
        self.assertFalse(pause['sync_progress']['can_resume'])
        self.call('reset-pages', progress_id=pause['sync_progress']['progress_id'], confirm=True)
        self.restart()
        self.assertNotIn('sync_progress', self.call('status'))
        self.assertIn('sync_progress', self.call('status', source='webshare'))
        self.assertEqual(self.call('status')['rate_limited_until'], pause['rate_limited_until'])
        self.failed(code='provider_rate')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    respond = DedicatedPages.respond
    call = DedicatedPages.call

    def test_resume_and_discard_target_selected_account(self):
        from playwright.sync_api import expect

        self.desk = self.server.app.personal
        self.requests, self.replies = [], []
        self.desk.sync.transport = httpx.MockTransport(self.respond)
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.replies.extend(case.complete(row()))
        ticket = self.call('preview', **FORM)['ticket']
        self.call('connect', ticket=ticket, confirm=True)
        self.replies.append(page(row(5)))
        ticket = self.call('preview', source='webshare', key=TOKEN)['ticket']
        self.call('connect', source='webshare', ticket=ticket, confirm=True)
        for source, replies in [('webshare', [part(), httpx.Response(503)]),
                                (SOURCE, [plan(2), SETTINGS, part(), httpx.Response(503)])]:
            self.replies.extend(replies)
            with self.assertRaisesRegex(personal.PersonalError, 'provider_unavailable'):
                self.call('refresh', source=source)
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        picker = panel.locator('select:has(option[value=websharededicated])')
        picker.select_option(SOURCE)
        panel.locator('select:has(option[value=file])').select_option('file')
        resume = panel.get_by_role('button', name='Resume from page 2')
        expect(resume).to_be_enabled()
        panel.get_by_role('button', name='Check progress').click()
        self.page.once('dialog', lambda d: d.accept())
        panel.get_by_role('button', name='Discard page progress').click()
        expect(resume).to_have_count(0)
        self.assertIn('sync_progress', self.call('status', source='webshare'))
        self.assertNotIn('sync_progress', self.call('status'))
        self.replies.extend([plan(2), SETTINGS, part(), httpx.Response(503)])
        with self.assertRaisesRegex(personal.PersonalError, 'provider_unavailable'):
            self.call('refresh')
        picker.select_option('webshare')
        picker.select_option(SOURCE)
        expect(resume).to_be_enabled()
        self.replies.extend([plan(2), SETTINGS, part(2, SECOND), unchanged(), SETTINGS, plan(2)])
        resume.click()
        apply = panel.get_by_role('button', name='Apply changes')
        expect(apply).to_be_visible()
        self.assertEqual(self.requests[-3], (FIRST, ETAG, 0))
        self.assertEqual(self.call('status')['count'], 1)
        self.page.once('dialog', lambda d: d.accept())
        apply.click()
        expect(apply).to_have_count(0)
        self.assertEqual(self.call('status')['count'], 2)
        self.assertIn('sync_progress', self.call('status', source='webshare'))
        case.private(self, self.page.content())
