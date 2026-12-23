"""Scheduled CLI invocations share only one private, settings-bound digest."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import pages as cli, crawl4ai as monitor
from tests.support.offline_guard import offline_network


URL = 'https://site.test/only'
PAGE = b'<head><meta name="proxy-workbench-owner" content="PUBLIC"></head><body>PRIVATE</body>'
FIRST, SECOND = '1' * 64, '2' * 64


@unittest.skipUnless(os.name == 'posix', 'Linux state directory operations')
class WatchTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.home / 'PRIVATE'
        self.root.mkdir(mode=0o700)
        self.state = self.root / 'markdown.sha256'
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.enterContext(patch.object(monitor, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(monitor, 'os', SimpleNamespace(geteuid=lambda: 1000, environ=os.environ)))
        self.route = self.enterContext(patch.object(cli, '_check'))
        self.page = self.enterContext(patch.object(monitor, '_page', return_value=PAGE))
        self.worker = self.enterContext(patch.object(subprocess, 'run'))
        self.worker.return_value.stdout = (FIRST + '\n').encode()

    def invoke(self, *extra, expected=0, engine='crawl4ai', marker='PUBLIC', port=48001, url=URL,
               directory=True):
        args = ['change-monitor', '--personal-port', str(port), '--confirm-personal']
        if engine:
            args.extend(['--' + engine, url, '--confirm-owner', 'site.test', '--owner-meta', marker])
        if directory:
            args.extend(['--state-dir', str(self.root)])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = entry.main([*args, *extra])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, expected, err.getvalue())
        self.assertEqual((err if status in (0, 3) else out).getvalue(), '')
        raw = out.getvalue() + err.getvalue()
        for value in ('PRIVATE', 'PUBLIC', 'site.test', str(self.home)):
            self.assertNotIn(value, raw)
        result = json.loads(raw)
        self.assertIs(result['ok'], status in (0, 3))
        if not result['ok']:
            self.assertEqual(set(result), {'ok', 'code'})
        return result

    def test_both_engines_advance_only_on_a_successful_change(self):
        for engine in ('crawl4ai', 'firecrawl'):
            with self.subTest(engine=engine):
                for digest, expected, changed in ((FIRST, 0, None), (FIRST, 0, False),
                                                  (SECOND, 3, True), (SECOND, 0, False)):
                    self.worker.return_value.stdout = (digest + '\n').encode()
                    result = self.invoke(engine=engine, expected=expected)
                    self.assertIs(result['changed'], changed)
                    self.assertEqual(result['markdown_sha256'], digest)
                    self.assertEqual(list(self.root.iterdir()), [self.state])
                    self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o600)
                    self.assertRegex(self.state.read_text(), digest + r' [a-f0-9]{64}\n\Z')
                self.state.unlink()
        self.assertEqual(self.page.await_count, 8)
        self.assertIs(self.invoke('--baseline', FIRST, directory=False)['changed'], True)

    def test_binding_and_corruption_checked_before_traffic(self):
        self.invoke()
        before = self.state.read_bytes()
        self.route.reset_mock()
        for args in (dict(engine='firecrawl'), dict(url=URL + '/new'), dict(marker='OTHER'), dict(port=48002)):
            self.assertEqual(self.invoke(expected=1, **args)['code'], 'state_mismatch')
        with patch.dict(monitor._IMAGES, crawl4ai='another-version'):
            self.assertEqual(self.invoke(expected=1)['code'], 'state_mismatch')
        self.assertEqual(self.state.read_bytes(), before)
        for bad in (b'', before + b'x', b'x' * 65536, b'0' + before[1:]):
            self.state.write_bytes(bad)
            self.invoke(expected=1)
            self.assertEqual(self.state.read_bytes(), bad)
        self.route.assert_not_called()

    def test_busy_or_unsafe_storage_rejected_before_traffic(self):
        import fcntl
        with cli.corporate_bundle._directory(self.root) as fd:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.invoke(expected=1)['code'], 'state_busy')
        self.root.chmod(0o755)
        self.invoke(expected=1)
        self.root.chmod(0o700)
        target = self.home / 'unrelated'
        target.write_bytes(b'PRIVATE')
        target.chmod(0o600)
        self.state.symlink_to(target)
        self.invoke(expected=1)
        self.state.unlink()
        self.state.hardlink_to(target)
        self.invoke(expected=1)
        self.state.unlink()
        os.mkfifo(self.state)
        self.invoke(expected=1)
        self.state.unlink()
        (self.root / 'other').touch()
        self.invoke(expected=1)
        self.assertEqual(target.read_bytes(), b'PRIVATE')
        self.route.assert_not_called()

    def test_refusals_do_not_advance_the_state_or_retry(self):
        self.page.side_effect = cli.MonitorError('rate_limited')
        self.assertEqual(self.invoke(expected=1)['code'], 'rate_limited')
        self.assertFalse(self.state.exists())
        self.page.side_effect = None
        self.invoke()
        before = self.state.read_bytes()
        self.page.side_effect = cli.MonitorError('service_refused')
        self.assertEqual(self.invoke(expected=1)['code'], 'service_refused')
        self.page.side_effect = None
        self.page.return_value = b'<head></head>'
        self.assertEqual(self.invoke(expected=1)['code'], 'ownership_unverified')
        self.page.return_value = PAGE
        self.worker.side_effect = subprocess.TimeoutExpired('PRIVATE', 60)
        self.assertEqual(self.invoke(expected=1)['code'], 'crawl4ai_unavailable')
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(self.worker.call_count, 2)
        self.assertEqual(self.route.call_count, 5)
        self.assertEqual(self.page.await_count, 5)
        for call in self.page.await_args_list:
            self.assertEqual(call.args, (URL, 'http://127.0.0.1:48001'))

    def test_failed_publication_preserves_previous_digest(self):
        self.invoke()
        before = self.state.read_bytes()
        self.worker.return_value.stdout = (SECOND + '\n').encode()
        with patch.object(os, 'replace', side_effect=OSError('PRIVATE')):
            self.assertEqual(self.invoke(expected=1)['code'], 'state_unavailable')
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [self.state])
        self.assertIs(self.invoke(expected=3)['changed'], True)

    def test_rejects_mixed_modes(self):
        self.invoke('--baseline', FIRST, expected=2)
        self.invoke('--state-dir', str(self.home), expected=2)
        self.invoke(engine=None, expected=1)
        self.invoke('--output', 'proxies.json', engine=None, expected=1)
        self.invoke('--reuse-seconds', '60', expected=1)
        self.route.assert_not_called()
