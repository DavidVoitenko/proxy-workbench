"""Tests for the in-memory host recorder (proxy_workbench.base.asked)."""
from __future__ import annotations

import ast
import asyncio
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.request

import httpx

from proxy_workbench.base import asked
from proxy_workbench.unblock.service.checkup import asked_page
from tests.project import test_privacy_docs as privacy_docs

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'proxy_workbench'


@contextmanager
def mock_dns_to_loopback(target_port):
    """Resolve ``*.mock`` to 127.0.0.1 while feeding a synthetic socket.getaddrinfo event to asked._audit."""
    real_getaddrinfo = socket.getaddrinfo

    def fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        name = host.decode('ascii', 'ignore') if isinstance(host, bytes) else host
        if isinstance(name, str) and name.rstrip('.').lower().endswith('.mock'):
            asked._audit('socket.getaddrinfo', (name, port, family, type, proto, flags))
            return real_getaddrinfo('127.0.0.1', port or target_port, family, type, proto, flags | socket.AI_NUMERICHOST)
        if name in ('127.0.0.1', '::1', 'localhost', None):
            return real_getaddrinfo(host, port, family, type, proto, flags)
        raise AssertionError(f'Unexpected real DNS lookup in test: {host!r}')

    with patch.object(socket, 'getaddrinfo', side_effect=fake_getaddrinfo):
        yield


def _start_server(handler_cls):
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_port, thread


def _stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


