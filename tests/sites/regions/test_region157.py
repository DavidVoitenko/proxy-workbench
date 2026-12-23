"""Authenticated signed-file review with scoped synthetic subscriptions on loopback."""
import base64
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn.sharing import grants as vpn_grants
from tests.sites.regions import test_region155 as fixture
from tests.network.dns import test_region_dns185 as dns_fixture

URL = '/api/region-options'


def upload(path, country='DE', key=''):
    return dict(action='preview', country=country, public_key=key,
                package=base64.b64encode(path.read_bytes()).decode('ascii'))


def approve(request, plan):
    return dict(request, action='install', confirm=True, revision=plan['revision'], digest=plan['digest'],
                preview_sha256=plan['preview_sha256'])


class RulesImpact(unittest.TestCase):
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
    setUp = fixture.RegionalRules.setUp

    def send(self, request, status=200):
        result = self.owner.post(URL, json=request)
        self.assertEqual(result.status_code, status, result.json().get('code'))
        for marker in (self.key, self.clash, self.url, 'fixture-', 'grt_', 'pwg_', 'acc_', 'one.invalid'):
            self.assertNotIn(marker, result.text)
        return result.json()

    def test_preview_reads_only_group_approvals_and_does_not_change_floors_or_grants(self):
        self.activate()
        request = upload(self.signed(8, dict(count=3, block=[1, 3])))
        self.assertEqual(self.owner.post(URL, json=request, headers={'X-Workbench-Token': ''}).status_code, 403)
        empty = self.send(request)
        self.assertEqual(empty['subscription_impact'], [])
        self.follow()
        self.assertEqual(self.send(approve(request, empty), 400)['code'], 'plan_changed')
        owner = self.preview.subscriptions
        before = owner._store._path.read_bytes(), owner._region_floor
        with patch.object(owner._pool, 'resolve', side_effect=AssertionError), patch.object(
                owner._store, '_active_grant', side_effect=AssertionError):
            plan = self.send(request)
            self.assertEqual(self.send(request), plan)
        self.assertEqual(before, (owner._store._path.read_bytes(), owner._region_floor))
        self.assertEqual(plan['subscription_impact'], [
            dict(id_suffix=k[-8:], format=kind, country='DE', revision=7, mode='rules', status='restrict', added=[3])
            for k, kind in zip(self.ids, ['clash', 'sing-box'])])
        self.assertIn('DOMAIN,three.invalid,Personal', self.remote.get(self.clash).json()['rules'])
        self.assertEqual(self.send(approve(request, plan))['status'], 'installed')
        self.assertIn('DOMAIN,three.invalid,REJECT', self.remote.get(self.clash).json()['rules'])

    def test_shared_floor_advances_before_install_even_for_a_device_that_skips_a_release(self):
        self.follow()
        self.publish(8, [1, 2])
        request = upload(self.signed(9, dict(count=3, block=[1])))
        old = self.send(request)
        self.assertEqual([r['status'] for r in old['subscription_impact']], ['unchanged'] * 2)
        self.assertIn('DOMAIN,two.invalid,REJECT', self.remote.get(self.clash).json()['rules'])
        self.assertEqual(self.send(approve(request, old), 400)['code'], 'plan_changed')
        fresh = self.send(request)
        self.assertEqual([(r['revision'], r['status'], r['reason']) for r in fresh['subscription_impact']],
                         [(8, 'paused', 'relaxed'), (7, 'paused', 'relaxed')])
        self.send(approve(request, fresh))
        for url in (self.url, self.clash):
            self.assertEqual(self.remote.get(url, headers={'If-None-Match': '*'}).status_code, 503)

    def test_country_loss_in_a_different_country_review_and_unsupported_rules(self):
        self.follow()
        for rules in [None, dict(count=2, block=[1])]:
            rows = self.send(upload(self.signed(8, rules)))['subscription_impact']
            self.assertEqual([r['reason'] for r in rows], ['incompatible'] * 2)
        request = upload(self.release(8, code='FR'), country='FR')
        plan = self.send(request)
        self.assertEqual([(r['country'], r['reason']) for r in plan['subscription_impact']], [('DE', 'country')] * 2)
        self.send(approve(request, plan))
        self.assertEqual(self.remote.get(self.clash).status_code, 503)

    def test_revoke_during_staging_and_change_of_trust_source_require_new_review(self):
        self.follow()
        request = upload(self.signed(8, dict(count=3, block=[1, 3])), key=self.key)
        consent = approve(request, self.send(request))
        self.trust.rename(self.home / 'unprovisioned')
        self.assertEqual(self.send(consent, 400)['code'], 'plan_changed')
        self.assertEqual([r['reason'] for r in self.send(request)['subscription_impact']], ['publisher'] * 2)
        self.trust.write_text(self.key)
        store = vpn_grants.GrantStore(self.home)
        with patch.object(region_presets, '_durable_file', side_effect=lambda fd: store.revoke(self.sing)):
            self.assertEqual(self.send(consent, 400)['code'], 'plan_changed')
        self.assertEqual(region_presets.show(self.home, 'DE', self.key)['revision'], 7)
        self.assertEqual([r['id_suffix'] for r in self.send(request)['subscription_impact']], [self.mihomo[-8:]])

    def test_expiry_and_hidden_revision_floor(self):
        self.follow()
        request = upload(self.signed(9, dict(count=3, block=[1, 2])))
        consent = approve(request, self.send(request))
        owner = self.preview.subscriptions
        with patch.object(owner._store, '_clock', return_value=self.now + 3600):
            self.assertEqual(self.send(consent, 400)['code'], 'plan_changed')
            self.assertEqual(self.send(request)['subscription_impact'], [])
        self.publish(10, [1, 2])
        self.assertEqual(self.remote.get(self.clash).status_code, 200)
        with owner._lock:
            region_presets._latest(self.home / 'region-presets').rename(self.home / 'hidden')
        self.assertEqual(self.send(request, 400)['code'], 'revision_not_newer')
        self.assertEqual(region_presets.show(self.home, 'DE', self.key)['revision'], 7)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_review_cancel_and_stale_group(self):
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
        page.set_default_timeout(8000)
        errors = []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.goto(base)
        page.locator('[data-tab="scan"]').first.click()
        area = page.locator('#region-options')
        area.locator('summary').first.click()
        area.locator('#region-options-country').fill('DE')
        area.locator('#region-options-file').set_input_files(self.signed(8, dict(count=3, block=[2])))
        review = area.get_by_role('button', name='Review signed file')
        review.click()
        expect(area).to_contain_text('2 subscriptions · 2 paused')
        expect(area).to_contain_text('The package removes an accepted block.')
        expect(area).to_contain_text(self.sing[-8:])
        install = area.get_by_role('button', name='Install package')
        dialogs = []
        page.once('dialog', lambda d: (dialogs.append(d.message), d.dismiss()))
        install.click()
        self.assertIn('2 subscriptions · 2 paused', dialogs[0])
        self.post('revoke', id=self.sing, confirm=True)
        page.once('dialog', lambda d: d.accept())
        install.click()
        expect(install).to_be_hidden()
        expect(area.get_by_role('status')).to_contain_text('The package or subscriptions changed.')
        self.assertEqual(region_presets.show(self.home, 'DE', self.key)['revision'], 7)
        review.click()
        expect(area).to_contain_text(self.mihomo[-8:])
        expect(area).not_to_contain_text(self.sing[-8:])
        page.once('dialog', lambda d: d.accept())
        install.click()
        expect(area.get_by_role('status')).to_contain_text('Package installed')
        self.assertEqual(self.remote.get(self.clash).status_code, 503)
        self.assertFalse(errors)


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class DNSImpact(unittest.TestCase):
    free_port = staticmethod(fixture.RegionalDNS.free_port)
    answers = staticmethod(fixture.RegionalDNS.answers)
    setUp = fixture.RegionalDNS.setUp
    post = fixture.RegionalDNS.post
    prepare = fixture.RegionalDNS.prepare
    approved = fixture.RegionalDNS.approved
    owner = fixture.RegionalDNS.owner
    apply = fixture.RegionalDNS.apply
    select_dns = fixture.RegionalDNS.select_dns
    request = fixture.RegionalDNS.request
    serve = fixture.RegionalDNS.serve
    batch = fixture.RegionalDNS.batch

    def test_new_dns_requires_measurement_even_with_same_transport_and_cannot_switch_profile(self):
        batch = self.batch()
        self.owner(batch)
        request = dict(fixture.review([self.mihomo, self.key_id], region_presets.desktop_selection(
            self.data, 'DE', self.key), self.issue['delivery_revision']), public_key=self.key)
        self.owner(fixture.confirm(request, self.owner(request)))
        for transport, name in [('dot', 'office'), ('doh', 'branch'), ('doh', 'office')]:
            with patch.object(self, 'data', self.sender / (transport + name)):
                self.data.mkdir(mode=0o700)
                dns_fixture.RegionalDesktopPair.install(self, 8, transport, name)
                incoming = upload(self.data / 'package.json', key=self.key)
            response = self.web.client.post(URL, json=incoming)
            self.assertEqual(response.status_code, 200)
            plan = response.json()
            rows = plan['subscription_impact']
            self.assertEqual([r['id_suffix'] for r in rows], [self.mihomo[-8:], self.key_id[-8:]])
            for marker in (self.key, self.server.address, 'acc_', 'grt_', 'local-test-secret', self.url):
                self.assertNotIn(marker, json.dumps(plan))
            if name == 'office':
                self.assertEqual([(r['status'], r['transport']) for r in rows], [('measure', transport)] * 2)
            else:
                self.assertEqual([(r['status'], r['reason']) for r in rows], [('paused', 'profile')] * 2)
        self.assertEqual(self.web.client.post(URL, json=approve(incoming, plan)).status_code, 200)
        for url in (self.clash, self.url):
            self.assertEqual(self.client.get(url).status_code, 503)
        self.assertEqual(len(self.server.received), 2)
