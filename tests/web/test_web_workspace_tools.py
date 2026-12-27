"""Integration boundaries shared by the standalone workspace tools."""
import re
import shutil
import unittest

from tests.support import web_support as ws


class WorkspaceToolsTests(unittest.TestCase):
    def setUp(self):
        row = ws.measurement('http://192.0.2.22:8080')
        folder = ws.build_data([row], extra_status={'checked': 10, 'scope_candidates': 10, 'passed': 6})
        self.addCleanup(shutil.rmtree, folder)
        self.server = ws.ServerFixture(folder)
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def test_feature_scripts_follow_the_app_and_are_individually_cacheable(self):
        page = self.client.get('/').text
        scripts = re.findall(r'<script src="(/[^"]+)" defer>', page)
        self.assertTrue(scripts[0].startswith('/app.js?'))
        expected = [
            '/source-compare.js', '/quick-start.js', '/provider-replacement.js', '/personal.js',
            '/start-guide.js', '/compare.js', '/alerts.js', '/quality-report.js',
            '/version-notice.js', '/desktop-updates.js', '/profile-gallery.js', '/providers.js',
            '/issue-report.js', '/gateway-traffic.js', '/gateway-connections.js', '/local-failures.js',
            '/dns-gateway.js', '/corporate-pac.js', '/gateway-lan.js', '/client-examples.js',
            '/glossary.js', '/group-ports.js', '/provider-comparison.js', '/encrypted-views.js',
            '/provider-trial.js', '/region-report.js', '/redirect-review.js', '/owner-archive.js',
            '/eco.js', '/quality.js', '/quality-changes.js', '/check-plan.js',
            '/thresholds.js', '/share-report.js', '/selection.js', '/error-help.js',
            '/personal-ca-panel.js', '/tray-settings.js', '/project-sign.js', '/blocklist-panel.js', '/connection-review.js',
            '/developer-export.js', '/region-options.js', '/allowlist-from-usage.js', '/attempt-report.js',
            '/asset-review.js', '/device-bundle.js', '/collection-find.js', '/desktop-batch.js',
            '/scrapoxy-import.js', '/archive-panel.js', '/workspace-panel.js', '/outage-retry.js',
            '/renewal-panel.js', '/purchase-claim.js', '/unblock.js', '/line-check.js', '/result-card.js', '/exit-rotation.js', '/antidetect.js', '/ipv6-prefix.js', '/own-proxies.js', '/home-devices.js', '/leave.js',
            '/appsec-tools.js', '/vault.js',
        ]
        if self.server.app.system_proxy is not None:
            expected.append('/system-proxy.js')
        if self.server.app.vpn_preview is not None:
            expected.extend([
                '/device-invite.js', '/rtc-review.js', '/reachability.js', '/vpn-preview.js',
                '/vpn-trust.js', '/phone-control.js', '/grants-panel.js', '/observe-panel.js',
                '/device-replacement.js', '/network-trust.js',
            ])
        self.assertCountEqual(scripts[1:], expected)
        self.assertLess(scripts.index('/selection.js'), scripts.index('/compare.js'))
        for prerequisite in ('/quality-report.js', '/quality-changes.js', '/share-report.js'):
            self.assertLess(scripts.index(prerequisite), scripts.index('/quality.js'))
        for name in ('start-guide', 'quality-dashboard', 'compare-selected', 'compare-dialog',
                     'share-report', 'share-report-dialog', 'alerts-indicator', 'local-alerts'):
            self.assertEqual(page.count('id="' + name + '"'), 1)
        for url in scripts + ['/demo.html', '/demo.js', '/demo.css']:
            response = self.client.get(url, headers={'X-Workbench-Token': ''})
            self.assertEqual(response.status_code, 200, url)
            self.assertNotIn(self.server.app.token, response.text)
            self.assertIn('no-cache', response.headers['Cache-Control'])
            self.assertEqual(self.client.get(url, headers={'If-None-Match': response.headers['ETag']}).status_code, 304)
        for url in ('/quality.py', '/api/quality', '/demo.json', '/demo/other.js'):
            self.assertEqual(self.client.get(url, headers={'X-Workbench-Token': ''}).status_code, 403)

    def test_published_totals_are_not_replaced_by_available_rows(self):
        report = self.client.get('/api/state').json()['export']
        self.assertEqual(report['available'], 1)
        self.assertEqual(report['published_checked'], 10)
        self.assertEqual(report['published_passed'], 6)
        self.assertEqual(report['published_state'], 'complete')
        self.assertEqual(self.client.get('/api/quality?days=3').status_code, 400)
        for days in (1, 7, 30):
            response = self.client.get('/api/quality', params={'days': days})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['totals']['checks'], 0)

    def test_background_poll_only_when_opted_in_and_throttled(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const opt = {dataset:{enabled:'false'}};
const $ = id => id === 'local-alerts' ? opt : null;
const document = {hidden:true};
let polling = false, calls = 0;
const UNCHANGED = Symbol();
const api = async () => { calls++; return UNCHANGED; };
""" + ws.js_slice('let stateTag = null;', 'const selectedProxies') + """
(async () => {
  await poll();
  assert.equal(calls, 0);
  opt.dataset.enabled = 'true';
  await poll();
  await poll();
  assert.equal(calls, 1);
  document.hidden = false;
  await poll();
  assert.equal(calls, 2);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
