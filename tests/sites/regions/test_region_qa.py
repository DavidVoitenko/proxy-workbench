"""Regional QA verification. Fake echoes and a loopback fake proxy only; nothing leaves 127.0.0.1."""
import ipaddress
import json
from pathlib import Path
import socket
import socketserver
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.sites.regions import qa as region_qa
from tests.support.offline_guard import offline_network


def ip(text):
    return ipaddress.ip_address(text)


# Synthetic ranges for the tests only. Real data comes from the user's local DB-IP file.
DB = geoip.CountryDB([(ip('5.9.0.0'), ip('5.9.255.255'), 'DE'),
                      (ip('23.0.0.0'), ip('23.0.0.255'), 'US'),
                      (ip('2a01:4f8::'), ip('2a01:4f8:ffff:ffff:ffff:ffff:ffff:ffff'), 'DE')])
ECHO = 'https://echo.example.test/ip'


def profile(*ports, host='127.0.0.1'):
    return {'schema': 1, 'host': host, 'ports': list(ports) or [{'name': 'de', 'port': 8901, 'country': 'DE'}]}


class FakeEcho:
    """Answers per port with queued (status, body) pairs and records every call."""

    def __init__(self, answers):
        self.answers = {port: list(items) for port, items in answers.items()}
        self.calls = []

    def __call__(self, port, url, timeout):
        self.calls.append((port, url))
        answer = self.answers[port].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class Base(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))


