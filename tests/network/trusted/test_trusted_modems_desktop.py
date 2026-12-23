"""Owner Desktop USB diagnostics with synthetic Linux managers. Loopback only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import modems_desktop as modems
from proxy_workbench.network.trusted import modems_port as ports, modems_watch as watch
from proxy_workbench.network.trusted import networks_linux as linux
from proxy_workbench.vpn.exits import VpnError
from tests.network.trusted import test_modems230 as fixture
from tests.support import web_support


class DesktopModems(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data)))
        os.environ.pop('PROXY_WORKBENCH_VPN_PREVIEW', None)
        os.environ.pop('PROXY_WORKBENCH_NETWORK_WATCH', None)
        self.case = c = fixture.Modems()
        self.addCleanup(c.doCleanups)
        c.setUp()

        def reader(obj):
            vars(obj).update(vars(linux._Reader()))

        self.enterContext(patch.object(watch.ProfileReader, '__init__', reader))
        self.enterContext(patch.object(watch, '_bus', return_value=2))
        for n, dev in c.devices.items():
            dev.update(Sim=f'/org/freedesktop/ModemManager1/SIM/{n}', SimIdentifier='89' + str(n) * 17,
                       Connection=linux.nm._ROOT + f'/Settings/{n}')
        self.enterContext(patch.object(network_trust_panel, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(modems, '_INTERVAL', 0.05))
        self.bind = self.enterContext(patch.object(ports, '_bound', side_effect=lambda route: nullcontext()))
        self.dial = self.enterContext(patch.object(ports, '_connect', side_effect=AssertionError))
        self.reserve = self.enterContext(patch.object(ports._Port, 'reserve', side_effect=AssertionError))
        self.addCleanup(self.reserve.assert_not_called)
        self.addCleanup(self.dial.assert_not_called)
        self.service = dict(host=fixture._HOST, address=fixture._IP)
        self.slots = [dict(slot=i, seconds=30, resume_seconds=5) for i in (1, 2)]

    def launch(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            self.server = web_support.ServerFixture(self.data)
        self.addCleanup(self.server.close)
        self.panel = self.server.app._network_trust

    def send(self, action, status=200, **fields):
        response = self.server.client.post('/api/network-trust', json=dict(action='modem-' + action, **fields))
        self.assertEqual(response.status_code, status, response.text)
        for marker in ('/SIM/', '00101', 'wwan', 'private.invalid', '10.0.', 'ModemManager1', '/sys/',
                       *self.service.values(), *(dev['SimIdentifier'] for dev in self.case.devices.values())):
            self.assertNotIn(marker, response.text)
        return response.json()

    def selection(self):
        view = self.send('list', confirm=True)
        self.assertEqual(view['profiles'], [dict(slot=i, kind='gsm', primary=i == 1) for i in (1, 2)])
        return dict(self.service, confirm=True, revision=view['revision'], slots=self.slots)

    def wait(self, *states):
        deadline = time.monotonic() + 4
        while True:
            rows = self.send('status')['slots']
            if tuple(row['state'] for row in rows) == states:
                return rows
            if time.monotonic() >= deadline:
                self.fail(str(rows))
            time.sleep(.025)

    def test_strict_selection_consent_and_no_silent_retargeting(self):
        self.launch()
        with patch.object(watch.ProfileReader, '_usb', side_effect=AssertionError):
            self.assertEqual(self.send('status'), dict(revision=None, slots=[]))
            self.send('list', 400, confirm=1)
        old = self.selection()
        fresh = self.selection()
        for change in (dict(confirm=False), dict(port=0), dict(slots=[]), dict(slots=self.slots * 2),
                       *(dict(slots=[dict(self.slots[0], **fields)]) for fields in
                         (dict(slot=True), dict(slot=65), dict(seconds=901), dict(seconds=2),
                          dict(seconds=4.5), dict(resume_seconds=False), dict(max_bytes=4096)))):
            self.send('start', 400, **(fresh | change))
        for change in (dict(host='https://invalid.test'), dict(address='127.0.0.1'), dict(address='10.1.1.1')):
            self.send('start', 409, **(fresh | change))
        self.send('start', 409, **old)
        self.case.active.pop(0)
        self.case.primary = self.case.active[0]
        self.send('start', **fresh)
        self.assertEqual([row['reason'] for row in self.wait('stopped', 'stopped')], ['changed', 'changed'])
        self.send('start', 409, **fresh)
        self.bind.assert_not_called()

    def test_renumbering_then_exact_return_and_two_distinct_replacements(self):
        self.launch()
        self.send('start', **self.selection())
        self.wait('ready', 'ready')
        c = self.case
        c.primary = c.active[1]
        old = c.active.pop(0)
        first, second = self.wait('paused', 'ready')
        self.assertEqual((first['interruptions'], second['interruptions']), (1, 0))
        c.active.append(old)
        restored, _ = self.wait('returned', 'ready')
        self.assertLessEqual(restored['remaining'], first['remaining'])
        c.devices[1]['SimIdentifier'] = '89' + '4' * 17
        self.assertEqual(self.wait('stopped', 'ready')[0]['reason'], 'sim')
        c.primary = c.active[0] = c.devices[2]['ActiveConnection'] = linux.nm._ROOT + '/ActiveConnection/12'
        self.assertEqual(self.wait('stopped', 'stopped')[1]['reason'], 'activation')
        self.assertIsNone(self.panel.thread)
        self.assertIsNone(self.server.app.personal.listener)

    def test_binding_profile_and_sim_failure_are_local(self):
        self.launch()
        self.case.devices[1]['SimIdentifier'] = 'invalid-sim-marker'
        self.send('start', **self.selection())
        self.assertEqual(self.wait('stopped', 'ready')[0]['reason'], 'noSim')
        self.case.devices[2]['Apn'] = 'new.invalid'
        self.assertEqual(self.wait('stopped', 'stopped')[1]['reason'], 'profile')
        self.bind.side_effect = VpnError('mobile_bind_unavailable')
        self.send('start', **self.selection())
        self.assertEqual(self.wait('stopped', 'stopped')[1]['reason'], 'binding')

    def test_expired_review_and_swap_during_initial_binding(self):
        self.launch()
        review = self.selection()
        with patch.object(modems, '_left', return_value=0):
            self.send('start', 409, **review)
        self.bind.assert_not_called()

        def swap(route):
            if route.interface == 'wwan1':
                self.case.devices[1]['SimIdentifier'] = '89' + '4' * 17
            return nullcontext()

        self.bind.side_effect = swap
        self.send('start', **self.selection())
        self.assertEqual(self.wait('stopped', 'ready')[0]['reason'], 'sim')

    def test_stop_does_not_wait_for_pending_read_or_allow_late_results(self):
        self.launch()
        pending, release = threading.Event(), threading.Event()

        def wait(route):
            pending.set()
            release.wait(5)
            return nullcontext()

        self.bind.side_effect = wait
        review = self.selection()
        revision = self.send('start', **review)['revision']
        try:
            self.assertTrue(pending.wait(2))
            self.send('stop', 409, revision=review['revision'])
            self.send('list', 409, confirm=True)
            self.send('stop', revision=revision)
            self.assertEqual(self.wait('stopped', 'stopped')[0]['reason'], 'cancelled')
        finally:
            release.set()
        for link in self.panel.modems.links:
            link.worker.join(2)
            self.assertFalse(link.worker.is_alive())
        self.assertEqual(self.wait('stopped', 'stopped')[1]['reason'], 'cancelled')

    def test_deadlines_including_lost_evidence_and_desktop_shutdown(self):
        self.launch()
        self.slots[0].update(resume_seconds=1)
        self.slots[1].update(seconds=1, resume_seconds=1)
        self.send('start', **self.selection())
        self.wait('ready', 'ready')
        self.case.devices[1]['Ip4Connectivity'] = 1
        self.wait('paused', 'ready')
        self.assertEqual([row['reason'] for row in self.wait('stopped', 'stopped')], ['timeout', 'expired'])
        self.case.devices[1]['Ip4Connectivity'] = 4
        self.send('start', **self.selection())
        self.wait('ready', 'ready')
        network_trust_panel.close(self.server.app)
        self.assertFalse(any(link.worker.is_alive() for link in self.panel.modems.links))
        self.send('status', 409)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_desktop_in_chrome(self):
        from playwright.sync_api import sync_playwright, expect
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop.PlatformObserver, 'start'))
        ready = threading.Event()
        adopt = desktop.DesktopHost.adopt

        def capture(host, server):
            adopt(host, server)
            self.gui = server
            ready.set()

        self.enterContext(patch.object(desktop.DesktopHost, 'adopt', capture))
        worker = self.enterContext(ThreadPoolExecutor(1))
        self.addCleanup(os.umask, os.umask(0o077))
        result = worker.submit(desktop.main, ['--data', str(self.data), '--no-browser', '--no-tray',
                                              '--no-api', '--no-gateway'])
        if not ready.wait(8):
            self.fail(str(result.result(timeout=1)))
        self.addCleanup(result.result, timeout=5)
        self.addCleanup(self.gui.shutdown)
        url = f'http://127.0.0.1:{self.gui.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        page = chrome.new_page(locale='en-US', service_workers='block')
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page.set_default_timeout(7000)
        page.goto(url + '#sources')
        page.once('dialog', lambda dialog: dialog.accept())
        page.get_by_role('button', name='Show VPN setup for this session').click()
        page.locator('#network-trust').get_by_text('Trusted networks', exact=True).click()
        area = page.locator('#usb-modems')
        area.get_by_text('USB modems on Linux', exact=True).click()
        area.get_by_role('button', name='List active USB connections').click()
        for i in range(2):
            area.get_by_role('checkbox').nth(i).check()
        area.get_by_label('Approved HTTPS hostname').fill(self.service['host'])
        area.get_by_label('Approved public IPv4').fill(self.service['address'])
        area.get_by_label('USB #2 · Duration (s)').fill('80')
        start = area.get_by_role('button', name='Check and observe')
        page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.bind.assert_not_called()
        prompts = []
        page.once('dialog', lambda dialog: (prompts.append(dialog.message), dialog.accept()))
        start.click()
        self.assertIn('USB #2 · 80 s total', prompts[0])
        self.assertIn(self.service['host'], prompts[0])
        expect(area).to_contain_text('USB #1 · Locally ready')
        expect(area).to_contain_text('USB #2 · Locally ready')
        self.case.devices[1]['Ip4Connectivity'] = 1
        expect(area).to_contain_text('USB #1 · Interrupted')
        self.case.devices[1]['Ip4Connectivity'] = 4
        expect(area).to_contain_text('Same SIM and activation restored')
        area.get_by_text('USB modems on Linux', exact=True).click()
        expect(start).not_to_be_visible()
        area.get_by_text('USB modems on Linux', exact=True).click()
        expect(area).to_contain_text('Same SIM and activation restored')
        self.case.devices[1]['SimIdentifier'] = '89' + '4' * 17
        expect(area).to_contain_text('SIM changed')
        expect(area).to_contain_text('USB #2 · Locally ready')
        area.get_by_role('button', name='Stop observing').click()
        expect(area).to_contain_text('USB #2 · Stopped')
        for marker in ('wwan1', 'private.invalid', self.case.devices[1]['SimIdentifier'], *self.service.values()):
            self.assertNotIn(marker, area.inner_text())
            for file in self.data.rglob('*'):
                if file.is_file():
                    self.assertNotIn(marker.encode(), file.read_bytes())
