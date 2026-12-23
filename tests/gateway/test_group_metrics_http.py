"""Loopback-only local HTTP server for anonymized group dashboards and badges."""
from contextlib import redirect_stderr, redirect_stdout
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.gateway import server as gateway, group_metrics as gm, group_metrics_http as gm_http, group_ports
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import scope
from tests.gateway.test_group_badges import assorted, names
from tests.gateway.test_group_metrics import DAY, IDS, NOW, SECRETS, config, group
from tests.gateway.rotation.test_pool_alerts import rows


TEN_MIN = NOW - 600


class _Clock:
    def __init__(self, wall=NOW, mono=100.0):
        self.wall = float(wall)
        self.mono = float(mono)

    def now(self):
        return self.wall

    def monotonic(self):
        return self.mono


class GroupMetricsHttpTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener opened')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.working = self.root / 'working.json'
        self.key_file = self.root / 'group.key'
        self.name = names()
        self.clock = _Clock()
        self.save(assorted())

    def save(self, doc):
        (self.home / group_ports.CONFIG).write_text(json.dumps(doc), encoding='utf-8')

    def save_working(self, groups, raw=None):
        doc = dict(schema=1, groups={name: dict(working=count, checked_at=checked)
                                     for name, (count, checked) in groups.items()})
        self.working.write_text(raw if raw is not None else json.dumps(doc), encoding='utf-8')
        return self.working

    def publish(self, items=None, *, age=60):
        exports = self.home / 'exports'
        if items is None:
            items = [dict(row, checked_at=int(self.clock.wall) - 300 + i * 20, valid_until=int(self.clock.wall) + 1800)
                     for i, row in enumerate(rows(*([3600] * 5)))]
        artifact = exportsvc.write_snapshot(
            exports,
            items,
            scope=scope(),
            now=int(self.clock.wall) - age,
            options=exportsvc.ExportOptions(readonly=False, set_ttl_seconds=9000),
        )
        exportsvc.publish(artifact, exports, confirm=True)
        return items

    def start_server(self, **kwargs):
        kwargs.setdefault('clock', self.clock.now)
        kwargs.setdefault('monotonic', self.clock.monotonic)
        server = gm_http.GroupMetricsServer(self.home, **kwargs)
        self.addCleanup(server.close)
        server.start(poll_interval=0.02)
        return server

    def request(self, port, path, *, method='GET', host=None, headers=(), timeout=5.0):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            if host is not False:
                conn.putheader('Host', f'127.0.0.1:{port}' if host is None else host)
            for name, value in headers:
                conn.putheader(name, value)
            conn.endheaders()
            resp = conn.getresponse()
            return resp.status, dict(resp.getheaders()), resp.read()
        finally:
            conn.close()

    def assert_private_headers(self, headers):
        self.assertEqual(headers['Cache-Control'], 'no-store, max-age=0')
        self.assertEqual(headers['Pragma'], 'no-cache')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
        self.assertEqual(headers['Content-Security-Policy'], "default-src 'none'; frame-ancestors 'none'")
        self.assertEqual(headers['Cross-Origin-Resource-Policy'], 'same-origin')
        self.assertEqual(headers['Connection'], 'close')
        self.assertFalse([name for name in headers if name.lower().startswith('access-control')])
        self.assertNotIn('Location', headers)
        self.assertNotIn('Set-Cookie', headers)

    def assert_clean(self, raw_bytes):
        text = raw_bytes.decode('utf-8', 'replace') if isinstance(raw_bytes, bytes) else raw_bytes
        for secret in (*SECRETS, str(self.home), str(self.root), 'aaaaaaaaaaaaaaa', 'Germany', '@', 'Python'):
            self.assertNotIn(secret, text)

    def test_get_and_head_dashboard_and_shields_with_working_sources(self):
        self.save_working({self.name['settled']: (2, TEN_MIN), self.name['unlimited']: (0, NOW)})
        stderr_buf = io.StringIO()
        with redirect_stderr(stderr_buf):
            server = self.start_server(working_path=self.working, label='team proxies')
            self.assertEqual(server._server.socket.getsockname()[0], '127.0.0.1')

            status, headers, body = self.request(server.port, '/group-dashboard.json')
            self.assertEqual(status, 200)
            self.assert_private_headers(headers)
            self.assertEqual(headers['Content-Type'], 'application/json; charset=utf-8')
            self.assertEqual(int(headers['Content-Length']), len(body))
            self.assert_clean(body)
            board = json.loads(body)
            self.assertEqual(set(board), set(gm.DASHBOARD_KEYS))
            self.assertEqual(board['working_source'], 'file')
            self.assertEqual(board['groups'][self.name['settled']]['state'], 'working')
            self.assertEqual(board['groups'][self.name['settled']]['working'], 2)
            self.assertEqual(board['groups'][self.name['unlimited']]['state'], 'down')

            head_status, head_headers, head_body = self.request(server.port, '/group-dashboard.json', method='HEAD')
            self.assertEqual((head_status, head_body), (200, b''))
            self.assert_private_headers(head_headers)
            self.assertEqual(int(head_headers['Content-Length']), len(body))

            for key, pseudo in self.name.items():
                path = f'/shields/{pseudo}.json'
                st, hdrs, raw = self.request(server.port, path)
                self.assertEqual(st, 200, key)
                self.assert_private_headers(hdrs)
                self.assertEqual(int(hdrs['Content-Length']), len(raw))
                self.assert_clean(raw)
                badge = json.loads(raw)
                self.assertTrue(gm.valid_badge(badge), badge)
                self.assertEqual(badge['label'], 'team proxies')
                expected = json.loads(gm.render_badge(board['groups'][pseudo], label='team proxies'))
                self.assertEqual(badge, expected)

                hst, hhdrs, hraw = self.request(server.port, path, method='HEAD')
                self.assertEqual((hst, hraw), (200, b''))
                self.assertEqual(int(hhdrs['Content-Length']), len(raw))

        self.assertEqual(stderr_buf.getvalue(), '')

    def test_publication_key_file_and_budget_only_modes(self):
        # Budget-only mode omits working counts.
        server_none = self.start_server()
        st, _, body = self.request(server_none.port, '/group-dashboard.json')
        self.assertEqual(st, 200)
        board_none = json.loads(body)
        self.assertEqual(board_none['working_source'], 'none')
        self.assertIsNone(board_none['groups'][self.name['settled']]['working'])
        server_none.close()

        # Publication + key-file mode uses keyed pseudonyms and publication counts.
        key = b'k' * 32
        self.key_file.write_bytes(key)
        self.save(config(group(
            'settled', 8901, protocol='all', country='DE',
            max_latency=0, tag='', pool_id='', selection=None,
            limit_bytes=1_000_000, period='day', used_bytes=250_000, period_start=DAY,
        )))
        self.publish()
        server_pub = self.start_server(key=key, working_from_publication=True)
        keyed_name = gm.pseudonym(IDS['settled'], key)
        st, _, body = self.request(server_pub.port, '/group-dashboard.json')
        self.assertEqual(st, 200)
        self.assert_clean(body)
        board_pub = json.loads(body)
        self.assertEqual(board_pub['working_source'], 'publication')
        self.assertIn(keyed_name, board_pub['groups'])
        self.assertNotIn(self.name['settled'], board_pub['groups'])
        self.assertEqual(board_pub['groups'][keyed_name]['working'], 5)

        st, _, shield_body = self.request(server_pub.port, f'/shields/{keyed_name}.json')
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(shield_body)['color'], 'brightgreen')
        st_old, _, _ = self.request(server_pub.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(st_old, 404)

    def test_guards_reject_bad_host_origin_cors_methods_paths_and_http09(self):
        server = self.start_server()
        port = server.port
        valid_shield = f"/shields/{self.name['settled']}.json"

        # Host header must be exact 127.0.0.1:<port>, single header only.
        for host in (f'localhost:{port}', '127.0.0.1', 'evil.invalid', f'127.0.0.1:{port}.evil', ''):
            st, hdrs, body = self.request(port, '/group-dashboard.json', host=host)
            self.assertEqual((st, body), (403, b''), host)
            self.assert_private_headers(hdrs)
        st, hdrs, body = self.request(port, '/group-dashboard.json', host=False)
        self.assertEqual((st, body), (403, b''))
        st, hdrs, body = self.request(port, '/group-dashboard.json', headers=[('Host', f'127.0.0.1:{port}')])
        self.assertEqual((st, body), (403, b''))

        # Origin and cross-site fetches are forbidden with no CORS headers.
        for hdrs_in in (
            [('Origin', 'http://evil.invalid')],
            [('Origin', f'http://127.0.0.1:{port}')],
            [('Origin', 'null')],
            [('Sec-Fetch-Site', 'cross-site')],
        ):
            st, hdrs, body = self.request(port, '/group-dashboard.json', headers=hdrs_in)
            self.assertEqual((st, body), (403, b''), hdrs_in)
            self.assert_private_headers(hdrs)

        # Disallowed HTTP methods including PUT, POST, CORS preflight OPTIONS, custom verbs.
        for method in ('POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'TRACE', 'CONNECT', 'CUSTOM'):
            st, hdrs, body = self.request(
                port,
                '/group-dashboard.json',
                method=method,
                headers=[('Origin', 'http://127.0.0.1'), ('Access-Control-Request-Method', 'GET')],
            )
            self.assertEqual((st, body), (405, b''), method)
            self.assertEqual(hdrs['Allow'], 'GET, HEAD')
            self.assert_private_headers(hdrs)

        # Path traversal, extra query/fragment, encoded paths, proxy-form URIs, arbitrary files.
        bad_paths_400 = (
            '/group-dashboard.json?x=1',
            '/group-dashboard.json#frag',
            f'{valid_shield}?format=json',
            '//group-dashboard.json',
            '/shields/../group-dashboard.json',
            '/shields/./' + self.name['settled'] + '.json',
            '/shields/%67' + self.name['settled'][1:] + '.json',
            '/shields\\g' + '0' * 16 + '.json',
            f'http://127.0.0.1:{port}/group-dashboard.json',
        )
        for path in bad_paths_400:
            st, hdrs, body = self.request(port, path)
            self.assertEqual((st, body), (400, b''), path)
            self.assert_private_headers(hdrs)

        unknown = 'g' + 'f' * 16
        bad_paths_404 = (
            '/',
            '/etc/passwd',
            '/group-ports.json',
            '/group-metrics.json',
            '/shields/',
            f'/shields/{unknown}.json',
            f"/shields/{self.name['settled'].upper()}.json",
            f"/shields/{self.name['settled']}.json/",
        )
        for path in bad_paths_404:
            st, hdrs, body = self.request(port, path)
            self.assertEqual((st, body), (404, b''), path)
            self.assert_private_headers(hdrs)

        # HTTP/0.9 and malformed protocol versions are rejected with no echo.
        for raw_req in (
            b'GET /group-dashboard.json\r\n',
            b'GET /group-dashboard.json HTTP/0.9\r\nHost: 127.0.0.1\r\n\r\n',
        ):
            with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
                sock.sendall(raw_req)
                reply = sock.recv(4096)
            self.assertTrue(reply.startswith(b'HTTP/1.1 400'), (raw_req, reply))
            self.assert_clean(reply)
            self.assertTrue(reply.endswith(b'\r\n\r\n'), reply)

        with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
            sock.sendall(b'GET /<secret-canary> HTTP/9.9\r\n\r\n')
            reply = sock.recv(4096)
        self.assertTrue(reply.startswith(b'HTTP/1.1 505') or reply.startswith(b'HTTP/1.1 400'), reply)
        self.assert_clean(reply)
        self.assertNotIn(b'secret-canary', reply)
        self.assertTrue(reply.endswith(b'\r\n\r\n'), reply)

    def test_cache_and_dynamic_source_replacement_and_fail_closed_damage(self):
        self.save_working({self.name['settled']: (2, NOW)})
        with patch.object(gm, 'read_snapshot', wraps=gm.read_snapshot) as read_snap:
            server = self.start_server(working_path=self.working, cache_seconds=1.5)
            st, _, body1 = self.request(server.port, '/group-dashboard.json')
            self.assertEqual(st, 200)
            self.assertEqual(read_snap.call_count, 1)

            # Within cache_seconds and unchanged files: cache serves without re-reading.
            self.clock.mono += 0.5
            st, _, body2 = self.request(server.port, f"/shields/{self.name['settled']}.json")
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(body2)['color'], 'brightgreen')
            self.assertEqual(read_snap.call_count, 1)

            # Advancing past cache_seconds refreshes from disk.
            self.clock.mono += 1.5
            st, _, _ = self.request(server.port, '/group-dashboard.json')
            self.assertEqual(st, 200)
            self.assertEqual(read_snap.call_count, 2)

        # Replacing group-ports.json immediately invalidates cache and updates responses.
        smaller = config(*[item for item in assorted()['groups'] if item['id'] != IDS['spent']])
        self.save(smaller)
        st, _, body = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)['configured'], 4)
        self.assertEqual(self.request(server.port, f"/shields/{self.name['spent']}.json")[0], 404)

        # Corrupting group-ports.json never serves the previous success.
        (self.home / group_ports.CONFIG).write_text('{corrupt', encoding='utf-8')
        st, _, body = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(st, 503)
        corrupt_board = json.loads(body)
        self.assertEqual((corrupt_board['snapshot'], corrupt_board['groups']), ('corrupt', {}))

        st, _, shield_body = self.request(server.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(st, 503)
        self.assertEqual(json.loads(shield_body), json.loads(gm.render_failed_badge(label='proxies')))

        # Restoring valid group-ports.json recovers cleanly.
        self.save(assorted())
        st, _, _ = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(st, 200)

        # Corrupting working.json drops working count instead of keeping stale green state.
        self.save_working({}, raw='{bad')
        st, _, shield_body = self.request(server.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(st, 200)
        badge = json.loads(shield_body)
        self.assertEqual(badge['color'], 'blue')
        self.assertNotIn('working', badge['message'])

        # Restoring working.json, then advancing past max_age, drops expired readings even within cache window.
        self.save_working({self.name['settled']: (2, int(self.clock.wall))})
        st, _, shield_body = self.request(server.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(shield_body)['color'], 'brightgreen')

        self.clock.wall += 120
        self.clock.mono += 0.2
        server_short_age = self.start_server(working_path=self.working, max_age=60, cache_seconds=1.5)
        st, _, _ = self.request(server_short_age.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(st, 200)
        # First request at wall == checked_at + 120 is already expired; reset and test crossing deadline while cached.
        self.save_working({self.name['settled']: (2, int(self.clock.wall))})
        st, _, b1 = self.request(server_short_age.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(json.loads(b1)['color'], 'brightgreen')
        self.clock.wall += 61
        self.clock.mono += 0.1
        st, _, b2 = self.request(server_short_age.port, f"/shields/{self.name['settled']}.json")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(b2)['color'], 'blue')

        # Missing data directory returns 503 unavailable without previous data.
        shutil.rmtree(self.home)
        st, _, body = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(st, 503)
        self.assertEqual(json.loads(body)['snapshot'], 'unavailable')

    def test_publication_expiry_and_damage_fail_closed(self):
        self.save(config(group(
            'settled', 8901, protocol='all', country='DE',
            max_latency=0, tag='', pool_id='', selection=None,
            limit_bytes=1_000_000, period='day', used_bytes=250_000, period_start=DAY,
        )))
        self.publish()
        server = self.start_server(working_from_publication=True, max_age=600, cache_seconds=1.5)
        shield = f"/shields/{self.name['settled']}.json"

        st, _, body = self.request(server.port, shield)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)['color'], 'brightgreen')

        # Advancing wall clock past max_age drops publication working count immediately.
        self.clock.wall += 700
        self.clock.mono += 0.1
        st, _, body = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(st, 200)
        board = json.loads(body)
        self.assertIsNone(board['groups'][self.name['settled']]['working'])
        self.assertEqual(board['working_dropped']['stale'], 1)

        # Fresh publication followed by damaged current.json immediately becomes rejected.
        self.publish()
        st, _, body = self.request(server.port, shield)
        self.assertEqual((st, json.loads(body)['color']), (200, 'brightgreen'))
        (self.home / 'exports' / 'current.json').write_text('{broken', encoding='utf-8')
        st, _, body = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(st, 200)
        board = json.loads(body)
        self.assertIsNone(board['groups'][self.name['settled']]['working'])
        self.assertEqual(board['working_dropped']['rejected'], 1)

    def test_windows_publication_rechecks_even_if_all_file_times_match(self):
        self.save(config(group('settled',8901,tag='',pool_id='',selection=None)))
        self.publish()
        with patch.object(gm_http, 'os', name='nt') as host:
            host.name = 'nt'
            cache = gm_http._BoardCache(self.home, working_from_publication=True, cache_seconds=2,
                                        clock=self.clock.now, monotonic=self.clock.monotonic)
        with patch.object(cache, '_signature', return_value=()):
            self.assertEqual(cache.get()['groups'][self.name['settled']]['working'], 5)
            listing, = (self.home / 'exports' / 'generations').glob('*/proxies.txt')
            listing.write_bytes(b'X' * listing.stat().st_size)
            self.assertIsNone(cache.get()['groups'][self.name['settled']]['working'])

    def test_cached_publication_invalidated_by_damage_to_another_manifest_file(self):
        self.save(config(group('settled',8901,tag='',pool_id='',selection=None)))
        self.publish()
        server = self.start_server(working_from_publication=True, max_age=600, cache_seconds=2)
        def reading():
            status, _, body = self.request(server.port, '/group-dashboard.json')
            self.assertEqual(status, 200)
            return json.loads(body)['groups'][self.name['settled']]['working']
        self.assertEqual(reading(), 5)
        listing, = (self.home/'exports'/'generations').glob('*/proxies.txt')
        saved = listing.stat()
        listing.write_bytes(b'X' * saved.st_size)
        os.utime(listing, ns=(saved.st_atime_ns, saved.st_mtime_ns))
        self.assertIsNone(reading())

    def test_a_replacement_while_loading_cannot_cache_an_obsolete_result(self):
        self.save_working({self.name['settled']:(1, NOW)})
        server = self.start_server(working_path=self.working, cache_seconds=2)
        original = gm.read_working
        def replace(path):
            previous = original(path)
            self.save_working({self.name['settled']:(0, NOW)})
            return previous
        with patch.object(gm, 'read_working', side_effect=replace):
            self.assertEqual(self.request(server.port, '/group-dashboard.json')[0],503)
        status, _, body = self.request(server.port, '/group-dashboard.json')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['groups'][self.name['settled']]['working'],0)

    def test_interrupt_during_accept_waits_for_poll_boundary_and_restores_handler(self):
        server = gm_http.GroupMetricsServer(self.home)
        self.addCleanup(server.close)
        previous = signal.getsignal(signal.SIGINT)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        signal.signal(signal.SIGINT, signal.default_int_handler)
        completed = []

        def accept(*, poll_interval):
            # Invoke the installed callback directly. No process signal is sent.
            callback = signal.getsignal(signal.SIGINT)
            callback(signal.SIGINT, None)
            completed.append('accepted')
            server._server.service_actions()
            self.fail('interrupt was ignored')

        with patch.object(server._server, 'serve_forever', side_effect=accept):
            with self.assertRaises(KeyboardInterrupt):
                server.serve_forever()
        self.assertEqual(completed, ['accepted'])
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
        self.assertEqual(server._server.fileno(), -1)

    def test_close_without_start_does_not_wait_for_a_nonexistent_background_thread(self):
        server = gm_http.GroupMetricsServer(self.home)
        with patch.object(server._server,'shutdown') as shutdown:
            server.close()
            server.close()
            shutdown.assert_not_called()
        self.assertEqual(server._server.fileno(),-1)

    def test_repeated_start_and_immediate_close_release_the_same_listener(self):
        server = gm_http.GroupMetricsServer(self.home)
        with server:
            first = server._thread
            self.assertIsNotNone(first)
            self.assertIs(server.start()._thread, first)
        self.assertFalse(first.is_alive())
        self.assertEqual(server._server.fileno(),-1)

    def test_a_group_loses_expired_rows_between_polls_even_inside_the_cache_window(self):
        self.save(config(group('settled',8901,tag='',pool_id='',selection=None)))
        now = int(self.clock.wall)
        entries = [dict(row,checked_at=now-120,valid_until=now+seconds)
                   for row,seconds in zip(rows(3600,3600),(1,300))]
        self.publish(entries)
        server = self.start_server(working_from_publication=True, max_age=600, cache_seconds=2)
        def reading():
            status, _, body = self.request(server.port, '/group-dashboard.json')
            self.assertEqual(status,200)
            return json.loads(body)['groups'][self.name['settled']]['working']
        self.assertEqual(reading(),2)
        self.clock.wall += 1.1
        self.clock.mono += 1.1
        self.assertIn(reading(), (1,None))

    def test_silent_client_times_out_without_logs_or_blocking(self):
        stderr_buf = io.StringIO()
        with redirect_stderr(stderr_buf):
            server = self.start_server(request_timeout=0.15)
            with socket.create_connection(('127.0.0.1', server.port), timeout=2.0) as idle:
                idle.sendall(b'GET /group-dashboard.json')  # incomplete request line
                self.assertEqual(idle.recv(1024), b'')
            st, _, _ = self.request(server.port, '/group-dashboard.json')
            self.assertEqual(st, 200)
        self.assertEqual(stderr_buf.getvalue(), '')

    def test_cli_validation_errors_and_no_static_writes(self):
        self.save_working({self.name['settled']: (1, NOW)})
        out_dir = self.root / 'unused-out'
        bad_cases = (
            ['--serve-port', '-1'],
            ['--serve-port', '1'],
            ['--serve-port', '80'],
            ['--serve-port', '1023'],
            ['--serve-port', '65536'],
            ['--serve-port', 'abc'],
            ['--serve-port', '+0'],
            ['--serve-port', '0', '--format', 'dashboard'],
            ['--serve-port', '0', '--write', str(out_dir)],
            ['--serve-port', '0', '--keep', '10'],
            ['--serve-port', '0', '--badges', str(out_dir)],
        )
        for opts in bad_cases:
            with self.subTest(opts=opts):
                buf = io.StringIO()
                with redirect_stdout(buf), redirect_stderr(buf):
                    code = gm.main(['--data', str(self.home), *opts])
                self.assertEqual(code, 2, buf.getvalue())
                self.assertIn('invalid_arguments', buf.getvalue())
                self.assertFalse(out_dir.exists())

        # --history rejects --serve-port as well.
        hist = self.root / 'hist.jsonl'
        hist.write_text('', encoding='utf-8')
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            code = gm.main(['--history', str(hist), '--serve-port', '0'])
        self.assertEqual(code, 2)
        self.assertIn('invalid_arguments', buf.getvalue())

        # Missing data folder and bad working file fail before binding.
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            code = gm.main(['--data', str(self.home / 'missing'), '--serve-port', '0'])
        self.assertEqual(code, 2)
        self.assertIn('data_unavailable', buf.getvalue())

        self.save_working({}, raw='{invalid')
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            code = gm.main(['--data', str(self.home), '--serve-port', '0', '--working', str(self.working)])
        self.assertEqual(code, 2)
        self.assertIn('invalid_working', buf.getvalue())

        # Occupied port reports serve_failed cleanly.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as holder:
            holder.bind(('127.0.0.1', 0))
            holder.listen(1)
            busy_port = holder.getsockname()[1]
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(buf):
                code = gm.main(['--data', str(self.home), '--serve-port', str(busy_port)])
            self.assertEqual(code, 1, buf.getvalue())
            self.assertIn('serve_failed', buf.getvalue())

    def test_cli_subprocess_startup_live_reload_and_sigint_shutdown(self):
        cmd = [
            sys.executable, '-B', '-m', 'proxy_workbench', 'group-metrics',
            '--data', str(self.home), '--serve-port', '0',
        ]
        if os.name == 'nt':
            # Windows cannot send SIGINT to a child with Popen. Trigger the
            # same Python signal handler from a thread inside the child.
            launcher = (
                'import _thread, runpy, sys, threading\n'
                'def interrupt():\n'
                '    if sys.stdin.readline().strip() == "stop":\n'
                '        _thread.interrupt_main()\n'
                'threading.Thread(target=interrupt, daemon=True).start()\n'
                'runpy.run_module("proxy_workbench", run_name="__main__", alter_sys=True)\n'
            )
            cmd[2:4] = ['-c', launcher]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if os.name == 'nt' else subprocess.DEVNULL,
            cwd=Path(__file__).resolve().parents[2],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            line = proc.stdout.readline()
            self.assertTrue(line.endswith('\n'), line)
            self.assert_clean(line)
            startup = json.loads(line)
            self.assertEqual(startup['result'], 'serving')
            port = startup['port']
            self.assertTrue(1024 <= port <= 65535)
            self.assertEqual(startup['base_url'], f'http://127.0.0.1:{port}')
            self.assertEqual(startup['dashboard'], f'http://127.0.0.1:{port}/group-dashboard.json')

            st, _, body = self.request(port, '/group-dashboard.json')
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(body)['configured'], 5)

            hst, _, hbody = self.request(port, f"/shields/{self.name['settled']}.json", method='HEAD')
            self.assertEqual((hst, hbody), (200, b''))

            # Replace group-ports.json on disk and confirm live update.
            self.save(config(*[item for item in assorted()['groups'] if item['id'] == IDS['settled']]))
            st, _, body = self.request(port, '/group-dashboard.json')
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(body)['configured'], 1)
            self.assertEqual(self.request(port, f"/shields/{self.name['spent']}.json")[0], 404)

            if os.name == 'nt':
                rest_out, rest_err = proc.communicate('stop\n', timeout=10)
            else:
                proc.send_signal(signal.SIGINT)
                rest_out, rest_err = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 130)
            self.assertEqual(rest_out, '')
            self.assertEqual(rest_err, '')

            # Port must be released after exit (allow SO_REUSEADDR past client TIME_WAIT).
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1', port), timeout=2).close()
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('127.0.0.1', port))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()


if __name__ == '__main__':
    unittest.main()