class ProfileTests(Base):
    def test_valid_profile(self):
        entries = region_qa.parse_profile(profile({'name': 'de', 'port': 8901, 'country': 'DE'},
                                                  {'name': 'us-east', 'port': 8902, 'country': 'US'}))
        self.assertEqual([(e.name, e.port, e.country) for e in entries], [('de', 8901, 'DE'), ('us-east', 8902, 'US')])
        self.assertEqual(entries[0].proxy_url, 'http://127.0.0.1:8901')

    def test_rejects_anything_but_exact_loopback(self):
        for host in ('0.0.0.0', 'localhost', '::1', '127.0.0.2', '10.0.0.5', ' 127.0.0.1'):
            with self.subTest(host=host), self.assertRaises(region_qa.RegionQAError) as caught:
                region_qa.parse_profile(profile(host=host))
            self.assertEqual(caught.exception.code, 'host_not_loopback')

    def test_rejects_malformed_entries(self):
        bad = [
            {'name': 'de', 'port': 8901, 'country': 'de'},
            {'name': 'de', 'port': 8901, 'country': 'ZZ'},
            {'name': 'de', 'port': 8901, 'country': 'DEU'},
            {'name': 'de', 'port': True, 'country': 'DE'},
            {'name': 'de', 'port': '8901', 'country': 'DE'},
            {'name': 'de', 'port': 0, 'country': 'DE'},
            {'name': 'de', 'port': 70000, 'country': 'DE'},
            {'name': 'de pass=x', 'port': 8901, 'country': 'DE'},
            {'name': 'de', 'port': 8901, 'country': 'DE', 'host': '1.2.3.4'},
            {'name': 'de', 'port': 8901},
        ]
        for item in bad:
            with self.subTest(item=item), self.assertRaises(region_qa.RegionQAError):
                region_qa.parse_profile(profile(item))
        for doc in ({'schema': 2, 'host': '127.0.0.1', 'ports': [{'name': 'a', 'port': 1, 'country': 'DE'}]},
                    {'schema': 1, 'host': '127.0.0.1', 'ports': []},
                    {'schema': 1, 'host': '127.0.0.1', 'ports': [], 'echo': ECHO}, [], None):
            with self.subTest(doc=doc), self.assertRaises(region_qa.RegionQAError):
                region_qa.parse_profile(doc)

    def test_rejects_duplicates(self):
        for second in ({'name': 'de', 'port': 8902, 'country': 'DE'}, {'name': 'de2', 'port': 8901, 'country': 'DE'}):
            with self.subTest(second=second), self.assertRaises(region_qa.RegionQAError) as caught:
                region_qa.parse_profile(profile({'name': 'de', 'port': 8901, 'country': 'DE'}, second))
            self.assertEqual(caught.exception.code, 'duplicate_entry')

    def test_load_profile_file(self):
        path = self.home / 'qa.json'
        path.write_text(json.dumps(profile()), encoding='utf-8')
        self.assertEqual(region_qa.load_profile(path)[0].port, 8901)
        link = self.home / 'link.json'
        link.symlink_to(path)
        for target, code in ((link, 'profile_missing'), (self.home / 'none.json', 'profile_missing')):
            with self.assertRaises(region_qa.RegionQAError) as caught:
                region_qa.load_profile(target)
            self.assertEqual(caught.exception.code, code)
        path.write_text('{broken', encoding='utf-8')
        with self.assertRaises(region_qa.RegionQAError) as caught:
            region_qa.load_profile(path)
        self.assertEqual(caught.exception.code, 'invalid_profile')

    def test_configured_groups(self):
        with self.assertRaises(region_qa.RegionQAError) as caught:
            region_qa.configured_groups(self.home)
        self.assertEqual(caught.exception.code, 'group_ports_missing')
        (self.home / 'group-ports.json').write_text(json.dumps({'schema': 1, 'groups': [
            {'port': 8901, 'country': 'DE'}, {'port': 8902, 'country': ''}]}), encoding='utf-8')
        self.assertEqual(region_qa.configured_groups(self.home), {8901: 'DE', 8902: ''})
        (self.home / 'group-ports.json').write_text('{"schema": 1}', encoding='utf-8')
        with self.assertRaises(region_qa.RegionQAError) as caught:
            region_qa.configured_groups(self.home)
        self.assertEqual(caught.exception.code, 'group_ports_invalid')

    def test_echo_must_be_explicit_https_without_credentials(self):
        self.assertEqual(region_qa.validate_echo_url('https://echo.example.test:8443/ip?f=json'),
                         ('echo.example.test', 8443, '/ip?f=json'))
        for url, code in ((None, 'echo_required'), ('', 'echo_required'), ('http://echo.example.test/', 'echo_not_https'),
                          ('https://u:p@echo.example.test/', 'echo_invalid'), ('https:///ip', 'echo_not_https'),
                          ('https://echo.example.test/#x', 'echo_invalid')):
            with self.subTest(url=url), self.assertRaises(region_qa.RegionQAError) as caught:
                region_qa.validate_echo_url(url)
            self.assertEqual(caught.exception.code, code)

    def test_parse_echo(self):
        self.assertEqual(region_qa.parse_echo(b'5.9.1.2\n'), '5.9.1.2')
        self.assertEqual(region_qa.parse_echo(b'{"ip": "2a01:4f8::1"}'), '2a01:4f8::1')
        self.assertEqual(region_qa.parse_echo(b'::ffff:5.9.1.2'), '5.9.1.2')
        for body, reason in ((b'{"ip":"5.9.1.2","origin":"5.9.1.3"}', 'echo_body_invalid'),
                             (b'{"ip":"5.9.1.2","ip":"5.9.1.2"}', 'echo_body_invalid'),
                             (b'224.0.0.10', 'echo_ip_not_public'), (b'2a01:4f8::1%en0', 'echo_body_invalid'),
                             (b'{"a":' + b'[' * 1600, 'echo_body_invalid'),
                             (b'127.0.0.1', 'echo_ip_not_public'), (b'192.168.1.5', 'echo_ip_not_public'),
                             (b'<html>', 'echo_body_invalid'), (b'{"addr": "5.9.1.2"}', 'echo_body_invalid'),
                             (b'\xff', 'echo_body_invalid'), (b'1' * 5000, 'echo_body_invalid')):
            with self.subTest(body=body[:20]), self.assertRaises(region_qa.EchoFailure) as caught:
                region_qa.parse_echo(body)
            self.assertEqual(caught.exception.reason, reason)


