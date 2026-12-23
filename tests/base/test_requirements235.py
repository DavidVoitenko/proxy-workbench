"""A local Desktop download can be checked by the installed CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.base import file_vault
from tests.base import test_delivery233 as delivery


@unittest.skipUnless(file_vault.supported() and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'optional local browser and file vault')
class Requirements(unittest.TestCase):
    fixture = delivery.RemainingDNS

    def test_download_revalidated_snapshot_and_compare_all_clients(self):
        from playwright.sync_api import sync_playwright

        case = self.fixture()
        self.addCleanup(case.doCleanups)
        case.setUp()
        status = case.owner(dict(action='status'))['devices']['client_requirements']
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block', accept_downloads=True)
        self.addCleanup(context.close)
        base = f'http://127.0.0.1:{case.web.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        page.goto(base + '#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        with page.expect_download() as saved:
            panel.get_by_role('button', name='Download active client requirements').click()
        self.assertEqual(saved.value.suggested_filename, 'client-requirements.json')
        target = root / 'devices.json'
        saved.value.save_as(target)
        target.chmod(0o600)
        data = target.read_text()
        self.assertEqual(json.loads(data), status)
        for value in (case.url, case.clash, case.unselected, 'local-test-secret', '://', 'credentials'):
            self.assertNotIn(value, data)
        server = root / 'server.json'
        server.touch(mode=0o600)
        server.write_text(json.dumps(dict(schema=1, serverVersion='1.19.35',
            minClientVer={'sing-box': '1.13.0', 'mihomo': '1.19.35'})))
        command = [sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-compat',
                   '--devices', str(target), '--server-requirements', str(server)]
        for item in status['devices']:
            program = item['client']['program']
            version = item['dns_client_version'] or ('1.19.35' if program == 'mihomo' else '1.14.9')
            command.extend(['--client', item['id'], program, version])
        completed = subprocess.run(command, capture_output=True, timeout=20)
        result = json.loads(completed.stdout)
        self.assertEqual(completed.returncode, 0, result.get('code'))
        self.assertEqual(result['code'], 'versions_match')
        self.assertEqual(len(result['devices']), status['count'])
        self.assertFalse(result['import_verified'])
