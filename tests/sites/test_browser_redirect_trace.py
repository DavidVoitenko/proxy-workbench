"""Opt-in Chrome loopback tests for redirect tracing in browser_check."""
import json
import os
import unittest

from proxy_workbench.sites import browser_check
from tests.support.offline_guard import offline_network
from tests.sites.test_browser_check import DOMAIN, _start_http_proxy_fixture


def _assert_step_types(testcase, steps):
    testcase.assertIsInstance(steps, list)
    for step in steps:
        testcase.assertIsInstance(step, dict)
        testcase.assertEqual(set(step), {'status', 'path', 'location'})
        testcase.assertIs(type(step['status']), int)
        testcase.assertIs(type(step['path']), str)
        testcase.assertTrue(step['location'] is None or type(step['location']) is str)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ChromeRedirectTraceTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))

    def _fixture(self, routes):
        server, thread, seen = _start_http_proxy_fixture(routes)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port, seen

    def _same_origin_routes(self):
        final_html = (
            b'<!doctype html><html><body><div id="done"></div>'
            b'<script>fetch("/sub-redir").catch(function(){}).then(function(){'
            b'document.getElementById("done").textContent="ready-ok";});</script>'
            b'</body></html>'
        )
        return {
            'http://shop.invalid/start?tok=secret-q': (
                302, {'Location': '/sub/../mid?step=secret-step#secret-frag'}, b''
            ),
            'http://shop.invalid/mid?step=secret-step': (
                301, {'Location': 'http://shop.invalid/final?done=secret-done#secret-frag'}, b''
            ),
            'http://shop.invalid/final?done=secret-done': (
                200, {'Content-Type': 'text/html'}, final_html
            ),
            'http://shop.invalid/sub-redir': (302, {'Location': '/sub-target'}, b''),
            'http://shop.invalid/sub-target': (200, {'Content-Type': 'application/json'}, b'{}'),
        }

    def test_trace_redirects_canonical_paths_cross_origin_and_subresources(self):
        p_same, seen_same = self._fixture(self._same_origin_routes())
        p_ext, seen_ext = self._fixture({
            'http://shop.invalid/start?tok=secret-q': (
                302, {'Location': 'http://other.invalid/ext-secret?p=1#secret-frag'}, b''
            ),
        })
        p_userinfo, seen_userinfo = self._fixture({
            'http://shop.invalid/start?tok=secret-q': (
                302, {'Location': 'http://user:secret-user@shop.invalid/priv-secret'}, b''
            ),
        })
        p_direct, seen_direct = self._fixture({
            'http://shop.invalid/start?tok=secret-q': (
                200, {'Content-Type': 'text/html'},
                b'<!doctype html><html><body><div id="done">ready-ok</div></body></html>',
            ),
        })

        report = browser_check.run(
            url='http://shop.invalid/start?tok=secret-q',
            domain=DOMAIN,
            confirm_owner=DOMAIN,
            ready_selector='#done',
            ready_text='ready-ok',
            ports=[p_same, p_ext, p_userinfo, p_direct],
            delay_ms=0,
            timeout=10.0,
            now=1_800_000_000,
            trace_redirects=True,
            _allow_test_http_invalid=True,
        )
        r_same, r_ext, r_userinfo, r_direct = report['results']

        self.assertEqual(r_same['code'], 'ok')
        _assert_step_types(self, r_same['redirects'])
        self.assertEqual(r_same['redirects'], [
            {'status': 302, 'path': '/start', 'location': '/mid'},
            {'status': 301, 'path': '/mid', 'location': '/final'},
        ])
        self.assertIn('http://shop.invalid/sub-redir', seen_same)
        self.assertIn('http://shop.invalid/sub-target', seen_same)

        for row, seen in ((r_ext, seen_ext), (r_userinfo, seen_userinfo)):
            self.assertEqual(row['code'], 'third_party_redirect')
            self.assertGreaterEqual(row['blocked']['redirect'], 1)
            _assert_step_types(self, row['redirects'])
            self.assertEqual(row['redirects'], [{'status': 302, 'path': '/start', 'location': None}])
            self.assertEqual(seen, ['http://shop.invalid/start?tok=secret-q'])

        self.assertEqual(r_direct['code'], 'ok')
        self.assertEqual(r_direct['redirects'], [])
        self.assertEqual(seen_direct, ['http://shop.invalid/start?tok=secret-q'])

        serialized = json.dumps(report)
        for leak in (
            'shop.invalid', 'other.invalid', '127.0.0.1',
            str(p_same), str(p_ext), str(p_userinfo), str(p_direct),
            'secret-q', 'secret-step', 'secret-done', 'secret-frag',
            'ext-secret', 'secret-user', 'priv-secret', 'sub-redir', 'sub-target',
            '#done', 'ready-ok',
        ):
            self.assertNotIn(leak, serialized)

    def test_default_run_omits_redirects_and_makes_no_extra_requests(self):
        p_same_plain, seen_plain = self._fixture(self._same_origin_routes())
        p_same_traced, seen_traced = self._fixture(self._same_origin_routes())

        kwargs = dict(
            url='http://shop.invalid/start?tok=secret-q',
            domain=DOMAIN,
            confirm_owner=DOMAIN,
            ready_selector='#done',
            ready_text='ready-ok',
            delay_ms=0,
            timeout=10.0,
            now=1_800_000_000,
            _allow_test_http_invalid=True,
        )
        plain = browser_check.run(ports=[p_same_plain], **kwargs)
        traced = browser_check.run(ports=[p_same_traced], trace_redirects=True, **kwargs)

        self.assertEqual(plain['results'][0]['code'], 'ok')
        self.assertNotIn('redirects', plain['results'][0])
        self.assertIn('redirects', traced['results'][0])
        self.assertEqual(seen_plain, seen_traced)

        serialized = json.dumps(plain)
        for leak in ('shop.invalid', str(p_same_plain), '/start', '/mid', '/final', 'secret-q', 'ready-ok'):
            self.assertNotIn(leak, serialized)


if __name__ == '__main__':
    unittest.main()
