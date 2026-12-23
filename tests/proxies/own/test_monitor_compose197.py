"""Public change-monitor command, one private HTTPS service and isolated converters."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.monitor import compose
from tests.integrations.monitor import test_monitor182 as fixture


_ID = 'sha256:' + '7' * 64
_REAL_RUN = subprocess.run
_ENV = 'PROXY_WORKBENCH_TEST_MONITOR_IMAGE'


def live_route(case):
    """Run the real admission check, private gateway and client against the local TLS responder."""
    import certifi
    from proxy_workbench import __main__
    from proxy_workbench.proxies.own import desk as personal, check as personal_check

    desk = case.enterContext(closing(personal.PersonalDesk(
        Path(case.enterContext(tempfile.TemporaryDirectory())), system_vault_factory=lambda: None)))
    case.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
    case.enterContext(patch.object(personal_check.engine, 'TLS', ssl.create_default_context(cafile=certifi.where())))
    account = f'http://user:fake-login@proxy.invalid:{case.server.server_port}'
    ticket = desk.handle('preview', dict(text=account))['ticket']
    row, = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
    desk.handle('check', dict(ids=[row['id']], target=fixture.ARGS[1]))
    desk.worker.join(5)
    case.assertFalse(desk.running)
    case.assertEqual(desk.handle('list', {})['items'][0]['status'], 'passed')
    desk.handle('connect', dict(ids=[row['id']], confirm=True))
    port = desk.listener.port
    case.assertNotEqual(port, case.server.server_port)

    def invoke(args, expected=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            status = __main__.main(['change-monitor', '--personal-port', str(port), '--confirm-personal', *args])
        case.assertEqual(status, expected, stream.getvalue())
        for marker in ('PRIVATE', 'PUBLIC', 'site.test', 'fake-login', 'proxy.invalid'):
            case.assertNotIn(marker, stream.getvalue())
        return json.loads(stream.getvalue())
    return desk, invoke


class ComposeWorkers(fixture.LocalPage, unittest.TestCase):
    cli = fixture.FirecrawlTests.cli

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(compose, '_docker', return_value='/usr/bin/docker'))
        self.pin = _ID
        self.commands = []
        self.run_worker.side_effect = self.invoke
        self.image = _ID.encode('ascii') + b'\n'
        self.reply = (fixture.DIGEST + '\n').encode()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def invoke(self, command, **options):
        self.commands.append(command)
        self.assertEqual(command[:3], ['/usr/bin/docker', '--host', 'unix:///var/run/docker.sock'])
        self.assertNotIn('PRIVATE', str(command) + str(options['env']))
        self.assertEqual(Path(options['env']['HOME']), options['cwd'])
        if command[3] == 'image':
            self.assertEqual(command[4], 'inspect')
            self.assertEqual(options['input'], b'')
            return subprocess.CompletedProcess(command, 0, stdout=self.image)
        if command[3:5] == ['container', 'inspect']:
            return subprocess.CompletedProcess(command, 0, stdout=b'a' * 64 + b' unrelated\n')
        self.assertEqual(command[3], 'compose')
        path = Path(command[command.index('--file') + 1])
        self.assertEqual(path.parent, options['cwd'])
        spec = json.loads(path.read_text())
        name, = spec['services']
        service = spec['services'][name]
        self.assertEqual(service['image'], self.pin)
        self.assertEqual(service['network_mode'], 'none')
        self.assertTrue(service['read_only'])
        self.assertNotIn('volumes', service)
        self.assertEqual(service['logging']['driver'], 'none')
        self.assertNotIn('PRIVATE', str(spec))
        if '--quiet' in command:
            self.assertEqual(options['input'], b'')
            return subprocess.CompletedProcess(command, 0, stdout=b'')
        self.assertEqual(command[-1], name)
        self.assertEqual(command[command.index('--pull') + 1], 'never')
        self.assertTrue(set(('-T', '-i', '--no-deps', '--rm')).issubset(command))
        self.assertEqual(options['input'], self.server.body)
        if self.reply is None:
            raise subprocess.TimeoutExpired(command, 60)
        return subprocess.CompletedProcess(command, 0, stdout=self.reply)

    def test_personal_gateway_is_rechecked_before_next_run(self):
        desk, invoke = live_route(self)
        args = [*fixture.ARGS, '--compose-worker', self.pin]
        self.assertEqual(invoke(args)['markdown_sha256'], fixture.DIGEST)
        desk.handle('disconnect', {})
        self.assertEqual(invoke(args, 1)['code'], 'gateway_unavailable')
        self.assertEqual(len(self.server.tunnels), 2)
        self.assertEqual(sum('run' in cmd for cmd in self.commands), 1)

    def test_digest_pinned_before_connect_and_bound_to_history(self):
        args = [*fixture.ARGS, '--state-dir', str(self.root), '--compose-worker', self.pin]
        if os.name != 'posix':
            # Saved watch state requires a POSIX directory lock.
            self.assertEqual(self.cli(args, expected=1)['code'], 'state_unavailable')
            self.assertEqual(self.server.requests, [])
            return
        self.assertIsNone(self.cli(args)['changed'])
        self.assertFalse(self.cli(args)['changed'])
        self.assertEqual(len(self.commands), 6)
        self.assertFalse(Path(self.commands[-1][self.commands[-1].index('--file') + 1]).exists())
        self.pin = 'sha256:' + '8' * 64
        self.image = (self.pin + '\n').encode()
        self.cli([*args[:-1], self.pin], expected=1)
        self.assertEqual(self.server.requests, ['/only', '/only'])

    def test_both_images_use_approved_gate_only(self):
        for kind in ('firecrawl', 'crawl4ai'):
            result = self.cli(['--' + kind, *fixture.ARGS[1:], '--compose-worker', _ID])
            self.assertEqual(result['markdown_sha256'], fixture.DIGEST)
            self.assertEqual(self.commands[-1][-1], kind)
        self.assertEqual(self.server.requests, ['/only', '/only'])

    def test_bad_image_or_ambiguous_cli_cannot_fetch_page(self):
        for value in ('latest', 'sha256:abcd', _ID + ':tag'):
            self.assertEqual(self.cli([*fixture.ARGS, '--compose-worker', value], expected=1)['code'],
                             'invalid_compose_image')
        self.cli(['--compose-worker', _ID], expected=1)
        self.cli([*fixture.ARGS, '--compose-worker', _ID, '--compose-worker', _ID], expected=2)
        self.assertFalse(self.commands)
        for actual in (b'a' * 64, _ID.encode() + b' volumes\n'):
            self.image = actual
            self.assertEqual(self.cli([*fixture.ARGS, '--compose-worker', _ID], expected=1)['code'],
                             'compose_image_mismatch')
        self.assertFalse(self.server.tunnels)

    def test_failure_does_not_retry_or_stop_another_project(self):
        args = [*fixture.ARGS, '--compose-worker', _ID]
        self.reply = None
        self.assertEqual(self.cli(args, expected=1)['code'], 'compose_unavailable')
        self.assertEqual(self.commands[-1][3:5], ['container', 'inspect'])
        self.reply = b'PRIVATE'
        self.assertEqual(self.cli(args, expected=1)['code'], 'invalid_worker_result')
        self.assertEqual(len(self.server.requests), 2)

    def test_service_refusal_cannot_reach_converter(self):
        self.server.code = 429
        self.assertEqual(self.cli([*fixture.ARGS, '--compose-worker', _ID], expected=1)['code'], 'rate_limited')
        self.assertTrue(all('run' not in cmd for cmd in self.commands))


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0 and os.environ.get(_ENV),
                     'explicit isolated Linux Compose check with a reviewed image')
class InstalledCompose(fixture.LocalPage, unittest.TestCase):
    def test_two_versions_and_loss_of_port(self):
        self.enterContext(patch.object(subprocess, 'run', _REAL_RUN))
        self.enterContext(patch.object(fixture.monitor, 'os', os))
        self.enterContext(patch.object(fixture.monitor, 'sys', sys))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        kind = os.environ.get('PROXY_WORKBENCH_TEST_MONITOR_KIND', 'firecrawl')
        self.assertIn(kind, ('firecrawl', 'crawl4ai'))
        args = ['--' + kind, *fixture.ARGS[1:], '--compose-worker', os.environ[_ENV], '--state-dir', str(root)]
        desk, invoke = live_route(self)
        first = invoke(args)
        self.assertIsNone(first['changed'])
        self.server.body = self.server.body.replace(b'PRIVATE', b'PRIVATE revised')
        second = invoke(args, expected=3)
        self.assertTrue(second['changed'])
        self.assertNotEqual(first['markdown_sha256'], second['markdown_sha256'])
        saved = (root / 'markdown.sha256').read_bytes()
        desk.handle('disconnect', {})
        self.assertEqual(invoke(args, expected=1)['code'], 'gateway_unavailable')
        self.assertEqual(len(self.server.tunnels), 3)  # one admission check, two page reads
        self.assertTrue(all(host == 'site.test:443' and 'Proxy-Authorization' in headers
                            for host, headers in self.server.tunnels))
        self.assertEqual((root / 'markdown.sha256').read_bytes(), saved)
