"""The regular Desktop run overlaps intake and verification through its CLI worker."""
import asyncio
from contextlib import asynccontextmanager, closing
import os
from pathlib import Path
import sqlite3
import sys
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as core
from tests.web import test_quick_start_browser as browser, test_web_quick_start as wizard
from tests.support.offline_guard import offline_network
from tests.proxies.checks.test_cli_resume_collection import A, B, FAST, SLOW


def fixture(argv):
    home = Path(argv[argv.index('--data') + 1])
    log = home / 'events.txt'
    overlap = '--check-as-collected' in argv

    def record(event):
        with log.open('a') as stream:
            stream.write(event + '\n')

    @asynccontextmanager
    async def stream(client, url, *args, **kwargs):
        record('fast' if url == FAST else 'slow')
        if url == SLOW and overlap and not (home / 'resume').exists():
            # No second result can be produced until a real job has
            # committed a checked endpoint from the first source.
            with closing(sqlite3.connect(home / db.DB_FILENAME)) as conn:
                async with asyncio.timeout(12):
                    while not conn.execute("SELECT 1 FROM job_item WHERE state='done'").fetchone():
                        await asyncio.sleep(.02)
                    (home / 'early').touch()
                    await asyncio.Future()
        payload = A if url == FAST else A + '\n' + B
        yield httpx.Response(200, content=(payload + '\n').encode(), request=httpx.Request('GET', url))
        record('end-fast' if url == FAST else 'end-slow')

    def make_client(proxy, config):
        async def answer(request):
            assert proxy in (A, B) and request.url.host == 'service.invalid'
            record('check-a' if proxy == A else 'check-b')
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    async def reachable(proxy, timeout):
        return proxy in (A, B)

    sources = [core.SourcePlan('fast-list', FAST), core.SourcePlan('slow-list', SLOW)]
    with (offline_network() as guard, patch.object(core, 'resolve_collect_sources', return_value=sources),
          patch.object(core, '_source_stream', stream), patch.object(core, 'normalize', core.normalize_custom),
          patch.object(core, 'reachable', reachable), patch.object(core, 'proxy_client', make_client)):
        status = __main__.main(argv)
        assert not guard
        return status


class FullRunOptions(unittest.TestCase):
    setUp = wizard.QuickStartWorker.setUp

    def test_strict_request_and_compatibility(self):
        for body in (dict(action='run', check_as_collected=1), dict(action='run', check_as_collected='true'),
                     dict(action='collect', check_as_collected=True), dict(action='scan', check_as_collected=False),
                     dict(action='run', quick_start=True, check_as_collected=True)):
            with self.assertRaisesRegex(ValueError, 'check_as_collected'):
                self.app.start(dict(body, settings=self.settings))
        for opts in ({}, {'check_as_collected': False}, {'check_as_collected': True}):
            with patch.object(gui.subprocess, 'Popen') as launch:
                launch.return_value.poll.return_value = launch.return_value.wait.return_value = 0
                state = self.app.start(dict(action='run', settings=self.settings, **opts))
                self.app._wait_thread.join(2)
                command = launch.call_args.args[0]
                self.assertEqual('--check-as-collected' in command, bool(opts.get('check_as_collected')))
                self.assertNotIn('--cancel-on-goal', command)
                self.assertNotIn('--deadline', command)
                self.assertEqual(state['check_as_collected'], '--check-as-collected' in command)
        self.assertNotIn('check_as_collected', self.app.settings())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
class DesktopRun(browser.QuickStartFixture):
    def setUp(self):
        super().setUp()
        self.app.save(dict(gui.defaults(), targets=[dict(url='https://service.invalid/health', statuses=[200])],
                           want=0, attempts=1, rate=0, prefilter=0, watch=0, workers=2))
        self.enterContext(patch.object(gui.paths, 'worker_command', lambda *args: [
            sys.executable, '-B', '-m', 'tests.proxies.checks.test_fullrun213', '--fixture', *args]))
        self.page.goto(self.base + '#scan')
        self.box = self.page.locator('#check-as-collected')
        self.launch = self.page.locator('#start')

    def finished(self, status):
        self.app._wait_thread.join(20)
        self.assertFalse(self.app._wait_thread.is_alive())
        self.assertEqual(self.app.job['exit_code'], status, (self.home / 'gui-run.log').read_text()[-600:])
        return (self.home / 'events.txt').read_text().splitlines()

    def start(self):
        with self.page.expect_response(lambda response: response.url == self.base + 'api/start') as reply:
            self.launch.click()
        self.assertEqual(reply.value.status, 200, reply.value.text())
        return reply.value.json()

    def test_stop_after_first_result_and_continue_only_unfinished_list(self):
        from playwright.sync_api import expect
        expect(self.box).to_be_checked()
        self.assertTrue(self.start()['check_as_collected'])
        deadline = time.monotonic() + 15
        while not (self.home / 'early').exists():
            if time.monotonic() > deadline or not self.app.running():
                self.fail((self.home / 'gui-run.log').read_text()[-800:])
            time.sleep(.02)
        expect(self.box).to_be_disabled()
        self.page.locator('#stop').click()
        first = self.finished(130)
        self.assertIn('check-a', first)
        self.assertNotIn('end-slow', first)
        (self.home / 'resume').touch()
        self.page.reload()
        expect(self.box).to_be_checked()
        self.start()
        events = self.finished(0)
        self.assertEqual(events.count('fast'), 1)
        self.assertEqual(events.count('slow'), 2)
        self.assertEqual(events.count('check-a'), 1)
        self.assertEqual(events.count('check-b'), 1)
        self.assertEqual(self.app.state()['export']['available'], 2)

    def test_sequential_mode_is_restored_on_reload(self):
        from playwright.sync_api import expect
        self.box.uncheck()
        self.assertFalse(self.start()['check_as_collected'])
        events = self.finished(0)
        self.assertLess(events.index('end-slow'), events.index('check-a'))
        self.page.reload()
        expect(self.box).not_to_be_checked()
        self.assertEqual(self.app.state()['export']['available'], 2)


if __name__ == '__main__' and sys.argv[1:2] == ['--fixture']:
    raise SystemExit(fixture(sys.argv[2:]))
