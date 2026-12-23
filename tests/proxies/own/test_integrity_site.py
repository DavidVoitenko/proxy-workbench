"""Generate owner fixtures and exercise genuine HTTP requests against nonforwarding loopback listeners."""
import asyncio
from contextlib import redirect_stdout, redirect_stderr
import gzip
import io
import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
import zipfile

import httpx

from proxy_workbench import __main__ as entry
from proxy_workbench.base import http_outcomes
from proxy_workbench.proxies.own import desk as personal, check as personal_check, reference as personal_reference
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network
from tests.sites.test_integrity_append import Stream


class _Reply(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = urlsplit(self.path)
        self.server.paths.append(self.path)
        if parts.hostname != 'owned.invalid' or parts.path not in personal_reference.SITE_FILES:
            return self.send_error(404)
        body = personal_reference.SITE_FILES[parts.path]
        if self.server.change and parts.path.endswith('.js'):
            body += b'/* synthetic addition */'
        body = gzip.compress(body)
        self.send_response(200)
        self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class IntegritySite(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.bundle = self.home / 'owner.zip'

    def cli(self, *args, expected=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(entry.main(list(args)), expected, err.getvalue())
        return out.getvalue(), err.getvalue()

    def stand(self, change):
        server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Reply))
        server.change, server.paths = change, []
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return f'http://127.0.0.1:{server.server_port}', server.paths

    def test_owner_zip_is_offline_and_both_cli_targets_detect_appended_content(self):
        self.cli('integrity', 'site-files', '--origin', 'http://owned.invalid', '--out', str(self.bundle))
        config = self.home / 'checks.json'
        with zipfile.ZipFile(self.bundle) as archive:
            self.assertEqual(set(archive.namelist()), {'checks.json', *('public' + k for k in personal_reference.SITE_FILES)})
            for path, body in personal_reference.SITE_FILES.items():
                self.assertEqual(archive.read('public' + path), body)
            config.write_bytes(archive.read('checks.json'))
        good, calls = self.stand(False)
        altered, other = self.stand(True)
        options = ['--attempts','1','--workers','2','--rate','0','--allow-private-endpoints',
                   '--data', str(self.home / 'local'), '--format', 'json']
        raw, _ = self.cli('test', good, altered, '--config', str(config), *options, expected=1)
        self.assertNotIn('synthetic addition', raw)
        results = {r['proxy']: r for r in json.loads(raw)['items']}
        self.assertEqual(http_outcomes.reference_state(results[good]), 'matched')
        self.assertEqual(http_outcomes.reference_state(results[altered]), 'changed')
        self.assertEqual(results[altered]['reference_checks'], {'matched':1, 'mismatch':1})
        self.assertEqual(len(calls), 2)
        self.assertCountEqual(calls, other)
        # A plain selected URL gets verification without a user-provided hash.
        js = next(url for url in calls if url.endswith('.js'))
        data, _ = self.cli('test', altered, '--url', js, *options, expected=1)
        self.assertEqual(http_outcomes.reference_state(json.loads(data)['items'][0]), 'changed')
        self.assertEqual(len(other), 3)

    def test_private_check_uses_existing_request_and_never_saves_the_body(self):
        desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        ticket = desk.handle('preview', {'text':'http://192.0.2.1:8080'})['ticket']
        item, = desk.handle('import', {'ticket':ticket, 'storage':'session'})['items']
        path, body = next(iter(personal_reference.SITE_FILES.items()))
        target = 'https://owned.invalid' + path
        calls = []
        def check(data):
            def echo(request):
                calls.append(str(request.url))
                return httpx.Response(200, content=data)
            with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
                    patch.object(personal_check, 'private_client', return_value=httpx.AsyncClient(
                        transport=httpx.MockTransport(echo), trust_env=False)):
                desk.handle('check', dict(ids=[item['id']], target=target))
                desk.worker.join(5)
                self.assertFalse(desk.running)
                return desk.handle('list', {})['items'][0]['history']['reference_status']
        self.assertEqual(check(body), 'matched')
        self.assertEqual(check(body + b'private-addition'), 'changed')
        self.assertNotIn('private-addition', '\n'.join(desk._db['session'].iterdump()))
        self.assertEqual(calls, [target, target])

    def test_ambiguous_frames_and_unavailable_targets_never_count_as_changes(self):
        path, body = next(iter(personal_reference.SITE_FILES.items()))
        url = 'http://owned.invalid' + path
        config = personal_check.check_config(url, status=200)
        for status, headers, data in [(200, {}, body + b'extra'), (503, {}, b''), (404, {}, b''),
                                      (200, {'Content-Encoding':'gzip'}, gzip.compress(body)[:-4]),
                                      (200, {'Content-Length':'2', 'Content-Range':'bytes 0-1/4'}, b'ok')]:
            def client(*args):
                return httpx.AsyncClient(transport=httpx.MockTransport(
                    lambda r: httpx.Response(status, headers=headers, stream=Stream(data))), trust_env=False)
            result = asyncio.run(proxytool.request_once('http://192.0.2.1:80', config['targets'][0], config,
                                                     proxytool.Rate(0), client_factory=client))
            self.assertEqual(result['reference'], 'unverified')
            self.assertNotEqual(result.get('error'), 'HASH_MISMATCH')

    def test_invalid_origin_and_existing_file_are_refused_and_other_urls_are_unchanged(self):
        for origin in ('https://user:PRIVATE@owned.invalid', 'http://localhost', 'https://owned.invalid/?PRIVATE',
                       'http://127.0.0.1', 'https://owned.invalid/sub', 'https://owned.invalid/#PRIVATE'):
            output = self.cli('integrity','site-files','--origin',origin,'--out',str(self.bundle),expected=2)
            self.assertNotIn('PRIVATE', str(output))
            self.assertFalse(self.bundle.exists())
        self.bundle.write_bytes(b'keep')
        self.cli('integrity', 'site-files', '--origin', 'https://owned.invalid', '--out', str(self.bundle), expected=2)
        self.assertEqual(self.bundle.read_bytes(), b'keep')
        target = 'https://owned.invalid' + next(iter(personal_reference.SITE_FILES))
        for rule in (dict(url=target, method='HEAD'), dict(url=target+'?v=2'), dict(url=target, headers={'X':'1'}),
                     dict(url=target, sha256='a'*64), dict(url=target, contains='other'), dict(url=target+'x')):
            self.assertIsNone(personal_reference.builtin(rule))
