"""Failure, interrupt, and ambiguity checks for proxy_workbench.proxies.providers.exit_sample."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import exit_sample
from proxy_workbench.sites.regions import qa as region_qa
from tests.support.offline_guard import offline_network


class ExitSampleInterruptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.mono = 0.0
        self.calls = []
        self.base = ['--port', '8721', '--echo-url', 'https://echo.example.test/ip',
                     '--confirm-owner', 'echo.example.test']

    def _run(self, args, replies, *, on_sleep=None):
        def echo(port, url, timeout, *, cafile):
            self.calls.append(self.mono)
            self.mono += 0.2
            item = replies.pop(0)
            item = item() if callable(item) else item
            if isinstance(item, BaseException):
                raise item
            return item if isinstance(item, tuple) else (200, item)

        def sleep(seconds):
            self.mono += seconds
            if on_sleep is not None:
                on_sleep()

        out, err = StringIO(), StringIO()
        with patch.object(region_qa, 'https_echo', echo), redirect_stdout(out), redirect_stderr(err):
            code = exit_sample.main(self.base + args, sleep=sleep,
                                    now=lambda: 1700000000 + self.mono, monotonic=lambda: self.mono)
        return code, out.getvalue(), err.getvalue()

    def test_ctrl_c_during_first_check_and_wait_stops_without_outputs(self):
        def stop_wait():
            raise KeyboardInterrupt

        for idx, (replies, on_sleep) in enumerate((([KeyboardInterrupt()], None), ([b'8.8.8.8'], stop_wait))):
            out_file, share_file = self.home / f'out-{idx}.json', self.home / f'share-{idx}.json'
            self.calls.clear()
            code, out, err = self._run(
                ['--samples', '3', '--output', str(out_file), '--share', str(share_file)],
                replies, on_sleep=on_sleep,
            )
            self.assertEqual((code, out, err), (130, '', ''))
            self.assertEqual(len(self.calls), 1)
            self.assertFalse(out_file.exists() or share_file.exists())

    def test_occupied_output_after_preflight_is_not_overwritten(self):
        for idx, name in enumerate(('out', 'share')):
            out_file, share_file = self.home / f'o-{idx}.json', self.home / f's-{idx}.json'
            target = out_file if name == 'out' else share_file
            code, out, err = self._run(
                ['--samples', '1', '--output', str(out_file), '--share', str(share_file)],
                [lambda t=target: (t.write_text(f'keep-{name}', encoding='utf-8'), b'8.8.8.8')[1]],
            )
            self.assertEqual((code, out), (2, ''))
            self.assertEqual(json.loads(err)['error'], 'output_exists')
            self.assertEqual(target.read_text(encoding='utf-8'), f'keep-{name}')
        self.assertFalse((self.home / 's-0.json').exists())

    def test_explicit_tls_failure_or_timeout_never_reports_held(self):
        for replies, expected_calls, reason in (
            ([b'8.8.8.8', region_qa.EchoFailure('echo_tls_failed')], 2, 'echo_tls_failed'),
            ([b'8.8.8.8', b'8.8.8.8', region_qa.EchoFailure('echo_timeout')], 3, 'echo_timeout'),
        ):
            self.calls.clear()
            code, out, err = self._run(['--sticky-seconds', '40'], list(replies))
            self.assertEqual((code, err), (1, ''))
            doc = json.loads(out)
            self.assertEqual((len(self.calls), doc['verdicts']['held'], doc['sample']['stop_code']),
                             (expected_calls, 0, reason))

    def test_noisy_json_with_conflicting_ip_keys_is_rejected(self):
        code, out, err = self._run(['--samples', '2'], [b'{"noise":1,"ip":"8.8.8.8","ip":"1.1.1.1"}', b'8.8.8.8'])
        self.assertEqual((code, err), (1, ''))
        doc = json.loads(out)
        self.assertEqual((doc['observations']['unknown'], doc['sample']['attempted'], doc['sample']['stop_code']),
                         (1, 1, 'echo_body_invalid'))
