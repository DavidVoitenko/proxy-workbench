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
from proxy_workbench.base.maintenance import exclusive_lock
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

    def test_the_certificate_of_the_site_behind_a_redirect_is_explained_too(self):
        def found(code, *evidence, also=()):
            return trust.site_issue(diagnose.Report('a.example.org', 443, code, 'low', tuple(
                diagnose.Evidence(probe, 'tls', outcome) for probe, outcome in evidence), also))
        self.assertEqual(found('unknown', ('site', 'ok'), ('redirect_site', 'mismatch')), 'mismatch')
        self.assertEqual(found('tls_intercepted', ('site', 'ok'), ('redirect_site', 'untrusted'), ('redirect_system_trust', 'ok')), 'local_trust')
        # What the system says about the first site proves nothing about the second one.
        self.assertEqual(found('tls_intercepted', ('site', 'ok'), ('system_trust', 'ok'), ('redirect_site', 'untrusted')), 'untrusted')
        # False names stand first, and the foreign certificate is still worth its explanation.
        self.assertEqual(found('dns_poisoned', ('site', 'mismatch'), also=('tls_intercepted',)), 'mismatch')
        self.assertIsNone(found('dns_poisoned', ('site', 'mismatch')))

    def test_report_public_and_advise_for_certificates_and_ooni(self):
        # Single expired site + DoH returning nxdomain proves clock is fine -> 'dates'
        ev = (
            diagnose.Evidence('site', 'tls', 'expired'),
            diagnose.Evidence('doh', 'dns', 'nxdomain', target='1.1.1.1'),
        )
        rep = diagnose.Report('expired-site.org', 443, 'unknown', 'low', ev)
        self.assertEqual(trust.site_issue(rep), 'dates')
        # Shared Report.public() stays clean for Android parity.
        raw_pub = rep.public()
        self.assertNotIn('ooni_url', raw_pub)
        self.assertNotIn('certificate', raw_pub)
        self.assertFalse(any(row['probe'] in ('OONI', 'certificate_help') for row in raw_pub['evidence']))
        # Desktop wrapper attaches certificate help, click-only OONI link, and suppresses advice on unknown+dates.
        pub = trust.desktop_report(rep, diagnose.advise(rep, has_nodes=True, has_own_server=False, has_domain=False))
        self.assertEqual(pub['certificate']['issue'], 'dates')
        self.assertEqual(pub['advice'], [])
        self.assertIn('ooni_url', pub)
        self.assertTrue(any(row['probe'] == 'OONI' for row in pub['evidence']))
        self.assertTrue(any(row['probe'] == 'certificate_help' for row in pub['evidence']))

        # Block page with mismatch still receives bypass advice.
        block_rep = diagnose.Report(
            'blocked-site.org', 443, 'block_page', 'high',
            (diagnose.Evidence('site', 'tls', 'mismatch'),),
        )
        self.assertEqual(trust.site_issue(block_rep), 'mismatch')
        block_shown = trust.desktop_report(
            block_rep,
            diagnose.advise(block_rep, has_nodes=True, has_own_server=False, has_domain=False),
        )
        self.assertTrue(block_shown['advice'])

        # Ok site gets no OONI link and no certificate warning.
        ok_rep = diagnose.Report('open-site.org', 443, 'ok', 'high', ())
        ok_pub = trust.desktop_report(ok_rep)
        self.assertNotIn('ooni_url', ok_pub)
        self.assertNotIn('certificate', ok_pub)
        self.assertFalse(any(row['probe'] in ('OONI', 'certificate_help') for row in ok_pub['evidence']))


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

    def test_no_system_dns_after_protection_changes_during_id_request(self):
        closed = False

        def guard():
            if closed:
                raise UnblockError('address_visible')

        def handler(request):
            nonlocal closed
            if request.url.path == '/id':
                closed = True
                return _stream_response(200, 'abcdef1234')
            return _stream_response(200, 'ip=1.2.3.4\n')

        async def run():
            with patch.object(asyncio.get_running_loop(), 'getaddrinfo', return_value=[]) as dns:
                with self.assertRaises(UnblockError):
                    await vpn_check.check(agree=True, guard=guard)
                dns.assert_not_called()

        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(handler)),
              patch.object(vpn_check, 'getproxies', return_value={})):
            asyncio.run(run())

    def test_guarded_dns_checks_the_route_before_each_question_to_the_vpn(self):
        proxy = 'http://127.0.0.1:10001'
        questions = []

        def guard():
            if questions:
                raise UnblockError('settings_changed')

        async def query(name, kind):
            questions.append((name, kind))
            return {'Status': 0}

        def handler(request):
            return _stream_response(200, 'abcdef1234' if request.url.path == '/id' else 'ip=1.2.3.4\n')

        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(handler)),
              patch.object(vpn_check.line_check.guard_check, 'for_proxy', return_value=query),
              self.assertRaisesRegex(UnblockError, 'settings_changed')):
            asyncio.run(vpn_check.check(agree=True, proxy=proxy, guard=guard))
        self.assertEqual(questions, [('1.abcdef1234.bash.ws', 'A')])

    def test_remaining_system_lookups_stop_when_the_first_one_triggers_protection(self):
        closed = False

        def guard():
            if closed:
                raise UnblockError('address_visible')

        async def first(*args, **kwargs):
            nonlocal closed
            closed = True
            return []

        def handler(request):
            return _stream_response(200, 'abcdef1234' if request.url.path == '/id' else 'ip=1.2.3.4\n')

        async def run():
            with patch.object(asyncio.get_running_loop(), 'getaddrinfo', side_effect=first) as dns:
                with self.assertRaises(UnblockError):
                    await vpn_check.check(agree=True, guard=guard)
                self.assertEqual(dns.await_count, 1)

        with patch.object(vpn_check, '_client', side_effect=self._make_client_factory(handler)), \
                patch.object(vpn_check, 'getproxies', return_value={}):
            asyncio.run(run())

    def test_dns_comparison_includes_resolvers_beyond_the_display_limit(self):
        rows = [dict(address=f'1.2.3.{i}') for i in range(1, 34)] + [dict(address='8.8.8.8')]
        with (patch.object(vpn_check, '_client', side_effect=self._make_client_factory(lambda req: _stream_response(404, ''))),
              patch.object(vpn_check.line_check, 'lookups', return_value=rows)):
            result = asyncio.run(vpn_check.check(agree=True, before={'dns': ['8.8.8.8']}, show=True))
        self.assertEqual(result['dns'], 'same')
        self.assertLessEqual(len(result['observed']['dns']), 32)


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

    def test_service_blocks_system_check_with_pending_proxy_recovery(self):
        service = Service(self.home / 'data')
        self.addCleanup(service.close)
        service.marks.set(system_proxy=8899)
        with patch.object(service, 'open'), patch.object(vpn_check, '_client') as client:
            reply = service.act({'action': 'check.vpn', 'agree': True})
        client.assert_not_called()
        self.assertEqual(reply['code'], 'busy')

    def test_a_server_change_on_the_same_port_invalidates_the_vpn_check(self):
        service = Service(self.home / 'data')
        self.addCleanup(service.close)
        view = dict(phase='connected', port=12345, current=dict(id='one'))

        async def switch(*, guard, **kwargs):
            guard()
            view['current'] = dict(id='two')
            guard()
            return {}

        with patch.object(service, 'open'), patch.object(service.connection, 'view', return_value=view), \
                patch.object(vpn_check, 'check', side_effect=switch):
            reply = service.act({'action': 'check.vpn', 'agree': True})
        self.assertEqual(reply.get('code'), 'busy')

    def refused(self, *extra):
        with (patch.object(vpn_check, 'check', side_effect=UnblockError('check_failed')) as check,
              patch.object(project_sign, 'use'), contextlib.redirect_stderr(io.StringIO()) as err):
            self.assertEqual(entry.main(['diagnose', 'vpn-check', '--yes', '--data', str(self.home), *extra]), 2)
        check.assert_not_called()
        return err.getvalue()

    def test_cli_protection_and_interrupted_connection_win_over_yes(self):
        folder = self.home / 'unblock'
        folder.mkdir()
        for options in ({'hide_address': True}, {'kill_switch': True}, {'shield': 'two'}, {'shield': 'tor'}):
            with self.subTest(options=options):
                (folder / 'service.json').write_text(json.dumps(dict(options=options)))
                self.assertIn('E_DIAGNOSE_ADDRESS_VISIBLE', self.refused())
        for raw in ('{"wanted":true}', '{"resume":{"action":"start"}}', '{', '{"options":3}'):
            with self.subTest(raw=raw):
                (folder / 'service.json').write_text(raw)
                self.refused()
        (folder / 'service.json').write_text('{}')
        with exclusive_lock(folder / 'service.lock'):
            self.assertIn('E_DIAGNOSE_BUSY', self.refused())
        (folder / 'running.json').write_text('{"system_proxy":7890}')
        self.refused()

    def test_cli_rejects_bad_baselines_before_reading_unbounded_data(self):
        path = self.home / 'base.json'
        for raw in (b' ' * 16385, b'[' * 5000, b'{"dns":[],"dns":[]}'):
            with self.subTest(size=len(raw)):
                path.write_bytes(raw)
                with patch.object(Path, 'read_bytes', side_effect=AssertionError('unbounded read')):
                    self.assertIn('E_VALIDATION_FIELD', self.refused('--input', str(path)))

    def test_cli_help_warns_about_the_system_route_before_yes(self):
        from proxy_workbench.cli import parser
        for language, warning in [('ru', 'сайты могут увидеть ваш адрес'), ('en', 'sites may see your address')]:
            with patch.object(i18n, 'LANG', language), patch.object(project_sign, 'use'):
                help_text = parser.parser().format_help()
            line = next(row for row in help_text.splitlines() if 'diagnose vpn-check' in row)
            self.assertIn(warning, line)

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

    def test_service_and_cli_diagnose_show_certificate_help_and_ooni_url(self):
        from types import SimpleNamespace
        from proxy_workbench.unblock.terminal import cli as unblock_cli

        ev = (
            diagnose.Evidence('site', 'tls', 'expired'),
            diagnose.Evidence('doh', 'dns', 'nxdomain', target='1.1.1.1'),
        )
        rep = diagnose.Report('expired-site.org', 443, 'unknown', 'low', ev)
        service = Service(self.home / 'data')
        self.addCleanup(service.close)
        with (patch.object(service, 'open'),
              patch.object(diagnose, 'diagnose', return_value=rep)):
            reply = service.act({'action': 'diagnose', 'host': 'expired-site.org', 'agree': True})
            self.assertTrue(reply['ok'], reply)
            for _ in range(50):
                state = service.state()
                job = next((row for row in state['jobs'] if row['id'] == reply['job']), None)
                if job and job['state'] != 'running':
                    break
                asyncio.run(asyncio.sleep(0.01))
            self.assertEqual(job['state'], 'done')
            result = job['result']
        self.assertEqual(result['certificate']['issue'], 'dates')
        self.assertEqual(result['advice'], [])
        self.assertIn('ooni_url', result)
        self.assertTrue(any(row['probe'] == 'OONI' for row in result['evidence']))
        self.assertTrue(any(row['probe'] == 'certificate_help' for row in result['evidence']))

        for as_json in (False, True):
            out = io.StringIO()

            class _FakeClient:
                json = as_json

                def __init__(self, _args):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *_exc):
                    return False

                def job(self, *_args, **_kwargs):
                    return result

                def show(self, payload, *lines):
                    out.write(json.dumps(payload) if self.json else '\n'.join(lines))

            args = SimpleNamespace(host='expired-site.org', whitelist=False, country=None, agree=True)
            with patch.object(unblock_cli, 'Client', _FakeClient), contextlib.redirect_stdout(out):
                unblock_cli._diagnose(args)
            text = out.getvalue()
            if as_json:
                parsed = json.loads(text)
                self.assertEqual(parsed['certificate']['issue'], 'dates')
                self.assertEqual(parsed['ooni_url'], result['ooni_url'])
            else:
                self.assertIn(result['certificate']['advice'], text)
                self.assertIn('OONI: ' + result['ooni_url'], text)