class VerifierTests(Base):
    entries = region_qa.parse_profile(profile({'name': 'de', 'port': 8901, 'country': 'DE'},
                                              {'name': 'us', 'port': 8902, 'country': 'US'}))

    def verifier(self, echo, *, open_ports=(8901, 8902), **kwargs):
        self.connects = []

        def connect(port, timeout):
            self.connects.append(port)
            return port in open_ports
        kwargs.setdefault('echo_url', ECHO)
        kwargs.setdefault('country_db', DB)
        return region_qa.RegionVerifier(self.entries, fetch=echo, connect=connect, **kwargs)

    def test_verified_and_mismatch(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(200, b'{"ip": "5.9.3.4"}')]})
        de, us = self.verifier(echo).run()
        self.assertEqual((de.status, de.reason, de.observed_country), ('verified', 'ok', 'DE'))
        self.assertEqual((us.status, us.reason, us.observed_country), ('unverified', 'country_mismatch', 'DE'))
        self.assertEqual(echo.calls, [(8901, ECHO), (8902, ECHO)])
        point = region_qa.endpoint(de)
        self.assertEqual((point.country, point.proxy_url), ('DE', 'http://127.0.0.1:8901'))
        with self.assertRaises(region_qa.RegionQAError):
            region_qa.endpoint(us)

    def test_blocked_echo_is_not_retried(self):
        for status, reason in ((403, 'echo_blocked'), (429, 'echo_blocked'), (451, 'echo_blocked'),
                               (503, 'echo_status_503')):
            echo = FakeEcho({8901: [(status, b''), (200, b'5.9.1.2')], 8902: [(200, b'23.0.0.9')] * 3})
            de, us = self.verifier(echo, samples=3).run()
            self.assertEqual((de.status, de.reason, de.samples), ('unverified', reason, 0))
            self.assertTrue(us.verified)
            self.assertEqual([c for c in echo.calls if c[0] == 8901], [(8901, ECHO)])

    def test_failure_reasons(self):
        echo = FakeEcho({8901: [region_qa.EchoFailure('group_unavailable')], 8902: [(200, b'8.8.4.4')]})
        de, us = self.verifier(echo).run()
        self.assertEqual(de.reason, 'group_unavailable')
        self.assertEqual((us.status, us.reason), ('unverified', 'country_unknown'))

    def test_closed_port_sends_no_echo(self):
        echo = FakeEcho({8902: [(200, b'23.0.0.9')]})
        de, us = self.verifier(echo, open_ports=(8902,)).run()
        self.assertEqual((de.status, de.reason), ('unverified', 'port_closed'))
        self.assertTrue(us.verified)
        self.assertEqual(echo.calls, [(8902, ECHO)])

    def test_missing_prerequisites_contact_nothing(self):
        for kwargs, reason in ((dict(country_db=None), 'geoip_missing'),
                               (dict(country_db=geoip.CountryDB()), 'geoip_missing'),
                               (dict(echo_url=None), 'echo_required'),
                               (dict(echo_url='http://echo.example.test/'), 'echo_not_https')):
            with self.subTest(reason=reason):
                echo = FakeEcho({})
                results = self.verifier(echo, **kwargs).run()
                self.assertEqual({(r.status, r.reason) for r in results}, {('unverified', reason)})
                self.assertEqual((echo.calls, self.connects), ([], []))

    def test_group_ports_cross_check(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')]})
        de, us = self.verifier(echo, groups={8901: 'DE', 8902: ''}).run()
        self.assertTrue(de.verified)
        self.assertEqual(us.reason, 'group_country_differs')
        de, us = self.verifier(FakeEcho({}), groups={}).run()
        self.assertEqual({de.reason, us.reason}, {'port_not_in_group_ports'})
        self.assertEqual(self.connects, [])

    def test_every_sample_must_match_and_first_failure_stops(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2'), (200, b'23.0.0.5'), (200, b'5.9.1.3')],
                         8902: [(200, b'23.0.0.1')] * 3})
        de, us = self.verifier(echo, samples=3).run()
        self.assertEqual((de.reason, de.samples, de.observed_country), ('country_mismatch', 2, 'US'))
        self.assertEqual(len([c for c in echo.calls if c[0] == 8901]), 2)
        self.assertEqual((us.status, us.samples), ('verified', 3))

    def test_limits(self):
        for kwargs in (dict(samples=0), dict(samples=11), dict(samples=True), dict(timeout=0), dict(timeout=500)):
            with self.subTest(kwargs=kwargs), self.assertRaises(region_qa.RegionQAError):
                self.verifier(FakeEcho({}), **kwargs)

    def test_report_is_honest_and_omits_addresses(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(403, b'')]})
        doc = region_qa.report(self.verifier(echo).run(), now=1_800_000_000)
        self.assertEqual(doc['totals'], {'ports': 2, 'verified': 1, 'unverified': 1})
        self.assertEqual([(r['name'], r['status'], r['reason']) for r in doc['countries']],
                         [('de', 'verified', 'ok'), ('us', 'unverified', 'echo_blocked')])
        self.assertNotIn('5.9.1.2', json.dumps(doc))
        lines = region_qa.summary_lines(doc)
        self.assertIn('1 verified, 1 unverified of 2 ports', lines[0])
        self.assertIn('expected US observed -: unverified (echo_blocked)', lines[2])


