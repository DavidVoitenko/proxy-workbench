"""Desktop owner HTTP handler and a non-forwarding HTTPS page on loopback."""
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.web import app as gui
from proxy_workbench.base import route_policy
from proxy_workbench.network import system_proxy_gateway
from tests.gateway.test_crawlee182 import metered_selection
from tests.integrations.monitor.test_monitor182 import ARGS, DIGEST, LocalPage


TOKEN = 'synthetic_' + 'a' * 33
ACCESS = 'acc_' + 'b' * 24
OWNER = ['--confirm-owner', 'site.test']


class DesktopTests(LocalPage, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN=''))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.desktop = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), gui.Handler))
        self.desktop.app = SimpleNamespace(token=TOKEN, data=self.root, personal=SimpleNamespace(handle=self.personal))
        self.session = dict(api_port=self.desktop.server_port, api_token=TOKEN, access_id=ACCESS)
        self.enterContext(patch.object(system_proxy_gateway, 'select', self.select))
        self.changes = {}
        self.reads = 0
        self.access = ACCESS
        # The client closes a refused reply without reading its body, so a slow
        # handler thread can fail to finish it. The standard server prints that
        # to the process-wide stderr, in the middle of the output under test.
        self.disconnects = []
        self.addCleanup(self.assert_only_disconnects)
        for server in (self.server, self.desktop):
            server.handle_error = lambda *_: self.disconnects.append(sys.exc_info()[1])
        worker = threading.Thread(target=self.desktop.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.desktop.shutdown)

    def assert_only_disconnects(self):
        self.assertEqual([exc for exc in self.disconnects if not isinstance(exc, ConnectionError)], [])

    def select(self, app, *, allow_public):
        self.assertIs(app, self.desktop.app)
        self.assertFalse(allow_public)
        self.reads += 1
        self.state = self.changes.get(self.reads)
        self.port = self.server.server_port
        if self.state == 'port':
            self.port = 48001 if self.port != 48001 else 48002
        names = ['site.test', 'other.test'] if self.state == 'extra' else ['site.test']
        policy = route_policy.Policy(dict(schema=1, rules=[dict(match=n, action='allow') for n in names]))
        return metered_selection(self.port, policy, lambda p: self.assertEqual(p, self.port))

    def personal(self, action, body):
        self.assertEqual((action, body), ('listener-status', {}))
        if self.state == 'stopped':
            return dict(listener=None)
        listener = dict(id='acc_' + 'c' * 24 if self.state == 'account' else self.access,
                        url=f'http://127.0.0.1:{self.port}', device_metered=self.state != 'unmetered',
                        device_revoked=self.state == 'revoked')
        if self.state == 'url':
            listener['url'] = 'http://other.test:8080'
        if self.state != 'missing':
            listener['device_budget'] = dict(limit_bytes=10000, remaining_bytes=10000 - self.reads, exhausted=False)
        listener['provider_budget'] = dict(limit_bytes=30000 if self.state == 'limit' else 20000,
                                           remaining_bytes=0 if self.state == 'empty' else 15000, exhausted=False)
        if self.state == 'invalid':
            listener['account_budget'] = dict(limit_bytes=1, remaining_bytes=True, exhausted=False)
        return dict(listener=listener)

    def invoke(self, args, expected=0, raw=None, confirm=True):
        self.reads = 0
        out, err = io.StringIO(), io.StringIO()
        argv = ['change-monitor', '--desktop-stdin']
        if confirm:
            argv.append('--confirm-personal')
        stdin = io.StringIO(json.dumps(self.session) if raw is None else raw)
        with patch.object(sys, 'stdin', stdin), redirect_stdout(out), redirect_stderr(err):
            try:
                status = entry.main(argv + args)
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, expected, err.getvalue())
        self.assertEqual((err if status in (0, 3) else out).getvalue(), '')
        report = out.getvalue() + err.getvalue()
        for value in (TOKEN, ACCESS, 'acc_', 'PRIVATE', 'PUBLIC', 'site.test'):
            self.assertNotIn(value, report)
        return json.loads(report)

    def test_client_settings_only_after_authentication_and_second_check(self):
        port = f'http://127.0.0.1:{self.server.server_port}'
        for client, settings in [('firecrawl', {'PROXY_SERVER':port}), ('crawl4ai', {'proxy_config':{'server':port}})]:
            args = ['--client-settings', client, *OWNER]
            self.assertEqual(self.invoke(args), dict(ok=True, identity_verified=True, client=client, settings=settings))
            self.assertEqual(self.reads, 2)
            self.changes[2] = 'revoked'
            self.assertEqual(self.invoke(args, 1)['code'], 'personal_route_unavailable')
            self.changes.clear()
            self.assertEqual(self.invoke([*args, '--also-page', ARGS[1]], 1)['code'], 'invalid_arguments')
            self.assertEqual(self.reads, 0)
        self.assertFalse(self.server.tunnels)
        self.run_worker.assert_not_called()

    def test_one_owned_page_with_each_engine_and_no_leaks(self):
        for engine in ('--firecrawl', '--crawl4ai'):
            result = self.invoke([engine, *ARGS[1:], '--baseline', DIGEST])
            self.assertEqual(result, dict(ok=True, identity_verified=True, markdown_sha256=DIGEST, changed=False))
            self.assertEqual(self.reads, 4)
        self.assertEqual(self.server.checks, ['/status'] * 2)
        self.assertEqual(self.server.requests, ['/only'] * 2)
        self.assertEqual([host for host, _ in self.server.tunnels], ['site.test:443'] * 2)
        self.assertEqual(self.run_worker.call_count, 2)
        headers = self.server.headers_seen + [h for _, h in self.server.tunnels]
        for hidden in (TOKEN, ACCESS, 'X-Workbench-Token'):
            self.assertNotIn(hidden, str(self.run_worker.call_args_list))
            for item in headers:
                self.assertNotIn(hidden, str(item))

    def test_invalid_or_mixed_sessions_and_owner_fail_before_status(self):
        for raw in ('', 'x' * 1025, '{}', '{"api_port":1,' + json.dumps(self.session)[1:],
                    json.dumps(self.session | dict(api_port=True)), json.dumps(self.session | dict(access_id=TOKEN)),
                    json.dumps(self.session | dict(api_token=TOKEN + '\n'))):
            self.assertEqual(self.invoke(ARGS, 1, raw)['code'], 'invalid_desktop_session')
        self.invoke(ARGS, 2, confirm=False)
        self.invoke(ARGS + ['--personal-port', '48001'], 2)
        for args in ([], ARGS[:2], ARGS[:-2], ARGS[:3] + ['other.test'] + ARGS[4:], ['--confirm-owner', '*.test']):
            self.invoke(args, 1)
            self.assertEqual(self.reads, 0)
        self.assertEqual(self.invoke(ARGS, 1, json.dumps(self.session | dict(api_token='b' * 43)))['code'],
                         'desktop_unavailable')
        self.invoke(['--confirm-owner', 'other.test'], 1)
        self.assertFalse(self.server.checks)
        self.assertFalse(self.server.tunnels)

    def test_approval_changes_before_connect_stop_all_requests(self):
        for change in ('port', 'account', 'stopped', 'revoked', 'unmetered', 'url', 'extra',
                       'limit', 'missing', 'invalid', 'empty'):
            with self.subTest(change=change):
                self.changes = {2: change}
                self.invoke(ARGS, 1)
                self.assertEqual(self.reads, 2)
        self.assertFalse(self.server.tunnels)
        self.run_worker.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'Linux state directory')
    def test_post_fetch_and_post_worker_checks_protect_state(self):
        args = ARGS + ['--state-dir', str(self.root)]
        self.invoke(args)
        state = self.root / 'markdown.sha256'
        before = state.read_bytes()
        self.run_worker.return_value.stdout = b'2' * 64 + b'\n'
        self.changes = {3: 'revoked'}
        self.invoke(args, 1)
        self.assertEqual(self.run_worker.call_count, 1)
        self.changes = {4: 'limit'}
        self.assertEqual(self.invoke(args, 1)['code'], 'personal_route_changed')
        self.assertEqual(self.run_worker.call_count, 2)
        self.changes = {}
        self.session['access_id'] = self.access = 'acc_' + 'd' * 24
        self.assertEqual(self.invoke(args, 1)['code'], 'state_mismatch')
        self.assertEqual(len(self.server.tunnels), 3)
        self.assertEqual(state.read_bytes(), before)
        self.session['access_id'] = self.access = ACCESS
        self.assertTrue(self.invoke(args, 3)['changed'])

    def test_export_checks_approval_and_never_includes_private_settings(self):
        path = self.root / 'proxies.json'
        args = OWNER + ['--output', str(path)]
        self.changes = {2: 'account'}
        self.invoke(args, 1)
        self.assertFalse(path.exists())
        self.changes = {}
        self.assertTrue(self.invoke(OWNER)['identity_verified'])
        self.assertTrue(self.invoke(args)['identity_verified'])
        self.assertEqual(self.reads, 3)
        self.assertEqual(json.loads(path.read_bytes()), {'workbench-personal': {
            'label': 'Workbench personal', 'url': f'http://127.0.0.1:{self.server.server_port}',
            'reuse_time_minimum': 300}})
        self.assertFalse(self.server.tunnels)

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'non-root Compose preparation')
    def test_compose_failure_if_route_changes_while_writing(self):
        self.changes = {3: 'port'}
        result = self.invoke(OWNER + ['--compose-dir', str(self.root)], 1)
        self.assertEqual(result, dict(ok=False, code='personal_route_changed'))
        self.assertFalse(self.server.tunnels)
        self.run_worker.assert_not_called()
        for name in ('proxies.json', 'monitor.env'):
            content = (self.root / name).read_text()
            for value in (TOKEN, ACCESS, 'site.test'):
                self.assertNotIn(value, content)
