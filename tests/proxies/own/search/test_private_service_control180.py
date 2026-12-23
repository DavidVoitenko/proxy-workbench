"""Owner-only direct comparisons. DNS and HTTPS terminate inside the test fixture."""
import json
import ssl
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import httpx
from httpcore._backends.auto import AutoBackend

from proxy_workbench.base import diagnostics
from proxy_workbench.reports import doctor_connectivity
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.own.search import service_control as private_service_control
from proxy_workbench.proxies.health import history
from tests.proxies.health import test_control179 as direct
from tests.integrations import test_health_digest164 as cli
from tests.proxies.jobs import test_service_history169 as source
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.own.test_echo203 import _Tunnel
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.proxies.jobs.test_history228 import _reply


class PrivateControl(unittest.TestCase):
    client = source.History.client
    start = source.History.start
    segment = source.History.segment
    check = source.History.check
    cli = cli._Digest.cli

    def setUp(self):
        source.History.setUp(self)
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.attempts',2) WHERE id='fixture'")
        self.conn.commit()
        self.lookup = self.enterContext(patch.object(history, '_lookup', return_value=[direct.address()]))
        self.transport = patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', return_value=httpx.Response(500))
        self.get = self.transport.start()
        self.addCleanup(self.transport.stop)
        self.enterContext(patch.object(diagnostics, '_default_control_check', side_effect=AssertionError))
        self.url = 'https://owner2.invalid/check'

    def seed(self, answer=None):
        key = self.check(answer or (lambda i, s: 500 if s == 2 else 200))
        self.options = ['--data', self.home, '--job-id', key, '--private-control', self.group, '--service', '2']
        return key

    def approve(self, view):
        return [*self.options, '--direct-service', self.url, '--confirm-direct', '--confirm-owner',
                '--confirm-comparison', view['comparison_sha256']]

    def test_once_and_reopen(self):
        key = self.seed()
        before = list(self.conn.iterdump())
        preview = self.cli(*self.options)
        self.assertEqual(preview['state'], 'preview')
        self.assertEqual((preview['paths'], preview['failed_paths'], preview['path_status']), (6, 6, 500))
        self.assertEqual(before, list(self.conn.iterdump()))
        self.lookup.assert_not_called()
        self.get.assert_not_called()
        result = self.cli(*self.approve(preview))
        self.assertEqual((result['finding'], result['direct_status']), ('same_response', 500))
        self.assertTrue(result['fresh'])
        self.assertEqual(self.cli(*self.options), result)
        self.assertEqual(self.cli('--data', self.home, '--digest', '--job-id', key)['private_comparison'], result)
        self.cli(*self.approve(preview), error='control_exists')
        self.get.assert_awaited_once()
        self.assertEqual(self.lookup.call_args.args[0], 'owner2.invalid')
        self.lookup.assert_called_once()
        request, = self.get.await_args.args
        self.assertEqual((request.method, request.url.host, request.headers['Host']), ('GET', direct.IP, 'owner2.invalid'))
        self.assertEqual(request.extensions['sni_hostname'], 'owner2.invalid')
        self.assertEqual(request.url.path, '/check')
        for field in ('authorization', 'proxy-authorization', 'cookie'):
            self.assertNotIn(field, request.headers)
        saved = self.store.checkpoint(key, private_service_control._NAME)
        for marker in (self.group, 'fixture', 'invalid', '192.0.2.', direct.IP, key):
            self.assertNotIn(marker, json.dumps(saved))
        self.assertIsNone(self.store.checkpoint(key, history._CONTROL))
        with patch.object(time, 'time', return_value=time.time() + 3700):
            self.assertFalse(self.cli(*self.options)['fresh'])


    def test_explicit_approval_cannot_change_url_collection_or_service(self):
        self.seed()
        command = self.approve(self.cli(*self.options))
        for flag in ('--confirm-direct', '--confirm-owner'):
            self.cli(*[word for word in command if word != flag], error='invalid_arguments')
        self.cli(*command, '--private-control', self.group, error='invalid_arguments')
        self.cli(*command, '--item', 1, error='invalid_arguments')
        self.cli(*command, '--digest', error='invalid_arguments')
        self.cli(*command, '--file', self.home, error='invalid_arguments')
        for original, wrong, error in ((self.url, self.url + '/changed', 'control_changed'),
                                       (self.group, 'other', 'control_unavailable'), ('2', '1', 'control_first'),
                                       (command[-1], '0' * 64, 'control_changed')):
            test = list(command)
            test[test.index(original)] = wrong
            self.cli(*test, error=error)
        with patch.object(time, 'time', return_value=time.time() + 61):
            self.cli(*command, error='control_expired')
        self.lookup.assert_not_called()
        self.get.assert_not_called()

    def test_success_and_one_attempt_never_enable_direct_checks(self):
        self.seed(lambda i, s: 200)
        self.cli(*self.options, error='control_first')
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.attempts',1) WHERE id='fixture'")
        self.conn.commit()
        self.seed()
        self.cli(*self.options, error='control_unavailable')
        self.lookup.assert_not_called()

    def test_distinguish_one_path_timeout_from_direct_success_without_changing_results(self):
        key = self.seed(lambda i, s: httpx.ConnectTimeout('private') if i == 2 and s == 2 else 200)
        before = self.conn.execute('SELECT verdict FROM observations WHERE job_id=? ORDER BY id', (key,)).fetchall()
        self.get.return_value = httpx.Response(200)
        review = self.cli(*self.options)
        self.assertEqual((review['path_result'], review['failed_paths']), ('timeout', 1))
        reply = self.cli(*self.approve(review))
        self.assertEqual(reply['finding'], 'direct_passed')
        self.assertIsNone(reply['path_status'])
        self.assertEqual(before, self.conn.execute(
            'SELECT verdict FROM observations WHERE job_id=? ORDER BY id', (key,)).fetchall())
        self.assertEqual(self.cli('--data', self.home, '--digest', '--job-id', key)['finding'], 'timeout')

    def test_transient_failure_and_redirect_are_never_retried(self):
        for result, finding in ((httpx.ReadTimeout('PRIVATE'), 'no_response'), (httpx.Response(
                302, headers={'location': 'https://other.invalid/private'}), 'different_response')):
            self.seed()
            self.get.side_effect = [result]
            self.get.reset_mock()
            reply = self.cli(*self.approve(self.cli(*self.options)))
            self.assertEqual(reply['finding'], finding)
            self.assertEqual(self.cli(*self.options), reply)
            self.get.assert_awaited_once()

    def test_unique_claim_precedes_dns_and_does_not_hold_a_write_lock(self):
        self.seed()
        command = self.approve(self.cli(*self.options))

        def change(host, timeout):
            self.conn.execute('BEGIN IMMEDIATE')
            self.conn.commit()
            self.assertEqual(self.cli(*self.options)['finding'], 'unconfirmed')
            self.cli(*command, error='control_exists')
            self.conn.execute("UPDATE profiles SET archived_at=? WHERE id='fixture'", (time.time(),))
            self.conn.commit()
            return [direct.address()]

        self.lookup.side_effect = change
        self.cli(*command, error='control_unavailable')
        self.get.assert_not_called()

    def test_ambiguous_destinations_are_never_contacted(self):
        for rows in ([direct.address('127.0.0.1')], [direct.address(), direct.address('9.9.9.9')]):
            self.seed()
            self.lookup.return_value = rows
            self.cli(*self.approve(self.cli(*self.options)), error='control_address')
            self.assertEqual(self.cli(*self.options)['finding'], 'unconfirmed')
        self.get.assert_not_called()

    def serve(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)

    def https(self, hostname, status=500):
        self.transport.stop()
        ca = issue('Temporary service test CA')
        leaf = _leaf_cert(ca, hostname)
        cert = self.home / 'direct-test.pem'
        cert.write_bytes(pem(leaf) + private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert)
        trust = ssl.create_default_context(cadata=pem(ca).decode())
        replies, names = [], []
        context.set_servername_callback(lambda sock, name, ctx: names.append(name))

        class OwnService(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                replies.append((self.headers['Host'], self.path))
                self.send_response(status)
                self.send_header('content-length', '0')
                self.end_headers()

        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), OwnService))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        self.serve(server)
        return server, trust, replies, names

    def compare_local(self, server, trust, command):
        original = AutoBackend.connect_tcp

        async def route(backend, host, port, **kwargs):
            self.assertEqual((host, port), (direct.IP, 443))
            return await original(backend, '127.0.0.1', server.server_port, **kwargs)

        with (patch.object(AutoBackend, 'connect_tcp', route),
              patch.object(doctor_connectivity, '_context', return_value=trust)):
            return self.cli(*command)

    def test_real_https_only_for_the_approved_service(self):
        self.seed()
        server, trust, replies, names = self.https('owner2.invalid')
        result = self.compare_local(server, trust, self.approve(self.cli(*self.options)))
        self.assertEqual(names, ['owner2.invalid'])
        self.assertEqual(result['finding'], 'same_response')
        self.assertEqual(replies, [('owner2.invalid', '/check')])

    def test_wrong_name_through_local_tunnel_then_directly(self):
        server, trust, replies, names = self.https('wrong.invalid')
        tunnel = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Tunnel))
        tunnel.routes = {'owner2.invalid:443': '127.0.0.1'}
        tunnel.port = server.server_port
        self.serve(tunnel)

        async def route():
            async with httpx.AsyncClient(verify=trust, trust_env=False,
                                         proxy=f'http://127.0.0.1:{tunnel.server_port}') as client:
                return await client.get(self.url)

        key = self.seed(lambda i, s: route if (i, s) == (2, 2) else 200)
        digest = ['--data', self.home, '--digest', '--job-id', key]
        before = self.cli(*digest)
        preview = self.cli(*self.options)
        self.assertEqual((preview['failed_paths'], preview['path_result']), (1, 'certificate_verification'))
        self.assertIsNone(preview['path_status'])
        command = self.approve(preview)
        self.cli(*command[:-1], '0' * 64, error='control_changed')
        self.lookup.assert_not_called()
        self.assertEqual(names, ['owner2.invalid'] * 2)
        result = self.compare_local(server, trust, command)
        self.assertEqual(result['finding'], 'same_certificate_failure')
        self.assertEqual(result['direct_result'], 'certificate_verification')
        self.assertIsNone(result['direct_status'])
        self.assertEqual(self.cli(*self.options), result)
        after = self.cli(*digest)
        self.assertEqual(after.pop('private_comparison'), result)
        self.assertEqual(before['services'], after['services'])
        self.cli(*command, error='control_exists')
        self.lookup.assert_called_once()
        self.assertEqual(names, ['owner2.invalid'] * 3)
        self.assertEqual(replies, [])
        saved = self.store.checkpoint(key, private_service_control._NAME)
        for marker in ('invalid', 'PRIVATE', 'CERTIFICATE_VERIFY_FAILED', 'ConnectError', direct.IP):
            self.assertNotIn(marker, json.dumps(saved))
        self.conn.execute("UPDATE checkpoint SET state_json=json_remove(state_json,'$.direct_result') "
                          "WHERE name=? AND job_id=?", (private_service_control._NAME, key))
        self.conn.commit()
        self.assertEqual(self.cli(*digest)['private_comparison'], {'state': 'unavailable'})
        self.cli(*command, error='control_exists')
        self.lookup.assert_called_once()

    def test_direct_pass_after_certificate_failure_on_every_path(self):
        self.seed(lambda i, s: _reply('cert') if s == 2 else 200)
        server, trust, replies, names = self.https('owner2.invalid', 200)
        view = self.cli(*self.options)
        self.assertEqual((view['failed_paths'], view['path_result']), (6, 'certificate_verification'))
        result = self.compare_local(server, trust, self.approve(view))
        self.assertEqual((result['finding'], result['direct_result'], result['direct_status']),
                         ('direct_passed', 'passed', 200))
        self.assertEqual(names, ['owner2.invalid'])
        self.assertEqual(replies, [('owner2.invalid', '/check')])

    def test_untrusted_root_directly_after_http_failure(self):
        self.seed()
        server, _, replies, names = self.https('owner2.invalid')
        trust = ssl.create_default_context(cadata=pem(issue('Unrelated test CA')).decode())
        result = self.compare_local(server, trust, self.approve(self.cli(*self.options)))
        self.assertEqual((result['finding'], result['path_status']), ('direct_certificate_failure', 500))
        self.assertEqual(result['direct_result'], 'certificate_verification')
        self.assertEqual(names, ['owner2.invalid'])
        self.assertEqual(replies, [])

    def test_unconfirmed_transport_cause_remains_unknown(self):
        hidden = httpx.ConnectError('CERTIFICATE_VERIFY_FAILED PRIVATE')
        hidden.__context__ = ssl.SSLCertVerificationError('PRIVATE')
        hidden.__suppress_context__ = True
        generic = httpx.ConnectError('TLS_CERT_INVALID PRIVATE')
        generic.__cause__ = ssl.SSLError('PRIVATE')
        for exc in (hidden, generic, httpx.ConnectError('CERTIFICATE_VERIFY_FAILED PRIVATE')):
            self.seed(lambda i, s: _reply('cert') if s == 2 else 200)
            self.get.side_effect = exc
            result = self.cli(*self.approve(self.cli(*self.options)))
            self.assertEqual((result['direct_result'], result['finding']), ('no_response', 'no_response'))
            self.assertEqual(self.cli(*self.options), result)

    def test_reject_ambiguous_mixed_and_incomplete_path_evidence(self):
        for answer in (lambda i, s: _reply('tls') if s == 2 else 200,
                       lambda i, s: _reply('connect') if s == 2 else 200,
                       lambda i, s: _reply('cert' if i else 'tls') if s == 2 else 200,
                       lambda i, s: _reply('cert') if s == 2 else 500):
            self.seed(answer)
            self.cli(*self.options, error='control_first')
        for field, value in (('attempt', 1), ('error_stage', 'tcp'), ('error_code', 'TLS_ERROR'),
                             ('tls_verified', True), ('headers_sent', True)):
            with self.subTest(field=field):
                key = self.seed(lambda i, s: _reply('cert') if s == 2 else 200)
                self.conn.execute("UPDATE observations SET verdict=json_set(verdict,?,json(?)) WHERE job_id=?",
                                  (f'$.samples[3].{field}', json.dumps(value), key))
                self.conn.commit()
                self.cli(*self.options, error='control_first')
        self.lookup.assert_not_called()
        self.get.assert_not_called()

    def test_legacy_missing_status_does_not_imply_a_certificate_failure(self):
        key = self.seed()
        preview = self.cli(*self.options)
        at = time.time()
        receipt = dict(service=2, started=at, finished=at, status=None)
        receipt['binding'] = jobrunner._sample_profile_digest([preview['comparison_sha256'], receipt])
        self.conn.execute('INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)',
                          (key, 'private_service_control_v1', at, json.dumps(receipt)))
        self.conn.commit()
        result = self.cli(*self.options)
        self.assertEqual((result['direct_result'], result['finding']), ('no_response', 'no_response'))
        self.assertEqual(self.cli('--data', self.home, '--digest', '--job-id', key)['private_comparison'], result)
        self.cli(*self.approve(preview), error='control_exists')
        self.lookup.assert_not_called()
        self.get.assert_not_called()

    def test_inconsistent_receipt_is_not_evidence_or_permission(self):
        key = self.seed()
        self.cli(*self.approve(self.cli(*self.options)))
        self.conn.execute("UPDATE checkpoint SET state_json=json_set(state_json,'$.status',200) "
                          "WHERE name=? AND job_id=?", (private_service_control._NAME, key))
        self.conn.commit()
        self.cli(*self.options, error='control_changed')
        result = self.cli('--data', self.home, '--digest', '--job-id', key)
        self.assertEqual(result['private_comparison'], {'state': 'unavailable'})
        self.get.assert_awaited_once()

    def test_lost_reply_and_newer_job_cannot_restore_authority(self):
        old = self.seed()
        command = self.approve(self.cli(*self.options))
        self.seed()
        self.assertNotEqual(old, self.job)
        self.cli(*command, error='control_changed')
        self.lookup.assert_not_called()
        self.get.assert_not_called()
