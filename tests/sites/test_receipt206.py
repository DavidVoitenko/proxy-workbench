"""Private review of linked owner-har recordings from an isolated Desktop and TLS fixture."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_cli, owner_fetch_receipts
from tests.sites import test_retention203 as sessions


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class ReceiptReview(unittest.TestCase):
    cli = sessions.PrivateDelivery.cli
    request = sessions.PrivateDelivery.request

    def setUp(self):
        sessions.PrivateDelivery.setUp(self)
        self.enterContext(patch.object(owner_fetch_receipts, 'time', self.clock))

    def capture(self, name, prior=None, code=0):
        destination = self.home / (name + '.receipt')
        session = self.home / (name + '.session')
        opts = ['--session-file', self.home / (prior + '.session')] if prior else []
        report = self.cli(code, *self.get, *opts, '--output', self.home / (name + '.har'),
                          '--save-session', session, '--save-receipt', destination)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        secrets = [self.target, self.capability, self.body['group'], '192.0.2.9', '2001:DB8::2']
        if code == 0:
            secrets.extend(json.loads(session.read_text()).values())
            secrets.extend(value for key, value in report['delivery'].items() if key.endswith('_tag'))
        for secret in secrets:
            self.assertNotIn(secret, destination.read_text())
        return destination

    def review(self, expected, *paths):
        argv = ['owner-har', '--review-session', *map(str, paths)]
        with patch.object(owner_fetch_cli, '_post', side_effect=AssertionError('unexpected POST')), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(__main__.main(argv), expected, err.getvalue())
        for secret in (self.capability, self.target, str(self.home), 'previous', 'current', 'private-marker'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertFalse(out.getvalue())
            return
        return json.loads(out.getvalue())

    def test_change_then_refusal_and_countdown(self):
        first = self.capture('a')
        self.server.addresses = ['192.0.2.9']
        second = self.capture('b', 'a')
        self.server.status, self.server.delay = 429, '500'
        third = self.capture('c', 'b', 1)
        self.clock.now += 123
        report = self.review(1, first, second, third)
        self.assertEqual(report['exit_changes'], [2])
        self.assertEqual(report['failures'], [3])
        self.assertEqual(report['requests'][2], dict(request=3, status=429, result='http_error',
                                                     exit_comparison='unknown'))
        self.assertEqual((report['recorded_pause'], report['retry_after']), ('active', 377))
        self.clock.now += 377
        self.assertEqual(self.review(1, first, second, third)['recorded_pause'], 'elapsed')
        self.assertEqual(len(self.server.requests), 3)

    def test_window_rollover_and_missing_header_do_not_imply_change(self):
        first = self.capture('a')
        self.clock.now += 100
        second = self.capture('b', 'a')
        self.clock.now += 21
        third = self.capture('c', 'b')
        self.server.addresses = []
        fourth = self.capture('d', 'c')
        report = self.review(0, first, second, third, fourth)
        self.assertEqual([r['exit_comparison'] for r in report['requests']],
                         ['unknown', 'same', 'unknown', 'unknown'])
        self.assertEqual(report['recorded_pause'], 'unobserved')
        feedback = self.home / 'feedback'
        self.cli(0, '--session-file', self.home / 'd.session', '--report-unavailable', '--save-receipt', feedback)
        report = self.review(1, first, second, third, fourth, feedback)
        self.assertEqual(report['failures'], [4])
        self.assertEqual(report['requests'][3]['feedback'], 'unavailable')
        self.assertEqual(report['retry_after'], 300)
        self.assertEqual(len(self.server.requests), 4)

    def test_terminal_transfer_error_and_untrusted_inputs(self):
        first = self.capture('a')
        other = self.capture('other')
        self.server.truncated = True
        failed = self.capture('b', 'a', 1)
        report = self.review(1, first, failed)
        self.assertEqual(report['failures'], [2])
        self.assertEqual(report['requests'][1]['status'], 200)
        for args in ((other, failed), (failed, first), (first, failed, other), (first, first),
                     (first, '--port', '1'), (first, '--confirm-get'), (first, '--review-session', other)):
            self.review(2, *args)
        link = self.home / 'symlink'
        link.symlink_to(first)
        self.review(2, link)
        first.chmod(0o644)
        self.review(2, first)
        first.chmod(0o600)
        data = json.loads(first.read_text())
        for change in (dict(status=True), dict(result='private-marker'), dict(exit_comparison='changed'),
                       dict(retry_after=5), dict(extra=self.capability)):
            first.write_text(json.dumps(dict(data, **change)))
            self.review(2, first)
        first.write_text('{"status":200,' + json.dumps(data)[1:])
        self.review(2, first)

    def test_preflight_guards(self):
        self.cli(2, *self.get, '--output', self.a, '--save-session', self.b, '--save-receipt', self.a)
        self.cli(2, *self.get, '--output', self.a, '--save-session', self.b, '--save-receipt', self.b)
        self.cli(2, *self.get, '--output', self.a, '--save-receipt', self.b)
        self.cli(2, *self.get, '--output', self.a, '--save-session', self.b, '--save-receipt', self.base[-1])
        self.request(400, **self.record, compare_exit=True)
        self.request(400, **self.record, client_session='a' * 64, delivery_id='b' * 32, compare_exit=1)
        self.assertFalse(self.server.tunnels)
