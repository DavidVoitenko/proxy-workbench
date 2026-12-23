"""TLS failure attribution in direct checks and saved diagnostics."""
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import socket
import ssl
import tempfile
import unittest
from unittest.mock import patch

import httpcore
import httpx

from proxy_workbench import __main__
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.jobs import test_health218 as transfers
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.own.test_echo203 import _Tunnel
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert


class CertificateCheck(unittest.TestCase):
    serve = transfers.LiveTransfers.serve

    def test_test_command_and_funnel_agree_after_connect(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('Temporary diagnostics CA')
        leaf = _leaf_cert(root, 'localhost')
        cert = home / 'service.pem'
        cert.write_bytes(private_key(leaf) + pem(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert)
        service = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), transfers._Service))
        service.socket = context.wrap_socket(service.socket, server_side=True)
        service.requests = []
        self.serve(service)
        relay = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Tunnel))
        relay.port = service.server_port
        relay.routes = {f'{host}:{relay.port}': '127.0.0.1' for host in ('localhost', 'wrong.example.test')}
        self.serve(relay)

        # Both names reach exactly the same TLS service with the same trust store.
        trust = ssl.create_default_context(cadata=pem(root).decode())
        self.enterContext(patch.object(proxytool, 'TLS', trust))
        config = home / 'targets.json'
        targets = [dict(url=f'https://{address}/private-marker') for address in relay.routes]
        config.write_text(json.dumps(dict(targets=targets)), encoding='utf-8')
        args = ['test', f'http://127.0.0.1:{relay.server_port}', '--allow-private-endpoints',
                '--config', str(config), '--data', str(home), '--workers', '1', '--rate', '0',
                '--no-fail-fast', '--attempts', '2', '--timeout', '4']

        def run(*options):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                status = __main__.main([*args, *options])
            self.assertEqual(status, 1, err.getvalue())
            for marker in ('private-marker', 'wrong.example.test', 'CERTIFICATE_VERIFY_FAILED'):
                self.assertNotIn(marker, out.getvalue() + err.getvalue())
            return out.getvalue(), err.getvalue()

        report = json.loads(run('--json')[0])
        item, = report['items']
        self.assertEqual((report['failed'], report['passed'], report['pending']), (1, 0, 0))
        for summary in (report, item):
            self.assertEqual(summary['outcomes'], {'passed': 2, 'transport_error': 2})
            self.assertEqual(summary['http_responses'], 2)
        self.assertEqual(item['errors'], ['TLS_CERT_INVALID'])
        good, bad = item['targets']
        self.assertTrue(good['ok'])
        self.assertEqual((bad['stage'], bad['code'], bad['status']), ('tls', 'TLS_CERT_INVALID', None))
        failures = [sample for sample in item['attempt_details'] if not sample['ok']]
        self.assertEqual(len(failures), 2)
        for sample in failures:
            self.assertEqual(sample['error_code'], 'TLS_CERT_INVALID')
            self.assertEqual(diagnostics.classification(sample), ('tls', 'TLS_CERT_INVALID'))
        funnel = diagnostics.build_funnel([dict(samples=item['attempt_details'])])
        self.assertEqual(funnel.stage_counters('tls').reasons, {'TLS_CERT_INVALID': 1})
        self.assertEqual(funnel.stage_counters('tcp').lost, 0)
        out, err = run()
        self.assertIn('TLS_CERT_INVALID', out)
        self.assertIn(diagnostics.code_action('TLS_CERT_INVALID'), err)
        self.assertNotIn('UNREACHABLE', out + err)
        self.assertEqual(len(service.requests), 4)


class NestedFailures(unittest.TestCase):
    def test_public_classifier_and_saved_stage_use_the_same_cause(self):
        for name in diagnostics.__all__:
            self.assertTrue(hasattr(diagnostics, name), name)
        row = dict(error='ConnectError', error_code='TLS_CERT_INVALID')
        self.assertEqual(diagnostics.classify_error(row), ('tls', 'TLS_CERT_INVALID'))
        self.assertEqual(diagnostics.stage_of(row), 'tls')

    def test_context_and_explicit_cause_without_rendering_private_messages(self):
        class PrivateConnectError(httpx.ConnectError):
            def __str__(self):
                raise AssertionError('The TLS diagnosis must not inspect exception text')

        exc = PrivateConnectError('secret')
        inner = httpcore.ConnectError('secret')
        inner.__context__ = ssl.SSLCertVerificationError('secret')
        exc.__cause__ = inner
        exc.__context__ = ConnectionResetError()
        for lang in ('ru', 'en'):
            help_text = diagnostics.explain_error(exc, lang=lang)
            self.assertEqual(help_text.code, 'TLS_CERT_INVALID')
            self.assertEqual(help_text.values, {})
            self.assertNotIn('secret', help_text.render(lang))
        inner.__cause__ = ssl.SSLError('secret')
        self.assertEqual(diagnostics.classification(exc), ('tls', 'TLS_ERROR'))

    def test_no_guess_from_error_text_hidden_context_or_unrelated_socket_failure(self):
        exc = httpx.ConnectError('[SSL: CERTIFICATE_VERIFY_FAILED] private-marker')
        cert = ssl.SSLCertVerificationError('private-marker')
        exc.__context__ = cert
        exc.__suppress_context__ = True
        self.assertEqual(diagnostics.classification(exc), ('tcp', 'UNREACHABLE'))
        refused = ConnectionRefusedError()
        refused.__context__ = cert
        exc.__cause__ = refused
        self.assertEqual(diagnostics.classification(exc), ('tcp', 'UNREACHABLE'))
        exc.__cause__ = exc
        self.assertEqual(diagnostics.classification(exc), ('tcp', 'UNREACHABLE'))
        for error, expected in ((refused, ('tcp', 'TCP_REFUSED')),
                                (httpx.ConnectTimeout('timeout'), ('tcp', 'TCP_TIMEOUT')),
                                (httpx.ReadTimeout('timeout'), ('target', 'TIMEOUT')),
                                (httpx.ConnectError('getaddrinfo failed'), ('dns', 'DNS_ERROR'))):
            error.__context__ = cert
            if isinstance(error, httpx.ConnectError):
                error.__cause__ = socket.gaierror()
            self.assertEqual(diagnostics.classification(error), expected)

    def test_saved_rows_with_and_without_verifiable_cause(self):
        rows = [dict(error='ConnectError', error_code='TLS_ERROR', error_stage='tls'),
                dict(error='ConnectError'), dict(error='ConnectError', error_code='UNREACHABLE')]
        funnel = diagnostics.build_funnel(rows)
        self.assertEqual(funnel.stage_counters('tls').reasons, {'TLS_ERROR': 1})
        self.assertEqual(funnel.stage_counters('tcp').reasons, {'UNREACHABLE': 2})