class LoopbackTests(Base):
    """The real transport, against a fake proxy on 127.0.0.1 that never forwards."""

    def fake_proxy(self, status):
        seen = []

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                head = []
                while True:
                    line = self.rfile.readline(4096)
                    if line in (b'\r\n', b'\n', b''):
                        break
                    head.append(line.decode('latin-1').strip())
                seen.append(head)
                self.wfile.write(f'HTTP/1.1 {status} Refused\r\nContent-Length: 0\r\n\r\n'.encode())

        server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1], seen

    def test_tunnel_refusals_map_to_reasons_once(self):
        for status, reason in ((502, 'group_unavailable'), (429, 'budget_exhausted'), (403, 'tunnel_403')):
            with self.subTest(status=status):
                port, seen = self.fake_proxy(status)
                with self.assertRaises(region_qa.EchoFailure) as caught:
                    region_qa.https_echo(port, ECHO, 5)
                self.assertEqual(caught.exception.reason, reason)
                self.assertEqual(len(seen), 1)
                # The request headers travel inside TLS; the local port only sees the tunnel target.
                # http.client switched CONNECT from HTTP/1.0 to 1.1 in Python 3.12.
                expected = (['CONNECT echo.example.test:443 HTTP/1.1', 'Host: echo.example.test:443']
                            if sys.version_info >= (3, 12) else ['CONNECT echo.example.test:443 HTTP/1.0'])
                self.assertEqual(seen[0], expected)

    def test_verifier_over_loopback_does_not_retry(self):
        port, seen = self.fake_proxy(502)
        entries = region_qa.parse_profile(profile({'name': 'de', 'port': port, 'country': 'DE'}))
        result, = region_qa.RegionVerifier(entries, echo_url=ECHO, country_db=DB, samples=5, timeout=5).run()
        self.assertEqual((result.status, result.reason), ('unverified', 'group_unavailable'))
        # One TCP availability probe (no request line) plus exactly one CONNECT.
        protocol = '1.1' if sys.version_info >= (3, 12) else '1.0'
        self.assertEqual([head[:1] for head in seen if head], [[f'CONNECT echo.example.test:443 HTTP/{protocol}']])

    def test_port_open(self):
        port, _ = self.fake_proxy(502)
        self.assertTrue(region_qa.port_open(port, 2))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            free = sock.getsockname()[1]
        self.assertFalse(region_qa.port_open(free, 2))
        result, = region_qa.RegionVerifier(region_qa.parse_profile(profile({'name': 'x', 'port': free, 'country': 'DE'})),
                                           echo_url=ECHO, country_db=DB, timeout=2).run()
        self.assertEqual(result.reason, 'port_closed')


def fake_pytest():
    module = types.ModuleType('pytest')
    module.param = lambda value, id=None, marks=(): ('param', value, id, marks)
    module.mark = types.SimpleNamespace(skip=lambda reason: ('skip', reason))
    return module


class FakeConfig:
    def __init__(self, **options):
        self.options = {'--region-qa-profile': None, '--region-qa-echo': None, '--region-qa-geoip': None,
                        '--region-qa-data': None, '--region-qa-samples': 1, '--region-qa-timeout': 5.0,
                        '--region-qa-cafile': None, '--region-qa-report': None, '--region-qa-strict': False}
        self.options.update(options)

    def getoption(self, name):
        return self.options[name]


class FakeMetafunc:
    def __init__(self, config, names=('region_endpoint',)):
        self.config, self.fixturenames, self.calls = config, list(names), []

    def parametrize(self, name, params):
        self.calls.append((name, params))


