"""Owner review and atomic regional advancement without triggering a client refresh."""
from dataclasses import replace
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn.sharing import grants as vpn_grants, region as vpn_subscription_region
from tests.sites.regions import test_region155 as fixture
from tests.vpn.test_vpn_preview import URL


def compare(request):
    return dict(request, action='subscription-region-compare')


def advance(request, plan):
    return dict(request, action='subscription-region-advance', confirm=True, preview_sha256=plan['preview_sha256'])


class GroupRevision(unittest.TestCase):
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

    def setUp(self):
        fixture.RegionalRules.setUp(self)
        self.follow()
        self.owner_state = self.preview.subscriptions

    def revisions(self):
        return {s.grant_id: s.region_updates.revision for s in self.owner_state._served.values() if s.region_updates}

    def test_only_selected_group_advances_without_fetching_or_recording_delivery(self):
        third, other = self.activate()
        request = dict(self.review, ids=[third])
        self.post(**fixture.confirm(request, self.post(**request)))
        request = compare(fixture.review(self.ids, self.publish(8, [1, 3])))
        before = self.owner_state._store._path.read_bytes(), self.owner_state._region_floor
        with patch.object(self.owner_state._pool, 'resolve', side_effect=AssertionError):
            plan = self.post(**request)
            self.assertEqual(self.post(**request), plan)
            for marker in ('one.invalid', 'fixture-', 'pwg_', self.key, 'acc_', self.clash, self.url, other, third):
                self.assertNotIn(marker, json.dumps(plan))
            self.assertEqual([(r['status'], r['accepted'], r['added']) for r in plan['devices']],
                             [('ready', [1], [3])] * 2)
            self.assertEqual(before, (self.owner_state._store._path.read_bytes(), self.owner_state._region_floor))
            self.assertEqual(self.post(**advance(request, plan))['advanced'], self.ids)
            self.assertEqual(before[0], self.owner_state._store._path.read_bytes())
            self.assertEqual(self.revisions(), {self.sing: 8, self.mihomo: 8, third: 7})
            self.post(expected=400, **advance(request, plan))
            current = self.post(**request)
            self.assertFalse(current['can_advance'])
            self.assertNotIn('preview_sha256', current)
            self.assertEqual([r['status'] for r in current['devices']], ['current'] * 2)
        self.assertIn('DOMAIN,three.invalid,REJECT', self.remote.get(self.clash).json()['rules'])
        self.assertEqual(self.remote.get(self.url).json()['route']['rules'][3]['action'], 'reject')
        self.publish(9, [1])
        self.assertEqual(self.remote.get(self.clash).status_code, 503)
        self.assertIn('DOMAIN,three.invalid,Personal', self.remote.get(other).json()['rules'])

    def test_no_partial_or_relaxed_rules_and_no_implicit_enrollment(self):
        other, _ = self.activate()
        request = compare(fixture.review(self.ids, self.publish(8, [1, 2])))
        self.post(expected=400, **dict(request, ids=self.ids + [other]))
        subset = self.post(**dict(request, ids=[self.sing]))
        self.assertEqual(subset['devices'][0]['reason'], 'group')
        self.assertFalse(subset['can_advance'])
        self.assertNotIn('preview_sha256', subset)
        self.assertEqual(self.revisions(), dict.fromkeys(self.ids, 7))
        self.assertEqual(self.remote.get(self.clash).status_code, 200)
        plan = self.post(**request)
        self.assertEqual([r['status'] for r in plan['devices']], ['current', 'ready'])
        self.assertEqual(self.post(**advance(request, plan))['advanced'], [self.sing])
        for revision, rules, why in ((9, [1], 'relaxed'), (10, None, 'incompatible')):
            request = compare(fixture.review(self.ids, self.publish(revision, rules)))
            result = self.post(**request)
            self.assertEqual([r['reason'] for r in result['devices']], [why] * 2)
            self.assertFalse(result['can_advance'])
            self.post(expected=400, **advance(request, plan))
            self.assertEqual(self.revisions(), dict.fromkeys(self.ids, 8))
            self.assertEqual(self.remote.get(self.url).status_code, 503)

    def test_no_partial_approval_on_mixed_status_or_removed_country(self):
        request = compare(fixture.review(self.ids, self.publish(8, [1, 3])))
        payload = advance(request, self.post(**request))
        with patch.object(self.preview.share, 'accepts', side_effect=lambda key: key == self.mihomo):
            plan = self.post(**request)
            self.assertEqual([r['status'] for r in plan['devices']], ['ready', 'paused'])
            self.assertEqual(plan['devices'][1]['reason'], 'access')
            self.assertFalse(plan['can_advance'])
            self.post(expected=400, **payload)
        self.release(9, code='FR')
        region_presets.update(self.home, self.source, self.key, confirmed=True)
        other = region_presets.desktop_selection(self.home, 'FR', self.key)
        french = dict(compare(fixture.review(self.ids, other)), country='FR')
        plan = self.post(**french)
        self.assertEqual([r['reason'] for r in plan['devices']], ['country'] * 2)
        self.assertNotIn('preview_sha256', plan)
        self.assertEqual(self.revisions(), dict.fromkeys(self.ids, 7))

    def test_owner_consent_stale_release_and_concurrent_refresh(self):
        request = compare(fixture.review(self.ids, self.publish(8, [1, 3])))
        payload = advance(request, self.post(**request))
        self.assertEqual(self.owner.post(URL, json=payload, headers={'X-Workbench-Token': ''}).status_code, 403)
        for change in (dict(ids=[]), dict(ids=self.ids[::-1]), dict(ids=[self.sing] * 2),
                       dict(confirm=1), dict(extra=True), dict(preview_sha256='0' * 64)):
            self.post(expected=400, **dict(payload, **change))
        self.post(expected=409, **dict(payload, delivery_revision='stale'))
        self.assertEqual(self.revisions(), dict.fromkeys(self.ids, 7))
        self.assertEqual(self.remote.get(self.clash).status_code, 200)
        self.post(expected=400, **payload)
        current = advance(request, self.post(**request))
        self.publish(9, [1, 2, 3])
        self.post(expected=400, **current)
        self.assertEqual(self.revisions(), {self.mihomo: 8, self.sing: 7})

    def test_external_revoke_during_final_signature_check(self):
        request = compare(fixture.review(self.ids, self.publish(8, [1, 3])))
        payload = advance(request, self.post(**request))
        installed = vpn_subscription_region._installed
        store = vpn_grants.GrantStore(self.home)
        calls = []

        def revoke(*args, **kwargs):
            result = installed(*args, **kwargs)
            calls.append(result[0])
            if len(calls) == 2:
                store.revoke(self.sing)
            return result

        with patch.object(vpn_subscription_region, '_installed', revoke):
            self.post(expected=400, **payload)
        self.assertEqual(calls, [8, 8])
        self.assertEqual(self.revisions()[self.mihomo], 7)
        self.publish(9, [1])
        self.assertEqual(self.remote.get(self.clash).status_code, 200)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_install_compare_cancel_stale_and_advance(self):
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
        area.locator('#region-options-file').set_input_files(self.signed(8, dict(count=3, block=[1, 3])))
        area.get_by_role('button', name='Review signed file').click()
        expect(area).to_contain_text('Additional blocks at positions 3')
        page.once('dialog', lambda d: d.accept())
        area.get_by_role('button', name='Install package').click()
        panel = area.locator('#region-options-subscriptions')
        choose = panel.get_by_role('button', name='Choose subscriptions')
        choose.click()
        first = panel.get_by_role('checkbox', name=self.mihomo[-8:])
        second = panel.get_by_role('checkbox', name=self.sing[-8:])
        check = panel.get_by_role('button', name='Compare approved subscriptions')
        apply = panel.get_by_role('button', name='Apply DE revision 8')
        first.check()
        check.click()
        expect(panel).to_contain_text('Select every active link')
        expect(apply).to_have_count(0)
        second.check()
        check.click()
        expect(panel).to_contain_text('Previously accepted blocks · 1')
        expect(panel).to_contain_text('Ready for revision 8')
        second.uncheck()
        expect(apply).to_have_count(0)
        second.check()
        check.click()
        page.once('dialog', lambda d: d.dismiss())
        apply.click()
        self.assertEqual(self.revisions(), dict.fromkeys(self.ids, 7))
        self.assertEqual(self.remote.get(self.clash).status_code, 200)
        page.once('dialog', lambda d: d.accept())
        apply.click()
        expect(panel).to_contain_text('The package or subscriptions changed.')
        self.assertEqual(self.revisions()[self.sing], 7)
        choose.click()
        first.check()
        second.check()
        check.click()
        expect(panel).to_contain_text('Already on revision 8.')
        expect(panel).to_contain_text('Ready for revision 8.')
        page.once('dialog', lambda d: d.accept())
        apply.click()
        expect(panel).to_contain_text('Revision 8 applied.')
        self.assertEqual(self.revisions(), dict.fromkeys(self.ids, 8))
        self.assertFalse(errors)


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class LocalRevision(unittest.TestCase):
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

    def test_approval_requires_measured_revision_and_unchanged_account_profile_and_ca(self):
        first = self.batch()
        self.owner(first)
        ids = [self.mihomo, self.key_id]

        def request():
            return dict(fixture.review(ids, region_presets.desktop_selection(self.data, 'DE', self.key),
                                       self.issue['delivery_revision']), public_key=self.key)

        self.owner(fixture.confirm(request(), self.owner(request())))
        self.prepare(8, 'doh', previous_revision=7,
                     previous_binding_sha256=first['approval']['binding_sha256'])
        review = compare(request())
        paused = self.owner(review)
        self.assertEqual([r['reason'] for r in paused['devices']], ['measure'] * 2)
        self.assertNotIn('preview_sha256', paused)
        self.apply()
        current = self.desktop.desk._dns_measured
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
            plan = self.owner(review)
            for marker in (self.key, self.server.address, 'acc_', 'local-test-secret', self.url, self.clash):
                self.assertNotIn(marker, json.dumps(plan))
            self.assertEqual([(r['profile'], r['transport'], r['dns_lab']['transport']) for r in plan['devices']],
                             [('office', 'dot', 'doh')] * 2)
            payload = advance(review, plan)
            for change in (dict(ca_sha256='0' * 64), dict(profile='branch'), dict(account=('other',))):
                with patch.object(self.desktop.desk, '_dns_measured', replace(current, **change)):
                    self.owner(payload, 400)
                    self.assertFalse(self.owner(review)['can_advance'])
            self.assertEqual(self.owner(payload)['advanced'], ids)
            self.assertEqual([r['status'] for r in self.owner(review)['devices']], ['current'] * 2)
        self.assertEqual(len(self.server.received), 2)
        self.assertEqual(self.client.get(self.url).json()['dns']['servers'][0]['type'], 'https')
        self.assertNotIn('dns', self.client.get(self.unselected).json())
