"""One owner GUI and a separate recipient over authenticated temporary loopback TLS."""

import json
import os
import socket
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx

from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn.sharing import share_tls as vpn_share_tls
from proxy_workbench.vpn import wake as vpn_wake
from tests.vpn.sharing import test_invite_flow135 as invitations
from tests.vpn import test_vpn_preview as fixture


class PhoneCheck(unittest.TestCase):
    start = fixture.DesktopPreview.start
    grant = fixture.DesktopPreview.grant
    post = invitations.InvitationFlow.post
    claim = invitations.InvitationFlow.claim
    invite = invitations.InvitationFlow.invite

    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.tls = invitations.LoopbackSettings(self.home)
        self.enterContext(patch.object(vpn_share_tls, 'load_settings', return_value=self.tls))
        self.owner = self.start()
        self.preview = self.server.app.vpn_preview
        self.remote = self.enterContext(
            httpx.Client(base_url=self.tls.origin, verify=self.tls.client, trust_env=False, timeout=5)
        )

    def issue(self, **args):
        reply = self.post('reach-issue', confirm=True, **args)
        parsed = urlsplit(reply.pop('url'))
        self.assertEqual((parsed.scheme, parsed.path, parsed.query), ('https', '/check', ''))
        self.assertEqual(reply['state'], 'pending')
        self.assertEqual(len(parsed.fragment), 43)
        self.assertEqual(set(reply), {'id', 'state', 'seconds', 'rtt_ms'})
        return reply['id'], parsed.fragment

    def handshake(self, path, body, expected=200):
        response = self.remote.post('/check/' + path, headers={'Origin': self.tls.origin}, json=body)
        self.assertEqual(response.status_code, expected)
        self.assertIn('no-store', response.headers['cache-control'])
        if expected != 200:
            self.assertFalse(response.content)
            return
        return response.json()

    def wait_closed(self):
        deadline = time.monotonic() + 3
        while self.preview.share._server and time.monotonic() < deadline:
            time.sleep(0.025)
        self.assertIsNone(self.preview.share._server)

    def test_confirm_without_any_grant_then_repeat_after_auto_close(self):
        status = self.post('reach-status')
        self.assertEqual(status, dict(id=None, state='idle', seconds=0, rtt_ms=None))
        self.post('reach-issue', 400, confirm=1)
        self.post('reach-issue', 400, confirm=True, url='https://invalid.invalid/')
        self.assertIsNone(self.preview.share._server)
        for _ in range(2):
            identifier, ticket = self.issue()
            with socket.socket() as other:
                other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                with self.assertRaises(OSError):
                    other.bind(('127.0.0.1', self.tls.port))
                    other.listen()
            landing = self.remote.get('/check')
            self.assertEqual(landing.status_code, 200)
            self.assertNotIn(ticket, landing.text)
            self.assertIn("connect-src 'self'", landing.headers['content-security-policy'])
            self.assertEqual(self.remote.get('/api/state').status_code, 404)
            self.assertEqual(self.remote.post('/check/begin', json={'ticket': ticket}).status_code, 403)
            self.handshake('begin', {'ticket': ticket, 'url': 'https://invalid.invalid'}, 404)
            self.handshake('finish', {'challenge': ticket}, 404)
            challenge = self.handshake('begin', {'ticket': ticket})['challenge']
            self.handshake('begin', {'ticket': ticket}, 404)
            self.assertLessEqual(self.post('reach-status')['seconds'], 20)
            self.assertEqual(self.handshake('finish', {'challenge': challenge}), {'confirmed': True})
            self.wait_closed()
            result = self.post('reach-status')
            self.assertEqual((result['id'], result['state'], result['seconds']), (identifier, 'confirmed', 0))
            self.assertIs(type(result['rtt_ms']), int)
            for value in (self.tls.origin, ticket, challenge):
                self.assertNotIn(value, json.dumps(result))
            devices = self.post('status')['devices']
            self.assertFalse(devices['served'] or devices['listening'])
            self.assertEqual(devices['store'], 'not_created')

    def test_revocation_and_new_link_invalidate_old_confirmations(self):
        first, ticket = self.issue()
        proof = self.handshake('begin', {'ticket': ticket})
        second, next_ticket = self.issue()
        self.post('reach-revoke', 400, id=first, confirm=True)
        self.handshake('finish', proof, 404)
        self.handshake('begin', {'ticket': ticket}, 404)
        self.handshake('begin', {'ticket': next_ticket})
        status = self.post('reach-revoke', id=second, confirm=True)
        self.assertEqual(status['state'], 'revoked')
        self.wait_closed()
        self.assertEqual(self.post('reach-status')['state'], 'revoked')

    def test_interruption_resets_ticket_and_requires_current_delivery_revision(self):
        _, ticket = self.issue()
        proof = self.handshake('begin', {'ticket': ticket})
        vpn_wake.interrupt(self.server.app, 'network')
        self.wait_closed()
        self.assertEqual(self.post('reach-status')['state'], 'idle')
        self.post('reach-issue', 409, confirm=True)
        revision = self.post('status')['delivery']['revision']
        self.issue(delivery_revision=revision)
        self.handshake('finish', proof, 404)
        self.assertEqual(self.post('reach-status')['state'], 'pending')
        vpn_wake.interrupt(self.server.app, 'sleep')
        self.post('reach-issue', 409, confirm=True, delivery_revision=revision)
        self.wait_closed()

    def test_independent_lifetimes_for_check_and_profile(self):
        self.selection = self.grant(scheme='https')
        self.options = dict(
            selection=self.selection,
            confirm=True,
            include_credentials=False,
            confirm_credentials=False,
            format='clash',
            minutes=30,
        )
        grant, invite = self.invite()
        identifier, ticket = self.issue()
        self.handshake('begin', {'ticket': invite}, 404)
        self.assertEqual(self.claim(ticket).status_code, 404)
        self.post('reach-revoke', confirm=True, id=identifier)
        profile = self.claim(invite).json()['url']
        self.assertEqual(self.remote.get(profile).status_code, 200)
        _, ticket = self.issue()
        self.post('revoke', id=grant, confirm=True)
        self.assertFalse(self.post('status')['devices']['listening'])
        self.assertEqual(self.remote.get(profile).status_code, 404)
        proof = self.handshake('begin', {'ticket': ticket})
        self.assertEqual(self.handshake('finish', proof), {'confirmed': True})
        self.wait_closed()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_desktop_and_mobile_contexts_have_disjoint_access(self):
        from playwright.sync_api import sync_playwright, expect

        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(
            channel='chrome',
            headless=True,
            args=[
                '--disable-background-networking',
                '--disable-sync',
                '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                '--no-proxy-server',
                '--ignore-certificate-errors-spki-list=' + self.tls.pin,
            ],
        )
        self.addCleanup(chrome.close)
        owner = str(self.owner.base_url).rstrip('/')
        desk = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(desk.close)
        desk.route(
            '**/*',
            lambda route: route.continue_() if route.request.url.startswith(owner + '/') else route.abort(),
        )
        page = desk.new_page()
        page.set_default_timeout(10000)
        failures = []
        page.on('pageerror', lambda error: failures.append(type(error).__name__))
        page.goto(owner + '/#sources')
        page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True).click()
        status = page.locator('#reach-status')
        expect(status).to_have_attribute('data-state', 'idle')
        page.once('dialog', lambda dialog: dialog.dismiss())
        page.locator('#reach-issue').click()
        self.assertIsNone(self.preview.share._server)
        page.once('dialog', lambda dialog: dialog.accept())
        with page.expect_response(
            lambda r: r.url.endswith(fixture.URL) and r.request.post_data_json.get('action') == 'reach-issue'
        ) as result:
            page.locator('#reach-issue').click()
        link = result.value.json()['url']
        expect(page.locator('#reach-qr svg')).to_be_visible()
        self.assertNotIn(link, page.locator('#reachability').inner_html())
        mobile = chrome.new_context(
            locale='ru-RU',
            service_workers='block',
            is_mobile=True,
            has_touch=True,
            viewport=dict(width=390, height=844),
        )
        self.addCleanup(mobile.close)
        mobile.route(
            '**/*',
            lambda route: (
                route.continue_() if route.request.url.startswith(self.tls.origin + '/') else route.abort()
            ),
        )
        phone = mobile.new_page()
        phone.set_default_timeout(8000)
        phone.on('pageerror', lambda error: failures.append(type(error).__name__))
        visited = []
        phone.on('request', lambda r: visited.append((r.method, urlsplit(r.url).path)))
        phone.goto(link)
        expect(phone.locator('#check')).to_be_enabled()
        self.assertTrue(phone.url == self.tls.origin + '/check')
        self.assertFalse(any(method == 'POST' for method, _ in visited))
        phone.locator('#check').tap()
        expect(phone.locator('#status')).to_have_text('Двусторонняя связь по HTTPS подтверждена.')
        self.assertEqual(
            [path for method, path in visited if method == 'POST'], ['/check/begin', '/check/finish']
        )
        self.assertNotIn(urlsplit(link).fragment, phone.content())
        page.bring_to_front()
        expect(status).to_have_attribute('data-state', 'confirmed', timeout=8000)
        expect(page.locator('#reach-qr svg')).to_have_count(0)
        self.assertFalse(self.post('status')['devices']['served'])
        self.assertEqual(failures, [])
