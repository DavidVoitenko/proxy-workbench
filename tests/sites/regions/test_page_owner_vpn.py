"""Offline tests for page_owner_vpn (idea-206: clean access, one-time check, endless loop, block)."""
import asyncio
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as program
from proxy_workbench.sites.regions import page_countries as pages, page_owner_vpn
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = 'http://owner.example/'
PIN = '8.8.8.8'
OK_HTML = '<html><title>Welcome</title><body><main>' + ('Real page content. ' * 30) + '</main></body></html>'
CHAL_HTML = '<html><title>Just a moment...</title><body>Verify you are human</body></html>'
BLOCK_HTML = '<html><title>Access denied</title><body>VPN detected. Please disable your VPN to continue.</body></html>'
META_LOOP = '<html><meta http-equiv="refresh" content="0;url=http://owner.example/">Verify you are human</html>'


class PageOwnerVpnTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_meta_refresh_and_vpn_block_detection(self):
        self.assertEqual(
            page_owner_vpn.extract_meta_refresh('<meta http-equiv="refresh" content="1;url=/next">', URL),
            'http://owner.example/next',
        )
        # Cross-origin and HTTPS downgrade must be refused.
        self.assertEqual(
            page_owner_vpn.extract_meta_refresh('<meta http-equiv="refresh" content="0;url=https://evil.example/">', URL),
            '',
        )
        self.assertEqual(
            page_owner_vpn.extract_meta_refresh('<meta http-equiv="refresh" content="0;url=http://owner.example/">',
                                                'https://owner.example/'),
            '',
        )
        self.assertTrue(page_owner_vpn.detect_vpn_block(403, {}, BLOCK_HTML, 'Access denied'))
        self.assertTrue(page_owner_vpn.detect_vpn_block(451, {}, '', ''))
        self.assertFalse(page_owner_vpn.detect_vpn_block(200, {}, OK_HTML, 'Welcome'))

    def test_challenge_once_vs_loop_vs_block_vs_429(self):
        scenarios = {
            'open': ([dict(reason=None, status=200, headers={}, html=OK_HTML, path='/', url=URL, redirect_loop=False)],
                     'open', 1, False),
            'once': ([dict(reason=None, status=403, headers={'set-cookie': 'chk=1; Path=/'}, html=CHAL_HTML,
                           path='/', url=URL, redirect_loop=False),
                      dict(reason=None, status=200, headers={}, html=OK_HTML, path='/', url=URL, redirect_loop=False)],
                     'challenge_once', 2, False),
            'loop': ([dict(reason=None, status=403, headers={'set-cookie': 'chk=1'}, html=CHAL_HTML,
                           path='/', url=URL, redirect_loop=False),
                      dict(reason=None, status=403, headers={}, html=CHAL_HTML,
                           path='/', url=URL, redirect_loop=False)],
                     'challenge_loop', 2, True),
            'meta_loop': ([dict(reason=None, status=403, headers={}, html=META_LOOP,
                                path='/', url=URL, redirect_loop=False)],
                          'challenge_loop', 1, True),
            'redirect_loop': ([dict(reason='captcha', status=302, headers={'cf-mitigated': 'challenge'},
                                    html='', path='/', url=URL, redirect_loop=True)],
                              'challenge_loop', 1, True),
            'blocked': ([dict(reason=None, status=403, headers={}, html=BLOCK_HTML,
                              path='/', url=URL, redirect_loop=False)],
                        'blocked', 1, False),
            'rate_limited': ([dict(reason=None, status=429, headers={}, html='Too many requests',
                                   path='/', url=URL, redirect_loop=False)],
                             'rate_limited', 1, False),
        }
        for name, (responses, exp_verdict, exp_probes, exp_loop) in scenarios.items():
            with self.subTest(name=name):
                seen_cookies = []
                seq = iter(responses)

                async def fake_probe(proxy, url, pin, *, cookie_header='', direct=False, timeout=12, robots_gate=None):
                    seen_cookies.append(cookie_header)
                    return next(seq)

                with patch.object(page_owner_vpn, '_single_probe', side_effect=fake_probe):
                    res = asyncio.run(page_owner_vpn._probe_with_followup('http://8.8.8.8:8080', URL, PIN))
                self.assertEqual(res['verdict'], exp_verdict)
                self.assertEqual(res['probes'], exp_probes)
                self.assertEqual(res['loop_detected'], exp_loop)
                if name == 'once':
                    self.assertEqual(seen_cookies, ['', 'chk=1'])

    def test_compare_direct_is_off_by_default_and_works_when_enabled(self):
        direct_calls = []

        async def fake_probe(proxy, url, pin, *, cookie_header='', direct=False, timeout=12, robots_gate=None):
            direct_calls.append(direct)
            if direct:
                return dict(reason=None, status=200, headers={}, html=OK_HTML, path='/', url=URL, redirect_loop=False)
            return dict(reason=None, status=403, headers={}, html=BLOCK_HTML, path='/', url=URL, redirect_loop=False)

        with (patch.object(pages.sources, '_source_addresses', return_value=(None, None, 80, [PIN])),
              patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'),
              patch.object(page_owner_vpn, '_single_probe', side_effect=fake_probe)):
            off_res = asyncio.run(page_owner_vpn.check_owner_vpn(URL, ['DE'], {'DE': ['http://8.8.8.8:8080']}))
            self.assertIsNone(off_res['direct'])
            self.assertNotIn(True, direct_calls)
            self.assertIn('compare_direct_hint', off_res['advice'])
            self.assertEqual(off_res['verdict'], 'blocked')

            on_res = asyncio.run(page_owner_vpn.check_owner_vpn(
                URL, ['DE'], {'DE': ['http://8.8.8.8:8080']}, compare_direct=True,
            ))
            self.assertTrue(on_res['direct']['opened'])
            self.assertIn('geo_diff', on_res['advice'])

    def test_api_and_cli_owner_vpn(self):
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)

        async def fake_probe(proxy, url, pin, *, cookie_header='', direct=False, timeout=12, robots_gate=None):
            return dict(reason=None, status=200, headers={}, html=OK_HTML, path='/', url=URL, redirect_loop=False)

        with (patch.object(pages, 'collection', return_value={'FR': ['http://8.8.8.8:8080']}),
              patch.object(pages.sources, '_source_addresses', return_value=(None, None, 80, [PIN])),
              patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'),
              patch.object(page_owner_vpn, '_single_probe', side_effect=fake_probe)):
            reply = fixture.client.post('/api/page-from-countries', json=dict(action='owner_vpn', url=URL))
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['verdict'], 'ok')
            with redirect_stdout(io.StringIO()) as out:
                code = program.main(['page-from-countries', '--url', URL, '--data', str(self.home), '--owner-vpn'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())['verdict'], 'ok')


if __name__ == '__main__':
    unittest.main()
