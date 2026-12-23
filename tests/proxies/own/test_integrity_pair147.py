"""One private paired run through the normal HTTPX reader with no external sockets."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
from http.server import BaseHTTPRequestHandler
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.sites import reference_store
from proxy_workbench.base import secrets
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_reference import JS, ALTERED, response


ORIGIN = 'https://owned.invalid'
TEXT = b'private-text-marker\n'
PAGES = {'/check.txt': TEXT, '/assets/current.js': JS}


class IntegrityPairTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.addresses = self.home / 'private-input'
        self.addresses.write_text('http://hidden-login:hidden-password@proxy.invalid:8041\n')
        self.manifest = self.home / 'private-pages.json'
        self.set_manifest(ORIGIN + '/assets/current.js', ORIGIN + ':443/check.txt')
        self.install()
        self.requests = []
        self.reply = lambda port, path: response(PAGES[path])
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.transport = personal_check.private_client
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=self.client))
        self.sessions = set(secrets._SESSIONS)

    def set_manifest(self, *urls):
        doc = dict(schema=1, entries=[dict(url=url, file=f'private-{n}') for n, url in enumerate(urls)])
        self.manifest.write_text(json.dumps(doc))

    def install(self, revision=0, pages=PAGES, origin=ORIGIN):
        args = ['set', '--origin', origin, '--data', str(self.home), '--revision', str(revision), '--confirm']
        for path, body in pages.items():
            source = self.home / Path(path).name
            source.write_bytes(body)
            args.extend(['--pair', path, str(source)])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(reference_store.main(args), 0)

    def client(self, endpoint, address, auth, config):
        def answer(request):
            self.requests.append((endpoint.port, request.method, str(request.url)))
            self.assertNotIn('hidden-', str(request.headers))
            return self.reply(endpoint.port, request.url.path)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False, follow_redirects=False)

    def cli(self, expected, *extra, owner='owned.invalid', explicit=False):
        args = ['--input', str(self.addresses), '--data', str(self.home), *extra]
        if owner is not None:
            args.extend(['--confirm-owner', owner])
        if explicit:
            args.extend(['--origin', ORIGIN, '--text', '/check.txt', '--js', '/assets/current.js'])
        else:
            args.extend(['--manifest', str(self.manifest)])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['integrity-pair', *args])
        self.assertEqual(code, expected, out.getvalue() + err.getvalue())
        self.assertEqual(set(secrets._SESSIONS), self.sessions)
        self.assertFalse((self.home / personal.PRIVATE_DB).exists())
        for marker in ('hidden-', 'private-', 'fixture-only-marker', 'inserted-marker', '.invalid', str(self.home)):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        self.assertFalse((out if code == 2 else err).getvalue())
        return json.loads((err if code == 2 else out).getvalue())

    def test_select_only_both_matches_with_one_get_per_path(self):
        self.addresses.write_text(self.addresses.read_text() + 'proxy.invalid:8042\nproxy.invalid:8043\n')

        def serve(port, path):
            if path.endswith('.js'):
                return response(ALTERED if port == 8042 else JS)
            if port == 8043:
                return response(TEXT, status=302, Location='https://other.invalid/')
            return response(gzip.compress(TEXT), **{'Content-Encoding': 'gzip'})

        self.reply = serve
        report = self.cli(1)
        self.assertEqual(report, dict(revision=1, stop_reason=None, matched_lines=[1], rows=[
            dict(line=1, text='matched', js='matched', state='matched'),
            dict(line=2, text='matched', js='changed', state='changed'),
            dict(line=3, text='unverified', js='matched', state='unverified')]))
        self.assertCountEqual(self.requests, [(port, 'GET', ORIGIN + path) for port in (8041, 8042, 8043)
                                              for path in PAGES])
        self.assertEqual(self.cli(1, '--matched-only', explicit=True), [1])

    def test_snapshot_is_shared_and_replacement_applies_to_the_next_run(self):
        def replace(port, path):
            if len(self.requests) == 1:
                self.install(1, {'/check.txt': TEXT, '/assets/current.js': ALTERED})
            return response(PAGES[path])

        self.reply = replace
        self.assertEqual(self.cli(0)['revision'], 1)
        updated = self.cli(1)
        self.assertEqual((updated['revision'], updated['matched_lines']), (2, []))
        self.assertEqual(updated['rows'][0]['js'], 'changed')

    def test_response_failures_cannot_be_selected(self):
        def serve(port, path):
            if path.endswith('.js'):
                raise httpx.ReadError('private-error')
            return response(TEXT, **{'Content-Range': 'bytes 0-5/100'})

        self.reply = serve
        result = self.cli(3)
        self.assertEqual(result['rows'], [dict(line=1, js='unverified', text='unverified', state='unverified')])
        self.assertEqual(result['matched_lines'], [])
        self.reply = lambda port, path: response(JS if path.endswith('.js') else TEXT.upper())
        self.assertEqual(self.cli(1)['rows'][0]['text'], 'changed')

    def test_verification_form_is_unavailable_even_with_complete_matching_bytes(self):
        challenge = b'<form class="captcha"></form>'
        self.reply = lambda port, path: (response(JS) if path.endswith('.js')
                                         else response(challenge, **{'Content-Type': 'text/html'}))
        self.assertEqual(self.cli(3)['rows'][0]['text'], 'unverified')
        self.install(1, {'/check.txt': challenge, '/assets/current.js': JS})
        self.assertEqual(self.cli(3, '--matched-only'), [])

    def test_service_pause_stops_remaining_dispatch(self):
        self.addresses.write_text('proxy.invalid:8041\nproxy.invalid:8042\n')
        self.reply = lambda port, path: response(TEXT, status=503)
        result = self.cli(3)
        self.assertEqual(result['stop_reason'], 'TARGET_UNAVAILABLE')
        self.assertEqual(len(self.requests), 1)
        self.assertEqual([row['state'] for row in result['rows']], ['unverified'] * 2)
        self.assertEqual(result['matched_lines'], [])

    def test_refuse_before_resolution(self):
        self.assertEqual(self.cli(2, owner='other.invalid')['error'], 'ownership_confirmation_mismatch')
        self.cli(2, owner=None)
        self.cli(2, '--js', '/other.js')
        for other in ('https://other.invalid/check.txt', 'http://owned.invalid/check.txt',
                      ORIGIN + ':8443/check.txt', ORIGIN + '/a/../check.txt', ORIGIN + '/check.txt?x',
                      ORIGIN + '/not-saved.txt', ORIGIN + '/other.js'):
            self.set_manifest(ORIGIN + '/assets/current.js', other)
            self.cli(2)
        self.install(1, {'/check.txt': TEXT})
        self.assertEqual(self.cli(2, explicit=True)['error'], 'missing_reference')
        self.install(2)
        self.addresses.write_text('proxy.invalid:8041\nprivate-bad-address\n')
        self.assertEqual(self.cli(2, explicit=True)['error'], 'invalid_input')
        self.resolve.assert_not_called()
        self.assertFalse(self.requests)

    def test_denylist_applies_to_both_paths(self):
        (self.home / 'denylist.txt').write_text('http://proxy.invalid:8041\n')
        self.assertEqual(self.cli(3)['matched_lines'], [])
        self.resolve.assert_not_called()
        self.assertFalse(self.requests)

    def test_loopback_private_transport_does_not_forward_or_execute_script(self):
        origin = 'http://owned.invalid'
        self.install(origin=origin)
        self.set_manifest(*(origin + path for path in PAGES))
        calls = []

        class Listener(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(self.path)
                body = PAGES[self.path.removeprefix(origin)]
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), Listener))
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.addresses.write_text(f'http://proxy.invalid:{server.server_port}\n')
        # Only the resolver remains synthetic. The ordinary private transport
        # reaches a non-forwarding listener and sends both exact request URLs.
        with patch.object(personal_check, 'private_client', self.transport):
            self.assertEqual(self.cli(0)['matched_lines'], [1])
        self.assertCountEqual(calls, [origin + path for path in PAGES])
