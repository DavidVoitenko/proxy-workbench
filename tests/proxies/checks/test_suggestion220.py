"""Desktop review, real local checks and a repository draft without outbound browsing."""
from contextlib import asynccontextmanager, closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import socket
import ssl
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from tests.network.corporate.test_corporate_ca import issue, pem
from tests.proxies.own.test_echo203 import _Tunnel
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.proxies.jobs import test_health218
from tests.proxies.checks import test_personal_browser
from tests.integrations.proxybroker import test_tls219
from tests.proxies.sources.test_source_assessment import HOST
from tests.support.workbench_support import add_candidate, store_profile


class _Source(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != '/public.txt':
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(self.server.data)))
        self.end_headers()
        self.wfile.write(self.server.data)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Suggestion(unittest.TestCase):
    setUp = test_personal_browser.PersonalBrowser.setUp
    serve = test_health218.LiveTransfers.serve
    origin = test_tls219.Certificates.origin

    def test_only_the_selected_repository_gets_the_verified_sample(self):
        from playwright.sync_api import expect

        root = issue('Temporary source test CA')
        self.enterContext(patch.object(proxytool, 'TLS', ssl.create_default_context(cadata=pem(root).decode())))
        service = self.origin(_leaf_cert(root, 'localhost'))
        target = f'localhost:{service.server_port}'
        config = proxytool.validate_targets([dict(url=f'https://{target}/PRIVATE')],
                                           SimpleNamespace(attempts=1, timeout=4, max_bytes=32768))
        # Pin each synthetic member to a distinct local port. Five are bound but do not listen.
        members = {}
        for index in range(50):
            if index < 45:
                relay = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Tunnel))
                relay.routes = {target: '127.0.0.1'}
                relay.port = service.server_port
                self.serve(relay)
                port = relay.server_port
            else:
                refused = self.enterContext(socket.socket())
                refused.bind(('127.0.0.1', 0))
                port = refused.getsockname()[1]
            members[f'http://{HOST}:{port}'] = f'http://127.0.0.1:{port}'
        feed = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Source))
        feed.data = ('\n'.join(members) + '\n').encode('ascii')
        self.serve(feed)
        source = 'http://lists.invalid/public.txt'
        real_client = proxytool.proxy_client
        visited = []

        @asynccontextmanager
        async def local_list(client, url, allow_private=False, headers=None):
            self.assertEqual(url, source)
            self.assertFalse(allow_private)
            async with client.stream('GET', f'http://127.0.0.1:{feed.server_port}/public.txt') as response:
                yield response

        def local_member(address, options):
            visited.append(address)
            return real_client(members[address], options)

        self.enterContext(patch.object(proxytool, '_source_stream', local_list))
        self.enterContext(patch.object(proxytool, 'proxy_client', local_member))
        db.migrate(self.home)
        with closing(db.connect(self.home)) as conn:
            db.create_collection(conn, 'Private', collection_id='col-private')
            store_profile(conn, 'PRIVATE-fixture', config)
            for address in members:
                add_candidate(conn, address, collection_id='col-private', origin='manual')
        app = self.server.app
        app._job_runner = jobrunner.runner_for(self.home)
        app._job_runner.start()

        page = self.page
        page.evaluate('() => {window.opened = []; window.open = (...args) => window.opened.push(args);}')
        page.locator('#catalog-add-toggle').click()
        page.locator('#catalog-add-url').fill(source)
        page.locator('#catalog-add-kind').select_option('line')
        panel = page.locator('#source-proposal')
        panel.get_by_role('button', name='Preview and draft a suggestion').click()
        panel.get_by_role('button', name='Review sample').click()
        start = panel.get_by_role('button', name='Check up to 50 saved members')
        expect(start).to_be_visible()
        self.assertFalse(visited)
        page.once('dialog', lambda dialog: dialog.accept())
        start.click()
        expect(panel.locator('dialog')).to_contain_text('Counts added', timeout=80000)
        self.assertCountEqual(visited, members.keys())
        self.assertEqual(len(service.requests), 45)
        panel.get_by_role('button', name='Insert the reviewed public URL').click()
        draft = panel.locator('#issue-report-text')
        body = draft.input_value()
        self.assertIn('Local sample · 50 of 50 · Passed 45 · Failed 5', body)
        for marker in (HOST, 'PRIVATE', 'col-private', '127.0.0.1', 'localhost', app.token):
            self.assertNotIn(marker, body)

        repo = panel.locator('#source-issue-repository')
        blank = panel.get_by_role('button', name='Open blank')
        prefill = panel.get_by_role('button', name='Open a filled')
        for invalid in ('http://example.org/a/b', 'https://user:secret@git.invalid/a/b',
                        'https://git.invalid/a/..', 'https://git.invalid/a/b?raw', 'https://git.invalid/a/b#x',
                        'https://git.invalid/a/b/issues', 'https://git.invalid/a/%2e', 'https://0x7f.0.0.1/a/b'):
            repo.fill(invalid)
            expect(prefill).to_be_disabled()
            expect(blank).to_be_disabled()
        destination = 'https://git.example.test:3080/manager/proxy-workbench'
        repo.fill(destination + '/')
        prompts = []

        def confirm(dialog):
            prompts.append(dialog.message)
            dialog.accept() if len(prompts) > 1 else dialog.dismiss()

        page.once('dialog', confirm)
        prefill.click()
        self.assertFalse(page.evaluate('window.opened'))
        self.assertIn(destination[8:], prompts[0])
        page.once('dialog', confirm)
        prefill.click()
        (link, target, flags), = page.evaluate('window.opened')
        self.assertEqual((target, flags), ('_blank', 'noopener,noreferrer'))
        self.assertEqual(link.split('?')[0], destination + '/issues/new')
        query = parse_qs(urlsplit(link).query)
        self.assertEqual(set(query), {'title', 'body'})
        self.assertEqual(query['body'], [body])
        self.assertIn('lists.invalid', query['title'][0])
        self.result_link = link
        draft.fill(body + ' PRIVATE')
        expect(prefill).to_be_disabled()
        panel.get_by_role('button', name='Close', exact=True).click()
        page.get_by_role('button', name='Preview and draft a suggestion').click()
        expect(repo).to_have_value('')
        expect(blank).to_have_text('Open blank GitHub issue ↗')
        self.assertEqual(len(page.evaluate('window.opened')), 1)
        self.assertEqual(len(visited), 50)
