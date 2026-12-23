"""Desktop country presets, portable drafts and exact DIRECT approvals on loopback."""
import json
import os
import unittest

from tests.vpn import test_country_browser134 as browser
from tests.vpn.test_vpn_restore_browser import TRUST

SITES = 'RU Bank.Invalid.\nlocal.example.ru\noptional.example.ru\nDE private.invalid\nshop.example.co.uk'
ROUTES = 'DE shop.invalid\nNL news.invalid'
DIRECT = ['bank.invalid', 'local.example.ru']
PLAN = ROUTES + ''.join('\nDIRECT ' + name for name in DIRECT)


def apply_preset(case):
    from playwright.sync_api import expect

    group = case.panel.locator('#vpn-country-presets')
    group.locator('summary').click()
    group.get_by_label('Local list of approved sites').fill(SITES)
    country = group.get_by_label('Destination country')
    expect(country.locator('option')).to_have_text(['Choose…', 'RU · Russia (3)', 'DE · Germany (1)',
                                                   'GB · United Kingdom (1)'])
    country.select_option('RU')
    add = case.button(group, 'Add checked sites to DIRECT')
    expect(add).to_be_disabled()
    expect(group.get_by_role('checkbox')).to_have_count(3)
    for name in DIRECT:
        group.get_by_label(name, exact=True).check()
    add.click()
    expect(add).to_be_disabled()
    expect(case.panel.get_by_label('Country and site')).to_have_value(PLAN)
    expect(case.panel.get_by_label(TRUST)).not_to_be_checked()
    preview = case.panel.locator('#vpn-country-preview')
    for label in ('shop.invalid → DE · Alpha', 'news.invalid → NL · Beta',
                  'bank.invalid → DIRECT', 'local.example.ru → DIRECT', 'public IP'):
        expect(preview).to_contain_text(label)
    expect(preview).not_to_contain_text('optional.example.ru')
    return group


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DirectCountries(unittest.TestCase):
    setUp = browser.CountryBrowser.setUp
    button = staticmethod(browser.CountryBrowser.button)
    choose = browser.CountryBrowser.choose
    request = browser.CountryBrowser.request
    read = browser.CountryBrowser.read
    status = browser.CountryBrowser.status

    def test_long_names_fit_and_dismissing_the_last_warning_stops_issuance(self):
        from playwright.sync_api import expect

        self.page.set_viewport_size({'width': 880, 'height': 900})
        issue = self.choose('clash', 'Create local subscription')
        group = self.panel.locator('#vpn-country-presets')
        group.locator('summary').click()
        names = ['.'.join([letter * 61] * 4 + ['ru']) for letter in 'abc']
        names.append('xn--e1afmkfd.xn--p1ai')
        group.get_by_label('Local list of approved sites').fill('\n'.join(names))
        group.get_by_label('Destination country').select_option('RU')
        for name in names:
            group.get_by_label(name, exact=True).check()
        self.button(group, 'Add checked sites to DIRECT').click()
        for area in (group, self.panel.locator('#vpn-country-preview')):
            self.assertTrue(area.evaluate('el => el.scrollWidth <= el.clientWidth'))
        trust = self.panel.get_by_label(TRUST)
        opt = self.panel.get_by_label('Include DIRECT in this local subscription')
        trust.check()
        opt.check()
        sent, warnings = [], []
        self.page.on('request', lambda req: sent.append(req.post_data_json) if req.url.endswith(browser.URL) else None)

        def verify(dialog):
            warnings.append(dialog.message)
            if names[-1] in dialog.message:
                dialog.dismiss()
            else:
                dialog.accept()

        self.page.on('dialog', verify)
        issue.click()
        expect(trust).not_to_be_checked()
        expect(opt).not_to_be_checked()
        self.assertGreater(len(warnings), 1)
        self.assertTrue(all('every download' in text and len(text) <= 960 for text in warnings))
        displayed = [line for text in warnings for line in text.splitlines() if line in names]
        self.assertEqual(displayed, names)
        self.assertEqual(sent, [])

    def test_explicit_draft_reopen_new_consent_and_identical_subscription(self):
        from playwright.sync_api import expect

        sent = []
        self.page.on('request', lambda req: sent.append(req.post_data_json) if req.url.endswith(browser.URL) else None)
        save = self.choose('clash', 'Save device profile')
        group = apply_preset(self)
        trust = self.panel.get_by_label(TRUST)
        opt = self.panel.get_by_label('Include DIRECT in this local subscription')
        trust.check()
        opt.check()
        prompts = []
        self.page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
        with self.page.expect_download() as downloading:
            self.button(group, 'Save route draft').click()
        self.assertIn('unencrypted', prompts[0])
        draft = downloading.value.path()
        self.assertEqual(draft.read_text(), '[routes]\n' + PLAN + '\n[sites]\nRU bank.invalid\n'
                         'RU local.example.ru\nRU optional.example.ru\nDE private.invalid\nGB shop.example.co.uk\n')
        self.page.reload()
        self.button(self.panel, 'VPN setup').click()
        for provider in ('Alpha', 'Beta'):
            self.panel.get_by_role('checkbox', name=provider).check()
        self.panel.get_by_label('Device profile format').select_option('clash')
        self.panel.get_by_label('Assign sites by exit country').check()
        field = self.panel.get_by_label('Country and site')
        expect(field).to_have_value('')
        group.locator('summary').click()
        expect(group.get_by_label('Local list of approved sites')).to_have_value('')
        trust.check()
        group.get_by_label('Open route draft').set_input_files(draft)
        expect(field).to_have_value(PLAN)
        expect(group.get_by_label('Destination country')).to_have_value('')
        expect(trust).not_to_be_checked()
        expect(opt).not_to_be_checked()
        trust.check()
        self.page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        save.click()
        expect(trust).not_to_be_checked()
        self.assertTrue(all(name in prompts[-1].splitlines() for name in DIRECT))
        self.assertIn('home network', prompts[-1])
        # The page may read its own state. Nothing was asked to be built, saved or sent.
        self.assertEqual({item['action'] for item in sent} - {'status', 'wake-status'}, set())
        self.page.on('dialog', lambda d: (prompts.append(d.message), d.accept()))
        trust.check()
        with self.request('formats') as checked:
            self.button(self.panel, 'Check export formats').click()
        for kind in ('clash', 'sing-box'):
            self.assertEqual(checked.value.json()['formats'][kind]['export'], 'ready')
        trust.check()
        with self.request('country-export') as saved, self.page.expect_download() as download:
            save.click()
        profile = download.value.path().read_bytes()
        self.assertEqual(json.loads(profile)['rules'][-3:],
                         ['DOMAIN,bank.invalid,DIRECT', 'DOMAIN,local.example.ru,DIRECT', 'MATCH,REJECT'])
        trust.check()
        issue = self.button(self.panel, 'Create local subscription')
        expect(issue).to_be_disabled()
        opt.check()
        with self.request('issue') as result:
            issue.click()
        for response in (checked.value, saved.value, result.value):
            body = response.request.post_data_json
            self.assertTrue(body['confirm_direct'])
            self.assertEqual(body['approved_direct'], DIRECT)
            self.assertEqual(body.get('confirm_direct_subscription', False), body['action'] == 'issue')
        self.assertFalse(any(name in str(sent) for name in ('private.invalid', 'optional.example.ru', 'shop.example.co.uk')))
        expect(self.link).to_be_visible()
        url = self.link.input_value()
        self.assertEqual(self.read(url).encode(), profile)
        self.page.reload()
        self.button(self.panel, 'VPN setup').click()
        expect(self.panel).to_contain_text('Fixed country routes')
        expect(self.link).to_have_count(0)
        self.assertNotIn('bank.invalid', str(self.status()))
        self.assertEqual(self.read(url).encode(), profile)
        self.button(self.panel, 'Revoke all subscriptions').click()
        expect(self.panel).to_contain_text('No active subscriptions.')
        self.read(url, revoked=True)

    def test_invalid_lists_conflicts_cancellation_and_changed_selection(self):
        from playwright.sync_api import expect

        self.choose('sing-box', 'Save device profile')
        group = self.panel.locator('#vpn-country-presets')
        group.locator('summary').click()
        sites = group.get_by_label('Local list of approved sites')
        country = group.get_by_label('Destination country')
        add = self.button(group, 'Add checked sites to DIRECT')
        field = self.panel.get_by_label('Country and site')
        for bad in ('*.example.ru', 'ZZ unknown.invalid', 'RU 127.1', 'DE 0x7f.0x1', 'DE xn--a.invalid',
                    'unknown.invalid', 'RU own.invalid\nDE OWN.INVALID.', 'RU https://bank.invalid',
                    'RU own.invalid:443', 'RU банк.invalid', '\n'.join(f'site{i}.ru' for i in range(257))):
            sites.fill(bad)
            expect(country).to_be_disabled()
            expect(add).to_be_disabled()
            expect(field).to_have_value(ROUTES)
        sites.fill('RU local.invalid\nRU shop.invalid')
        country.select_option('RU')
        for name in ('local.invalid', 'shop.invalid'):
            group.get_by_label(name, exact=True).check()
        add.click()
        expect(field).to_have_value(ROUTES)
        sites.fill('DE local.ru\nRU new.invalid')
        country.select_option('DE')
        group.get_by_label('local.ru').check()
        country.select_option('RU')
        expect(add).to_be_disabled()
        expect(group.get_by_label('local.ru')).to_have_count(0)
        group.get_by_label('new.invalid').check()
        sites.fill('DE local.ru\nRU changed.invalid')
        expect(add).to_be_disabled()
        expect(country).to_have_value('')
        upload = group.get_by_label('Open route draft')

        def load(text):
            upload.set_input_files({'name': 'routes.txt', 'mimeType': 'text/plain', 'buffer': text.encode()})

        for text in ('[routes]\nDIRECT *.invalid\n[sites]\n', '[routes]\nDIRECT new.invalid\n[sites]\nXX x.invalid',
                     '[routes]\nDIRECT x.invalid\n[sites]\n[sites]\n', 'x' * 140001):
            load(text)
            expect(group).to_contain_text('Invalid draft')
            expect(field).to_have_value(ROUTES)
        self.page.once('dialog', lambda d: d.dismiss())
        load('[routes]\nDE new.invalid\n[sites]\nRU other.invalid')
        expect(group).not_to_contain_text('Invalid draft')
        expect(field).to_have_value(ROUTES)
        expect(sites).to_have_value('DE local.ru\nRU changed.invalid')
        self.panel.get_by_role('checkbox', name='Alpha').uncheck()
        expect(self.panel.locator('#vpn-country-preview')).to_contain_text('shop.invalid → DE · Check the countries')
