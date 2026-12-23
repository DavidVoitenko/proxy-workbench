"""One owner approval across incomplete mirrors, with disposable keys and loopback TLS."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import ssl
import sys
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.delivery.catalog import releases as asset_catalog, mirrors
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.delivery import update_preflight
from proxy_workbench.vpn import distribution as dist
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.desktop.updates import test_update241 as desktop
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_ui169 import ROUTE


FIRST, SECOND = 'first.team.example', 'second.team.example'
SERIAL = dict(desktop.ALL, parallel=False)


class Mirror(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        host = self.headers['Host']
        name = self.path.rsplit('/', 1)[-1]
        span = self.headers.get('Range')
        case = self.server.case
        case.calls.append((host, name, span, self.headers.get('If-Range')))
        if (host, name) in case.unavailable:
            self.send_error(404)
            return
        body = case.files[name]
        offset = 13 if span == 'bytes=13-' else 0
        self.send_response(206 if offset else 200)
        if offset:
            self.send_header('Content-Range', f'bytes {offset}-{len(body)-1}/{len(body)}')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('ETag', f'"{host}"')
        self.send_header('Content-Length', str(len(body) - offset))
        self.end_headers()
        if (host, name) in case.cut:
            self.wfile.write(body[:13])
            case.cut[host, name].set()
            case.release.wait(8)
            if case.finish:
                self.wfile.write(body[13:])
        else:
            self.wfile.write(body[offset:])


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorGroup(desktop.Fixture, unittest.TestCase):
    post = desktop.Preparation.post
    approval = desktop.Preparation.approval

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.prepare()
        fx = self.fx
        self.enterContext(patch.object(asset_catalog, '_BUILTIN_PUBLISHER', bytes.fromhex(fx.app.public.read_text())))
        self.enterContext(patch.object(update_preflight, '_BUILTIN_PUBLISHER', bytes.fromhex(fx.desktop.public)))
        self.addCleanup(self.http.assert_not_called)
        self.archive = next(iter(fx.fx.config['targets'].values()))['archive']
        self.package = fx.desktop.name
        self.files = {p.name: p.read_bytes() for p in (fx.home / 'v7').iterdir()}
        self.files.update({self.archive: fx.fx.archive.read_bytes(), 'updates.json': fx.desktop.catalog,
                           self.package: fx.desktop.assets[self.package]})
        self.calls, self.unavailable, self.cut = [], set(), {}
        self.finish = False
        self.release = Event()
        self.release.set()
        self.plans(FIRST, SECOND)

        issuer = tls.issue('Test publisher mirror')
        leaf = tls._leaf_cert(issuer, '*.team.example')
        path = fx.home / 'test.pem'
        path.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Mirror))
        server.case = self
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        trust = ssl.create_default_context(cadata=tls.pem(issuer).decode())
        self.enterContext(patch.object(ssl, 'create_default_context', return_value=trust))
        hosts = {FIRST: '127.0.0.1', SECOND: '127.0.0.1'}
        self.enterContext(patch.object(mirrors, '_address', side_effect=hosts.__getitem__))
        connect = socket.socket.connect

        def local(sock, address):
            return connect(sock, server.server_address if address == ('127.0.0.1', 443) else address)

        self.enterContext(patch.object(socket.socket, 'connect', local))

    def plans(self, *hosts):
        for path, plan in ((self.fx.assets_path, self.fx.assets), (self.fx.software_path, self.fx.software)):
            path.write_text(json.dumps(dict(plan, mirrors=[f'https://{host}/files' for host in hosts])))

    def restart(self):
        self.server.close()
        self.server = web_support.ServerFixture(self.fx.data)
        self.addCleanup(self.server.close)
        self.app = self.server.app
        self.host = SimpleNamespace(app=self.app, server=self.server.server, _quitting=False, quit=Mock())
        self.app.version_notice.catalog.bind_installer(self.host)
        self.addCleanup(self.host.quit.assert_not_called)
        self.calls.clear()

    def install(self, component, approval, expected):
        def send(**params):
            response = self.server.client.post(ROUTE, json=params)
            self.assertEqual(response.status_code, 200)
            return response.json()

        action = component + '-install'
        self.assertEqual(send(action=action, ticket=approval['ticket'], confirm=True)['code'], 'install_plan_mismatch')
        review = send(action=component + '-cache')
        self.assertEqual(review['code'], component + '_planned')
        self.assertFalse(review['applied'])
        done = send(action=action, ticket=review['ticket'], confirm=True)
        self.assertEqual(done['code'], expected)
        self.assertTrue(done['applied'])

    def test_return_to_primary_then_resume_both_archives_and_install_offline(self):
        self.unavailable = {(FIRST, 'check_bundle.json'), (SECOND, 'filter.json'), (FIRST, 'updates.json')}
        self.cut = {(FIRST, name): Event() for name in (self.archive, self.package)}
        approval = self.approval(SERIAL)
        self.assertEqual(self.calls, [])
        ready = self.post(approval, 'updates_cached')
        self.assertEqual(set(ready['verified']), {'core', 'desktop', 'data_set'})
        self.assertEqual([(h, n) for h, n, *_ in self.calls[:6]],
                         [(FIRST, 'catalog.json'), (FIRST, 'catalog.sig'), (FIRST, 'check_bundle.json'),
                          (SECOND, 'check_bundle.json'), (SECOND, 'filter.json'), (FIRST, 'filter.json')])
        self.assertEqual([row for row in self.calls if row[2]],
                         [(SECOND, name, 'bytes=13-', None) for name in (self.archive, self.package)])
        self.unchanged()
        self.restart()
        self.assertEqual(self.post(dict(SERIAL, action='prepare-cache'), 'updates_cached'), ready)
        self.install('set', approval, 'set_applied')
        self.install('core', approval, 'core_installed')
        self.assertTrue(dist.status(self.fx.data)['ok'])
        self.assertEqual(geoip.CountryDB.from_file(geoip.default_path(self.fx.data)).lookup('192.0.2.1'), 'DE')
        self.assertEqual(self.calls, [])

    def cancel(self, plan, *names):
        self.cut = {(FIRST, name): Event() for name in names}
        self.release.clear()
        request = self.approval(plan)
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(self.post, request, 'download_cancelled')
            try:
                self.assertTrue(all(ready.wait(5) for ready in self.cut.values()))
                self.post(dict(action='prepare-cancel', ticket=request['ticket']), 'cancel_requested')
            finally:
                self.release.set()
            result.result()
        self.unchanged()
        self.assertEqual({row[0] for row in self.calls}, {FIRST})

    def test_cancel_before_fallback_then_restart_with_reordered_mirrors(self):
        self.cancel(desktop.ALL, self.archive, self.package)
        for cache, name in ((self.fx.fx.cache, self.archive), (self.fx.desktop.cache, self.package)):
            part, = cache.glob('*.part')
            self.assertEqual(part.read_bytes(), self.files[name][:13])
            self.assertTrue(part.with_suffix('.resume').is_file())
        old = self.approval()
        self.restart()
        self.plans(SECOND, FIRST)
        self.post(old, 'download_plan_mismatch')
        fresh = self.approval()
        self.assertNotEqual(fresh['download_sha256'], old['download_sha256'])
        self.assertEqual(self.calls, [])
        self.post(fresh, 'updates_cached')
        self.assertCountEqual(self.calls, [(SECOND, 'updates.json', None, None),
                                          (SECOND, self.archive, 'bytes=13-', None),
                                          (SECOND, self.package, 'bytes=13-', None)])
        self.unchanged()

    def test_wrong_bytes_on_return_to_primary_stop_the_group(self):
        self.unavailable = {(FIRST, 'check_bundle.json'), (SECOND, 'filter.json')}
        self.files['filter.json'] = self.files['filter.json'].replace(b'ads.', b'bad.')
        self.post(self.approval(SERIAL), 'asset_mismatch')
        self.assertEqual(self.calls[-1][:2], (FIRST, 'filter.json'))
        self.assertFalse((self.fx.app.cache / 'v7').exists())
        self.assertFalse(self.fx.desktop.target.exists())
        self.unchanged()

    def test_cli_restarts_incomplete_data_objects_without_replacing_the_catalog(self):
        self.cut = {(FIRST, geoip.DB_NAME): Event(), (SECOND, 'source_bundle.json'): Event()}
        approval = self.fx.approve()
        report = self.fx.cli(*approval)
        self.assertEqual(self.fx.cli('--verify-cache'), report)
        self.assertEqual([row for row in self.calls if row[1] in (geoip.DB_NAME, 'source_bundle.json')],
                         [(FIRST, geoip.DB_NAME, None, None), (SECOND, geoip.DB_NAME, None, None),
                          (SECOND, 'source_bundle.json', None, None), (FIRST, 'source_bundle.json', None, None)])
        self.assertEqual(sum(name == 'catalog.json' for _, name, *_ in self.calls), 1)
        self.unchanged()

    def test_exhausted_mirrors_retry_only_missing_files_under_the_signed_catalog(self):
        self.unavailable = {(FIRST, 'check_bundle.json'), (FIRST, 'filter.json'), (SECOND, 'filter.json')}
        self.post(self.approval(SERIAL), 'download_failed')
        self.assertEqual([h for h, n, *_ in self.calls if n == 'filter.json'], [SECOND, FIRST])
        self.restart()
        self.plans(SECOND, FIRST)
        self.unavailable.clear()
        plan = self.post(SERIAL, 'preparation_planned')
        self.assertEqual(plan['asset_progress']['saved'], ['check_bundle'])
        self.assertEqual(self.calls, [])
        self.post(self.approval(SERIAL), 'updates_cached')
        self.assertFalse(any(n in ('catalog.sig', 'catalog.json', 'check_bundle.json') for _, n, *_ in self.calls))
        self.unchanged()

    def test_inflight_core_completes_after_cancel_but_requires_new_approval(self):
        self.finish = True
        self.cancel(SERIAL, self.archive)
        part, = self.fx.fx.cache.glob('*.part')
        self.assertEqual(part.read_bytes(), self.files[self.archive])
        self.assertFalse(list(self.fx.fx.cache.glob('*.archive')))
        self.restart()
        self.post(self.approval(SERIAL), 'updates_cached')
        self.assertEqual([row[1] for row in self.calls], ['updates.json', self.package])
        self.assertFalse(part.exists())
        self.unchanged()
