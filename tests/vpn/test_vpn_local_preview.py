"""One-shot route review in the opt-in GUI. Never read a real routing table."""
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import conflicts
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as preview
from tests.vpn.test_vpn_conflicts import LINUX_CONFLICT, MACOS, PRIVATE, ROUTE_PRINT


REQUEST = {'action': 'local-routes', 'confirm': True}
CANARY = 'PRIVATE-raw-data'


def sample(text=LINUX_CONFLICT):
    report = conflicts.analyze_bytes(text.encode())
    report['findings'] = [{k: entry[k] for k in ('code', 'basis', 'severity', 'count')}
                          for entry in report['findings']]
    return report


class LocalPreview(unittest.TestCase):
    start = preview.DesktopPreview.start

    def setUp(self):
        preview.DesktopPreview.setUp(self)
        self.capture = self.enterContext(patch.object(conflicts, 'analyze_local', create=True, return_value=sample()))

    def test_feature_must_be_enabled(self):
        client = self.start(False)
        self.assertEqual(client.post(preview.URL, json=REQUEST).status_code, 404)
        self.capture.assert_not_called()

    def test_authorization_and_a_fresh_boolean_confirmation_are_required(self):
        client = self.start()
        self.assertEqual(client.post(preview.URL, json={'action':'status'}).status_code, 200)
        for headers in ({'X-Workbench-Token':''}, {'Origin':'https://other.invalid'}):
            reply = client.post(preview.URL, json=REQUEST, headers=headers)
            self.assertEqual(reply.status_code, 403)
        for confirm in [False, 'true', 1, None]:
            reply = client.post(preview.URL, json=dict(REQUEST, confirm=confirm))
            self.assertEqual(reply.status_code, 400)
            self.assertEqual(reply.json()['code'], 'confirmation_required')
        for field in ('path', 'command', 'os', 'config', 'document', 'selection', 'data_dir'):
            reply = client.post(preview.URL, json={**REQUEST, field:CANARY})
            self.assertEqual(reply.status_code, 400)
            self.assertNotIn(CANARY, reply.text)
        self.capture.assert_not_called()
        self.assertEqual(client.post(preview.URL, json=REQUEST).status_code, 200)
        self.assertEqual(client.post(preview.URL, json={'action':'local-routes'}).status_code, 400)
        self.capture.assert_called_once_with()

    def test_only_checked_counts_and_fixed_localized_guidance_leave_the_endpoint(self):
        client = self.start()
        report = self.capture.return_value
        report.update(raw=CANARY, path=CANARY, summary=CANARY, can_enable_tunnel=True)
        report['counts']['private_label'] = CANARY
        for item in report['findings']:
            item.update(summary=CANARY, advice=CANARY, help={'en':CANARY})
        with patch.object(self.desk, '_items', side_effect=AssertionError('unexpected private access')):
            reply = client.post(preview.URL, json=REQUEST)
        self.capture.assert_called_once_with()
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        actual = reply.json()
        self.assertEqual(set(actual), {'version','verdict','complete','can_enable_tunnel','counts','findings'})
        self.assertEqual(actual['verdict'], 'conflict_signal')
        self.assertIs(actual['complete'], False)
        self.assertIs(actual['can_enable_tunnel'], False)
        self.assertEqual(actual['counts'], dict(ipv4_routes=6, ipv6_routes=3, ignored_routes=0))
        self.assertEqual(len(actual['findings']), len(report['findings']))
        for entry in actual['findings']:
            self.assertEqual(set(entry), {'code','basis','severity','count','help'})
            for lang in ('ru','en'):
                self.assertEqual(entry['help'][lang], conflicts.guidance(entry['code'], lang, 'linux'))
        for marker in (CANARY, str(self.home), *PRIVATE):
            self.assertNotIn(marker, reply.text)
        self.assertFalse((self.home / 'vpn-grants').exists())

    def test_synthetic_os_reports_use_their_own_guidance_without_raw_names(self):
        client = self.start()
        for text, platform in [(MACOS, 'macos'), (ROUTE_PRINT, 'windows')]:
            with self.subTest(platform=platform):
                self.capture.return_value = sample(text)
                reply = client.post(preview.URL, json=REQUEST)
                report = reply.json()
                self.assertEqual(report['verdict'], 'conflict_signal')
                self.assertFalse(report['complete'] or report['can_enable_tunnel'])
                self.assertTrue(report['findings'])
                for entry in report['findings']:
                    for lang in ('ru', 'en'):
                        self.assertEqual(entry['help'][lang], conflicts.guidance(entry['code'], lang, platform))
                for marker in PRIVATE:
                    self.assertNotIn(marker, reply.text)

    def test_missing_data_or_faults_cannot_announce_success_or_echo_diagnostics(self):
        client = self.start()
        broken = sample()
        broken['findings'][0]['code'] = CANARY
        bad_count = sample()
        bad_count['counts']['ipv4_routes'] = CANARY
        for result in [dict(version=1, verdict='invalid_input', reason='file_unreadable', line=123),
                       dict(version=1, verdict='invalid_input', reason=CANARY, line=CANARY),
                       broken, bad_count, None, dict(sample(), complete=True),
                       dict(sample(), verdict='no_conflict_observed'), TimeoutError(CANARY)]:
            self.capture.side_effect = [result]
            reply = client.post(preview.URL, json=REQUEST)
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['verdict'], 'invalid_input')
            self.assertIn(reply.json()['reason'], ['invalid_document','file_unreadable'])
            self.assertFalse(reply.json()['complete'] or reply.json()['can_enable_tunnel'])
            self.assertNotIn(CANARY, reply.text)
            self.assertNotIn('line', reply.json())
        for verdict in ('review_needed', 'incomplete'):
            report = sample()
            report['verdict'] = verdict
            report['findings'] = [item for item in report['findings'] if item['basis'] == 'missing']
            self.capture.side_effect = [report]
            result = client.post(preview.URL, json=REQUEST).json()
            self.assertEqual(result['verdict'], verdict)
            self.assertFalse(result['complete'] or result['can_enable_tunnel'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in offline Chrome test')
class LocalPreviewBrowser(unittest.TestCase):
    def test_cancel_confirm_and_clear_previous_result_on_failure(self):
        from playwright.sync_api import expect
        from types import SimpleNamespace
        from proxy_workbench.vpn import local_routes as local
        from tests.vpn.test_vpn_local_conflicts import V4, V6
        browser.PersonalBrowser.setUp(self)
        # Keep the entire route adapter and parser on the actual GUI path,
        # substituting only the guest platform and the two synthetic files.
        self.enterContext(patch.object(local, '_PROC', self.home))
        self.enterContext(patch.object(local, 'sys', SimpleNamespace(platform='linux', byteorder='little')))
        (self.home/'route').write_text(V4, encoding='ascii')
        (self.home/'ipv6_route').write_text(V6, encoding='ascii')
        capture = self.enterContext(patch.object(local, 'snapshot', wraps=local.snapshot))
        panel = self.page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        check = panel.locator('#vpn-local-routes')
        expect(check).to_be_enabled()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        check.click()
        capture.assert_not_called()
        self.page.on('dialog', lambda dialog: dialog.accept())
        check.click()
        expect(panel).to_contain_text('Route conflict detected')
        expect(panel).to_contain_text('IPv4 · 3 · IPv6 · 1')
        finding = conflicts.guidance('ipv4_split_default', 'en', 'linux')
        panel.get_by_text(finding['title'], exact=False).first.click()
        expect(panel.get_by_text(finding['cause'], exact=True)).to_be_visible()
        for marker in PRIVATE:
            self.assertNotIn(marker, panel.inner_text())
        (self.home/'route').write_text(CANARY, encoding='ascii')
        check.click()
        expect(check).to_be_enabled()
        expect(panel).not_to_contain_text('Route conflict detected')
        expect(panel).not_to_contain_text('IPv4 · 3')
        expect(panel).not_to_contain_text(CANARY)
        self.assertEqual(capture.call_count, 2)
