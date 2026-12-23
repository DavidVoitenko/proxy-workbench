"""Signed destination port restrictions. Real CLI, owner API and loopback HTTPS downloads."""
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.sharing import server as vpn_subscription
from tests.sites.regions import test_region155 as fixture, test_region_update147 as packages
from tests.vpn.sharing import test_region163 as group


class SignedPorts(unittest.TestCase):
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
    cli = packages.RegionUpdateTests.cli

    def setUp(self):
        fixture.RegionalRules.setUp(self)
        self.command = ['region-presets', 'update', '--source', str(self.source), '--data', str(self.home),
                        '--public-key', self.key, '--country', 'DE']

    def install(self, revision, ports, block=(1,)):
        self.preview.subscriptions.status()
        self.signed(revision, dict(count=3, block=list(block), allowed_ports=ports))
        plan = self.cli('--preview')
        self.assertEqual(self.cli('--confirm', '--sha256', plan['release_sha256'])['revision'], revision)
        return fixture.review(self.ids, region_presets.desktop_selection(self.home, 'DE', self.key))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and
                         os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'), 'requires two local client pins')
    def test_native_clients_read_full_profiles_with_the_new_restrictions(self):
        private = self.home / 'clients'
        vpn_distribution.install(private, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, version = vpn_distribution.resolve_pinned(private)
        key = 'PROXY_WORKBENCH_TEST_SING_BOX'
        targets = [(self.clash, 'clash', version.lstrip('v'), device_bundle_check.Pin(str(binary), digest)),
                   (self.url, 'sing-box', os.environ[key + '_VERSION'],
                    device_bundle_check.Pin(os.environ[key], os.environ[key + '_SHA256']))]
        self.follow()
        for revision, ports in [(8, [443, 8443]), (9, [])]:
            self.install(revision, ports)
            for url, kind, current, pin in targets:
                with self.subTest(kind=kind, ports=ports):
                    response = self.remote.get(url)
                    self.assertEqual(response.status_code, 200)
                    result = device_bundle_check.check(kind, current, pin, response.content)
                    self.assertEqual(result['status'], 'passed')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_port_only_change_and_stop_all_destinations(self):
        from playwright.sync_api import expect, sync_playwright
        self.follow()
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        errors, prompts = [], []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.goto(base)
        page.locator('[data-tab="scan"]').first.click()
        area = page.locator('#region-options')
        area.locator('summary').first.click()
        area.locator('#region-options-country').fill('DE')
        panel = area.locator('#region-options-subscriptions')
        for revision, ports, text in [(8, [443, 8443], 'Allowed TCP destination ports · 443, 8443'),
                                       (9, [], 'All TCP destination ports are blocked.')]:
            upload = self.signed(revision, dict(count=3, block=[1], allowed_ports=ports))
            area.locator('#region-options-file').set_input_files(upload)
            area.get_by_role('button', name='Review signed file').click()
            expect(area).to_contain_text('2 subscriptions · 0 paused')
            expect(area).to_contain_text(text)
            page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
            area.get_by_role('button', name='Install package').click()
            self.assertIn(text, prompts[-1])
            panel.get_by_role('button', name='Choose subscriptions').click()
            for item in self.ids:
                panel.get_by_role('checkbox', name=item[-8:]).check()
            panel.get_by_role('button', name='Compare approved subscriptions').click()
            expect(panel).to_contain_text(text)
            expect(panel).not_to_contain_text('No additional blocks')
            if revision == 9:
                expect(panel).to_contain_text('Current · Allowed TCP destination ports · 443, 8443')
            apply = panel.get_by_role('button', name=f'Apply DE revision {revision}')
            page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
            apply.click()
            self.assertIn(text, prompts[-1])
            page.once('dialog', lambda d: d.accept())
            apply.click()
            expect(panel).to_contain_text(f'Revision {revision} applied.')
        self.assertFalse(errors)
        self.assertTrue(all(rule.endswith(',REJECT') for rule in self.remote.get(self.clash).json()['rules']))

    def test_sign_preview_and_confirm_exact_file(self):
        settings = self.home / 'settings.json'
        rules = dict(count=3, block=[1, 3], allowed_ports=[1, 443, 444, 65535])
        unsigned = json.loads(self.signed(8, rules).rename(self.home / 'fixture.json').read_bytes())
        unsigned.pop('signature')
        settings.write_text(json.dumps(unsigned))
        signed = self.source / 'operator.json'
        with patch.object(self, 'command', ['region-presets', 'sign', str(settings), '--public-key', self.key]), \
                patch('sys.stdin', io.TextIOWrapper(io.BytesIO(self.signer.private_bytes_raw().hex().encode()))):
            self.cli('--key-stdin', '--output', str(signed))
        plan = self.cli('--preview')
        self.assertEqual(plan['changes']['DE']['subscription_rules'], dict(
            before=dict(count=3, block=[1]), after=rules, denied_tcp_ranges=[[2, 442], [445, 65534]],
            would_relax=False))
        self.assertEqual(region_presets.show(self.home, 'DE', self.key)['revision'], 7)
        signed.write_bytes(signed.read_bytes().replace(b'[1,443,444,65535]', b'[1,442,444,65535]'))
        with self.assertRaisesRegex(region_presets.PresetError, 'invalid_signature'):
            region_presets.verify(signed, self.key)
        self.signed(8, dict(rules, allowed_ports=[443]))
        self.cli('--confirm', '--sha256', plan['release_sha256'], error='release_digest_mismatch')
        self.assertEqual(region_presets.show(self.home, 'DE', self.key)['revision'], 7)

    def test_strict_port_list_even_with_valid_signature(self):
        for bad in (None, {}, '443', [True], [False], [0], [65536], [443.0], ['443'], [-1],
                    [443, 443], [443, 80], list(range(1, 34))):
            with self.subTest(bad=bad), self.assertRaisesRegex(region_presets.PresetError, 'invalid_subscription_rules'):
                region_presets.verify(self.signed(8, dict(count=3, block=[1], allowed_ports=bad)), self.key)

    def test_review_approved_links_and_real_delivery_preserves_exits_credentials_and_denials(self):
        self.review = self.install(8, [80, 443])
        original = [self.remote.get(url) for url in (self.clash, self.url)]
        self.assertEqual(self.post(**self.review)['devices'][0]['rules']['allowed_ports'], [80, 443])
        self.assertEqual(self.remote.get(self.clash).content, original[0].content)
        self.follow()
        for url, previous, key in zip((self.clash, self.url), original, ('proxies', 'outbounds')):
            reply = self.remote.get(url, headers={'If-None-Match': previous.headers['etag']})
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()[key], previous.json()[key])
            if url == self.clash:
                self.assertEqual(reply.json()['rules'], [
                    'NETWORK,UDP,REJECT', 'DOMAIN,one.invalid,REJECT',
                    *(f'AND,((NETWORK,TCP),(DOMAIN,{host}.invalid),(DST-PORT,{port})),Personal'
                      for host in ('two', 'three') for port in (80, 443)), 'MATCH,REJECT'])
            else:
                self.assertEqual(reply.json()['route']['rules'], [
                    dict(network='udp', action='reject'), dict(domain=['one.invalid'], action='reject'),
                    *(dict(domain=[host + '.invalid'], network='tcp', port=[80, 443], action='route',
                           outbound='Personal') for host in ('two', 'three')), dict(action='reject')])
            self.assertEqual(self.remote.get(url, headers={'If-None-Match': reply.headers['etag']}).status_code, 304)
        self.post('revoke', id=self.sing, confirm=True)
        self.missing(self.url, '*', 404)

    def test_legacy_to_ports_group_floor_skipped_revision_wildcard_and_empty_allowlist(self):
        self.follow()
        old = self.remote.get(self.url).headers['etag']
        request = group.compare(self.install(8, [443]))
        subset = self.post(**dict(request, ids=[self.sing]))
        self.assertEqual(subset['devices'][0]['reason'], 'group')
        plan = self.post(**request)
        self.assertEqual([row['allowed_ports'] for row in plan['devices']], [[443]] * 2)
        reply = self.remote.get(self.clash, headers={'If-None-Match': '*'})
        self.assertEqual(reply.status_code, 200)
        self.assertIn('DST-PORT,443', reply.text)
        self.post(expected=400, **group.advance(request, plan))
        for rev, rules in [(9, dict(count=3, block=[1], allowed_ports=[80, 443])),
                           (10, dict(count=3, block=[1])),
                           (11, dict(count=3, block=[], allowed_ports=[443]))]:
            self.preview.subscriptions.status()
            self.signed(rev, rules)
            if rev == 9:
                self.assertTrue(self.cli('--preview')['changes']['DE']['subscription_rules']['would_relax'])
            self.cli('--confirm')
            self.missing(self.url, old)
            self.missing(self.clash, '*')
            current = fixture.review(self.ids, region_presets.desktop_selection(self.home, 'DE', self.key))
            self.assertEqual([row['reason'] for row in self.post(**group.compare(current))['devices']], ['relaxed'] * 2)
        request = group.compare(self.install(12, []))
        plan = self.post(**request)
        self.assertEqual([row['accepted_ports'] for row in plan['devices']], [[443]] * 2)
        self.assertEqual(self.post(**group.advance(request, plan))['advanced'], self.ids)
        self.assertTrue(all(rule.endswith(',REJECT') for rule in self.remote.get(self.clash).json()['rules']))
        self.assertTrue(all(rule['action'] == 'reject' for rule in self.remote.get(self.url).json()['route']['rules']))
        self.install(13, [443])
        self.missing(self.clash, '*')

    def test_renderer_cannot_drop_port_checks_even_with_a_matching_tag(self):
        self.follow()
        self.install(8, [443])
        for url, kind in ((self.clash, 'clash'), (self.url, 'sing-box')):
            tag = self.remote.get(url).headers['etag']
            renderer = vpn_subscription._RENDER[kind]

            def tampered(*args, **kwargs):
                doc = json.loads(renderer(*args, **kwargs).to_bytes())
                if kind == 'clash':
                    doc['rules'][2] = 'DOMAIN,two.invalid,Personal'
                else:
                    doc['route']['rules'][2]['port'] = [443.0]
                return vpn_core._encode(doc)

            with patch.dict(vpn_subscription._RENDER, {kind: tampered}):
                self.missing(url, tag)

    def test_subset_preserves_local_blocks_and_cannot_reopen_a_port(self):
        policy = dict(schema=1, rules=[dict(r) for r in self.policy['rules']])
        policy['rules'][2]['action'] = 'block'
        key, url = self.activate(destination_policy=policy)
        req = dict(self.install(8, [80, 443]), ids=[key])
        self.post(**fixture.confirm(req, self.post(**req)))
        first = self.remote.get(url)
        self.assertIn('DST-PORT,80', first.text)
        self.install(9, [443])
        response = self.remote.get(url, headers={'If-None-Match': first.headers['etag']})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['rules'], [
            'NETWORK,UDP,REJECT', 'DOMAIN,one.invalid,REJECT',
            'AND,((NETWORK,TCP),(DOMAIN,two.invalid),(DST-PORT,443)),Personal',
            'DOMAIN,three.invalid,REJECT', 'MATCH,REJECT'])
        self.assertEqual(response.json()['proxies'], first.json()['proxies'])
        self.install(10, [80, 443])
        self.missing(url, first.headers['etag'])
        self.assertIn('DOMAIN,one.invalid,Personal', self.remote.get(self.clash).json()['rules'])