class PluginTests(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(sys.modules, pytest=fake_pytest()))
        self.profile = self.home / 'qa.json'
        self.profile.write_text(json.dumps(profile({'name': 'de', 'port': 8901, 'country': 'DE'},
                                                   {'name': 'us', 'port': 8902, 'country': 'US'})), encoding='utf-8')
        self.geoip = self.home / 'countries.csv'
        self.geoip.write_text('5.9.0.0,5.9.255.255,DE\n23.0.0.0,23.0.0.255,US\n', encoding='utf-8')

    def configured(self, **options):
        return FakeConfig(**{'--region-qa-profile': str(self.profile), '--region-qa-echo': ECHO,
                             '--region-qa-geoip': str(self.geoip), **options})

    def test_options_registered(self):
        added = []
        group = types.SimpleNamespace(addoption=lambda name, **kw: added.append(name))
        region_qa.pytest_addoption(types.SimpleNamespace(getgroup=lambda *a: group))
        self.assertIn('--region-qa-profile', added)
        self.assertIn('--region-qa-strict', added)

    def test_not_configured_skips_and_touches_nothing(self):
        metafunc = FakeMetafunc(FakeConfig())
        with patch.object(region_qa, 'port_open', side_effect=AssertionError('no probe')):
            region_qa.pytest_generate_tests(metafunc)
        (name, params), = metafunc.calls
        self.assertEqual(params, [('param', None, 'region-qa', ('skip', 'region QA unverified: not_configured'))])
        other = FakeMetafunc(FakeConfig(), names=('tmp_path',))
        region_qa.pytest_generate_tests(other)
        self.assertEqual(other.calls, [])

    def test_verified_param_and_unverified_skip(self):
        echo = FakeEcho({8901: [(200, b'5.9.1.2')], 8902: [(200, b'5.9.1.3')]})
        config = self.configured()
        with patch.object(region_qa, 'https_echo', lambda port, url, timeout, cafile=None: echo(port, url, timeout)), \
                patch.object(region_qa, 'port_open', lambda port, timeout: True):
            metafunc = FakeMetafunc(config)
            region_qa.pytest_generate_tests(metafunc)
            region_qa.pytest_generate_tests(FakeMetafunc(config))  # cached, no second check
        (name, (de, us)), = metafunc.calls
        self.assertEqual(name, 'region_endpoint')
        self.assertEqual(de, ('param', region_qa.RegionEndpoint('de', 'DE', 8901, 'http://127.0.0.1:8901'), 'de-DE', ()))
        self.assertEqual(us, ('param', None, 'us-US', ('skip', 'region QA unverified: country_mismatch')))
        self.assertEqual(len(echo.calls), 2)

        lines = []
        reporter = types.SimpleNamespace(section=lambda title: lines.append(title), write_line=lines.append)
        region_qa.pytest_terminal_summary(reporter, 0, config)
        self.assertEqual(lines[0], 'region QA')
        self.assertIn('1 verified, 1 unverified', lines[1])

    def test_sessionfinish_writes_report_and_strict_fails(self):
        report = self.home / 'out' / 'region.json'
        report.parent.mkdir()
        config = self.configured(**{'--region-qa-report': str(report), '--region-qa-strict': True,
                                    '--region-qa-geoip': str(self.home / 'missing.csv')})
        session = types.SimpleNamespace(config=config, exitstatus=0)
        with patch.object(region_qa, 'port_open', side_effect=AssertionError('no probe without geoip')):
            region_qa.pytest_sessionfinish(session, 0)
        doc = json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(doc['totals'], {'ports': 2, 'verified': 0, 'unverified': 2})
        self.assertEqual({row['reason'] for row in doc['countries']}, {'geoip_missing'})
        self.assertEqual(session.exitstatus, 1)

    def test_invalid_profile_is_reported_not_hidden(self):
        self.profile.write_text(json.dumps(profile(host='0.0.0.0')), encoding='utf-8')
        config = self.configured(**{'--region-qa-strict': True})
        metafunc = FakeMetafunc(config)
        region_qa.pytest_generate_tests(metafunc)
        (_, params), = metafunc.calls
        self.assertEqual(params[0][3], ('skip', 'region QA unverified: host_not_loopback'))
        session = types.SimpleNamespace(config=config, exitstatus=0)
        region_qa.pytest_sessionfinish(session, 0)
        self.assertEqual(session.exitstatus, 1)

    def test_data_folder_cross_check(self):
        (self.home / 'group-ports.json').write_text(json.dumps({'schema': 1, 'groups': [
            {'port': 8901, 'country': 'NL'}]}), encoding='utf-8')
        config = self.configured(**{'--region-qa-data': str(self.home)})
        with patch.object(region_qa, 'port_open', side_effect=AssertionError('no probe')):
            metafunc = FakeMetafunc(config)
            region_qa.pytest_generate_tests(metafunc)
        (_, (de, us)), = metafunc.calls
        self.assertEqual(de[3], ('skip', 'region QA unverified: group_country_differs'))
        self.assertEqual(us[3], ('skip', 'region QA unverified: port_not_in_group_ports'))


if __name__ == '__main__':
    unittest.main()
