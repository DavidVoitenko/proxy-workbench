"""Private node diagnostics via local CONNECT, disposable TLS, CLI and Desktop."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
import signal
import socket
import ssl
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import local_network
from proxy_workbench.vpn.clients import node_port, node_port_resume
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_nodes201 as nodes, test_resumeprofile213 as resume
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _ConnectHandler, _EchoHandler, _leaf_cert


_NAMES = ('owner.invalid', 'status.invalid')
_STAGE = ('open', 'connect', 'tls_setup', 'tls', 'send_head', 'read_http')


class Stages(unittest.TestCase):
    def test_timeout_and_io_failure_keep_only_the_active_operation(self):
        for error, result in ((TimeoutError, 'timeout'), (OSError, 'path_unconfirmed')):
            for n, stage in enumerate(_STAGE):
                with (self.subTest(stage=stage, result=result), patch.object(socket, 'create_connection') as start,
                      patch.object(HTTPConnection, '_tunnel') as connect, patch.object(HTTPConnection, 'request') as head,
                      patch.object(HTTPConnection, 'getresponse') as read):
                    context = Mock()
                    steps = [start, connect, context, context.return_value.wrap_socket, head, read]
                    steps[n].side_effect = error('private-secret')
                    check = node_port._probe(_NAMES[0], 10240, 'private-login', context)
                    self.assertEqual(check, dict(result=result, stage=stage))
                    self.assertEqual([s.call_count for s in steps], [int(i <= n) for i in range(len(steps))])
                    self.assertEqual(start.call_args.args[:2], (('127.0.0.1', 10240), 8))
                    self.assertEqual(node_port_resume._decode(node_port_resume._encode(check)), check)

    def test_old_formats_do_not_invent_a_stage_or_admit_a_failed_prefix(self):
        for encoded, expected in (('t', dict(result='timeout')), ('u', dict(result='path_unconfirmed')),
                                  ('204-7', dict(result='passed', http_status=204, elapsed_ms=7))):
            self.assertEqual(node_port_resume._decode(encoded), expected)
            self.assertEqual(node_port_resume._encode(expected), encoded)
        for value in ('uz', 'tv', 'r429-2', '200-7;uv;200-8', 'ue;204-7', 'th;ui'):
            with self.subTest(value=value), self.assertRaisesRegex(VpnError, 'resume_changed'):
                node_port_resume._decode(value, 3)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'ordinary POSIX login')
class LocalChecks(unittest.TestCase):
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach
    run_plan = resume.Resume.run_plan

    def setUp(self):
        resume.Resume.setUp(self)
        self.answers, self.opens, self.heads = [], [], []
        root = issue('Temporary service test CA')
        contexts = {}
        for name in _NAMES:
            leaf = _leaf_cert(root, name)
            cert, key = self.home/'cert.pem', self.home/'key.pem'
            cert.write_bytes(pem(leaf))
            key.write_bytes(private_key(leaf))
            contexts[name] = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexts[name].load_cert_chain(cert, key)
        self.enterContext(patch.object(node_port, '_context',
            side_effect=lambda: ssl.create_default_context(cadata=pem(root).decode())))

        class Connect(_ConnectHandler):
            def do_CONNECT(handler):
                self.opens.append(handler.path)
                answer = handler.server.answer = self.answers.pop(0)
                if answer in ('connect', 'tls'):
                    handler.close_connection = True
                    handler.send_response_only(407 if answer == 'connect' else 200, 'private-detail')
                    handler.end_headers()
                    return
                name = _NAMES[0] if answer == 'certificate' else handler.path.split(':')[0]
                handler.server.tls = contexts[name]
                super().do_CONNECT()

        def head(handler):
            self.heads.append((handler.headers['Host'], handler.path, handler.headers.get('Proxy-Authorization')))
            answer = handler.server.answer
            handler.close_connection = True
            if answer == 'closed':
                return
            if answer == 'malformed':
                handler.wfile.write(b'private-detail\r\n\r\n')
                return
            handler.send_response_only(answer, 'private-detail')
            handler.send_header('X-Private', 'private-detail')
            handler.end_headers()

        @contextmanager
        def start(core, port, config, reservation):
            reservation.close()
            with local_network.LocalHTTPServer(('127.0.0.1', port), Connect) as server:
                server.lock, server.tunnels = threading.Lock(), []
                worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
                worker.start()
                try:
                    yield SimpleNamespace(poll=lambda: None)
                finally:
                    server.shutdown()
                    worker.join(3)

        self.enterContext(patch.object(_EchoHandler, 'do_HEAD', head, create=True))
        self.start.side_effect, self.probe.side_effect = start, self.real_probe

    def test_connect_tls_and_explicit_service_refusal_have_distinct_outcomes(self):
        self.answers = ['connect', 'tls', 429]
        reply = self.run_plan('--resumable', expected=1)
        self.assertEqual([(r['result'], r['stage'], r.get('http_status')) for r in reply['rows']], [
            ('path_unconfirmed', 'connect', None), ('path_unconfirmed', 'tls', None),
            ('target_refused', 'response', 429)])
        self.assertFalse({'checked_receipt', 'resume'} & reply.keys())
        self.assertNotIn('private-detail', json.dumps(reply))
        self.assertEqual(self.opens, ['owner.invalid:443'] * 3)
        self.assertEqual(self.heads, [('owner.invalid', '/', None)])

    def test_malformed_header_and_invalid_status_do_not_publish_server_text_or_continue(self):
        self.answers = ['malformed', 999, 204]
        reply = self.run_plan(expected=1)
        self.assertEqual([(r['result'], r['stage'], r['reason']) for r in reply['rows']], [
            ('path_unconfirmed', 'read_http', 'invalid_http'), ('target_refused', 'read_http', 'invalid_http')])
        self.assertEqual((self.answers, reply['skipped']), ([204], 1))
        self.assertNotIn('http_status', str(reply))
        self.assertNotIn('private-detail', str(reply))

    def test_named_series_keeps_failure_and_resumes_only_the_remaining_services(self):
        self.args[-1] = ','.join(_NAMES)
        self.answers = [204, 'certificate', 'closed', 204, 204]

        def pause(*args):
            check = self.real_probe(*args)
            if len(self.opens) == 2:
                signal.raise_signal(signal.SIGINT)
            return check

        self.probe.side_effect = pause
        first = self.run_plan('--checkpoint', 'local', expected=2)
        row, = first['rows']
        self.assertEqual(row['checks'][1], dict(result='path_unconfirmed', stage='tls', reason='certificate_unverified'))
        self.assertEqual(row['reason'], 'certificate_unverified')
        self.assertEqual(row['checks'][0]['stage'], 'response')
        path = self.home / '.pwb-node-check-local.conf'
        receipt = path.read_text()
        self.assertNotIn('private-detail', receipt)
        path.write_text(receipt.replace('uv', 'ue'))
        self.assertEqual(self.cli('--resume', 'local', expected=2)['code'], 'resume_changed')
        path.write_text(receipt)
        plan = self.cli('--resume', 'local')
        self.assertEqual((plan['completed'], plan['requests']), ([row], 4))
        done = self.run_plan('--resume', 'local', plan=plan, expected=1)
        self.assertEqual(done['available_rows'], [3])
        self.assertEqual(done['rows'][1]['checks'], [
            dict(result='path_unconfirmed', stage='read_http', reason='connection_closed')])
        restored = self.cli('--resume', 'local')
        self.assertEqual((restored['completed'], restored['requests']), (done['rows'], 0))
        self.assertEqual(self.cli('--from-check', 'local', '--serve', '2', expected=2)['code'], 'row_not_passed')
        self.assertEqual(self.opens, [name + ':443' for name in (*_NAMES, _NAMES[0], *_NAMES)])
        self.assertEqual(self.heads, [(name, '/', None) for name in (_NAMES[0], _NAMES[0], *_NAMES)])
        for marker in ('private-detail', *_NAMES):
            self.assertNotIn(marker, str(done))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_gateway_and_results_show_per_service_errors_after_restore(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        owner = self.attach(self.server.app, self.server.server)
        self.page.goto(self.page.url.split('#')[0] + '#gateway')
        self.page.reload()
        panel = self.page.locator('#node-port')
        self.answers = [204, 'certificate', 204, 'closed']

        def run(*args):
            if self.probe.call_count == 5:
                return dict(result='timeout', stage='send_head')
            check = self.real_probe(*args)
            if self.probe.call_count == 2:
                owner.stop.set()
            return check

        self.probe.side_effect = run
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill(','.join(_NAMES))
        panel.get_by_label('Check name (optional)').fill('morning')
        PersonalBrowser.button(panel, 'Review and save progress').click()
        panel.get_by_label('I control the selected nodes').check()
        PersonalBrowser.button(panel, 'Check all nodes').click()
        expect(panel).to_contain_text('Check interrupted')
        PersonalBrowser.button(panel, 'Review saved check').click()
        expect(panel).to_contain_text('Already checked rows to skip · 1 (Service 2 · Could not verify the service certificate)')
        expect(panel).to_contain_text('Up to 4 HTTPS requests')
        self.assertEqual(self.probe.call_count, 2)
        panel.get_by_label('I control the selected nodes').check()
        PersonalBrowser.button(panel, 'Check all nodes').click()

        def check(table):
            expect(table).to_contain_text('Service 1 · HTTP 204')
            expect(table).to_contain_text('Service 2 · Could not verify the service certificate')
            expect(table).to_contain_text('Service 2 · Connection closed while reading HTTP headers')
            expect(table).to_contain_text('Service 1 · Timeout · Sending HEAD')
            expect(table.get_by_role('button')).to_have_count(0)
            for marker in ('private-detail', nodes._KEY, nodes._USER, *_NAMES):
                self.assertNotIn(marker, table.inner_text())

        check(panel.locator('tbody'))
        PersonalBrowser.button(panel, 'Clear node results').click()
        expect(panel.locator('tbody')).to_have_count(0)
        PersonalBrowser.button(panel, 'Review saved check').click()
        check(panel.locator('tbody'))
        self.page.locator('.nav[data-tab="results"]').click()
        self.page.locator('#show-personal-nodes').check()
        check(self.page.locator('#personal-node-rows'))
        self.assertEqual(self.probe.call_count, 5)
