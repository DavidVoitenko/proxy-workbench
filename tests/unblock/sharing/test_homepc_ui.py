"""Chrome against the shipped desktop window for remote home computer access (idea 218)."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class HomePcWindow(unittest.TestCase):
    route = ui.Desktop.route
    open = ui.Desktop.open
    until = ui.Desktop.until
    home = ui.Desktop.home
    way = ui.Desktop.way

    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.folder)
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = os.environ.get('PROXY_WORKBENCH_TEST_CHROME_PATH')
        args = ['--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        if chrome:
            args.extend(['--single-process', '--disable-gpu'])
        self.browser = playwright.chromium.launch(
            channel=None if chrome else 'chrome', executable_path=chrome, headless=True, args=args
        )
        self.addCleanup(self.browser.close)

    def test_desktop(self):
        self.run_flow(1440, 'en')

    def test_narrow(self):
        self.run_flow(390, 'ru')

    def run_flow(self, width, lang):
        from playwright.sync_api import expect
        closed_state = dict(
            enabled=False, running=False, stopped_by_protection=False,
            host_tunnel_ip='10.66.0.1', listen_port=51820,
            counts=dict(pending=0, active=0, revoked=0, expired=0, connected=0),
            peers=[], protection_conflicts=[],
        )
        pending_state = dict(
            enabled=True, running=True, stopped_by_protection=False,
            host_tunnel_ip='10.66.0.1', listen_port=51820,
            counts=dict(pending=1, active=0, revoked=0, expired=0, connected=0),
            peers=[dict(
                peer_id='pr_0123456789abcdef', label='Trip Laptop', preset='single',
                ports=[dict(protocol='tcp', port=3389), dict(protocol='tcp', port=22)],
                full_tunnel=False, state='pending', peer_ip='10.66.0.2',
                created_at=1800000000, invite_expires_at=1800000900, expires_at=1800086400,
                claimed_at=None, ended_at=None, nat=dict(mode='relay_needed'),
                connected=False, live_connections=0, last_seen=None,
            )],
            protection_conflicts=[],
        )
        active_state = dict(
            pending_state,
            counts=dict(pending=0, active=1, revoked=0, expired=0, connected=1),
            peers=[dict(pending_state['peers'][0], state='active', connected=True, live_connections=2)],
        )
        with self.browser.new_context(locale=lang, viewport=dict(width=width, height=890),
                                      service_workers='block') as context:
            self.stub = ui.Stub()
            self.stub.state['tools']['homepc'] = closed_state
            self.stub.replies['homepc.status'] = lambda _b: dict(ok=True, **self.stub.state['tools']['homepc'])
            self.stub.replies['homepc.preview'] = dict(
                ok=True, confirm='pconf_sample_token',
                ports=[dict(protocol='tcp', port=3389), dict(protocol='tcp', port=22)],
                ttl_seconds=86400, nat=dict(mode='relay_needed'),
                closed_scope=['other_ports', 'home_network', 'internet'],
                protection_conflicts=[],
            )
            def on_enable(_b):
                self.stub.state['tools']['homepc'] = pending_state
                return dict(ok=True, ticket='pinv_synthetic_0001', peer_id='pr_0123456789abcdef', status=pending_state)
            def on_claim(_b):
                self.stub.state['tools']['homepc'] = active_state
                return dict(
                    ok=True,
                    client_wg='[Interface]\nPrivateKey = synthetic\nAddress = 10.66.0.2/32\n',
                    qr_svg=ui.QR,
                    status=active_state,
                )
            def on_stop(_b):
                self.stub.state['tools']['homepc'] = closed_state
                return dict(ok=True, revoked_count=1, status=closed_state)
            self.stub.replies['homepc.enable'] = on_enable
            self.stub.replies['homepc.claim'] = on_claim
            self.stub.replies['homepc.stop'] = on_stop

            context.route('**/*', self.route)
            context.add_init_script(
                f"if (location.hostname === '127.0.0.1') localStorage.setItem('proxy-workbench-lang','{lang}')"
            )
            self.page = context.new_page()
            self.page.set_default_timeout(10000)
            failures = []
            self.page.on('pageerror', lambda error: failures.append(str(error)))

            self.home()
            self.page.locator('#ob-home-ways').click()
            trigger = self.page.locator('#ob-homepc-open')
            expect(trigger).to_be_visible()
            self.assertNotIn('homepc.preview', self.stub.actions())
            self.assertNotIn('homepc.enable', self.stub.actions())
            trigger.click()

            box = self.page.locator('#ob-homepc')
            expect(box).to_be_visible()
            box.locator('#ob-homepc-files > summary').click()       # The files are the second way.
            expect(box.locator('#ob-homepc-status')).to_contain_text('Доступ закрыт' if lang == 'ru' else 'Access is closed')
            expect(box.locator('#ob-homepc-active')).to_be_hidden()

            box.locator('#ob-homepc-s-desktop').check()
            box.locator('#ob-homepc-s-files').check()
            box.locator('#ob-homepc-label').fill('Trip Laptop')
            box.locator('#ob-homepc-preview').click()

            review = box.locator('#ob-homepc-review')
            expect(review).to_be_visible()
            expect(review).to_contain_text('TCP 3389, TCP 22')
            box.locator('#ob-homepc-enable').click()

            expect(box.locator('#ob-homepc-invite')).to_be_visible()
            expect(box.locator('#ob-homepc-ticket-code')).to_have_text('pinv_synthetic_0001')
            box.locator('#ob-homepc-claim-now').click()

            expect(box.locator('#ob-homepc-client')).to_be_visible()
            client_code = box.locator('#ob-homepc-client-code')
            self.assertEqual(client_code.evaluate('el => el.tagName'), 'PRE')
            self.assertEqual(client_code.evaluate('el => getComputedStyle(el).whiteSpace'), 'pre-wrap')
            qr = box.locator('#ob-homepc-qr img')
            expect(qr).to_be_visible()
            self.assertTrue(qr.evaluate('img => img.complete && img.naturalWidth > 0'))
            expect(box.locator('#ob-homepc-ticket-code')).to_have_text('')
            expect(box.locator('#ob-homepc-active')).to_be_visible()
            expect(box.locator('#ob-homepc-list')).to_contain_text('Trip Laptop')
            expect(box.locator('#ob-homepc-list')).to_contain_text('Подключено сейчас (2)' if lang == 'ru' else 'Connected now (2)')
            # Ensure homepc is NOT duplicated inside #ob-others.
            self.assertEqual(self.page.locator('#ob-others [data-ob-open="homepc"]').count(), 0)

            box.locator('#ob-homepc-client-hide').click()
            expect(box.locator('#ob-homepc-client-code')).to_have_text('')
            expect(box.locator('#ob-homepc-client')).to_be_hidden()

            # Verify no-QR fallback message is visible when qr_svg is None.
            self.stub.replies['homepc.claim'] = lambda _b: (
                self.stub.state['tools'].__setitem__('homepc', active_state) or dict(
                    ok=True,
                    client_wg='[Interface]\nPrivateKey = synthetic_noqr\nAddress = 10.66.0.2/32\n',
                    qr_svg=None,
                    status=active_state,
                )
            )
            box.locator('#ob-homepc-claim-fold > summary').click()
            box.locator('#ob-homepc-claim-input').fill('pinv_synthetic_noqr')
            box.locator('#ob-homepc-claim-form button[type="submit"]').click()
            expect(box.locator('#ob-homepc-no-qr')).to_be_visible()
            box.locator('#ob-homepc-client-hide').click()
            expect(box.locator('#ob-homepc-no-qr')).to_be_hidden()

            self.assert_fits(box, width)
            box.locator('#ob-homepc-stop').click()
            expect(box.locator('#ob-homepc-active')).to_be_hidden()
            expect(box.locator('#ob-homepc-status')).to_contain_text('Доступ закрыт' if lang == 'ru' else 'Access is closed')
            self.assertEqual(failures, [])

    def assert_fits(self, locator, width):
        overflow = self.page.evaluate('() => document.documentElement.scrollWidth > window.innerWidth + 1')
        self.assertFalse(overflow, f'horizontal overflow at width {width}')
