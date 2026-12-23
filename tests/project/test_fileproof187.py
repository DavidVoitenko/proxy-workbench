"""Saved profile comparison through Desktop and a synthetic loopback HTTPS device."""
from hashlib import sha256
import json
import os
import unittest
from unittest.mock import patch

import httpx

from tests.project import test_handoff225 as fixture
from tests.proxies.own.test_country_export_flow134 import HOSTS
from tests.vpn.test_vpn_preview import URL


ACTION = 'subscription-file-check'


class SavedProfile(unittest.TestCase):
    setUp = fixture.Handoff.setUp
    start = fixture.Handoff.start
    grant = fixture.Handoff.grant
    post = fixture.Handoff.post
    claim = fixture.Handoff.claim
    record = fixture.Handoff.record
    activate = fixture.Handoff.activate
    compose = fixture.Handoff.compose
    counts = fixture.Handoff.counts
    interrupt = fixture.Handoff.interrupt
    devices = fixture.Handoff.devices

    def request(self, key, content):
        full = self.devices()[key]['profile_refresh']['full']
        self.assertIsNotNone(full)
        return dict(id=key, revision=full['revision'], number=full['number'],
                    delivery_revision=self.preview.delivery.state()['revision'], sha256=sha256(content).hexdigest())

    def check(self, data, matches):
        reply = self.post(ACTION, **data)
        self.assertEqual(reply, dict(id=data['id'], revision=data['revision'], number=data['number'],
                                     matches=matches))
        self.assertIs(reply['matches'], matches)

    def test_exact_bytes_all_formats_no_render_no_record_no_echo(self):
        self.activate()  # Keep the same listener and its ended reports across revocations.
        for kind in ('clash', 'sing-box', 'links', 'base64'):
            with self.subTest(format=kind):
                key, url = self.activate(format=kind, include_credentials=True, confirm_credentials=True)
                response = self.remote.get(url)
                self.assertEqual(response.status_code, 200)
                options = self.request(key, response.content)
                before = self.counts(key), self.subs._store.journal()
                with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
                    self.check(options, True)
                    self.check(options, True)
                    self.check(dict(options, sha256=sha256(response.content + b'\n').hexdigest()), False)
                self.assertEqual((self.counts(key), self.subs._store.journal()), before)
                status = json.dumps(self.post('status'))
                listener = next(s for s in self.subs._served.values() if s.grant_id == key)
                summary = status + json.dumps(before) + repr(listener) + repr(self.subs._refresh_reports[key])
                for private in (*HOSTS, 'fixture-login-', 'fixture-password-', url.split('/')[-1],
                                options['sha256'], repr(bytes.fromhex(options['sha256']))):
                    self.assertNotIn(private, summary)
                self.post('revoke', id=key, confirm=True)
                self.assertIsNone(listener._file_sha256)
                self.assertEqual(self.post(ACTION, 400, **options)['code'], 'not_active')

    def test_only_a_complete_ordinary_write_counts(self):
        key, url = self.activate()
        for headers in (fixture.PAGE, fixture.STARTUP, fixture.PAGE | fixture.STARTUP):
            self.assertEqual(self.remote.get(url, headers=headers).status_code, 200)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': '*'}).status_code, 304)
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(url)
        self.assertIsNone(self.devices()[key]['profile_refresh']['full'])
        empty = dict(id=key, revision=0, number=2, delivery_revision=None, sha256='0' * 64)
        self.assertEqual(self.post(ACTION, 400, **empty)['code'], 'plan_changed')
        first = self.remote.get(url)
        point = self.request(key, first.content)
        self.assertEqual(point['number'], 3)
        for headers in (fixture.PAGE, fixture.STARTUP):
            self.assertEqual(self.remote.get(url, headers=headers).status_code, 200)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': first.headers['etag']}).status_code, 304)
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(url)
        self.check(point, True)
        self.assertEqual(self.remote.get(url).status_code, 200)
        self.assertEqual(self.post(ACTION, 400, **point)['code'], 'plan_changed')
        current = self.request(key, first.content)
        self.check(current, True)
        self.compose(key, 0, [1], 1)
        self.assertEqual(self.post(ACTION, 400, **current)['code'], 'plan_changed')
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': '*'}).status_code, 304)
        self.assertEqual(self.post(ACTION, 400, **dict(current, revision=1))['code'], 'plan_changed')
        second = self.remote.get(url)
        new = self.request(key, second.content)
        self.check(new, True)
        self.check(dict(new, sha256=point['sha256']), False)

    def test_new_ranking_at_the_same_revision_keeps_prior_bytes_until_full_write(self):
        key, url = self.activate()
        self.compose(key, 0, [1, 2], 1)
        first = self.remote.get(url)
        original = self.request(key, first.content)
        winner = HOSTS.index(first.json()['proxies'][0]['server'])
        # Give the other original member a second comparable success.
        self.record(1 - winner, ('NL', 'DE')[winner], age=1)
        with self.interrupt() as attempts, self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(url)
        self.assertNotEqual(first.content, attempts[0])
        self.check(original, True)
        changed = self.remote.get(url)
        latest = self.request(key, changed.content)
        self.assertEqual(latest['revision'], original['revision'])
        self.assertEqual(changed.content, attempts[0])
        self.assertEqual(self.post(ACTION, 400, **original)['code'], 'plan_changed')
        self.check(dict(latest, sha256=original['sha256']), False)
        self.check(latest, True)

    def test_owner_only_exact_schema_and_live_access(self):
        key, url = self.activate()
        point = self.request(key, self.remote.get(url).content)
        body = dict(point, action=ACTION)
        result = self.owner.post(URL, headers={'X-Workbench-Token': ''}, json=body)
        self.assertEqual(result.status_code, 403)
        recipient = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                     json=dict(body, token=url.split('/')[-1]))
        self.assertEqual((recipient.status_code, recipient.content), (404, b''))
        for field in point:
            self.assertEqual(self.post(ACTION, 400, **{k: v for k, v in point.items() if k != field})['code'],
                             'invalid_request')
        for change in (dict(content='private'), dict(id=url), dict(id=[]), dict(revision=False),
                       dict(number=True), dict(number=0), dict(number=1.0), dict(sha256=None),
                       dict(sha256='F' * 64), dict(sha256='0' * 63), dict(sha256='a' * 64 + '\n')):
            reply = self.post(ACTION, 400, **(point | change))
            self.assertEqual(reply['code'], 'invalid_request')
            self.assertNotIn(point['sha256'], json.dumps(reply))
        self.assertEqual(self.post(ACTION, 409, **dict(point, delivery_revision='stale'))['code'], 'preview_expired')
        local = self.post('issue', **self.options)
        pending = self.post('invite', **self.options, confirm_share=True)
        other, _ = self.activate()
        for grant in (local, pending):
            self.assertEqual(self.post(ACTION, 400, **dict(point, id=grant['grant']['id']))['code'], 'not_active')
        self.assertEqual(self.post(ACTION, 400, **dict(point, id=other))['code'], 'plan_changed')
        self.preview.delivery.set_network_state(network_state='captive_portal')
        self.assertEqual(self.post(ACTION, 400, **point)['code'], 'not_active')
        self.preview.delivery.set_network_state(network_state='online')
        self.check(point, True)
        self.desk.handle('rotate', dict(ids=[self.entries[0]['id']], password='changed'))
        self.assertEqual(self.post(ACTION, 400, **point)['code'], 'selection_changed')

    def test_recheck_persistent_expiry_and_external_revocation(self):
        first, url = self.activate(minutes=2)
        second, other = self.activate()
        expired = self.request(first, self.remote.get(url).content)
        revoked = self.request(second, self.remote.get(other).content)
        expiry = self.devices()[first]['grant']['expires_at']
        self.subs._store.revoke(second)
        self.assertEqual(self.post(ACTION, 400, **revoked)['code'], 'not_active')
        with patch.object(self.subs._store, '_clock', return_value=expiry + 1):
            self.assertEqual(self.post(ACTION, 400, **expired)['code'], 'not_active')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
    def test_browser_uses_only_local_hash_and_handles_lost_and_superseded_replies(self):
        from playwright.sync_api import expect, sync_playwright
        key, url = self.activate(include_credentials=True, confirm_credentials=True)
        self.assertEqual(self.remote.get(url, headers=fixture.PAGE).status_code, 200)
        owner = str(self.owner.base_url).rstrip('/')
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        posts, outside, messages, errors = [], [], [], []
        lose = False

        def local(route):
            req = route.request
            if not req.url.startswith(owner + '/'):
                outside.append(req.url)
                return route.abort()
            if req.url == owner + URL and req.method == 'POST' and req.post_data_json.get('action') == ACTION:
                posts.append(req.post_data_json)
                if lose:
                    route.fetch()  # Process the owner request, lose only its answer.
                    return route.abort()
            return route.continue_()

        context.route('**/*', local)
        page = context.new_page()
        page.on('console', lambda message: messages.append(message.text))
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(10000)
        page.goto(owner + '/#sources')
        vpn = page.locator('#vpn-preview')
        vpn.get_by_role('button', name='VPN setup', exact=True).click()
        summary = vpn.locator('summary').filter(has_text='Compare saved profile · ' + key[-8:])
        summary.click()
        expect(vpn).to_contain_text('Download the full profile in the client')
        received = self.remote.get(url)
        content = received.content
        point = self.request(key, content)
        counts = self.counts(key)
        check = vpn.get_by_role('button', name='Check activation · ' + key[-8:])
        check.click()
        compare = vpn.get_by_role('button', name='Compare with a local file · ' + key[-8:])
        summary.click()
        expect(compare).to_be_visible()
        expect(vpn).to_contain_text('Only the SHA-256')
        expect(vpn).to_contain_text('who saved the file')
        name = 'private-device-file.yaml'

        def choose(data):
            with page.expect_file_chooser() as picker:
                compare.click()
            picker.value.set_files(dict(name=name, mimeType='application/yaml', buffer=data))
            self.assertEqual(picker.value.element.input_value(), '')

        choose(b'')
        expect(vpn).to_contain_text('Cannot read this file')
        choose(b'x' * (1024 * 1024 + 1))
        expect(vpn).to_contain_text('Cannot read this file')
        self.assertFalse(posts)
        choose(content)
        expect(vpn).to_contain_text('The copy matches the sent file byte for byte.')
        self.assertEqual(posts, [dict(point, action=ACTION)])
        choose(content + b'\n')
        expect(vpn).to_contain_text('The bytes differ.')
        expect(vpn).not_to_contain_text('The copy matches')
        self.assertEqual(posts[-1], dict(point, action=ACTION, sha256=sha256(content + b'\n').hexdigest()))
        lose = True
        choose(content)
        expect(vpn).to_contain_text('No result received.')
        expect(vpn).not_to_contain_text('The bytes differ.')
        self.assertEqual(len(posts), 3)
        lose = False
        choose(content)
        expect(vpn).to_contain_text('The copy matches')
        self.assertEqual(self.counts(key), counts)
        # Another complete response at r0 invalidates this tab's file number.
        self.assertEqual(self.remote.get(url).status_code, 200)
        choose(content)
        expect(vpn).to_contain_text('Access or delivery changed.')
        expect(vpn).not_to_contain_text('The copy matches')
        check.click()
        expect(vpn).not_to_contain_text('Access or delivery changed.')
        summary.click()
        choose(content)
        expect(vpn).to_contain_text('The copy matches')
        self.assertEqual(posts[-1]['number'], point['number'] + 1)
        summary.click()
        expect(vpn).not_to_contain_text('The copy matches')
        self.assertFalse(outside or errors)
        state = page.evaluate('JSON.stringify([localStorage,sessionStorage,history.state])')
        for marker in (name, point['sha256'], 'fixture-password-', 'fixture-login-', url.split('/')[-1], *HOSTS):
            self.assertNotIn(marker, page.content() + state + str(messages))
