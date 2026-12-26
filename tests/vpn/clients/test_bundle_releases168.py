"""Recognize packaged executable bytes in the owner window, without running a client."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_panel as panel
from proxy_workbench.delivery import offline_kit
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.clients.sing_box_pins import SING, SING_VERSION
from tests.vpn.devices import test_bundle_delivery165 as delivery
from tests.proxies.checks import test_personal_browser


class Releases(unittest.TestCase):
    session = delivery.Review.session
    setUp = delivery.Review.setUp
    post = delivery.Review.post

    def test_owner_catalog_contains_only_unpacked_executable_pins(self):
        action = dict(action='client_releases')
        self.assertEqual(self.browser.post(delivery.ROUTE, json=action).status_code, 403)
        response = self.browser.post(delivery.ROUTE, json=action, headers=self.headers)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        expected = {}
        for target, pin in offline_kit._kit_pins().items():
            expected[pin.sha256] = dict(program='mihomo', version=pin.version[1:], platform=target)
        for target, pin in SING.items():
            expected[pin.sha256] = dict(program='sing-box', version=SING_VERSION, platform=target)
        self.assertEqual(response.json(), dict(releases=expected))
        self.body.update(action)
        self.assertEqual(self.post(400)['code'], 'invalid_request')
        with patch.dict(SING, {'linux-arm64': SING['darwin-arm64']}):
            self.assertRaisesRegex(panel.VpnError, 'invalid_manifest', panel.handler, None, action)

    def test_baseline_mihomo_executable_identifies_the_exact_target(self):
        for target in dist.COMPATIBLE_TARGETS:
            with self.subTest(target=target):
                pin = next(iter(dist._pins(target).values()))
                client = self.body['client']
                client.update(program='mihomo', version=pin.version.lstrip('v'), minimum=pin.version.lstrip('v'),
                              sha256=pin.sha256, observed_sha256=pin.sha256)
                report = self.post()
                self.assertEqual(report['client_platform'], target)
                self.assertEqual(report['within_limits'], 1)
                self.assertEqual((report['client_check'], report['compatibility']), ('not_run', 'unverified'))
                client.update(version='1.19.35')
                self.assertEqual(self.post(409)['code'], 'client_release_mismatch')

    def test_known_bytes_bind_program_and_version_but_grant_no_approval(self):
        client = self.body['client']
        self.assertIsNone(self.post()['client_platform'])
        digest = SING['linux-arm64'].sha256
        client.update(sha256=digest.upper(), observed_sha256=digest)
        self.assertEqual(self.post(409)['code'], 'client_release_mismatch')
        client.update(version=SING_VERSION, program='mihomo')
        self.assertEqual(self.post(409)['code'], 'client_release_mismatch')
        client.update(program='sing-box', minimum='')
        self.assertEqual(self.post(409)['code'], 'invalid_client_minimum')
        client['minimum'] = '1.15.0'
        self.assertEqual(self.post()['within_limits'], 0)
        client['minimum'] = '1.11.0'
        report = self.post()
        self.assertEqual(report['client_platform'], 'linux-arm64')
        self.assertEqual(report['within_limits'], 2)
        self.assertEqual((report['client_check'], report['compatibility']), ('not_run', 'unverified'))
        self.body['confirm_owner'] = False
        self.assertEqual(self.post(409)['code'], 'confirmation_required')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class Desktop(unittest.TestCase):
    def test_recognition_manual_conflict_and_replacement(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        test_personal_browser.PersonalBrowser.setUp(self)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        policy, binary = home / 'policy', home / 'mihomo-1.19.35'
        policy.write_bytes(delivery.POLICY)
        # Exercise the shipped pins with an optional offline fixture. Otherwise pin synthetic bytes.
        fixture = os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX')
        if fixture:
            binary.write_bytes(Path(fixture).read_bytes())
        else:
            binary.write_bytes(delivery.BINARY)
            pin = replace(SING['darwin-arm64'], sha256=delivery.digest(delivery.BINARY))
            self.enterContext(patch.dict(SING, {'darwin-arm64': pin}))
        digest = delivery.digest(binary.read_bytes())
        platform = next(target for target, pin in SING.items() if pin.sha256 == digest)
        item = delivery.selection('1.14.0')
        files = delivery.save(home / 'bundle', item)

        page = self.page
        nav = page.locator('.nav[data-tab=mobile]')
        if not nav.is_visible():
            page.locator('#workspace-mode').click()
        nav.click()
        area = page.locator('#device-bundle-review')
        area.locator('summary').click()
        pickers = area.locator('input[type=file]')
        pins = area.get_by_placeholder('SHA-256')
        versions = area.get_by_placeholder('X.Y.Z')
        program = area.locator('select')
        owner = area.get_by_role('checkbox').first
        run = test_personal_browser.PersonalBrowser.button(area, 'Verify and preview')
        output = area.get_by_role('status')
        with page.expect_request('**' + delivery.ROUTE) as lookup:
            pickers.nth(1).set_input_files(binary)
        self.assertEqual(lookup.value.post_data_json, {'action': 'client_releases'})
        expect(area).to_contain_text('Release identified by SHA-256 · sing-box · ' + SING_VERSION + ' · ' + platform)
        expect(program).to_have_value('sing-box')
        expect(versions.first).to_have_value(SING_VERSION)
        expect(pins.nth(1)).to_have_value(digest)
        expect(versions.last).to_have_value('')
        expect(owner).not_to_be_checked()
        pickers.first.set_input_files(policy)
        pins.first.fill(delivery.digest(delivery.POLICY))
        pickers.last.set_input_files(files)
        pins.last.fill(item['sha256'])
        versions.last.fill('1.11.0')
        versions.first.fill('1.15.0')
        owner.check()
        expect(run).to_be_disabled()
        expect(area).to_contain_text('differs from the identified release')
        versions.first.fill(SING_VERSION)
        expect(owner).not_to_be_checked()
        owner.check()
        with page.expect_request('**' + delivery.ROUTE) as verified:
            run.click()
        self.assertEqual(verified.value.post_data_json, dict(
            confirm_owner=True, confirm_credentials=False, server=delivery.server(), bundles=[item],
            client=dict(program='sing-box', version=SING_VERSION, minimum='1.11.0',
                        observed_sha256=digest, sha256=digest)))
        expect(output).to_contain_text('Profiles within version limits · 1')
        expect(output).to_contain_text(platform)
        expect(output).to_contain_text('Import and connectivity are unverified')
        # Chromium emits cancel on reselecting the same path, even if its bytes changed.
        binary.write_bytes(b'unknown client')
        pickers.nth(1).set_input_files(binary)
        expect(area).to_contain_text('Unknown release')
        expect(owner).not_to_be_checked()
        expect(output).to_be_empty()
        for field in [program, versions.first, versions.last, pins.nth(1)]:
            expect(field).to_have_value('')

        # A change on disk with no picker event is caught at the next verification.
        program.select_option('sing-box')
        versions.first.fill('1.14.0')
        versions.last.fill('1.11.0')
        pins.nth(1).fill(delivery.digest(b'unknown client'))
        owner.check()
        binary.write_bytes(b'changed again')
        run.click()
        expect(area).to_contain_text('Selection changed')
        expect(owner).not_to_be_checked()
        expect(pins.nth(1)).to_have_value('')
        expect(output).to_be_empty()
