"""The real owner routes and HTTPS recipient, using only two disposable loopback listeners."""
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import ssl
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import serialization
import httpx

from proxy_workbench import device_usage, version_notice, vpn_share, vpn_share_tls, vpn_wake
from tests import test_vpn_preview as fixture, test_vpn_share_tls135 as certs


class LoopbackSettings:
    """Production configuration requires a private IP. Bind tests only to loopback."""
    host = '127.0.0.1'

    def __init__(self, path, *, bound_port=None):
        if bound_port is None:
            with socket.socket() as sock:
                sock.bind((self.host, 0))
                bound_port = sock.getsockname()[1]
        self.port = bound_port
        self.origin = f'https://{self.host}:{self.port}'
        cert, key, self.client = certs._material(path, self.host)
        self.server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server.minimum_version = ssl.TLSVersion.TLSv1_2
        self.server.load_cert_chain(cert, key)
        public = x509.load_pem_x509_certificate(cert.read_bytes()).public_key()
        spki = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.pin = base64.b64encode(hashlib.sha256(spki).digest()).decode('ascii')

    def allows(self, peer):
        return peer == self.host

    def context(self):
        return self.server


class InvitationFlow(unittest.TestCase):
    start = fixture.DesktopPreview.start
    grant = fixture.DesktopPreview.grant

    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        # Keep the advertised port bound until the first invitation opens the
        # real TLS listener. Picking a free port and closing it leaves a race.
        reserved = self.enterContext(socket.socket())
        reserved.bind((LoopbackSettings.host, 0))
        self.tls = LoopbackSettings(self.home, bound_port=reserved.getsockname()[1])
        original_bind = vpn_share._Server.server_bind

        def bind_primary(server):
            if (server.settings is self.tls and not server.proof_only and reserved.fileno() != -1
                    and server.server_address == reserved.getsockname()):
                # Transfer the bound socket, not just its number. Listening and
                # TLS handling still begin in the normal production path.
                server.socket.close()
                server.socket = reserved.dup()
                reserved.close()
                if server.allow_reuse_address:
                    server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                server.server_address = server.socket.getsockname()
                server.server_name, server.server_port = server.server_address[:2]
            else:
                original_bind(server)

        self.enterContext(patch.object(vpn_share._Server, 'server_bind', bind_primary))
        self.enterContext(patch.object(vpn_share_tls, 'load_settings', return_value=self.tls))
        self.owner = self.start()
        self.selection = self.grant(scheme='https')
        self.remote = self.enterContext(httpx.Client(base_url=self.tls.origin, verify=self.tls.client,
                                                     trust_env=False, timeout=5))
        self.options = dict(selection=self.selection, confirm=True, include_credentials=False,
                            confirm_credentials=False, format='clash', minutes=30)

    def post(self, action, expected=200, **options):
        reply = self.owner.post(fixture.URL, json=dict(action=action, **options))
        self.assertEqual(reply.status_code, expected, reply.json().get('code'))
        for marker in (fixture.USER, fixture.SECRET, 'fixture-secret.pem'):
            self.assertNotIn(marker, reply.text)
        return reply.json()

    def invite(self):
        result = self.post('invite', **self.options, confirm_share=True, device_limit_mb=12)
        self.assertNotIn('url', result)
        self.assertEqual(result['minutes'], 10)
        parsed = urlsplit(result['invitation'])
        self.assertEqual((parsed.scheme, parsed.path), ('https', '/invite'))
        self.assertNotIn('pwg_', result['invitation'])
        return result['grant']['id'], parsed.fragment

    def claim(self, ticket, *, origin=None):
        return self.remote.post('/claim', headers={'Origin': origin or self.tls.origin}, json=dict(ticket=ticket))

    def test_advertised_port_is_reserved_without_serving_until_invited(self):
        self.assertIsNone(self.server.app.vpn_preview.share._server)
        with socket.socket() as competitor, self.assertRaises(OSError):
            competitor.bind((self.tls.host, self.tls.port))
        _, ticket = self.invite()
        self.assertEqual(self.claim(ticket).status_code, 200)

    def test_instruction_pictures_bound_to_one_pending_claim(self):
        image = Path(__file__).parents[1] / 'docs/assets/screenshots/results-light.png'
        png = base64.b64encode(image.read_bytes()).decode('ascii')
        grant, ticket = self.invite()
        other, second = self.invite()
        options = dict(id=grant, ticket=ticket, pictures={'installImage': png},
                       sequence=1, confirm_pictures=True)

        def change(expected=200, **changes):
            return self.post('invite-pictures', expected, **{**options, **changes})

        change(400, confirm_pictures=False)
        change(400, id=other)
        change(400, ticket=second)
        for value in ('https://invalid.example/image.png', 'file:///invalid.png', png[:-8], 5, 'A' * 2796208):
            change(400, pictures={'importImage': value})
        change(400, pictures={'other': png})
        self.assertEqual(change(), {'attached': True})
        self.assertNotIn(png[:128], json.dumps(self.post('status')))
        self.assertNotIn(png[:128], self.remote.get('/invite').text)
        self.assertNotIn('pictures', self.claim(second).json())
        change(400, id=other, ticket=second)
        self.assertEqual(change(sequence=2, pictures={}), {'attached': False})
        change(400)  # A delayed upload cannot undo the withdrawal.
        self.assertNotIn('pictures', self.claim(ticket).json())

        grant, ticket = self.invite()
        options.update(id=grant, ticket=ticket)
        change()
        self.post('revoke', id=grant, confirm=True)
        self.assertEqual(self.claim(ticket).status_code, 404)
        change(400, sequence=2)
        grant, ticket = self.invite()
        options.update(id=grant, ticket=ticket)
        change()
        response = self.claim(ticket)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['cache-control'])
        self.assertTrue(response.json()['pictures'] == options['pictures'])
        self.assertNotIn('pictures', self.remote.get(response.json()['url']).text)
        self.assertEqual(self.claim(ticket).status_code, 404)
        change(400, sequence=2)
        grant, ticket = self.invite()
        options.update(id=grant, ticket=ticket)
        change()
        ledger = self.server.app.vpn_preview.share._ledger
        with patch.object(ledger, '_clock', return_value=ledger._clock() + 601):
            self.assertEqual(self.claim(ticket).status_code, 404)
            change(400, sequence=2)
            ledger.sweep()
            self.assertFalse(ledger._pending)

    def test_https_delivery_rejects_plaintext_exits_even_in_a_mixed_selection(self):
        for scheme in ('http', 'socks5'):
            plain = self.grant(scheme=scheme)
            for selection in (plain, self.selection + plain):
                with self.subTest(scheme=scheme, count=len(selection)):
                    reply = self.post('invite', 400, **dict(self.options, selection=selection), confirm_share=True)
                    self.assertEqual(reply['code'], 'https_exit_required')
                    self.assertNotIn('invitation', reply)
                    self.assertIsNone(self.server.app.vpn_preview.share._server)
                    devices = self.post('status')['devices']
                    self.assertFalse(devices['served'] or devices['listening'])
                    self.assertEqual(devices['store'], 'not_created')

    def test_https_is_opt_in_and_only_shared_grants_can_be_read(self):
        self.post('invite', 400, **self.options)
        self.post('invite', 400, **self.options, confirm_share=True, device_limit_mb=-1)
        self.assertIsNone(self.server.app.vpn_preview.share._server)
        private = self.post('issue', **self.options)
        grant, ticket = self.invite()
        self.assertEqual(self.remote.get(urlsplit(private['url']).path).status_code, 404)
        self.assertEqual(self.remote.get('/api/state').status_code, 404)
        landing = self.remote.get('/invite')
        self.assertEqual(landing.status_code, 200)
        self.assertNotIn(ticket, landing.text)
        self.assertEqual(self.claim(ticket, origin='https://invalid.example').status_code, 403)
        self.assertEqual(self.claim(ticket).status_code, 200)
        self.assertEqual(self.claim(ticket).status_code, 404)
        rows = self.post('status')['devices']['served']
        self.assertEqual(next(row['invitation'] for row in rows if row['grant']['id']==grant), 'claimed')
        self.assertFalse(any(value in json.dumps(rows) for value in (ticket, 'pwg_', 'inv_', self.tls.origin)))
        ledger = device_usage.DeviceUsageStore(self.home, read_only=True)
        self.assertEqual(ledger.check_access(grant)['remaining_bytes'], 12_000_000)

    def test_claim_refresh_policy_and_active_revocation(self):
        first, ticket = self.invite()
        _, other = self.invite()
        result = self.claim(ticket)
        self.assertEqual(result.status_code, 200)
        url = result.json()['url']
        self.assertTrue(url.startswith(self.tls.origin + '/sub/pwg_'))
        self.assertEqual(self.remote.get(url, headers={'Origin': 'https://other.invalid'}).status_code, 403)
        response = self.remote.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['profile-update-interval'], '1')
        self.assertIn('no-store', response.headers['cache-control'])
        self.assertNotIn(fixture.SECRET, response.text)
        proxy, = response.json()['proxies']
        self.assertIs(proxy['tls'], True)
        self.assertIs(proxy['skip-cert-verify'], False)
        self.assertEqual(self.remote.get(url).content, response.content)
        self.post('revoke', id=first, confirm=True)
        self.assertEqual(self.remote.get(url).status_code, 404)
        self.assertEqual(self.claim(other).status_code, 200)
        vpn_wake.interrupt(self.server.app, 'sleep')
        self.assertIsNone(self.server.app.vpn_preview.share._server)
        self.assertFalse(self.post('status')['restore']['has_pending'])
        with self.assertRaises(httpx.ConnectError):
            self.remote.get(url)

    def test_process_profile_does_not_replace_site_permissions(self):
        opts = dict(selection=self.selection, confirm=True, apps=['pwb-alpha'],
                    include_credentials=False, confirm_credentials=False)
        answer = self.post('app-export', **opts)
        rules = json.loads(answer['content'])['rules']
        self.assertEqual(rules[-1], 'MATCH,REJECT')
        self.assertTrue(rules[1].startswith('PROCESS-NAME,pwb-alpha,exit-'))
        self.post('app-export', 400, **opts, destination_policy={'schema':1,'rules':[]})
        self.post('app-export', 400, **dict(opts, apps=['pwb-alpha','PWB-ALPHA']))
        self.assertFalse(self.post('status')['devices']['served'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_receives_and_checks_link_over_tls(self):
        from playwright.sync_api import sync_playwright, expect
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking','--disable-sync','--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block', accept_downloads=True)
        self.addCleanup(context.close)
        owner = str(self.owner.base_url).rstrip('/')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(
            (owner+'/',self.tls.origin+'/')) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(owner + '/#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        panel.get_by_role('checkbox', name='QA').check()
        panel.get_by_label('Device profile format').select_option('clash')
        panel.locator('summary').filter(has_text='Allowed applications').click()
        panel.get_by_label('Allowed applications', exact=True).fill('pwb-alpha')
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        page.once('dialog', lambda d: d.accept())
        with page.expect_download() as downloaded:
            panel.get_by_role('button', name='Save application profile').click()
        doc = json.loads(downloaded.value.path().read_bytes())
        self.assertTrue(doc['rules'][1].startswith('PROCESS-NAME,pwb-alpha,exit-'))
        self.assertNotIn(fixture.SECRET, str(doc))
        panel.get_by_label('Allowed applications', exact=True).fill('')
        panel.get_by_label('Optional device limit in MB').fill('12')
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        page.once('dialog', lambda d: d.accept())
        with page.expect_response(lambda r:r.url.endswith(fixture.URL) and
                                  r.request.post_data_json.get('action')=='invite') as issued:
            panel.get_by_role('button', name='Invite a device via HTTPS', exact=True).click()
        self.assertEqual(issued.value.status, 200)
        invite = issued.value.json()['invitation']
        expect(panel.get_by_role('img', name='One-time invitation')).to_be_visible()
        self.assertFalse('inv_' in panel.inner_text())
        panel.locator('summary').filter(has_text='Add screenshots to the guide').click()
        panel.get_by_label('Install the app', exact=True).set_input_files(
            Path(__file__).parents[1] / 'docs/assets/screenshots/results-light.png')
        attach = panel.get_by_role('button', name='Attach to this invitation')
        page.once('dialog', lambda d: d.dismiss())
        attach.click()
        expect(attach).to_be_enabled()
        page.once('dialog', lambda d: d.accept())
        attach.click()
        expect(panel.get_by_role('button', name='Remove from invitation')).to_be_enabled()
        recipient = context.new_page()
        recipient.set_default_timeout(10000)
        recipient.goto(invite)
        expect(recipient.locator('#claim')).to_be_enabled()
        self.assertTrue(recipient.url == self.tls.origin + '/invite')
        expect(recipient.locator('#pictures img')).to_have_count(0)
        recipient.locator('#claim').click()
        image = recipient.locator('#pictures img')
        expect(image).to_be_visible()
        self.assertTrue(image.evaluate('img => img.naturalWidth > 0 && img.src.startsWith("data:image/png;base64,")'))
        expect(recipient.locator('#pictures figcaption')).to_have_text('Install the app')
        expect(recipient.locator('#check')).to_be_visible()
        recipient.locator('#check').click()
        expect(recipient.locator('#status')).to_have_text('The subscription profile is available.')
        self.assertFalse('pwg_' in recipient.locator('body').inner_text())
        recipient.locator('#clear').click()
        expect(recipient.locator('#actions')).to_be_hidden()
        expect(image).to_have_count(0)
        panel.get_by_role('button', name='Refresh', exact=True).click()
        expect(panel).to_contain_text('Invitation activated')
        page.once('dialog', lambda d: d.accept())
        panel.get_by_role('button', name='Revoke all subscriptions').click()
        expect(panel).to_contain_text('No active subscriptions.')
