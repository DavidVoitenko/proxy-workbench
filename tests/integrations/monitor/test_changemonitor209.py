"""Owner CLI, real Desktop handoffs and two loopback HTTPS-over-CONNECT peers."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import pages as change_monitor, compose, crawl4ai as monitor
from tests.integrations.mcp import test_browserport207 as ports
from tests.integrations.monitor.test_monitor182 import PAGE


OWNER = ports.fixture.OWNER
PAGE_ARGS = ['https://' + OWNER + '/only', '--owner-meta', 'PUBLIC']
UPDATED = PAGE.replace(b'PRIVATE', b'revised')
IMAGE = os.environ.get('PROXY_WORKBENCH_TEST_CHANGEDETECTION_IMAGE')


class Fixture:
    def setUp(self):
        desk = self.fixture = ports.BrowserPort()
        self.addCleanup(desk.doCleanups)
        desk.setUp()
        self.office, self.home = desk.other, desk.upstream
        self.office.answers = [(200, PAGE)] * 4
        self.home.answers = [(200, UPDATED)] * 4
        self.enterContext(patch('certifi.where', return_value=str(desk.ca)))
        handler = ports.fixture.tls._EchoHandler
        header = handler.send_header

        def html(self, key, value):
            header(self, key, 'text/html' if key == 'Content-Type' else value)

        self.enterContext(patch.object(handler, 'send_header', html))
        self.root = desk.home.resolve()
        self.session = dict(api_port=desk.server.server.server_port, api_token=desk.server.app.token,
                            access_id=desk.office, port=desk.port, assignment=desk.limit.revocation)

    def cli(self, *args, expected=0, **session):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(self.session | session))), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            code = entry.main(['change-monitor', '--desktop-stdin', '--trusted-port', '--confirm-personal',
                               '--confirm-owner', OWNER, *map(str, args)])
        self.assertEqual(code, expected, stderr.getvalue() + stdout.getvalue())
        report = stderr.getvalue() + stdout.getvalue()
        for value in (self.session['api_token'], 'acc_', self.session['assignment'], OWNER, 'PUBLIC', 'PRIVATE'):
            self.assertNotIn(value, report)
        return json.loads(report)

    def move(self):
        self.fixture.switch({}, 1)
        self.session['access_id'] = self.fixture.ids[0]

    def project(self, name):
        path = self.root / name
        path.mkdir(mode=0o700)
        return path

    def assert_paths(self, office, home):
        for peer, count in ((self.office, office), (self.home, home)):
            self.assertEqual([url for url, _ in peer.requests], ['/ip'] + ['/only'] * count)
            self.assertEqual([url for url, _ in peer.tunnels], [OWNER + ':443'] * (1 + count))


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'non-root personal gateway')
class TrustedPort(Fixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(monitor, 'sys', SimpleNamespace(platform='linux')))
        self.convert = self.enterContext(patch.object(monitor, '_fingerprint',
                                                      side_effect=lambda body, _: hashlib.sha256(body).hexdigest()))

    def test_same_settings_and_fingerprints_across_two_grants(self):
        args = {engine: ['--' + engine, *PAGE_ARGS, '--state-dir', self.project(engine)]
                for engine in ('firecrawl', 'crawl4ai')}
        left = 49152
        proxy = 'http://127.0.0.1:' + str(self.fixture.port)
        for moved in (False, True):
            if moved:
                self.move()
                self.cli(*args['firecrawl'], expected=1, access_id=self.fixture.office)
            ceiling = left
            for engine, command in args.items():
                settings = self.cli('--client-settings', engine)['settings']
                self.assertEqual(settings, {'PROXY_SERVER': proxy} if engine == 'firecrawl'
                                 else {'proxy_config': {'server': proxy}})
                report = self.cli(*command, expected=3 if moved else 0)
                self.assertIs(report['changed'], True if moved else None)
                self.assertEqual(report['limit_bytes'], ceiling)
                self.assertGreater(report['measured_bytes'], 0)
                left -= report['measured_bytes']
                self.assertEqual(report['remaining_bytes'], left)
            path = self.project('second' if moved else 'first') / 'proxies.json'
            self.cli('--output', path)
            self.assertEqual(json.loads(path.read_bytes())['workbench-personal']['url'], proxy)
        self.assert_paths(2, 2)
        self.fixture.post('personal/disconnect')
        self.assertEqual(sum(r['total_bytes'] for r in self.fixture.usage.sessions(state='settled')), 49152 - left)

    def test_mismatch_and_untrusted_network_prevent_connect(self):
        args = ['--firecrawl', *PAGE_ARGS]
        wrong = 42000 if self.fixture.port != 42000 else 42001
        for fields in (dict(port=wrong), dict(assignment='f' * 32), dict(assignment=None), dict(port=True)):
            self.cli(*args, expected=1, **fields)
        self.cli('--firecrawl', 'https://other.example.test/only', *PAGE_ARGS[1:], expected=1)
        self.assertTrue(self.fixture.observe(name='unknown')['paused'])
        self.cli(*args, expected=1)
        self.assert_paths(0, 0)
        self.convert.assert_not_called()

    def test_series_stops_if_network_moves_during_the_interval(self):
        class Linux:
            platform = 'linux'

            @property
            def stderr(self):
                return sys.stderr

        snapshots = []

        def snapshot(payload):
            snapshots.append(payload)
            return '0' * 64

        with patch.object(change_monitor, 'sys', Linux()), patch.object(change_monitor, 'time') as clock, \
                patch.object(compose, 'worker', return_value=nullcontext(snapshot)):
            clock.sleep.side_effect = lambda _: self.move()
            self.cli('--compose-dir', self.project('series'), '--changedetection', *PAGE_ARGS,
                     '--checks', '2', '--confirm-periodic', '--compose-worker', 'sha256:' + '7' * 64, expected=1)
            clock.sleep.assert_called_once_with(300)
        self.assertEqual(len(snapshots), 1)
        self.assert_paths(1, 0)

    def test_change_during_conversion_stops_page_set_before_saving(self):
        root = self.project('watch')
        args = ['--crawl4ai', *PAGE_ARGS, '--state-dir', root, '--also-page', 'https://' + OWNER + '/later']

        def interrupt(body, engine):
            self.move()
            return '0' * 64

        self.convert.side_effect = interrupt
        self.cli(*args, expected=1)
        self.assertEqual(list(root.iterdir()), [])
        self.assert_paths(1, 0)

    def test_rate_limit_blocks_next_run_even_after_network_change(self):
        args = ['--firecrawl', *PAGE_ARGS, '--state-dir', self.project('watch')]
        self.cli(*args)
        state = args[-1] / 'markdown.sha256'
        original = state.read_bytes()
        self.office.answers = [(429, PAGE)]
        self.assertEqual(self.cli(*args, expected=1)['code'], 'rate_limited')
        self.move()
        self.assertEqual(self.cli(*args, expected=1)['code'], 'desktop_unavailable')
        self.assertEqual(state.read_bytes(), original)
        self.assert_paths(2, 0)
        self.convert.assert_called_once()

    def test_switch_during_tls_fetch_rejects_body_and_keeps_hold(self):
        fetch = monitor._page

        async def interrupt(*args):
            body = await fetch(*args)
            self.move()
            return body

        with patch.object(monitor, '_page', interrupt):
            self.cli('--firecrawl', *PAGE_ARGS, expected=1)
        self.cli('--crawl4ai', *PAGE_ARGS, expected=1)
        self.assert_paths(1, 0)
        self.convert.assert_not_called()


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0 and IMAGE, 'isolated local Compose image')
class Installed(Fixture, unittest.TestCase):
    def test_two_series_with_same_port_and_installed_worker(self):
        left = 49152
        for project in ('first', 'second'):
            if project == 'second':
                self.move()
            root = self.project(project)
            with patch.object(change_monitor, 'time') as clock:
                report = self.cli('--compose-dir', root, '--changedetection', *PAGE_ARGS,
                                  '--checks', '2', '--confirm-periodic', '--compose-worker', IMAGE)
            clock.sleep.assert_called_once_with(300)
            self.assertEqual((report['checks'], report['changes'], report['paused']), (2, 0, True))
            self.assertEqual(report['limit_bytes'], left)
            self.assertGreater(report['measured_bytes'], 0)
            left -= report['measured_bytes']
            self.assertEqual(report['remaining_bytes'], left)
            self.assertTrue((root / 'datastore/changedetection.json').is_file())
            self.assertEqual(json.loads((root / 'proxies.json').read_bytes())['workbench-personal']['url'],
                             'http://127.0.0.1:' + str(self.fixture.port))
        self.assert_paths(2, 2)


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0 and
                     os.environ.get('PROXY_WORKBENCH_TEST_MONITOR_IMAGE'),
                     'isolated Linux guest with a trusted converter image')
class InstalledConverter(Fixture, unittest.TestCase):
    def test_keep_one_port_and_change_text_between_networks(self):
        engine = os.environ.get('PROXY_WORKBENCH_TEST_MONITOR_KIND', 'firecrawl')
        self.assertIn(engine, ('firecrawl', 'crawl4ai'))
        command = ['--' + engine, *PAGE_ARGS, '--state-dir', self.project(engine), '--compose-worker',
                   os.environ['PROXY_WORKBENCH_TEST_MONITOR_IMAGE']]
        proxy = 'http://127.0.0.1:' + str(self.fixture.port)
        first = self.cli(*command)
        self.assertIsNone(first['changed'])
        self.assertEqual(first['limit_bytes'], 49152)
        self.move()
        self.cli(*command, expected=1, access_id=self.fixture.office)
        second = self.cli(*command, expected=3)
        self.assertTrue(second['changed'])
        self.assertNotEqual(first['markdown_sha256'], second['markdown_sha256'])
        self.assertEqual(second['limit_bytes'], first['remaining_bytes'])
        self.assertEqual(second['remaining_bytes'], 49152 - first['measured_bytes'] - second['measured_bytes'])
        self.assertEqual(self.cli('--client-settings', engine)['settings'],
                         {'PROXY_SERVER': proxy} if engine == 'firecrawl' else {'proxy_config': {'server': proxy}})
        self.assert_paths(1, 1)
        self.fixture.post('personal/disconnect')
        self.assertEqual(sum(r['total_bytes'] for r in self.fixture.usage.sessions(state='settled')),
                         49152 - second['remaining_bytes'])
