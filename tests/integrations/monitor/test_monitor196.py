"""One fixed loopback CONNECT listener and a synthetic offline worker for a page set."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import crawl4ai as monitor
from proxy_workbench.integrations.monitor.desktop import DesktopSession
from tests.integrations.monitor.test_monitor182 import ARGS, DIGEST, LocalPage, PAGE


SECOND = 'https://site.test/second'
THIRD = 'https://site.test/third'


@unittest.skipUnless(os.name == 'posix', 'Linux state directory operations')
class PageSetTests(LocalPage, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = self.root / 'markdown.sha256'
        self.pause = self.enterContext(patch.object(monitor, 'time')).sleep
        self.source = ['--personal-port', str(self.server.server_port)]
        self.args = [*ARGS, '--also-page', SECOND, '--state-dir', str(self.root)]

    def invoke(self, args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = entry.main(['change-monitor', *self.source, '--confirm-personal', *args])
        self.assertEqual(status, expected, err.getvalue())
        self.assertEqual((err if status in (0, 3) else out).getvalue(), '')
        report = out.getvalue() + err.getvalue()
        for value in ('PRIVATE', 'PUBLIC', 'site.test', 'other.test', '/second', str(self.root)):
            self.assertNotIn(value, report)
        return json.loads(report)

    def test_independent_comparisons_follow_urls_even_when_reordered(self):
        events = []

        def convert(*args, **kwargs):
            path = self.server.requests[-1]
            events.append((path, len(self.server.checks)))
            self.assertEqual(kwargs['input'], PAGE)
            return SimpleNamespace(stdout=(digests[path] + '\n').encode())

        self.run_worker.side_effect = convert
        self.pause.side_effect = lambda seconds: events.append(('delay', seconds))
        digests = {'/only': DIGEST, '/second': '2' * 64}
        first = self.invoke(self.args)
        self.assertEqual(first, dict(ok=True, identity_verified=False, changed=None, pages=[
            dict(markdown_sha256=d, changed=None) for d in digests.values()]))
        self.assertEqual(events, [('/only', 1), ('delay', 1), ('/second', 2)])
        before = self.state.read_bytes()
        self.assertEqual(len(before), 2 * 130)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        reverse = [ARGS[0], SECOND, *ARGS[2:], '--also-page', ARGS[1], '--state-dir', str(self.root)]
        self.assertFalse(self.invoke(reverse)['changed'])
        self.assertEqual(self.state.read_bytes(), before)
        digests['/second'] = '3' * 64
        result = self.invoke(reverse, 3)
        self.assertTrue(result['changed'])
        self.assertEqual(result['pages'], [dict(markdown_sha256='3' * 64, changed=True),
                                           dict(markdown_sha256=DIGEST, changed=False)])
        self.assertFalse(self.invoke(self.args)['changed'])
        self.assertEqual([host for host, _ in self.server.tunnels], ['site.test:443'] * 8)
        self.assertEqual(self.server.checks, ['/status'] * 8)
        self.assertEqual(self.pause.call_args_list, [call(1)] * 4)

    def test_existing_single_page_file_still_matches(self):
        config = [ARGS[1], 'site.test', 'PUBLIC', 'firecrawl', 'localhost/workbench-firecrawl:1af9901a5d61',
                  self.server.server_port]
        raw = json.dumps(['monitor-v1', config, DIGEST], separators=(',', ':')).encode()
        record = f'{DIGEST} {hashlib.sha256(raw).hexdigest()}\n'.encode()
        self.state.write_bytes(record)
        self.state.chmod(0o600)
        result = self.invoke([*ARGS, '--state-dir', str(self.root)])
        self.assertEqual(result, dict(ok=True, identity_verified=False, markdown_sha256=DIGEST, changed=False))
        self.assertEqual(self.state.read_bytes(), record)
        self.pause.assert_not_called()

    def test_validate_entire_set_before_first_request(self):
        for bad in (ARGS[1], SECOND, 'https://other.test/x', SECOND + '?private', SECOND + '#wrong',
                    'http://site.test/third', 'https://site.test:8080/third', 'https://site.test/../third'):
            self.assertEqual(self.invoke([*self.args, '--also-page', bad], 1)['code'], 'owned_page_required')
        extra = [x for i in range(4) for x in ('--also-page', THIRD + str(i))]
        for args in (self.args[:-2], self.args[:-2] + ['--baseline', DIGEST],
                     ['--also-page', SECOND], self.args + extra):
            self.assertEqual(self.invoke(args, 1)['code'], 'invalid_arguments')
        self.assertFalse(self.server.checks)
        self.assertFalse(self.server.tunnels)
        self.assertFalse(self.state.exists())

    def test_reject_changed_set_or_truncated_state_before_traffic(self):
        self.invoke(self.args)
        self.server.checks.clear()
        self.server.tunnels.clear()
        changed = [THIRD if value == SECOND else value for value in self.args]
        for args in (changed, ['--crawl4ai', *self.args[1:]]):
            self.assertEqual(self.invoke(args, 1)['code'], 'state_mismatch')
        self.state.write_bytes(self.state.read_bytes()[:130])
        self.assertEqual(self.invoke([*ARGS, '--state-dir', str(self.root)], 1)['code'], 'state_mismatch')
        self.assertEqual(self.invoke(self.args, 1)['code'], 'state_mismatch')
        self.assertFalse(self.server.checks)
        self.assertFalse(self.server.tunnels)

    def test_later_refusal_stops_without_partial_updates_or_redirects(self):
        args = ['--crawl4ai', *self.args[1:], '--also-page', THIRD]
        self.invoke(args)
        before = self.state.read_bytes()
        self.run_worker.return_value.stdout = b'2' * 64 + b'\n'
        for status, body, code in ((302, PAGE, 'service_refused'), (429, PAGE, 'rate_limited'),
                                   (200, PAGE.replace(b'PUBLIC', b'bad'), 'ownership_unverified')):
            self.server.requests.clear()
            self.server.tunnels.clear()
            self.run_worker.reset_mock()
            self.server.code, self.server.body = 200, PAGE

            def refuse_next(_):
                self.server.code, self.server.body = status, body

            self.pause.side_effect = refuse_next
            self.assertEqual(self.invoke(args, 1), dict(ok=False, code=code))
            self.assertEqual(self.server.requests, ['/only', '/second'])
            self.assertEqual([host for host, _ in self.server.tunnels], ['site.test:443'] * 2)
            self.run_worker.assert_called_once()
            self.assertEqual(self.state.read_bytes(), before)

    def test_recheck_port_between_pages_before_connect(self):
        self.pause.side_effect = lambda _: self.server.status.update(available=0)
        self.assertEqual(self.invoke(self.args, 1)['code'], 'personal_listener_required')
        self.assertEqual(self.server.checks, ['/status'] * 2)
        self.assertEqual(self.server.requests, ['/only'])
        self.assertFalse(self.state.exists())

    def test_desktop_cannot_select_new_route_for_next_page(self):
        self.source = ['--desktop-stdin']
        port = self.server.server_port
        approved = (port, {'device_budget': 100000})
        changed = (port + 1, approved[1])
        session = DesktopSession(45671, 'a' * 43, 'acc_' + 'b' * 24)
        with patch.object(DesktopSession, 'from_stdin', return_value=session), \
                patch.object(DesktopSession, 'approved_route', side_effect=[approved] * 4 + [changed]):
            self.assertEqual(self.invoke(self.args, 1)['code'], 'personal_route_changed')
        self.assertEqual(self.server.requests, ['/only'])
        self.assertEqual(self.server.checks, ['/status'] * 2)
        self.assertFalse(self.state.exists())
