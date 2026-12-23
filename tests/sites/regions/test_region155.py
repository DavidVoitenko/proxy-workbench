"""One owner-reviewed subscription group, signed releases and real loopback clients."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.network.dns import lab_profile as dns_lab_profile, lab_windows as dns_lab_windows
from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import options as region_options, presets as region_presets
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.sharing import grants as vpn_grants, region as vpn_subscription_region
from tests.sites.regions import test_dns230 as dns, test_region_update147 as packages
from tests.vpn import test_subscription_client151 as https
from tests.vpn.test_vpn_preview import URL


def review(ids, release, delivery=None):
    return dict(action='subscription-region-review', ids=ids, country='DE', public_key='',
                revision=release['revision'], digest=release['digest'], delivery_revision=delivery)


def confirm(request, plan):
    return dict(request, action='subscription-region-follow', confirm=True, preview_sha256=plan['preview_sha256'])


class RegionalRules(unittest.TestCase):
    start = https.SubscriptionClient.start
    grant = https.SubscriptionClient.grant
    post = https.SubscriptionClient.post
    claim = https.SubscriptionClient.claim
    record = https.SubscriptionClient.record
    activate = https.SubscriptionClient.activate
    release = packages.RegionUpdateTests.release
    policy = dict(schema=1, rules=[dict(match=host + '.invalid', action='allow')
                                  for host in ('one', 'two', 'three')])

    def setUp(self):
        https.SubscriptionClient.setUp(self)
        if os.name == 'nt':
            from proxy_workbench.vpn.ssh import port_windows as ssh_port_windows
            from proxy_workbench.proxies.export.events_live_windows import current_user_sid
            from proxy_workbench.base.storage.private_windows import _Windows
            if dns_lab_windows.c.WinDLL('shell32.dll', winmode=0x800).IsUserAnAdmin():
                with self.assertRaisesRegex(ValueError, 'ordinary_user_required'):
                    ssh_port_windows._user(dns_lab_windows.c.WinDLL('advapi32.dll', winmode=0x800),
                                           dns_lab_windows.c.WinDLL('kernel32.dll', winmode=0x800))
                self.enterContext(patch.object(ssh_port_windows, '_user',
                                  lambda security, kernel: current_user_sid(kernel, security)))
            _Windows(self.home)._mkdir(self.home / 'region-presets')
        self.root = self.home
        self.source = self.home / 'releases'
        self.source.mkdir()
        self.now = int(self.now)
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.trust = self.home / region_options.PUBLIC_KEY
        self.trust.write_text(self.key)
        self.options.update(destination_policy=self.policy)
        self.mihomo, self.clash = self.activate()
        self.sing, self.url = self.activate(format='sing-box', include_credentials=True, confirm_credentials=True)
        self.ids = [self.mihomo, self.sing]
        self.review = review(self.ids, self.publish(7, [1]))

    def signed(self, revision, rules, **options):
        country = dict(warning=dict(en='Review', ru='Проверьте'),
                       options=dict(timeout=4, rate=8, workers=2, max_bytes=1024, request_profile='standard'))
        if rules is not None:
            country['subscription_rules'] = rules
        return self.release(revision, countries=dict(DE=country), **options)

    def publish(self, revision, blocks, **options):
        # A client can receive a bodiless reply before the listener finishes
        # journaling and releases the install lock. The updater is nonblocking.
        self.preview.subscriptions.status()
        self.signed(revision, None if blocks is None else dict(count=3, block=blocks), **options)
        result = region_presets.update(self.home, self.source, self.key, country='DE', confirmed=True)
        self.assertEqual((result['status'], result['revision']), ('installed', revision))
        return region_presets.desktop_selection(self.home, 'DE', self.key)

    def follow(self):
        plan = self.post(**self.review)
        self.assertEqual([x['id'] for x in plan['devices']], self.ids)
        for marker in ('one.invalid', 'fixture-', 'pwg_', self.key, 'acc_'):
            self.assertNotIn(marker, json.dumps(plan))
        payload = confirm(self.review, plan)
        self.assertEqual(self.post(**payload)['ids'], self.ids)
        return payload

    def missing(self, url, tag, status=503):
        reply = self.remote.get(url, headers={'If-None-Match': tag})
        self.assertEqual((reply.status_code, reply.content), (status, b''))
        for field in ('etag', 'subscription-userinfo', 'profile-update-interval', 'announce'):
            self.assertNotIn(field, reply.headers)

    def read(self, url, tag, rejected):
        result = self.remote.get(url, headers={'If-None-Match': tag})
        self.assertEqual(result.status_code, 200)
        current = result.headers['etag']
        self.assertNotEqual(current, tag)
        profile = result.json()
        self.assertNotIn('dns', profile)
        if url == self.clash:
            self.assertEqual(profile['rules'], ['NETWORK,UDP,REJECT', *[
                'DOMAIN,' + rule['match'] + (',REJECT' if i in rejected else ',Personal')
                for i, rule in enumerate(self.policy['rules'], 1)], 'MATCH,REJECT'])
            self.assertNotIn('fixture-password-', result.text)
        else:
            rules = profile['route']['rules']
            self.assertEqual(rules[0], dict(network='udp', action='reject'))
            self.assertEqual(rules[-1], dict(action='reject'))
            self.assertEqual([r['action'] for r in rules[1:-1]],
                             ['reject' if i in rejected else 'route' for i in range(1, 4)])
            self.assertIn('fixture-password-', result.text)
        for marker in ('region', 'subscription_rules', 'publisher', 'pwg_', self.key, 'grt_'):
            self.assertNotIn(marker, result.text)
        same = self.remote.get(url, headers={'If-None-Match': 'W/' + current})
        self.assertEqual((same.status_code, same.content, same.headers['etag']), (304, b'', current))
        return result

    def test_signed_narrowing_and_revocation_on_two_activated_links(self):
        _, other = self.activate()
        ordinary = self.remote.get(other)
        original = [self.remote.get(url) for url in (self.clash, self.url)]
        self.follow()
        for rev, blocked in ((7, [1]), (8, [1, 3]), (9, [1, 3])):
            if rev != 7:
                self.publish(rev, blocked)
            original = [self.read(url, response.headers['etag'], blocked)
                        for url, response in zip((self.clash, self.url), original)]
            devices = self.post('status')['devices']['served']
            self.assertEqual([x['grant']['region_revision'] for x in devices if x['grant']['id'] in self.ids],
                             [rev, rev])
            self.assertEqual(self.remote.get(other).content, ordinary.content)
        self.assertEqual(self.remote.get(self.clash, headers={'X-PWB-Mihomo-Profile': '1'}).status_code, 404)
        self.post('revoke', id=self.mihomo, confirm=True)
        self.missing(self.clash, original[0].headers['etag'], 404)
        self.assertEqual(self.remote.get(self.url).content, original[1].content)

    def test_review_is_mandatory_exact_and_atomic(self):
        with patch.object(self.preview.subscriptions._pool, 'resolve', side_effect=AssertionError):
            payload = confirm(self.review, self.post(**self.review))
        self.assertEqual(self.owner.post(URL, json=payload, headers={'X-Workbench-Token': ''}).status_code, 403)
        for change in (dict(ids=[]), dict(ids=[self.sing] * 2), dict(ids=self.ids[::-1]), dict(digest='0' * 64),
                       dict(ids=[self.sing]), dict(revision=True), dict(country='FR'), dict(confirm=1),
                       dict(preview_sha256='0' * 64), dict(public_key='0' * 64), dict(profile='injected')):
            self.post(expected=400, **dict(payload, **change))
        self.post(expected=409, **dict(payload, delivery_revision='stale'))
        self.post('revoke', id=self.sing, confirm=True)
        self.post(expected=400, **payload)
        self.assertIn('DOMAIN,one.invalid,Personal', self.remote.get(self.clash).json()['rules'])
        self.publish(8, [1, 2])
        self.post(expected=400, **dict(payload, ids=[self.mihomo]))

    def test_unclaimed_unrestricted_unsupported_and_stale_startups(self):
        pending = self.post('invite', **self.options, confirm_share=True)
        ordinary, _ = self.activate(destination_policy=dict(schema=1, rules=[]))
        incompatible, _ = self.activate(destination_policy=dict(schema=1, rules=self.policy['rules'][::-1]))
        for key in (pending['grant']['id'], ordinary, incompatible):
            self.post(expected=400, **dict(self.review, ids=[self.mihomo, key]))
        self.assertEqual(self.remote.get(self.clash, headers={'X-PWB-Mihomo-Profile': '1'}).status_code, 200)
        self.post(expected=400, **self.review)

    def test_https_rules_do_not_require_dns_lab_files_on_windows(self):
        with patch.object(dns_lab_profile, '_WINDOWS', True), patch.object(
                dns_lab_windows, 'storage', side_effect=lambda *a, **k: nullcontext()) as storage:
            self.follow()
            self.assertEqual(self.remote.get(self.clash).status_code, 200)
            self.assertTrue(storage.called)
            for call in storage.call_args_list:
                self.assertIs(call.kwargs['desktop'], False)

    def test_distinct_login_tags_survive_redaction_on_the_same_endpoint(self):
        text = '\n'.join(f'https://fixture-login-{i}:fixture-password-{i}@shared.invalid:8080' for i in (4, 5))
        ticket = self.desk.handle('preview', {'text': text})['ticket']
        saved = self.desk.handle('import', {'ticket': ticket, 'storage': 'session'})['items']
        selection = [{k: row[k] for k in ('id', 'revision', 'storage')}
                     for row in saved if row['proxy'] == 'https://shared.invalid:8080']
        self.assertEqual(len(selection), 2)
        for row in selection:
            self.entries.append(row)
            self.record(-1, 'DE')
        key, url = self.activate(selection=selection)
        original = self.remote.get(url).json()['proxies']
        self.assertEqual(len({entry['name'] for entry in original}), 2)
        req = dict(self.review, ids=[key])
        self.post(**confirm(req, self.post(**req)))
        result = self.remote.get(url)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['proxies'], original)
        self.assertNotIn('fixture-', result.text)
        self.assertIn('DOMAIN,one.invalid,REJECT', result.json()['rules'])

    def test_external_revoke_during_final_signature_check(self):
        self.follow()
        tag = self.remote.get(self.clash).headers['etag']
        store = vpn_grants.GrantStore(self.home)
        read = vpn_subscription_region._read
        seen = []

        def intervene(*args):
            result = read(*args)
            seen.append(result[0])
            if len(seen) == 2:
                store.revoke(self.mihomo)
            return result

        with patch.object(vpn_subscription_region, '_read', intervene):
            self.missing(self.clash, tag, 404)
        self.assertEqual(seen, [7, 7])

    def test_retry_cannot_cross_revision_even_with_unchanged_rules(self):
        self.follow()
        nonce = 'a' * 32
        first = self.remote.get(self.clash, headers={'X-PWB-Refresh': 'start ' + nonce})
        self.assertEqual(first.status_code, 200)
        self.publish(8, [1])
        rejected = self.remote.get(self.clash, headers={'X-PWB-Refresh': 'retry ' + nonce})
        self.assertEqual((rejected.status_code, rejected.content), (404, b''))
        self.assertEqual(self.read(self.clash, first.headers['etag'], [1]).content, first.content)

    def test_reject_unknown_fields_and_invalid_rule_positions(self):
        for rules in ({}, dict(count=0, block=[]), dict(count=True, block=[]), dict(count=257, block=[]),
                      dict(count=3, block=[3, 1]), dict(count=3, block=[1, 1]), dict(count=2, block=[3]),
                      dict(count=3, block=[True]), dict(count=3, block=[1], server='127.0.0.1')):
            with self.assertRaisesRegex(region_presets.PresetError, 'invalid_subscription_rules'):
                region_presets.verify(self.signed(8, rules), self.key)

    def test_one_file_cannot_transfer_consent_to_a_different_country(self):
        codes = ('RU', 'IR', 'CN', 'TM', 'MM')
        countries = {code: dict(warning=dict(en='Review', ru='Проверьте'),
                                options=dict(timeout=4, rate=8, workers=2, max_bytes=1024, request_profile='standard'),
                                subscription_rules=dict(count=3, block=[1 if code == 'RU' else 2]))
                     for code in codes}
        self.release(8, countries=countries)
        region_presets.update(self.home, self.source, self.key, country=list(codes), confirmed=True)
        request = dict(review(self.ids, region_presets.desktop_selection(self.home, 'RU', self.key)), country='RU')
        approved = confirm(request, self.post(**request))
        for country in codes[1:]:
            self.post(expected=400, **dict(approved, country=country))
        self.post(**approved)
        result = self.remote.get(self.clash)
        self.assertIn('DOMAIN,one.invalid,REJECT', result.json()['rules'])
        self.assertIn('DOMAIN,two.invalid,Personal', result.json()['rules'])

    def test_no_downgrade_substitution_or_conditional_fallback(self):
        payload = self.follow()
        self.post(expected=400, **payload)
        tag = self.remote.get(self.clash).headers['etag']
        self.publish(8, [1, 2])
        tag = self.read(self.clash, tag, [1, 2]).headers['etag']
        folder = self.home / 'region-presets'
        latest = region_presets._latest(folder)
        original = latest.read_bytes()
        latest.rename(self.home / 'hidden')
        self.missing(self.url, '*')  # the other device never read v8
        alternate = self.signed(8, dict(count=3, block=[1, 2, 3])).read_bytes()
        fake = folder / region_presets._release_name(8, hashlib.sha256(alternate).hexdigest())
        fake.write_bytes(alternate)
        self.missing(self.clash, tag)
        fake.rename(self.home / 'alternate')
        other = self.signed(9, dict(count=3, block=[1, 2]), signer=Ed25519PrivateKey.generate()).read_bytes()
        wrong = folder / region_presets._release_name(9, hashlib.sha256(other).hexdigest())
        wrong.write_bytes(other)
        self.missing(self.clash, tag)
        wrong.rename(self.home / 'other')
        latest.write_bytes(original)
        self.trust.rename(self.home / 'untrusted')
        self.missing(self.clash, tag)
        self.trust.write_text(self.key)
        with patch.object(region_presets, '_clock', return_value=self.now + 600):
            self.missing(self.clash, tag)
        self.publish(9, [1])  # cannot restore previously blocked sites
        self.missing(self.url, '*')
        self.publish(10, None)
        self.missing(self.clash, tag)
        self.publish(11, [1, 2, 3])
        self.read(self.clash, tag, [1, 2, 3])

    def test_revoke_or_update_during_conditional_read(self):
        self.follow()
        owner = self.preview.subscriptions
        old = owner._device_traffic
        for revoke in (False, True):
            tag = self.remote.get(self.clash).headers['etag']
            ready, resume = threading.Event(), threading.Event()

            def pause(key):
                ready.set()
                resume.wait(5)
                return old(key)

            with patch.object(owner, '_device_traffic', pause), ThreadPoolExecutor(1) as pool:
                reply = pool.submit(self.remote.get, self.clash, headers={'If-None-Match': tag})
                try:
                    self.assertTrue(ready.wait(3))
                    if revoke:
                        self.post('revoke', id=self.mihomo, confirm=True)
                    else:
                        self.publish(8, [1, 2])
                finally:
                    resume.set()
                result = reply.result(timeout=5)
                self.assertEqual(result.status_code, 404 if revoke else 200)
                if revoke:
                    self.assertFalse(result.content)
                else:
                    self.assertIn('DOMAIN,two.invalid,REJECT', result.json()['rules'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and
                         os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'), 'requires two local client pins')
    def test_existing_cores_read_exact_https_profiles_twice_offline(self):
        directory = self.home / 'isolated'
        vpn_distribution.install(directory, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, version = vpn_distribution.resolve_pinned(directory)
        clash_pin = device_bundle_check.Pin(str(binary), digest)
        key = 'PROXY_WORKBENCH_TEST_SING_BOX'
        sing_pin = device_bundle_check.Pin(os.environ[key], os.environ[key + '_SHA256'])
        self.follow()
        for blocks in ([1], [1, 2]):
            if len(blocks) > 1:
                self.publish(8, blocks)
            for url, kind, v, pin in ((self.clash, 'clash', version.lstrip('v'), clash_pin),
                                      (self.url, 'sing-box', os.environ[key + '_VERSION'], sing_pin)):
                response = self.remote.get(url)
                self.assertEqual(response.status_code, 200)
                report = device_bundle_check.check(kind, v, pin, response.content)
                self.assertEqual(report['status'], 'passed')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_owner_panel_review_cancel_and_enable(self):
        from playwright.sync_api import expect, sync_playwright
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
        area.get_by_role('button', name='Preview preset').click()
        area.get_by_role('button', name='Choose subscriptions').click()
        panel = area.locator('#region-options-subscriptions')
        clash = panel.get_by_role('checkbox', name=self.mihomo[-8:])
        sing = panel.get_by_role('checkbox', name=self.sing[-8:])
        clash.check()
        sing.check()
        check = panel.get_by_role('button', name='Review selected subscriptions')
        follow = panel.get_by_role('button', name='Enable signed updates')
        check.click()
        expect(follow).to_be_visible()
        expect(panel).to_contain_text('Block positions 1 in the list of 3 site rules.')
        sing.uncheck()
        expect(follow).to_have_count(0)
        check.click()
        page.once('dialog', lambda dialog: dialog.dismiss())
        follow.click()
        self.assertIn('DOMAIN,one.invalid,Personal', self.remote.get(self.clash).json()['rules'])
        page.once('dialog', lambda dialog: dialog.accept())
        follow.click()
        expect(panel).to_contain_text('Updates enabled.')
        panel.get_by_role('button', name='Choose subscriptions').click()
        expect(panel).to_contain_text('Active settings · r7')
        self.assertIn('DOMAIN,one.invalid,REJECT', self.remote.get(self.clash).json()['rules'])
        self.assertEqual(self.remote.get(self.url).json()['route']['rules'][1]['action'], 'route')
        self.assertFalse(errors)


@unittest.skipUnless(file_vault.supported() and (sys.platform == 'darwin' or sys.platform.startswith('linux')),
                     'requires file vault and atomic DNS refresh')
class RegionalDNS(unittest.TestCase):
    free_port = staticmethod(dns.DNSDelivery.free_port)
    answers = staticmethod(dns.DNSDelivery.answers)
    setUp = dns.DNSDelivery.setUp
    post = dns.DNSDelivery.post
    prepare = dns.DNSDelivery.prepare
    approved = dns.DNSDelivery.approved
    owner = dns.DNSDelivery.owner
    apply = dns.DNSDelivery.apply
    select_dns = dns.DNSDelivery.select_dns
    request = dns.DNSDelivery.request
    serve = dns.DNSDelivery.serve
    batch = dns.DNSDelivery.batch
    live_mihomo = dns.fixture.RegionalBatch.live_mihomo
    live_query = dns.fixture.RegionalBatch.live_query

    def check_clients(self, profiles):
        if sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'):
            self.live_mihomo(profiles[0].content)
        key = 'PROXY_WORKBENCH_TEST_SING_BOX'
        if sys.platform == 'darwin' and os.environ.get(key):
            pin = device_bundle_check.Pin(os.environ[key], os.environ[key + '_SHA256'])
            self.live_query(pin, profiles[1].content)

    def test_verified_publication_follows_only_after_owner_measurement(self):
        first = self.batch()
        request = dict(review([self.mihomo, self.key_id], region_presets.desktop_selection(self.data, 'DE', self.key),
                              self.issue['delivery_revision']), public_key=self.key)
        self.owner(request, 400)  # measurement alone is not consent for these clients
        self.owner(first)
        self.owner(confirm(request, self.owner(request)))
        urls = (self.clash, self.url)
        profiles = [self.client.get(url) for url in urls]
        self.assertEqual(profiles[1].json()['dns']['servers'][0]['type'], 'tls')
        self.check_clients(profiles)
        self.prepare(8, 'doh', previous_revision=7,
                     previous_binding_sha256=first['approval']['binding_sha256'])
        for url in urls:
            self.assertEqual(self.client.get(url, headers={'If-None-Match': '*'}).status_code, 503)
        self.apply()  # Desktop owner review and measurement, no second grant assignment
        current = self.desktop.desk._dns_measured
        for change in (dict(ca_sha256='0' * 64), dict(profile='another'), dict(public_key='0' * 64)):
            with patch.object(self.desktop.desk, '_dns_measured', replace(current, **change)):
                for url in urls:
                    self.assertEqual(self.client.get(url, headers={'If-None-Match': '*'}).status_code, 503)
        updated = [self.client.get(url, headers={'If-None-Match': old.headers['etag']})
                   for url, old in zip(urls, profiles)]
        self.assertEqual(updated[0].content, (self.folder / 'mihomo.json').read_bytes())
        self.assertEqual(updated[1].json()['dns']['servers'][0]['type'], 'https')
        for result in updated:
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.client.get(result.url, headers={'If-None-Match': result.headers['etag']}).status_code, 304)
        self.assertNotIn('dns', self.client.get(self.unselected).json())
        self.assertEqual(len(self.server.received), 2)
        self.check_clients(updated)
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        for url in urls:
            result = self.client.get(url, headers={'If-None-Match': '*'})
            self.assertEqual((result.status_code, result.content), (503, b''))
