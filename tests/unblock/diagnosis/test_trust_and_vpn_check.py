"""Offline tests for OONI links, certificate error classification, vpn_check and CLI."""
import asyncio
import contextlib
import io
import json
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n, project_sign
from proxy_workbench.unblock.diagnosis import diagnose, trust, vpn_check
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.service import Service
from tests.support.offline_guard import offline_network


def _ssl_error(code, message='cert failed'):
    err = ssl.SSLCertVerificationError(message)
    err.verify_code = code
    return err


def _stream_response(status, text):
    class _Stream(httpx.AsyncByteStream):
        def __init__(self, data):
            self._data = data

        async def __aiter__(self):
            if self._data:
                yield self._data

    return httpx.Response(status, stream=_Stream(text.encode('utf-8')))


def _connect_error(ssl_err, *, context_only=False):
    outer = httpx.ConnectError('tls failed')
    if context_only:
        outer.__context__ = ssl_err
    else:
        outer.__cause__ = ssl_err
    return outer


class TrustAndOoniTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def test_measurements_allows_public_domains_and_rejects_local_or_ip(self):
        self.assertEqual(
            trust.measurements('Example.ORG.'),
            'https://explorer.ooni.org/search?test_name=web_connectivity&domain=example.org',
        )
        for bad in ('localhost', 'router.local', 'app.internal', 'box.localdomain', 'a.private',
                    'intranet.intranet', '192.0.2.1', '2001:db8::1', 'not_a_domain.org', 'a.example',
                    'singlelabel', ''):
            self.assertIsNone(trust.measurements(bad), bad)

    def test_certificate_issue_and_advice_cover_all_cases(self):
        self.assertEqual(trust.certificate_issue(['mismatch', 'ok']), 'mismatch')
        self.assertEqual(trust.certificate_issue(['untrusted', 'untrusted'], local=True), 'local_trust')
        self.assertEqual(trust.certificate_issue(['untrusted', 'untrusted']), 'replacement')
        self.assertEqual(trust.certificate_issue(['untrusted', 'ok'], replaced=True), 'replacement')
        self.assertEqual(trust.certificate_issue(['untrusted', 'ok']), 'untrusted')
        self.assertEqual(trust.certificate_issue(['expired', 'expired']), 'clock')
        self.assertEqual(trust.certificate_issue(['expired', 'ok']), 'dates')
        self.assertIsNone(trust.certificate_issue(['ok', 'ok']))
        for lang in ('ru', 'en'):
            with patch.object(i18n, 'LANG', lang):
                for issue in ('clock', 'dates', 'local_trust', 'mismatch', 'replacement', 'untrusted'):
                    text = trust.certificate_advice(issue)
                    self.assertTrue(text)
                    self.assertNotIn('\u2014', text)

    def test_report_public_and_advise_for_certificates_and_ooni(self):
        # Single expired site + DoH returning nxdomain proves clock is fine -> 'dates'
        ev = (
            diagnose.Evidence('site', 'tls', 'expired'),
            diagnose.Evidence('doh', 'dns', 'nxdomain', target='1.1.1.1'),
        )
        rep = diagnose.Report('expired-site.org', 443, 'unknown', 'low', ev)
        self.assertEqual(trust.site_issue(rep), 'dates')
        self.assertEqual(diagnose.advise(rep, has_nodes=True, has_own_server=False, has_domain=False), ())
        pub = rep.public()
        self.assertEqual(pub['certificate']['issue'], 'dates')
        self.assertIn('ooni_url', pub)
        self.assertTrue(any(row['probe'] == 'OONI' for row in pub['evidence']))
        self.assertTrue(any(row['probe'] == 'certificate_help' for row in pub['evidence']))

        # Block page with mismatch still receives bypass advice.
        block_rep = diagnose.Report(
            'blocked-site.org', 443, 'block_page', 'high',
            (diagnose.Evidence('site', 'tls', 'mismatch'),),
        )
        self.assertEqual(trust.site_issue(block_rep), 'mismatch')
        self.assertTrue(diagnose.advise(block_rep, has_nodes=True, has_own_server=False, has_domain=False))

        # Ok site gets no OONI link and no certificate warning.
        ok_rep = diagnose.Report('open-site.org', 443, 'ok', 'high', ())
        ok_pub = ok_rep.public()
        self.assertNotIn('ooni_url', ok_pub)
        self.assertNotIn('certificate', ok_pub)


class VpnCheckTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def test_baseline_validation(self):
        parsed = vpn_check.baseline({'ipv4': ['1.2.3.4'], 'ipv6': ['2606:4700:4700::1001'], 'dns': ['8.8.4.4']})
        self.assertEqual(parsed['ipv4'], {'1.2.3.4'})
        for bad in ('nope', {'extra': []}, {'ipv4': ['127.0.0.1']}, {'ipv4': ['2606:4700:4700::1001']},
                    {'ipv4': ['198.51.100.1']}, {'dns': ['1.2.3.4'] * 33}, {'ipv4': [1]}):
            with self.assertRaises(UnblockError):
                vpn_check.baseline(bad)

    def test_verification_walks_cause_and_context_without_looping(self):
        err = _connect_error(_ssl_error(10), context_only=True)
        self.assertEqual(vpn_check._verification(err), 'expired')
        loop_a = httpx.ConnectError('a')
        loop_b = httpx.ConnectError('b')
        loop_a.__cause__ = loop_b
        loop_b.__cause__ = loop_a
        self.assertIsNone(vpn_check._verification(loop_a))

    def _make_client_factory(self, handler_public, handler_system=None):
        def factory(proxy, trust_store):
            handler = handler_system if (trust_store == 'system' and handler_system) else handler_public
            return httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return factory

    def test_check_requires_consent(self):
        with self.assertRaises(UnblockError) as caught:
            asyncio.run(vpn_check.check(agree=False))
        self.assertEqual(caught.exception.code, 'consent_required')

    def test_check_reports_different_same_warp_and_show(self):
        def handler(request: httpx.Request):
            url = str(request.url)
            if url == 'https://1.1.1.1/cdn-cgi/trace':
                return _stream_response(200, 'ip=1.2.3.10\nloc=DE\nwarp=off\n')
            if '2606:4700:4700::1111' in url:
                return _stream_response(200, 'ip=2606:4700:4700::1001\nloc=DE\nwarp=on\n')
            if url == 'https://bash.ws/id':
                return _stream_response(200, 'abcdef1234\n')
            if request.url.host.endswith('.bash.ws'):
                return _stream_response(200, '')
            if '/dnsleak/test/' in url:
                return _stream_response(200, json.dumps([{'type': 'dns', 'ip': '8.8.4.4', 'country': 'DE', 'asn': 'AS64500 Example'}]))
            return _stream_response(404, '')

        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(handler)),
              patch.object(vpn_check, 'getproxies', return_value={'https': 'http://127.0.0.1:8080'})):
            res = asyncio.run(vpn_check.check(
                agree=True,
                before={'ipv4': ['1.2.3.1'], 'dns': ['8.8.4.4']},
                show=False,
            ))
        self.assertEqual(res['ipv4'], 'different')
        self.assertEqual(res['ipv6'], 'unknown')  # WARP answer is ignored
        self.assertEqual(res['dns'], 'same')
        self.assertEqual(res['certificate']['state'], 'verified')
        self.assertNotIn('observed', res)

        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(handler)),
              patch.object(vpn_check, 'getproxies', return_value={'https': 'http://127.0.0.1:8080'})):
            shown = asyncio.run(vpn_check.check(agree=True, show=True))
        self.assertEqual(shown['ipv4'], 'observed')
        self.assertEqual(shown['observed']['ipv4'], ['1.2.3.10'])

    def test_three_untrusted_hosts_accepted_locally_is_local_trust(self):
        # Regression test: 1.1.1.1, 2606:4700:4700::1111 and bash.ws all untrusted,
        # all accepted by the system trust store -> must be local_trust (not replacement).
        def public_handler(request: httpx.Request):
            raise _connect_error(_ssl_error(20, 'unable to get local issuer certificate'))

        def system_handler(request: httpx.Request):
            return _stream_response(200, '')

        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(public_handler, system_handler)),
              patch.object(vpn_check, 'getproxies', return_value={'https': 'http://127.0.0.1:8080'})):
            res = asyncio.run(vpn_check.check(agree=True))
        self.assertEqual(res['certificate']['state'], 'local_trust')
        self.assertIn('advice', res['certificate'])

    def test_guard_cancellation_aborts_immediately(self):
        calls = 0

        def guard():
            nonlocal calls
            calls += 1
            if calls >= 2:
                raise UnblockError('cancelled')

        def handler(request: httpx.Request):
            return _stream_response(200, 'ip=1.2.3.10\nwarp=off\n')

        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(handler)),
              patch.object(vpn_check, 'getproxies', return_value={'https': 'http://127.0.0.1:8080'})):
            with self.assertRaises(UnblockError) as caught:
                asyncio.run(vpn_check.check(agree=True, guard=guard))
        self.assertEqual(caught.exception.code, 'cancelled')


class ServiceAndCliVpnCheckTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def test_service_check_vpn_respects_protection_and_hides_addresses_from_jobs(self):
        service = Service(self.home / 'data')
        self.addCleanup(service.close)
        with patch.object(service, 'open'):
            self.assertEqual(service.act({'action': 'check.vpn', 'agree': False})['code'], 'consent_required')
            for opts in ({'hide_address': True}, {'kill_switch': True}, {'shield': 'two'}, {'shield': 'tor'}):
                service.private.set(options=opts)
                self.assertEqual(service.act({'action': 'check.vpn', 'agree': True})['code'], 'address_visible')
            service.private.set(options={})

            async def fake_check(**kwargs):
                return {
                    'route': 'system', 'ipv4': 'observed', 'ipv6': 'unknown', 'dns': 'observed',
                    'certificate': {'state': 'verified'}, 'observed': {'ipv4': ['1.2.3.7'], 'ipv6': [], 'dns': []},
                }

            with patch('proxy_workbench.unblock.diagnosis.vpn_check.check', side_effect=fake_check):
                reply = service.act({'action': 'check.vpn', 'agree': True, 'show': True})
            self.assertTrue(reply['ok'], reply)
            self.assertNotIn('1.2.3.7', str(service.jobs.rows()))

    def test_cli_diagnose_vpn_check_requires_yes_and_runs_with_baseline(self):
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['diagnose', 'vpn-check', '--data', str(self.home)])
        self.assertEqual(status, 2)
        self.assertIn('E_CONFIRM_REQUIRED', err.getvalue())

        baseline_file = self.home / 'base.json'
        baseline_file.write_text(json.dumps({'ipv4': ['1.2.3.1']}), encoding='utf-8')
        fake_result = {
            'route': 'system', 'ipv4': 'different', 'ipv6': 'unknown', 'dns': 'observed',
            'certificate': {'state': 'verified'}, 'observed': {'ipv4': ['1.2.3.9'], 'ipv6': [], 'dns': []},
        }
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(vpn_check, 'check', return_value=fake_result) as mocked,
              patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['diagnose', 'vpn-check', 'show', '--yes', '--input', str(baseline_file),
                                 '--json', '--data', str(self.home)])
        self.assertEqual(status, 0, err.getvalue())
        self.assertEqual(json.loads(out.getvalue()), fake_result)
        self.assertEqual(mocked.call_args.kwargs['before'], {'ipv4': ['1.2.3.1']})
        self.assertTrue(mocked.call_args.kwargs['show'])