class AskedRecorderTests(unittest.TestCase):
    def setUp(self):
        asked.install()
        asked.reset()

    def _rows_by_host(self, data=None, chosen=()):
        snap = asked.snapshot(data=data, chosen=chosen)
        return snap, {row['host']: row for row in snap['rows']}

    def test_direct_proxy_urllib_and_redirects_are_recorded_with_right_mark(self):
        class TargetHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/go-direct':
                    self.send_response(302)
                    self.send_header('Location', f'http://redir-direct-b.mock:{target_port}/done')
                    self.end_headers()
                    return
                body = b'ok'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt, *args):
                pass

        class ProxyHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith('http://redir-start.mock/'):
                    self.send_response(302)
                    self.send_header('Location', 'http://redir-end.mock/done')
                    self.end_headers()
                    return
                body = b'proxied'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt, *args):
                pass

        target, target_port, target_thread = _start_server(TargetHandler)
        proxy, proxy_port, proxy_thread = _start_server(ProxyHandler)
        try:
            with mock_dns_to_loopback(target_port):
                # 1. Direct httpx call
                with httpx.Client(trust_env=False) as client:
                    resp = client.get(f'http://direct.mock:{target_port}/ok')
                    self.assertEqual(resp.status_code, 200)

                # 2. Proxied httpx call
                with httpx.Client(proxy=f'http://127.0.0.1:{proxy_port}', trust_env=False) as client:
                    resp = client.get('http://via-proxy.mock/ok')
                    self.assertEqual(resp.status_code, 200)

                # 3. Direct urllib call
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f'http://urllib-direct.mock:{target_port}/ok', timeout=5) as resp:
                    self.assertEqual(resp.read(), b'ok')

                # 4. Redirect through proxy
                with httpx.Client(proxy=f'http://127.0.0.1:{proxy_port}', follow_redirects=True, trust_env=False) as client:
                    resp = client.get('http://redir-start.mock/go')
                    self.assertEqual(resp.status_code, 200)

                # 5. Redirect direct
                with httpx.Client(follow_redirects=True, trust_env=False) as client:
                    resp = client.get(f'http://redir-direct-a.mock:{target_port}/go-direct')
                    self.assertEqual(resp.status_code, 200)

                # 6. Async httpx direct and proxied
                async def run_async():
                    async with httpx.AsyncClient(trust_env=False) as client:
                        r = await client.get(f'http://async-direct.mock:{target_port}/ok')
                        self.assertEqual(r.status_code, 200)
                    async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{proxy_port}', trust_env=False) as client:
                        r = await client.get('http://async-proxy.mock/ok')
                        self.assertEqual(r.status_code, 200)

                asyncio.run(run_async())
        finally:
            _stop_server(proxy, proxy_thread)
            _stop_server(target, target_thread)

        snap, rows = self._rows_by_host()
        self.assertTrue(rows['direct.mock']['direct'])
        self.assertEqual(rows['direct.mock']['count'], 1)
        self.assertFalse(rows['via-proxy.mock']['direct'])
        self.assertEqual(rows['via-proxy.mock']['count'], 1)
        self.assertTrue(rows['urllib-direct.mock']['direct'])
        self.assertEqual(rows['urllib-direct.mock']['count'], 1)
        self.assertFalse(rows['redir-start.mock']['direct'])
        self.assertFalse(rows['redir-end.mock']['direct'])
        self.assertTrue(rows['redir-direct-a.mock']['direct'])
        self.assertTrue(rows['redir-direct-b.mock']['direct'])
        self.assertTrue(rows['async-direct.mock']['direct'])
        self.assertFalse(rows['async-proxy.mock']['direct'])
        self.assertTrue(snap['search_included'])

    def test_unknown_host_and_reason_classification(self):
        self.assertEqual(asked.reason_of('unlisted-host.mock'), 'unknown')
        self.assertEqual(asked.reason_of('api.github.com'), 'updates')
        self.assertEqual(asked.reason_of('raw.githubusercontent.com'), 'lists')
        self.assertEqual(asked.reason_of('www.gstatic.com'), 'check')
        self.assertEqual(asked.reason_of('api64.ipify.org'), 'address')
        self.assertEqual(asked.reason_of('dns.google'), 'names')
        self.assertEqual(asked.reason_of('download.db-ip.com'), 'countries')
        self.assertEqual(asked.reason_of('stun.cloudflare.com'), 'calls')
        self.assertEqual(asked.reason_of('random123.github.io'), 'check')
        self.assertEqual(asked.reason_of('sub.my-chosen-site.mock', chosen={'my-chosen-site.mock'}), 'chosen')

        with tempfile.TemporaryDirectory() as tmp:
            service = SimpleNamespace(
                data=Path(tmp),
                options=lambda: {'must_open': ['user-must.mock'], 'domains': [], 'direct_domains': [], 'site_countries': {}},
                store=SimpleNamespace(subscriptions=lambda: [{'url': 'https://sub-list.mock/path?token=xyz'}]),
            )
            asked._note_direct('unlisted-host.mock')
            asked._note_direct('user-must.mock')
            asked._note_direct('sub-list.mock')
            view = asked_page.asked_view(service)
            by_host = {row['host']: row for row in view['rows']}
            self.assertEqual(by_host['unlisted-host.mock']['reason'], 'unknown')
            self.assertEqual(by_host['user-must.mock']['reason'], 'chosen')
            self.assertEqual(by_host['sub-list.mock']['reason'], 'chosen')
            self.assertEqual(view['core_check_host'], 'www.gstatic.com')

    def test_main_process_writes_nothing_and_strips_credentials_path_and_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            before = sorted(p.name for p in data.iterdir())
            secret_url = 'https://user:secret@secret-clean.mock/private/path?token=1#frag'
            sys.audit('urllib.Request', secret_url, None, {}, 'GET')
            # Bare IPs, loopback, and private addresses must be ignored
            for ignored in ('127.0.0.1', '::1', 'localhost', '192.168.1.10', '10.0.0.5', '1.1.1.1', '2606:4700:4700::1111', '[::1]'):
                asked._audit('socket.getaddrinfo', (ignored, 443, 0, 0, 0, 0))

            service = SimpleNamespace(
                data=data,
                options=lambda: {'must_open': [], 'domains': [], 'direct_domains': [], 'site_countries': {}},
                store=SimpleNamespace(subscriptions=lambda: []),
            )
            view = asked_page.asked_view(service)
            after = sorted(p.name for p in data.iterdir())
            self.assertEqual(before, after)

            serialized = json.dumps(view)
            self.assertIn('secret-clean.mock', serialized)
            for forbidden in ('user', 'secret:', 'private/path', 'token=1', 'frag', '127.0.0.1', '192.168.1.10', '1.1.1.1'):
                self.assertNotIn(forbidden, serialized)

    def test_cap_at_400_hosts_counts_overflow(self):
        for i in range(425):
            asked._note_direct(f'host-{i}.mock')
        snap = asked.snapshot()
        self.assertEqual(len(snap['rows']), asked.MAX_HOSTS)
        self.assertEqual(snap['more'], 25)
        # Repeat an already overflowed host: distinct count must not grow
        asked._note_direct('host-410.mock')
        self.assertEqual(asked.snapshot()['more'], 25)

    def test_two_process_child_file_is_merged_and_deleted_by_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            asked._note_direct('parent-only.mock')
            code = (
                "import sys\n"
                "from pathlib import Path\n"
                "from proxy_workbench.base import asked\n"
                f"data = Path({str(data)!r})\n"
                "with asked.child(data):\n"
                "    sys.audit('socket.getaddrinfo', 'child-search.mock', 443, 0, 0, 0, 0)\n"
                "    sys.audit('socket.getaddrinfo', 'child-search.mock', 443, 0, 0, 0, 0)\n"
                "    sys.audit('socket.gethostbyname', 'child-modem.mock')\n"
            )
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            env.pop('WORKBENCH_TEST_OFFLINE_LOG', None)
            proc = subprocess.run([sys.executable, '-c', code], env=env, cwd=str(ROOT), capture_output=True, text=True, check=True)
            self.assertEqual(proc.returncode, 0)

            search_file = data / asked.SEARCH_FILE
            self.assertTrue(search_file.is_file())
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(search_file.stat().st_mode), 0o600)

            snap1, rows1 = self._rows_by_host(data=data)
            self.assertIn('parent-only.mock', rows1)
            self.assertIn('child-search.mock', rows1)
            self.assertEqual(rows1['child-search.mock']['count'], 2)
            self.assertIn('child-modem.mock', rows1)
            self.assertTrue(rows1['child-modem.mock']['direct'])
            self.assertEqual(rows1['child-modem.mock']['count'], 1)
            # Repeat read must not double-count child rows
            _, rows2 = self._rows_by_host(data=data)
            self.assertEqual(rows2['child-search.mock']['count'], 2)

            # Session deletes stale file on entry and again on exit
            with asked.session(data):
                self.assertFalse(search_file.exists())
                asked._write_search_file(data, {'late.mock': [1, time.time(), time.time(), True]}, 0)
                self.assertTrue(search_file.exists())
            self.assertFalse(search_file.exists())

    def test_every_host_literal_in_sources_has_a_reason_or_is_only_a_link(self):
        self.assertEqual(set(asked.REASONS) & set(asked.ONLY_LINKS), set())
        found = set()
        for path in PACKAGE.rglob('*.py'):
            for name in privacy_docs.file_destinations(path):
                try:
                    ipaddress.ip_address(name)
                    continue
                except ValueError:
                    pass
                found.add(name)
        for path in (PACKAGE / 'unblock').rglob('*.py'):
            if path.name == 'blocked_sites.py':
                continue
            tree = ast.parse(path.read_text(encoding='utf-8'))
            documentation = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in documentation:
                    for name in privacy_docs.alone(node.value):
                        try:
                            ipaddress.ip_address(name)
                            continue
                        except ValueError:
                            pass
                        found.add(name)
        known = set(asked.REASONS) | set(asked.ONLY_LINKS)
        missing = sorted(found - known)
        self.assertEqual(missing, [], f'Hosts missing from asked.REASONS or asked.ONLY_LINKS: {missing}')

    def test_install_does_not_eagerly_import_httpx_and_wraps_on_first_import(self):
        code = (
            "from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
            "import json, sys, threading\n"
            "import proxy_workbench.web.app\n"
            "from proxy_workbench.base import asked\n"
            "assert 'httpx' not in sys.modules, 'httpx already imported by web.app'\n"
            "asked.install()\n"
            "assert 'httpx' not in sys.modules, 'asked.install eagerly imported httpx'\n"
            "from httpx import Client\n"
            "class H(BaseHTTPRequestHandler):\n"
            "    def do_GET(self):\n"
            "        self.send_response(200); self.send_header('Content-Length', '2'); self.end_headers(); self.wfile.write(b'ok')\n"
            "    def log_message(self, *a): pass\n"
            "srv = ThreadingHTTPServer(('127.0.0.1', 0), H)\n"
            "t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()\n"
            "try:\n"
            "    with Client(proxy=f'http://127.0.0.1:{srv.server_port}', trust_env=False) as c:\n"
            "        r = c.get('http://lazy-wrap.mock/ok')\n"
            "        assert r.status_code == 200\n"
            "finally:\n"
            "    srv.shutdown(); srv.server_close(); t.join(timeout=2)\n"
            "print(json.dumps(asked.snapshot()))\n"
        )
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        proc = subprocess.run([sys.executable, '-c', code], env=env, cwd=str(ROOT), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f'stdout={proc.stdout}\nstderr={proc.stderr}')
        snap = json.loads(proc.stdout.strip().splitlines()[-1])
        by_host = {row['host']: row for row in snap['rows']}
        self.assertIn('lazy-wrap.mock', by_host)
        self.assertFalse(by_host['lazy-wrap.mock']['direct'])

    def test_child_flush_retries_on_windows_permission_error_and_does_not_lose_dirty_state(self):
        # Case A: os.replace raises PermissionError once, then succeeds on retry.
        real_replace = os.replace
        calls = {'n': 0}

        def flaky_replace(src, dst):
            calls['n'] += 1
            if calls['n'] == 1:
                raise PermissionError('transient Windows sharing violation')
            return real_replace(src, dst)

        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            asked.reset()
            with patch.object(os, 'replace', side_effect=flaky_replace):
                with asked.child(data):
                    asked._note_direct('retry-replace.mock')
            self.assertGreaterEqual(calls['n'], 2)
            doc = json.loads((data / asked.SEARCH_FILE).read_text(encoding='utf-8'))
            self.assertIn('retry-replace.mock', doc['entries'])

        # Case B: First flush fails to write -> _dirty stays True and subsequent flush writes the host.
        real_write = asked._write_search_file
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            asked.reset()
            with patch.object(asked, 'FLUSH_INTERVAL', 0.05):
                with patch.object(asked, '_write_search_file', return_value=False) as fake_write:
                    with asked.child(data):
                        asked._note_direct('keep-dirty.mock')
                        deadline = time.monotonic() + 1.0
                        while fake_write.call_count < 1 and time.monotonic() < deadline:
                            time.sleep(0.02)
                        self.assertGreaterEqual(fake_write.call_count, 1)
                        # Now restore real writer before exit flush runs.
                        fake_write.side_effect = real_write
                        fake_write.return_value = True
            search_file = data / asked.SEARCH_FILE
            self.assertTrue(search_file.is_file(), 'Exit flush lost dirty state after failed write')
            doc = json.loads(search_file.read_text(encoding='utf-8'))
            self.assertIn('keep-dirty.mock', doc['entries'])

    def test_concurrent_direct_lookup_does_not_drop_proxied_httpx_request_and_keepalive_stays_direct(self):
        class TargetHandler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def do_GET(self):
                body = b'ok'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'keep-alive')
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt, *args):
                pass

        class RacingProxyHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                # Simulate another thread resolving the same host directly while proxied request is in flight.
                asked._audit('socket.getaddrinfo', ('race-host.mock', 443, 0, 0, 0, 0))
                body = b'proxied'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt, *args):
                pass

        target, target_port, target_thread = _start_server(TargetHandler)
        proxy, proxy_port, proxy_thread = _start_server(RacingProxyHandler)
        try:
            # Case A: Concurrent direct lookup must not drop the proxied httpx request.
            with httpx.Client(proxy=f'http://127.0.0.1:{proxy_port}', trust_env=False) as client:
                resp = client.get('http://race-host.mock/ok')
                self.assertEqual(resp.status_code, 200)
            _, rows = self._rows_by_host()
            self.assertEqual(rows['race-host.mock']['count'], 2)

            # Case B: Reused direct HTTP/1.1 keep-alive connection stays marked direct=True.
            with mock_dns_to_loopback(target_port):
                with httpx.Client(trust_env=False) as client:
                    r1 = client.get(f'http://keepalive.mock:{target_port}/1')
                    self.assertEqual(r1.status_code, 200)
                    asked.reset()
                    r2 = client.get(f'http://keepalive.mock:{target_port}/2')
                    self.assertEqual(r2.status_code, 200)
            _, rows = self._rows_by_host()
            self.assertTrue(rows['keepalive.mock']['direct'])
        finally:
            _stop_server(proxy, proxy_thread)
            _stop_server(target, target_thread)

    def test_write_search_file_works_without_os_fchmod(self):
        attrs = {name: getattr(os, name) for name in dir(os) if name != 'fchmod'}
        os_without_fchmod = SimpleNamespace(**attrs)
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            with patch.object(asked, 'os', os_without_fchmod):
                with asked.child(data):
                    asked._note_direct('win-no-fchmod.mock')
            search_file = data / asked.SEARCH_FILE
            self.assertTrue(search_file.is_file())
            doc = json.loads(search_file.read_text(encoding='utf-8'))
            self.assertIn('win-no-fchmod.mock', doc['entries'])
            leftovers = [p.name for p in data.iterdir() if p.name.startswith('.' + asked.SEARCH_FILE + '.')]
            self.assertEqual(leftovers, [])

    def test_gethostbyname_idna_and_malformed_hosts(self):
        asked._audit('socket.gethostbyname', ('modem-host.mock',))
        asked._note_direct('пример.рф')
        asked._note_direct('xn--e1afmkfd.xn--p1ai')
        for bad in ('a..b.mock', '.leading.mock', 'bad#frag.mock', 'bad\\slash.mock'):
            asked._note_direct(bad)

        _, rows = self._rows_by_host()
        self.assertIn('modem-host.mock', rows)
        self.assertTrue(rows['modem-host.mock']['direct'])
        self.assertIn('xn--e1afmkfd.xn--p1ai', rows)
        self.assertNotIn('пример.рф', rows)
        self.assertEqual(rows['xn--e1afmkfd.xn--p1ai']['count'], 2)
        for bad in ('a..b.mock', '.leading.mock', 'bad#frag.mock', 'bad\\slash.mock'):
            self.assertNotIn(bad, rows)

    def test_reasons_cover_where_explain_dnsbl_subdomains_and_real_store_subscriptions(self):
        from proxy_workbench.cli import where

        bundled_chosen = asked_page._bundled_chosen_hosts()
        unknown_where = []
        only_links_where = []
        for host in sorted(where._EXPLAIN):
            try:
                ipaddress.ip_network(host, strict=False)
                continue
            except ValueError:
                pass
            if host in asked.ONLY_LINKS:
                only_links_where.append(host)
            if asked.reason_of(host, bundled_chosen) == 'unknown':
                unknown_where.append(host)
        self.assertEqual(only_links_where, [], f'Active where._EXPLAIN hosts marked ONLY_LINKS: {only_links_where}')
        self.assertEqual(unknown_where, [], f'where._EXPLAIN hosts missing reasons: {unknown_where}')

        for sub in (
            '4.3.2.1.zen.spamhaus.org',
            '4.3.2.1.bl.spamcop.net',
            '4.3.2.1.bl.blocklist.de',
            '4.3.2.1.dnsbl.dronebl.org',
            '4.3.2.1.origin.asn.cymru.com',
            'AS13335.asn.cymru.com',
            '4.3.2.1.dnsel.torproject.org',
        ):
            with self.subTest(subdomain=sub):
                self.assertEqual(asked.reason_of(sub), 'check')

        for dns_host in (
            'dns.nextdns.io',
            'dns10.quad9.net',
            'dot.sb',
            'one.one.one.one',
            'protective.joindns4.eu',
            'unfiltered.joindns4.eu',
        ):
            self.assertEqual(asked.reason_of(dns_host), 'names')
        for check_host in ('www.bbc.com', 'bale.ai', 'www.facebook.com', 'chatgpt.com', 'claude.ai'):
            self.assertEqual(asked.reason_of(check_host), 'check')
        self.assertEqual(asked.reason_of('downloads.sourceforge.net'), 'updates')
        self.assertEqual(asked.reason_of('tor.eff.org'), 'tor')

        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / 'gui-settings.json').write_text(
                json.dumps({'anonymity': {'judge_url': 'http://my-judge.mock/'}}),
                encoding='utf-8',
            )
            service = SimpleNamespace(
                data=data,
                extra={'test_url': 'https://custom-check.mock/generate_204'},
                options=lambda: {'must_open': ['chatgpt'], 'domains': [], 'direct_domains': [], 'site_countries': {}},
                store=SimpleNamespace(subscriptions=lambda: [{'id': 's1', 'host': 'real-sub.mock'}]),
            )
            asked._note_direct('real-sub.mock')
            asked._note_direct('my-judge.mock')
            asked._note_direct('chatgpt.com')
            view = asked_page.asked_view(service)
            by_host = {row['host']: row for row in view['rows']}
            self.assertEqual(by_host['real-sub.mock']['reason'], 'chosen')
            self.assertEqual(by_host['my-judge.mock']['reason'], 'chosen')
            self.assertIn('chatgpt.com', asked_page._chosen_hosts(service))
            self.assertEqual(by_host['chatgpt.com']['reason'], 'check')
            self.assertEqual(view['core_check_host'], 'custom-check.mock')


if __name__ == '__main__':
    unittest.main()
