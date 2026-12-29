"""The panel "Exit through your home" in Chrome, against a stub. No router and no core."""
from __future__ import annotations

import os
from pathlib import Path
import unittest

from proxy_workbench.unblock.sharing import share
from tests.unblock.servers import test_unblock_ui as base


SHOTS = os.environ.get('PROXY_WORKBENCH_HOME_EXIT_SHOTS')
NETWORK = dict(ok=True, router=True, opens=True, ipv6=True, address='9.9.9.7', computer='192.168.7.5', port=8443)
CODE = dict(device='g1', name='My phone', link='vless://one', invite='vless://one\nhysteria2://two', qr_svg=share.qr_svg('vless://one'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class HomeExitTests(unittest.TestCase):
    setUp, route, until, last, home, open = (getattr(base.Desktop, name) for name in ('setUp', 'route', 'until', 'last', 'home', 'open'))

    def shot(self, name):
        if SHOTS:
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=str(Path(SHOTS) / f'{name}.png'))

    def test_the_whole_way(self):
        from playwright.sync_api import expect
        tools = self.stub.state['tools']
        tools['homeexit'] = dict(running=False, waiting=False)
        devices = [dict(id='g1', name='My phone', online=False, used=0, seen=None, away=False, outdated=False)]

        def start(body):
            tools['homeexit'] = dict(running=True, waiting=False, phase='running', online=0, vpn=False, only_ipv6=False, by_hand=False,
                                     autostart=False, used=0, away=False, devices=devices)
            return dict(ok=True, code=CODE)

        def stop(body):
            tools['homeexit'] = dict(running=False, waiting=False)
            return dict(ok=True)
        self.stub.replies.update({
            'homeexit.saved': dict(ok=True, devices=[], forwarded=False, autostart=False, host=None),
            'homeexit.check': dict(NETWORK, state='by_hand', why=None, opens=False, ipv6=False),
            'homeexit.preview': dict(ok=True, confirm='token', router=['443/tcp'], computer=['50000/tcp'], devices=['My phone']),
            'homeexit.start': start, 'homeexit.stop': stop})
        self.home()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-experts > summary').click()
        self.page.locator('#ob-ways [data-ob-open=homeexit]').click()
        area = self.page.locator('#ob-homeexit')
        expect(area.locator('#ob-homeexit-form')).to_be_hidden()
        # Verify the progress bar and Cancel button slot inside #ob-homeexit are wired.
        self.stub.steps = 99
        self.stub.replies['homeexit.check'] = lambda body: self.stub.job('homeexit.check', lambda: None, dict(NETWORK, state='by_hand', why=None, opens=False, ipv6=False))
        def cancel_job(body):
            for job in self.stub.state['jobs']:
                if job['id'] == body['job']:
                    job.update(state='cancelled', code='cancelled')
            return dict(ok=True)
        self.stub.replies['cancel'] = cancel_job
        area.locator('#ob-homeexit-check').click()
        job_box = area.locator('[data-ob-job]')
        expect(job_box).to_be_visible()
        expect(job_box.locator('button')).to_be_visible()
        job_box.locator('button').click()
        expect(job_box).to_be_hidden()
        expect(area.locator('#ob-homeexit-message')).to_contain_text('cancelled', ignore_case=True)
        self.stub.replies['homeexit.check'] = dict(NETWORK, state='by_hand', why=None, opens=False, ipv6=False)
        area.locator('#ob-homeexit-check').click()
        expect(area.locator('#ob-homeexit-verdict')).to_contain_text('open port 8443 (TCP and UDP) there for this computer, 192.168.7.5')
        self.shot('home-exit-1')
        # The box is a condition here, so the browser keeps the form.
        area.locator('#ob-homeexit-form [type=submit]').click()
        self.assertNotIn('homeexit.preview', self.stub.actions())
        self.stub.replies['homeexit.check'] = dict(NETWORK, state='ready', why=None)
        area.locator('#ob-homeexit-check').click()
        expect(area.locator('#ob-homeexit-verdict')).to_contain_text('can be reached from outside')
        expect(area.locator('#ob-homeexit-myself-box')).to_be_hidden()
        area.locator('#ob-homeexit-name').fill('My phone')
        area.locator('#ob-homeexit-form [type=submit]').click()
        expect(area.locator('#ob-homeexit-ports')).to_contain_text('443/tcp')
        self.shot('home-exit-2')
        area.locator('#ob-homeexit-start').click()
        expect(area.locator('#ob-homeexit-code img')).to_be_visible()
        self.assertEqual(self.last('homeexit.start')['confirm'], 'token')
        expect(area.locator('#ob-homeexit-notes')).to_contain_text('No device has come from outside yet')
        self.shot('home-exit-3')
        devices[0].update(online=True, away=True, used=2_000_000)
        tools['homeexit'].update(online=1, away=True)
        expect(area.locator('#ob-homeexit-notes')).to_contain_text('Checked from outside', timeout=15_000)
        expect(area.locator('#ob-homeexit-list')).to_contain_text('My phone')
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        area.locator('#ob-homeexit-stop').click()
        expect(area.locator('#ob-homeexit-code')).to_be_hidden()
        expect(area.locator('#ob-homeexit-setup')).to_be_visible()
