"""One-route exit evidence using an owned echo. The local TLS path has its own fixture."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.proxies.providers import exit_sample
from proxy_workbench.sites.regions import qa as region_qa


class ExitSample(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.mono = 0.0
        self.calls = []
        self.base = ['--port', '8721', '--echo-url', 'https://echo.example.test/ip']
        self.owner = ['--confirm-owner', 'echo.example.test']

    def sleep(self, seconds):
        self.mono += seconds

    def request(self, args, replies, expected=0, *, sleep=None):
        def echo(port, url, timeout, *, cafile):
            self.assertEqual((port, url), (8721, self.base[-1]))
            self.calls.append(self.mono)
            self.mono += 0.26
            answer = replies.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer if isinstance(answer, tuple) else (200, answer)
        out, err = StringIO(), StringIO()
        with patch.object(region_qa, 'https_echo', echo), redirect_stdout(out), redirect_stderr(err):
            code = exit_sample.main(self.base + args, sleep=sleep or self.sleep,
                                    now=lambda: 1700000000 + self.mono, monotonic=lambda: self.mono)
        self.assertEqual(code, expected, err.getvalue())
        self.assertFalse((out if code == 2 else err).getvalue())
        result = (err if code == 2 else out).getvalue()
        for marker in ('echo.example', '8721', '8.8.8.8', '1.1.1.1', 'private-marker', str(self.home)):
            self.assertNotIn(marker, result)
        return json.loads(result) if result else None

    def test_preview_through_installed_route_and_failures_never_connect(self):
        out = StringIO()
        with patch.object(region_qa, 'https_echo', side_effect=AssertionError), redirect_stdout(out):
            self.assertEqual(entry.main(['exit-sample', *self.base, '--sticky-seconds', '600']), 0)
        self.assertEqual(json.loads(out.getvalue())['requested'], 31)
        for args in (['--samples', '0'], ['--samples', '182'], ['--sticky-seconds', '21'],
                     ['--samples', '2', '--confirm-owner', 'other.example.test'],
                     ['--samples', '2', '--share', str(self.home / 'share')],
                     ['--samples', '2', '--echo-url', 'https://echo.example.test/?private-marker'],
                     ['--samples', '2', '--echo-url', 'https://127.0.0.1/'],
                     ['--samples', '2', '--echo-url', 'https://private-marker@echo.example.test/']):
            with self.subTest(args=args):
                self.request(args, [], expected=2)
        self.assertFalse(self.calls)

    def test_sticky_duration_and_observed_change_bounds(self):
        args = self.owner + ['--sticky-seconds', '60', '--share', str(self.home / 'summary')]
        doc = self.request(args, [b'8.8.8.8', b'8.8.8.8', b'1.1.1.1', b'8.8.8.8'], expected=1)
        self.assertEqual(self.calls, [0, 20, 40, 60])
        self.assertEqual(doc['verdicts']['changed'], 1)
        changes = doc['sample']['changes']
        self.assertEqual([(i['from_exit'], i['to_exit']) for i in changes], [(1, 2), (2, 1)])
        self.assertEqual((changes[0]['from_at'], changes[0]['to_at']), (1700000020, 1700000040))
        data = (self.home / 'summary').read_text()
        self.assertEqual(json.loads(data)['sample']['changes'], changes)
        self.assertNotIn('8.8.8.8', data)
        self.assertNotIn('echo.example', data)
        self.request(args, [], expected=2)

    def test_held_or_switch_of_address_family(self):
        args = self.owner + ['--sticky-seconds', '40']
        doc = self.request(args, [b'8.8.8.8', b'::ffff:8.8.8.8', b'8.8.8.8'])
        self.assertEqual(doc['verdicts']['held'], 1)
        doc = self.request(args, [b'8.8.8.8', b'2606:4700:4700::1111', b'8.8.8.8'], expected=1)
        self.assertEqual(doc['sample']['changes'], [])
        self.assertEqual(doc['verdicts']['not_contradicted'], 1)
        self.assertEqual(doc['sessions'][0]['family_switches'], 2)

    def test_late_wake_never_catches_up(self):
        doc = self.request(self.owner + ['--sticky-seconds', '80'], [b'8.8.8.8'],
                           expected=1, sleep=lambda dt: self.sleep(dt + 50))
        self.assertEqual(doc['sample']['stop_code'], 'missed_interval')
        self.assertEqual(doc['verdicts']['held'], 0)
        self.assertEqual(self.calls, [0])

    def test_invalid_or_refused_echo_ends_the_run(self):
        for error in (b'private-marker', b'127.0.0.1', b'224.0.0.1', b'1' * 4097,
                      (301, b'private-marker'), (503, b''), region_qa.EchoFailure('echo_timeout')):
            doc = self.request(self.owner + ['--samples', '4'], [b'8.8.8.8', error], expected=1)
            self.assertEqual(doc['observations']['unknown'], 1)
            self.assertEqual(doc['sample']['attempted'], 2)
            self.assertTrue(doc['sample']['stop_code'])

    def test_destinations_checked_before_first_request(self):
        obj = self.home / 'test.json'
        args = self.owner + ['--samples', '2', '--output', str(obj)]
        self.request(args + ['--share', str(obj)], [], expected=2)
        self.assertFalse(obj.exists())
        self.request(args, [b'8.8.8.8', b'8.8.8.8'])
        self.assertEqual(json.loads(obj.read_text())['repetition']['repeated_assignments'], 1)
        self.request(args, [], expected=2)
