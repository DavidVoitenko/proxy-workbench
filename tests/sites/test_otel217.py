"""One private text comparison through two real loopback listeners and Chrome's HAR importer."""
import hashlib
import json
import os
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch, owner_fetch_har, web_bot_auth
from tests.sites import test_directhar199 as pair, test_web_bot_https as wire
from tests.proxies.providers import test_exit_sample_tls as tls

BODY = b'status=ok\ncache=hit\ndatabase=up\n'
PIN = hashlib.sha256(BODY).hexdigest()
CONSENT = ('X-Workbench-HAR', 'text-v1')
SETTING = 'PROXY_WORKBENCH_FETCH_HAR_TEXT_SHA256'


class _Origin(tls._QuietHandler):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append((self.path, dict(self.headers)))
            status, body, fields = self.server.answers.pop(0)
            if self.path != '/ready' or not self.server.verifier.verify(
                    'GET', wire.ORIGIN + self.path, list(self.headers.items())):
                status, body, fields = 403, b'', []
        self.send_response(status, 'private-reason')
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.send_header('Cache-Control', 'no-store')
        for field in fields:
            self.send_header(*field)
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class TextComparison(unittest.TestCase):
    cli = pair.CompareGroups.cli
    post = pair.CompareGroups.post

    def setUp(self):
        pair.CompareGroups.setUp(self)
        self.enterContext(patch.object(tls, '_EchoHandler', _Origin))
        self.server.verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.server.answers = [(200, BODY, [CONSENT])] * 2
        plain = dict(language='en', accept='text/plain')
        presets = dict(health=plain, marked=dict(plain, marker='probe-a'), other=dict(plain, language='uk'))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_PRESETS=json.dumps(presets)))
        self.configure(PIN)
        self.flags = [*self.pair, '--text-sha256', PIN]
        self.again = [*self.flags, '--repeat', str(self.before)]

    def configure(self, pin):
        with patch.dict(os.environ, {SETTING: pin}):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')

    def test_signed_pair_and_no_reuse(self):
        # Observe both real connections, without replacing the transfer or the listeners.
        ports = []
        connect = socket.socket.connect

        def observe(sock, address):
            if isinstance(address, tuple) and address[1] in (self.primary.port, self.port):
                ports.append(address[1])
            return connect(sock, address)

        with patch.object(socket.socket, 'connect', observe):
            report, _ = self.cli(0, self.before, *self.flags)
            self.assertTrue(report['comparison_ready'])
            self.assertIn('403', self.cli(2, self.after, *self.flags))
            report, _ = self.cli(1, self.after, *self.again)
        # Each port receives one local readiness check and the transfer.
        self.assertEqual(ports, [self.primary.port] * 2 + [self.port] * 2)
        self.assertEqual(report['group_comparison']['comparison']['received_bytes'], len(BODY))
        self.assertIn('403', self.cli(2, self.home / 'third.har', *self.again))
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (2, 2))
        signatures = set()
        for role, path, (_, fields) in zip(('primary', 'comparison'), (self.before, self.after),
                                            self.server.requests, strict=True):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            raw = path.read_text()
            log = json.loads(raw)['log']
            self.assertIn(role, log['comment'])
            row, = log['entries']
            self.assertEqual(row['response']['content'],
                             dict(text=BODY.decode(), size=len(BODY), mimeType='text/plain'))
            self.assertEqual(row['request']['url'], owner_fetch_har.PLACEHOLDER)
            self.assertEqual(row['request']['cookies'] + row['response']['cookies'], [])
            headers = {k.lower(): v for k, v in fields.items()}
            forbidden = {'cookie', 'authorization', 'proxy-authorization', 'via', 'x-forwarded-for'}
            self.assertFalse(forbidden & headers.keys())
            signatures.add(headers['signature'])
            for secret in (self.capability, self.target, self.other, self.body['group'], PIN, 'private-reason',
                           *(headers[k] for k in wire.SIGNATURE_HEADERS)):
                self.assertNotIn(secret, raw + repr(report))
        self.assertEqual(len(signatures), 2)

    def test_permission_and_exact_first_file(self):
        self.cli(2, self.before, *self.flags, args=self.args[:-1])
        self.cli(2, self.before, '--text-sha256', PIN)
        self.configure('')
        self.assertIn('403', self.cli(2, self.before, *self.flags))
        self.configure(PIN)
        opts = dict(record_har=True, preset='health', compare_group=self.other, text_sha256=PIN)
        for override in (dict(retries=1), dict(fixture_log=[]), dict(include_exit_ip=True), dict(text_sha256=None)):
            self.assertEqual(self.post(**{**opts, **override}).status_code, 400)
        for override in (dict(text_sha256='0' * 64), dict(preset='marked'), dict(url=self.target + '/elsewhere')):
            self.assertEqual(self.post(**{**opts, **override}).status_code, 403)
        self.assertFalse(self.server.tunnels)
        self.cli(0, self.before, *self.flags)
        original = self.before.read_bytes()
        for field in ('text', 'cookie', 'time'):
            doc = json.loads(original)
            row, = doc['log']['entries']
            if field == 'text':
                row['response']['content']['text'] = 'secret-marker'
            elif field == 'cookie':
                row['request']['cookies'].append(dict(name='secret-marker'))
            else:
                row['time'] += 1
            self.before.write_text(json.dumps(doc))
            self.cli(2, self.after, *self.again)
        self.before.write_bytes(original)
        self.cli(2, self.after, *self.repeat)
        self.assertIn('403', self.cli(2, self.after, *self.again,
                                      args=['other' if a == 'health' else a for a in self.args]))
        self.manager.action(dict(action='stop', id=self.other))
        self.manager.action(dict(action='start', id=self.other))
        self.assertIn('403', self.cli(2, self.after, *self.again))
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.tunnels), 1)

    def test_refused_or_unsafe_response_consumes_permission(self):
        for status, body, headers in ((200, BODY, []), (200, BODY, [CONSENT, ('Set-Cookie', 'secret-marker=1')]),
                                      (200, BODY + b'secret-marker', [CONSENT]), (200, b'x' * 129, [CONSENT]),
                                      (403, BODY, [CONSENT]), (429, BODY, [('Retry-After', '180')])):
            pin = hashlib.sha256(body).hexdigest()
            self.configure(pin)
            self.server.answers = [(status, body, headers)]
            flags = [*self.pair, '--text-sha256', pin]
            err = self.cli(2, self.before, *flags)
            self.assertIn('502', err)
            self.assertFalse(self.before.exists())
            self.assertIn('429' if status == 429 else '403', self.cli(2, self.before, *flags))
        self.assertIn('Retry-After:', err)
        self.assertEqual(len(self.server.tunnels), 6)

    def test_expired_pair_has_no_second_transfer(self):
        self.cli(0, self.before, *self.flags)
        service = self.desktop.app.owner_fetch
        service._pending_pair = service._pending_pair._replace(expires=0)
        self.assertIn('403', self.cli(2, self.after, *self.again))
        self.assertEqual(len(self.server.tunnels), 1)
        self.assertFalse(self.after.exists())

    def test_second_refused_no_repeat(self):
        self.server.answers[1] = (403, b'secret-marker', [])
        self.cli(0, self.before, *self.flags)
        self.assertIn('502', self.cli(2, self.after, *self.again))
        self.assertIn('403', self.cli(2, self.after, *self.again))
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.tunnels), 2)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome DevTools import')
    def test_network_response_tab(self):
        from playwright.sync_api import sync_playwright

        self.cli(0, self.before, *self.flags)
        self.cli(1, self.after, *self.again)
        profile = self.home / 'chrome'
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                profile, channel='chrome', headless=True, chromium_sandbox=True, viewport=dict(width=1700, height=800),
                env={k: os.environ[k] for k in ('HOME', 'PATH', 'TMPDIR') if k in os.environ},
                args=['--remote-debugging-port=0', '--remote-allow-origins=devtools://devtools',
                      '--no-proxy-server', '--disable-background-networking',
                      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'])
            try:
                port = (profile / 'DevToolsActivePort').read_text().splitlines()[0]
                session = context.new_cdp_session(context.pages[0])
                target = session.send('Target.getTargetInfo')['targetInfo']['targetId']
                panel = context.new_page()
                panel.set_default_timeout(8000)
                inspector = 'devtools://devtools/bundled/inspector.html'
                panel.goto(f'{inspector}?ws=127.0.0.1:{port}/devtools/page/{target}&panel=network')
                panel.get_by_role('button', name='Toggle screencast', pressed=True).click()
                with panel.expect_file_chooser() as picker:
                    panel.get_by_role('button', name='Import HAR file').click()
                picker.value.set_files(self.after)
                panel.get_by_text('owner.invalid', exact=True).first.click()
                panel.get_by_role('tab', name='Response', exact=True).click()
                lines = []
                for line in BODY.decode().splitlines():
                    item = panel.get_by_text(line, exact=True).first
                    item.wait_for()
                    lines.append(item.inner_text())
                self.assertEqual(lines, BODY.decode().splitlines())
                print('Chrome', context.browser.version, 'Network > Response', lines)
            finally:
                context.close()
        self.assertEqual(len(self.server.requests), 2)
