"""One private IPv6 batch with two independently verified HTTPS resources."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal, check_ipv6 as ipv6
from proxy_workbench.base import secrets
from tests.sites import test_ipv6_pair197 as paired


SITE = 'https://echo.example.test:8443/health'
IP = '3ffe:2::3'
ECHO = ipv6.PEER_FAMILY[6]


class SiteAndEcho(unittest.TestCase):
    setUp = paired.FamilyPair.setUp
    _serve = paired.FamilyPair._serve
    access = paired.FamilyPair.access

    def cli(self, expected, *, site=SITE, site_ip=IP, echo=paired.URL, echo_ip=paired.IP,
            consent=None, trust=True):
        args = ['ipv6-pair', 'site', '--data', str(self.home), '--input', str(self.input),
                '--target', site, '--ipv6', site_ip, '--echo', echo, '--echo-ipv6', echo_ip,
                '--confirm-owned', *(consent if consent is not None else (site, site_ip, echo, echo_ip))]
        if trust:
            args.append('--trust-proxies')
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(args)
        result = out.getvalue() + err.getvalue()
        self.assertEqual(code, expected, result)
        self.assertFalse((out if code == 2 else err).getvalue())
        for marker in ('hidden-', 'proxy.invalid', 'example.test', paired.IP, IP, str(self.home), 'private-body'):
            self.assertNotIn(marker, result)
        self.assertEqual(set(secrets._SESSIONS), self.sessions)
        self.assertFalse((self.home / personal.PRIVATE_DB).exists())
        return json.loads(result)

    def test_select_independent_matches_and_intersection_in_input_order(self):
        server = self._serve([(200, ECHO), (200, b'private-body'),
                              (200, ipv6.PEER_FAMILY[4]), (200, ECHO),
                              (200, ECHO), (404, b'')])
        self.access(server, rows=3)
        report = self.cli(1)
        self.assertEqual(report['matching_lines'], dict(exit_ipv4=[2], exit_ipv6=[1, 3],
                                                        target_ipv6=[1, 2], both_ipv6=[1]))
        self.assertEqual(report['limits']['requests'], 6)
        self.assertEqual(self.lookup.await_count, 3)
        self.assertEqual([dest for dest, _ in server.tunnels], [f'[{paired.IP}]:8443', f'[{IP}]:8443'] * 3)
        self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'] * 3)
        self.assertEqual(self.sni, ['echo.example.test'] * 6)
        for _, headers in server.requests:
            self.assertEqual(headers['Host'], 'echo.example.test:8443')
            self.assertNotIn('Proxy-Authorization', headers)
        first, second, third = report['rows']
        self.assertEqual(first['network'], 'same')
        self.assertIsNone(second['ipv6']['exit_family'])
        self.assertIsNone(third['ipv6']['target_family'])
        self.assertEqual([x['ipv6']['http_status'] for x in report['rows']], [200, 200, 404])

    def test_site_refusal_stops_remaining_lines_but_keeps_the_echo(self):
        server = self._serve([(200, ECHO), (403, b'')])
        self.access(server, rows=2)
        report = self.cli(3)
        self.assertEqual(report['stop_reason'], 'TARGET_UNAVAILABLE')
        self.assertEqual(report['matching_lines']['exit_ipv6'], [1])
        self.assertEqual(report['rows'][0]['ipv6']['http_status'], 403)
        self.assertEqual(report['rows'][1]['echo']['result'], 'missing')
        self.assertEqual(len(server.requests), 2)

    def test_bad_echo_does_not_hide_site_or_borrow_its_answer(self):
        server = self._serve([(200, b'private-body'), (200, ECHO), (200, ECHO), (200, b'ok')])
        self.access(server)
        report = self.cli(3)
        self.assertEqual(report['matching_lines'], dict(exit_ipv4=[], exit_ipv6=[], target_ipv6=[1], both_ipv6=[]))
        self.assertEqual(self.cli(0)['matching_lines']['both_ipv6'], [1])

    def test_tls_failure_and_service_pause(self):
        server = self._serve([(200, ECHO), (429, b'')])
        self.access(server)
        report = self.cli(3, site=SITE.replace('echo.', 'wrong.'))
        self.assertEqual(report['matching_lines']['exit_ipv6'], [1])
        self.assertEqual(report['matching_lines']['target_ipv6'], [])
        self.assertEqual(self.sni, ['echo.example.test', 'wrong.example.test'])
        self.access(server, rows=2)
        report = self.cli(3)
        self.assertEqual(report['stop_reason'], 'RATE_LIMITED')
        self.assertEqual(report['rows'][0]['ipv6']['result'], 'missing')
        self.assertEqual(report['rows'][1]['echo']['result'], 'missing')
        self.assertEqual(len(server.requests), 2)

    def test_mismatched_network_never_enters_selection(self):
        server = self._serve([(200, ECHO), (200, b'ok')])
        self.access(server, rows=2)
        with patch.object(ipv6.local_network, 'route_addresses', side_effect=[(), (), ('changed',), (), ()]):
            report = self.cli(3)
        self.assertEqual(report['stop_reason'], 'network_changed')
        self.assertEqual(report['rows'][0]['network'], 'changed')
        self.assertFalse(any(report['matching_lines'].values()))
        self.assertEqual(len(server.requests), 2)

    def test_both_pins_and_consent_are_checked_before_proxy_dns(self):
        for kwargs in (dict(site_ip='::1'), dict(echo_ip='::ffff:' + paired.V4),
                       dict(site=paired.URL), dict(echo=paired.URL + '?private'),
                       dict(site='https://proxy.invalid/health'), dict(echo='http://echo.example.test/ip'),
                       dict(trust=False), dict(consent=[SITE, paired.IP, paired.URL, IP])):
            with self.subTest(kwargs=kwargs):
                self.cli(2, **kwargs)
        for rule in (IP, paired.IP, 'https://echo.example.test:8443', '3ffe:2::/64'):
            (self.home / 'denylist.txt').write_text(rule)
            self.assertEqual(self.cli(2)['error'], 'target_denied')
        self.lookup.assert_not_called()
