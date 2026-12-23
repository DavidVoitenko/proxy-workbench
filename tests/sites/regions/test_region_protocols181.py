"""Only the owner's existing exits may pass a signed protocol restriction."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn import core as vpn_core, wake as vpn_wake
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.sharing import server as vpn_subscription
from tests.sites.regions import test_region155 as fixture, test_region157 as package
from tests.vpn.sharing import test_region163 as group
from tests.sites.regions import test_region_ports174 as ports


ALL = ['http', 'https', 'socks5', 'socks5h']


def rules(protocols, **extra):
    return dict(count=3, block=[1], allowed_protocols=protocols, **extra)


class SignedProtocols(unittest.TestCase):
    start = fixture.RegionalRules.start
    grant = fixture.RegionalRules.grant
    post = fixture.RegionalRules.post
    claim = fixture.RegionalRules.claim
    record = fixture.RegionalRules.record
    activate = fixture.RegionalRules.activate
    release = fixture.RegionalRules.release
    policy = fixture.RegionalRules.policy
    signed = fixture.RegionalRules.signed
    publish = fixture.RegionalRules.publish
    follow = fixture.RegionalRules.follow
    missing = fixture.RegionalRules.missing
    send = package.RulesImpact.send
    cli = ports.SignedPorts.cli
    setUp = ports.SignedPorts.setUp

    def install(self, revision, protocols, **extra):
        self.preview.subscriptions.status()
        self.signed(revision, rules(protocols, **extra))
        review = self.cli('--preview')
        self.assertEqual(self.cli('--confirm', '--sha256', review['release_sha256'])['revision'], revision)
        return fixture.review(self.ids, region_presets.desktop_selection(self.home, 'DE', self.key))

    def local(self, selection, kind='clash', **extra):
        grant = self.post('issue', **dict(self.options, selection=selection, format=kind, **extra))
        return grant['grant']['id'], grant['url']

    def test_strict_whole_file_contract_and_signed_cli_comparison(self):
        self.assertEqual(list(vpn_devices._SCHEMES), ALL)
        for bad in (None, {}, True, 'https', [None], [1], [True], [[]], [{}], ['https', 'https'],
                    ['socks5', 'https'], ['HTTPS'], ['https '], ['http://'], ['socks'], ['direct'], ALL + ['http']):
            with self.subTest(bad=bad), self.assertRaisesRegex(region_presets.PresetError, 'invalid_subscription_rules'):
                region_presets.verify(self.signed(8, rules(bad)), self.key)
        unsigned = json.loads(self.signed(8, rules(['https'])).rename(self.home / 'fixture.json').read_bytes())
        unsigned.pop('signature')
        origin = self.home / 'operator.json'
        origin.write_text(json.dumps(unsigned))
        release = self.source / 'release.json'
        with patch.object(self, 'command', ['region-presets', 'sign', str(origin), '--public-key', self.key]), \
                patch('sys.stdin', io.TextIOWrapper(io.BytesIO(self.signer.private_bytes_raw().hex().encode()))):
            self.cli('--key-stdin', '--output', str(release))
        plan = self.cli('--preview')
        self.assertEqual(plan['changes']['DE']['subscription_rules'], dict(
            before=dict(count=3, block=[1]), after=rules(['https']), denied_protocols=['http', 'socks5', 'socks5h'],
            would_relax=False))
        release.write_bytes(release.read_bytes().replace(b'"https"', b'"http"'))
        with self.assertRaisesRegex(region_presets.PresetError, 'invalid_signature'):
            region_presets.verify(release, self.key)
        self.signed(8, rules(ALL))
        self.cli('--confirm', '--sha256', plan['release_sha256'], error='release_digest_mismatch')

    def test_local_and_https_must_review_every_selected_exit_before_following(self):
        http = self.grant(scheme='http')
        mixed, url = self.local(http + self.entries[:1])
        self.post('invite', expected=400, **dict(self.options, selection=http), confirm_share=True)
        self.post(expected=400, **dict(self.review, ids=[mixed]))  # No local opt-in for a legacy package.
        original = self.remote.get(url)
        self.assertEqual(len(original.json()['proxies']), 2)
        request = dict(self.install(8, ['https']), ids=[self.sing, mixed])
        with patch.object(self.preview.subscriptions._pool, 'resolve', side_effect=AssertionError):
            plan = self.post(**request)
        self.assertFalse(plan['can_follow'])
        self.assertNotIn('preview_sha256', plan)
        self.assertEqual([r['exit_protocols'] for r in plan['devices']], [['https'], ['http', 'https']])
        self.assertEqual(plan['devices'][1]['reason'], 'protocols')
        self.post(expected=400, **fixture.confirm(request, dict(preview_sha256='0' * 64)))
        self.assertEqual(self.remote.get(self.url).json()['route']['rules'][1]['action'], 'route')
        self.assertEqual(self.remote.get(url).content, original.content)
        request = dict(self.install(9, ALL, allowed_ports=[443]), ids=[mixed])
        self.assertEqual(self.post(**request)['devices'][0]['reason'], 'port_https')
        request = dict(self.install(10, ALL), ids=[mixed])
        approval = fixture.confirm(request, self.post(**request))
        self.post(expected=400, **dict(approval, confirm=False))
        self.post(expected=400, **dict(approval, ids=[self.mihomo]))
        self.post(**approval)
        reply = self.remote.get(url, headers={'If-None-Match': original.headers['etag']})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(original.json()['proxies'], reply.json()['proxies'])
        self.assertIn('DOMAIN,one.invalid,REJECT', reply.json()['rules'])
        self.assertIn('DOMAIN,one.invalid,Personal', self.remote.get(self.clash).json()['rules'])

    def test_interruption_after_renewal_never_offers_a_copy_missing_the_signed_rules(self):
        key, url = self.local(self.entries[:1])
        request = dict(self.install(8, ['https']), ids=[key])
        self.post(**fixture.confirm(request, self.post(**request)))
        self.post('renew', id=key, minutes=10, confirm=True)
        self.assertIn('DOMAIN,one.invalid,REJECT', self.remote.get(url).json()['rules'])
        vpn_wake.interrupt(self.server.app, 'sleep')
        self.assertEqual(self.post('status')['restore']['pending_count'], 0)
        vpn_wake.interrupt(self.server.app, 'wake')
        self.assertEqual(self.post('restore-status')['entries'], [])

    def test_local_source_schemes_survive_both_profile_encodings_and_mixed_links_pause_as_a_unit(self):
        selection = self.grant(scheme='socks5') + self.grant(scheme='socks5h')
        devices = [self.local(selection, kind, include_credentials=kind == 'sing-box',
                              confirm_credentials=kind == 'sing-box') for kind in ('clash', 'sing-box')]
        self.ids = [key for key, _ in devices]
        self.review = self.install(8, ALL)
        self.follow()
        original = [self.remote.get(url) for _, url in devices]
        for reply, key in zip(original, ('proxies', 'outbounds')):
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(len(reply.json()[key]), 2 if key == 'proxies' else 3)
            self.assertEqual('secret-password' in reply.text, key == 'outbounds')
            for marker in ('allowed_protocols', 'subscription_rules', 'region', 'pwg_', 'grt_', self.key):
                self.assertNotIn(marker, reply.text)
        compare = group.compare(self.install(9, ['socks5', 'socks5h']))
        subset = self.post(**dict(compare, ids=self.ids[:1]))
        self.assertEqual(subset['devices'][0]['reason'], 'group')
        plan = self.post(**compare)
        self.assertEqual([r['accepted_protocols'] for r in plan['devices']], [ALL] * 2)
        self.assertEqual([r['allowed_protocols'] for r in plan['devices']], [['socks5', 'socks5h']] * 2)
        self.assertEqual(self.post(**group.advance(compare, plan))['advanced'], self.ids)
        tags = []
        for (_, url), previous in zip(devices, original):
            get = self.remote.get(url, headers={'If-None-Match': previous.headers['etag']})
            self.assertEqual((get.status_code, get.content), (200, previous.content))
            tags.append(get.headers['etag'])
            self.assertNotEqual(tags[-1], previous.headers['etag'])
            self.assertEqual(self.remote.get(url, headers={'If-None-Match': tags[-1]}).status_code, 304)
        request = package.upload(self.signed(10, rules(['socks5'])))
        preview = self.send(request)
        self.assertEqual([r['reason'] for r in preview['subscription_impact']], ['protocols'] * 2)
        self.send(package.approve(request, preview))
        self.missing(devices[0][1], tags[0])
        self.missing(devices[0][1], '*')
        # Even the second device must not accept a later widening after a blocked GET.
        compare = group.compare(self.install(11, ['socks5', 'socks5h']))
        paused = self.post(**compare)
        self.assertFalse(paused['can_advance'])
        self.assertEqual([r['reason'] for r in paused['devices']], ['relaxed'] * 2)
        self.assertEqual([r['accepted_protocols'] for r in paused['devices']], [['socks5']] * 2)
        for (_, url), tag in zip(devices, tags):
            self.missing(url, tag)

    def test_protocol_only_upgrade_and_omission_preserve_group_floor_ports_and_confirmation(self):
        self.follow()
        prior = self.remote.get(self.clash)
        upload = package.upload(self.signed(8, rules(['http', 'https'])))
        preview = self.send(upload)
        for row in preview['subscription_impact']:
            self.assertEqual((row['status'], row['added'], row['allowed_protocols']),
                             ('restrict', [], ['http', 'https']))
        self.send(package.approve(upload, preview))
        req = group.compare(fixture.review(self.ids, region_presets.desktop_selection(self.home, 'DE', self.key)))
        plan = self.post(**req)
        updated = self.remote.get(self.clash, headers={'If-None-Match': '*'})
        self.assertEqual((updated.status_code, updated.content), (200, prior.content))
        self.assertNotEqual(prior.headers['etag'], updated.headers['etag'])
        self.post(expected=400, **group.advance(req, plan))
        self.install(9, ['https'], allowed_ports=[443])
        first = self.remote.get(self.clash)
        self.assertIn('DST-PORT,443', first.text)
        for rev, newer in [(10, rules(['http', 'https'], allowed_ports=[443])),
                           (11, dict(count=3, block=[1], allowed_ports=[443])),
                           (12, rules(['https']))]:
            self.preview.subscriptions.status()
            self.signed(rev, newer)
            plan = self.cli('--preview')['changes']['DE']['subscription_rules']
            if rev != 12:
                self.assertTrue(plan['would_relax'])
            self.cli('--confirm')
            self.missing(self.url, '*')
            self.missing(self.clash, first.headers['etag'])
        self.install(13, ['https'], allowed_ports=[443])
        self.assertEqual(self.remote.get(self.url).json()['route']['rules'][2]['port'], [443])
        self.install(14, [], allowed_ports=[443])
        self.missing(self.url, '*')
        self.missing(self.clash, first.headers['etag'])

    def test_existing_tag_and_retry_cannot_reuse_old_tls_transport_or_skip_wire_verification(self):
        self.review = self.install(8, ['https'])
        self.follow()
        for url, kind in ((self.clash, 'clash'), (self.url, 'sing-box')):
            reply = self.remote.get(url)
            renderer = vpn_subscription._RENDER[kind]

            def tampered(*args, **kwargs):
                doc = json.loads(renderer(*args, **kwargs).to_bytes())
                if kind == 'clash':
                    proxy = doc['proxies'][0]
                    proxy['tls'] = False
                    del proxy['skip-cert-verify']
                else:
                    del doc['outbounds'][1]['tls']
                return vpn_core._encode(doc)

            with patch.dict(vpn_subscription._RENDER, {kind: tampered}):
                self.missing(url, reply.headers['etag'])
        nonce = 'b' * 32
        first = self.remote.get(self.clash, headers={'X-PWB-Refresh': 'start ' + nonce})
        self.assertEqual(first.status_code, 200)
        owner = self.preview.subscriptions
        ready, resume = threading.Event(), threading.Event()

        def during_handoff(_):
            ready.set()
            if not resume.wait(8):
                raise TimeoutError

        with patch.object(owner, '_device_traffic', during_handoff), ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.remote.get, self.clash, headers={'If-None-Match': first.headers['etag']})
            try:
                self.assertTrue(ready.wait(5))
                self.install(9, [])
            finally:
                resume.set()
            reply = pending.result(timeout=5)
        self.assertEqual((reply.status_code, reply.content), (503, b''))
        self.assertNotIn('etag', reply.headers)
        retry = self.remote.get(self.clash, headers={'X-PWB-Refresh': 'retry ' + nonce})
        self.assertEqual((retry.status_code, retry.content), (404, b''))
        self.missing(self.url, '*')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_review_cancel_enable_compare_and_pause(self):
        from playwright.sync_api import expect, sync_playwright
        http = self.grant(scheme='http')
        local, url = self.local(http + self.entries[:1])
        extra, other = self.local(http, kind='sing-box')
        self.install(8, ALL)
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        errors, prompts = [], []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.goto(base)
        page.locator('[data-tab="scan"]').first.click()
        area = page.locator('#region-options')
        area.locator('summary').first.click()
        area.locator('#region-options-country').fill('DE')
        area.get_by_role('button', name='Preview preset').click()
        panel = area.locator('#region-options-subscriptions')
        choose = panel.get_by_role('button', name='Choose subscriptions')
        choose.click()
        panel.get_by_role('checkbox', name=local[-8:]).check()
        panel.get_by_role('button', name='Review selected subscriptions').click()
        expect(panel).to_contain_text('Selected exit protocols · HTTP, HTTPS')
        follow = panel.get_by_role('button', name='Enable signed updates')
        page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        follow.click()
        self.assertIn('Allowed exit protocols · HTTP, HTTPS, SOCKS5, SOCKS5H', prompts[-1])
        self.assertIn('issue a new local link', prompts[-1])
        self.assertIn('DOMAIN,one.invalid,Personal', self.remote.get(url).text)
        page.once('dialog', lambda d: d.accept())
        follow.click()
        expect(panel).to_contain_text('Updates enabled.')
        tag = self.remote.get(url).headers['etag']
        for revision, protocols in [(9, ['http', 'https']), (10, ['https'])]:
            upload = self.signed(revision, rules(protocols))
            area.locator('#region-options-file').set_input_files(upload)
            area.get_by_role('button', name='Review signed file').click()
            expect(area).to_contain_text('0 paused' if revision == 9 else '1 paused')
            description = 'Allowed exit protocols · ' + ', '.join(protocols).upper()
            expect(area).to_contain_text(description)
            page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
            area.get_by_role('button', name='Install package').click()
            self.assertIn(description, prompts[-1])
            choose.click()
            panel.get_by_role('checkbox', name=local[-8:]).check()
            panel.get_by_role('button', name='Compare approved subscriptions').click()
            expect(panel).to_contain_text('Current · Allowed exit protocols · HTTP, HTTPS')
            expect(panel).to_contain_text(description)
            expect(panel).not_to_contain_text('No additional blocks')
            apply = panel.get_by_role('button', name=f'Apply DE revision {revision}')
            if revision == 9:
                page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
                apply.click()
                self.assertIn(description, prompts[-1])
                expect(panel).to_contain_text('Revision 9 applied.')
            else:
                expect(panel).to_contain_text('A selected exit uses a blocked protocol.')
                expect(apply).to_have_count(0)
        self.missing(url, tag)
        panel.get_by_role('checkbox', name=extra[-8:]).check()
        panel.get_by_role('button', name='Review selected subscriptions').click()
        expect(panel.get_by_text('Selected exit protocols · HTTP', exact=True)).to_be_visible()
        expect(follow).to_have_count(0)
        self.assertEqual(self.remote.get(other).json()['route']['rules'][1]['action'], 'route')
        self.assertFalse(errors)
