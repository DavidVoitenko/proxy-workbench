"""The local comparison panel renders aggregate network counts only."""
import os
import unittest

from tests.proxies.checks import test_personal_browser as browser


def inventory():
    def provider(name):
        return dict(provider=name, ipv4_24=1, ipv6_64=0, shared_networks=1,
                    measured_7d=1, successful_7d=1, success_rate_7d=1,
                    network_types={'hosting': 2}, asns=1, unknown_asn=0,
                    organizations=[dict(asn=64496, org='Local ASN', networks=1)])
    return dict(providers=[provider('Alpha'), provider('Beta')], asn_available=True,
                overlaps=[dict(left='Alpha', right='Beta', shared_asns=1, ipv4_24=1, ipv6_64=0)],
                overlap_count=1, network_facts={'state': 'ready'})


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class NetworkOutcomeBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_inventory_compatibility_and_stale_refresh(self):
        from playwright.sync_api import expect

        page = self.page
        area = page.locator('#provider-comparison')
        path = '**/api/personal/networks'
        pending = []
        page.route(path, lambda route: pending.append(route))
        data = inventory()
        data['providers'][1]['organizations'][0]['org'] = 'private.invalid'
        data['providers'][1].update(success_rate_7d=0, successful_7d=0)
        data['overlaps'].append(dict(left='Alpha', right='secret@private.invalid'))
        with page.expect_request(path) as request:
            self.button(area, 'Network overlap').press('Enter')
        self.assertEqual(request.value.post_data_json, {'outcomes': True})
        expect(self.button(area, 'Refresh')).to_be_disabled()
        pending.pop().fulfill(json=data)
        table = area.get_by_role('table', name='Network overlap')
        expect(table).to_contain_text('100% (1/1)')
        expect(table).to_contain_text('0% (0/1)')
        table.locator('summary').first.press('Enter')
        expect(table).to_contain_text('AS64496 · Local ASN')
        area.get_by_text('Shared networks · 1', exact=True).click()
        expect(area).to_contain_text('Alpha ↔ Beta')
        self.assertNotIn('private.invalid', area.inner_html())

        with page.expect_request(path):
            self.button(area, 'Refresh').click()
        expect(area.get_by_role('table')).to_have_count(0)
        page.evaluate("document.dispatchEvent(new Event('pwb:vault-change'))")
        expect(self.button(area, 'Network overlap')).to_be_visible()
        with page.expect_response(path) as response:
            pending.pop().fulfill(json=data)
        response.value.finished()
        expect(area.get_by_role('table')).to_have_count(0)
        expect(area).not_to_contain_text('Alpha')

    def test_outcomes_keep_neutral_readings_separate_and_anonymous(self):
        from playwright.sync_api import expect

        def bucket(addresses, passed, failed, excluded):
            checks = passed + failed
            return dict(unique_addresses=addresses, passed=passed, failed=failed, checks=checks,
                        success_rate=passed / checks if checks else None,
                        error_rate=failed / checks if checks else None, excluded_neutral=excluded)

        data = inventory()
        data['providers'][0]['unknown_asn'] = 1
        data['providers'][1].update(success_rate_7d=0, successful_7d=0)
        neutral = bucket(1, 0, 0, 2)
        alpha, beta = bucket(2, 1, 1, 3), bucket(1, 0, 2, 0)
        shared = dict(left=bucket(1, 1, 1, 1), right=beta, comparable=True, success_rate_diff=0.5)
        data['outcomes'] = dict(
            schema='network-outcomes/1', incomplete=True,
            overall=dict(bucket(3, 1, 3, 3), all_passed_networks=0, mixed_networks=1,
                         all_failed_networks=0, measured_networks=1),
            families=dict(ipv4_24=bucket(2, 1, 3, 1), ipv6_64=neutral), unknown_family=dict(items=0),
            providers=[dict(alpha, provider='Alpha', login='private-marker'), dict(beta, provider='Beta')],
            asns=[dict(bucket(2, 1, 3, 1), asn=64496, org='private.invalid')], missing_asn=neutral,
            provider_comparisons=[dict(left='Alpha', right='Beta', comparable=True, success_rate_diff=0.5,
                                       shared_networks=1, shared_asns=1, on_shared_networks=shared,
                                       on_shared_asns=shared, prefix='192.0.2.0/24')],
            excluded=dict(stale_items=1, stale_history=2, revision_mismatch=4, duplicate_histories=5,
                          invalid_history=0, conflicting_histories=1))
        page = self.page
        page.route('**/api/personal/networks', lambda route: route.fulfill(json=data))
        area = page.locator('#provider-comparison')
        self.button(area, 'Network overlap').click()
        result = area.locator('section')
        tables = result.locator('table')
        expect(tables.nth(0).locator('tbody tr').first.locator('td')).to_have_text(
            ['3', '7', '1 / 4', '3', '3', '25%'])
        expect(tables.nth(1).locator('tbody tr').first.locator('td')).to_have_text(
            ['2', '5', '1 / 2', '1', '3', '50%'])
        expect(tables.nth(1).locator('tbody tr').last.locator('td')).to_have_text(
            ['1', '2', '0 / 2', '2', '0', '0%'])
        expect(tables.nth(2)).to_contain_text('AS64496')
        expect(tables.nth(2).locator('tbody tr').last.locator('td')).to_have_text(
            ['1', '2', '0 / 0', '0', '2', '—'])
        for n in (3, 4, 5):
            expect(result).to_contain_text(f'× {n}')
        result.locator('summary').press('Enter')
        expect(result.get_by_role('combobox').locator('option')).to_have_text(['Alpha ↔ Beta'])
        expect(result.get_by_role('table')).to_have_count(6)
        expect(result.get_by_text('· +50', exact=False)).to_have_count(3)
        for marker in ('private-marker', 'private.invalid', '192.0.2.0'):
            self.assertNotIn(marker, area.inner_html())

        # A conflicting denominator invalidates this snapshot, including the previous pair.
        data['outcomes']['overall']['checks'] = 1
        self.button(area, 'Refresh').click()
        expect(area).to_contain_text('Could not load comparison data.')
        expect(area.get_by_role('table')).to_have_count(0)
        expect(area).not_to_contain_text('Alpha')
