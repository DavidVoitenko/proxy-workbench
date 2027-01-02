"""One way for all names of a page, and a server of its own for one site, with the real service, core and TLS pages.

Everything stays on this computer. Who answers tells the way: the names lead to 127.0.0.1 here and to ::1 behind the
server, and a different page stands at each. Needs PROXY_WORKBENCH_TEST_CORE_DATA and port 443, because only pages on
that port are compared. On Linux an ordinary user gets it by `sysctl net.ipv4.ip_unprivileged_port_start=443`.
"""
from __future__ import annotations

from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
from socketserver import TCPServer
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.service import service, sites
from proxy_workbench.unblock.service.one_site import fit
from tests.unblock.nodes import test_unblock_profile as model
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import PASSWORD, link, until


FOUR = ('api.shop.example', 'cdn.shop.example', 'shop.example', 'www.shop.example')
#: This one opens only through the server.
FIFTH = 'pay.shop.example'
OTHER = 'news.example'


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def own_address():
    """An address of this computer in its network. A server on 127.0.0.1 is a helper, and no site is pinned to one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(('192.0.2.1', 9))         # Nothing is sent. The system only looks for the way.
        return probe.getsockname()[0]


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class Live(unittest.TestCase):
    def setUp(self):
        from proxy_workbench.vpn.distribution import resolve_pinned
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.binary = str(resolve_pinned(Path(base.LIVE))[0])
        self.data, roots, contexts = self.folder / 'data', [], {}
        shutil.copytree(Path(base.LIVE) / 'vpn-core', self.data / 'vpn-core')
        for number, name in enumerate((*FOUR, FIFTH, OTHER)):
            text, key = server._certificate(name, time.time())
            path = self.folder / f'{number}.pem'
            path.write_text(text + key)
            contexts[name] = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexts[name].load_cert_chain(path)
            roots.append(text)

        def chosen(connection, name, _):
            if name in contexts:
                connection.context = contexts[name]
        contexts[OTHER].sni_callback = chosen
        self.trust = trust = ssl.create_default_context(cadata='\n'.join(roots))
        # (who answers, name): the first one does not let the server in, and the second one nobody else.
        self.refused = {('server', 'shop.example'), ('direct', FIFTH)}
        self.web('direct', '0.0.0.0' if sys.platform == 'darwin' else '127.0.0.1', socket.AF_INET, contexts[OTHER])
        self.web('server', '::' if sys.platform == 'darwin' else '::1', socket.AF_INET6, contexts[OTHER])

        class Through(sites.Through):
            def _context(self, kind):
                return trust
        self.enterContext(mock.patch.object(sites.Sites, 'network', Through))
        self.enterContext(mock.patch.object(fit._Through, '_context', Through._context))
        # The names of the test are nowhere in the world. Our own resolver sends whatever is asked directly to 127.0.0.1.
        names, build = model.Names(), profile.build
        self.addCleanup(names.close)

        def known(*args, **options):
            config = build(*args, **options)
            return {**config, 'dns': {**config['dns'], 'nameserver': [names.url], 'direct-nameserver': [names.url]}}
        self.enterContext(mock.patch.object(profile, 'build', known))

    def web(self, label, host, kind, context=None):
        test = self

        class Page(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                name = self.headers.get('Host', '').partition(':')[0]
                refused = (label, name) in test.refused
                body = b'' if self.path == '/generate_204' else label.encode()
                self.send_response(403 if refused else 200 if body else 204)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                if self.command == 'GET':
                    self.wfile.write(body)
            do_HEAD = do_GET

        class Server(ThreadingHTTPServer):
            address_family, daemon_threads = kind, True

            def server_bind(self):
                if kind == socket.AF_INET6:     # Else it would take the other address too.
                    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                TCPServer.server_bind(self)     # The one of HTTP asks for the name of this computer, and macOS takes half a minute.
                self.server_name, self.server_port = host, self.server_address[1]

            def handle_error(self, request, client_address):
                pass
        try:
            found = Server((host, 443 if context else 0), Page)
        except OSError as exc:
            if os.environ.get('PROXY_WORKBENCH_TEST_PORT_443') == '1':
                raise
            self.skipTest(f'port 443 is not free for this user: {exc}')
        if context:
            found.socket = context.wrap_socket(found.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=found.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(found.server_close)
        self.addCleanup(found.shutdown)
        return found.server_address[1]

    def far(self, name='Far', *closed, host='127.0.0.1'):
        """A server of the person: one more core, in which every name leads to the other page. It refuses those in `closed`."""
        port, folder = free_port(), self.folder / name
        folder.mkdir()
        names = {**dict.fromkeys((*FOUR, FIFTH, OTHER), '::1'), 'check.example': '127.0.0.1'}
        for site in closed:
            names.pop(site)                     # Else the rule would see the address and not the name.
        (folder / 'config.json').write_text(json.dumps({
            'mode': 'rule', 'log-level': 'silent', 'ipv6': True, 'hosts': names,
            'rules': [*(f'DOMAIN,{site},REJECT' for site in closed), 'MATCH,DIRECT'],
            'listeners': [{'name': 'in', 'type': 'shadowsocks', 'port': port, 'listen': host,
                           'cipher': 'aes-128-gcm', 'password': PASSWORD, 'udp': False}]}))
        process = subprocess.Popen([self.binary, '-d', str(folder), '-f', str(folder / 'config.json')],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.kill)

        def ready():
            with socket.socket() as probe:
                return probe.connect_ex((host, port)) == 0
        until(ready)
        return link(name, port, host=host)

    def open(self, name):
        """A page that stays open, like in a browser: (the connection, who answered)."""
        raw = socket.create_connection(('127.0.0.1', self.port), 10)
        self.addCleanup(raw.close)
        raw.sendall(f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}:443\r\n\r\n'.encode())
        if b' 200 ' not in raw.recv(4096):
            raise ConnectionError(name)
        page = self.trust.wrap_socket(raw, server_hostname=name)
        self.addCleanup(page.close)
        page.sendall(f'GET / HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode())
        text = b''
        while not text.endswith((b'direct', b'server')):
            part = page.recv(4096)
            if not part:
                raise ConnectionError(name)
            text += part
        return page, text[-6:].decode()

    def ways(self, *names):
        """{name: who answers a new page now}. While the core changes its rules a connection may be cut: asked again."""
        found = {}
        for name in names:
            for _ in range(5):
                with suppress(OSError):
                    page, found[name] = self.open(name)
                    page.close()
                    break
        return found

    def service(self, *keys, **options):
        """The service of an empty folder with these keys, connected."""
        check = self.web('check', '127.0.0.1', socket.AF_INET)
        found = service.Service(
            self.data, extra=dict(test_url=f'http://check.example:{check}/generate_204'),
            timing=runtime.Timing(probe=.5, retry=.1, timeout=2), manager=runtime._Manager(
                None, self.data / 'system-proxy', system_proxy.MacOS, base.Adapter()))
        self.addCleanup(found.close)

        def act(action, **fields):
            reply = found.act({'action': action, **fields})
            self.assertTrue(reply['ok'], reply)
            return reply
        for key in keys:
            act('add', text=key)
        if options:
            act('save_options', **options)
        act('start', system_proxy=False)
        self.port = until(lambda: (view := act('state')['session'])['phase'] == 'connected' and view['port'], 60)
        return found, act


class OneWay(Live):
    def test_a_page_with_four_names_goes_one_way_and_comes_back_together(self):
        found, act = self.service(self.far(), first_way=True)
        session = found.connection.session
        until(lambda: session.options.first_login, 30)

        seen, change, begun = [], session.change, time.monotonic()      # Every list that the core has got.

        def told(**fields):
            row = [round(time.monotonic() - begun, 2), fields.get('first_direct', ())]
            seen.append(row)
            try:
                return change(**fields)
            except Exception as exc:
                row.append(repr(exc))
                raise
            finally:
                row.append(round(time.monotonic() - begun, 2))
        session.change = told
        self.addCleanup(lambda: print('What the engine was told:', *seen, sep='\n  '))
        # shop.example shows a refusal to the server, so its page opens directly. The names beside it follow.
        open_pages = [self.open(name) for name in (*FOUR, OTHER)]
        self.assertEqual([who for _, who in open_pages], ['server'] * 5)
        until(lambda: session.loaded.first_direct == FOUR, 60)
        self.assertEqual(self.ways(*FOUR, OTHER), {**dict.fromkeys(FOUR, 'direct'), OTHER: 'server'})
        self.assertEqual({names for _, names, *_ in seen if names}, {FOUR}, 'the names did not move together')
        rows = {row['site']: row for row in act('state')['first_way']['items']}
        self.assertEqual(rows['shop.example']['vpn']['code'], 'site_refused')
        self.assertEqual({rows[name]['way'] for name in FOUR}, {'direct'})

        # A name that does not open directly takes the whole site back, and nothing of it stays on the direct way.
        page, who = self.open(FIFTH)
        self.assertEqual(who, 'server')
        until(lambda: not session.loaded.first_direct, 60)
        self.assertEqual(self.ways(*FOUR, FIFTH, OTHER), dict.fromkeys((*FOUR, FIFTH, OTHER), 'server'))
        for page, _ in [*open_pages, (page, who)]:
            page.close()
        act('stop')
        until(lambda: act('state')['session']['phase'] == 'stopped', 30)


class Pinned(Live):
    def test_another_server_for_a_site_and_a_pin_that_opens_at_once(self):
        self.refused.clear()
        host = own_address()
        found, act = self.service(self.far('First', 'shop.example', host=host), strategy='fallback')
        session, names = found.connection.session, {}

        def job(action, **fields):
            ident = act(action, **fields, **{'async': True})['job']
            row = until(lambda: next((row for row in act('state')['jobs'] if row['id'] == ident and row['state'] != 'running'), None), 60)
            self.assertEqual(row['state'], 'done', row)
            return row['result']

        def opens(site):
            with suppress(OSError):
                page, who = self.open(site)
                page.close()
                return who == 'server'
            return False

        def about():
            pins = session.loaded
            return dict(saved=found.pins.saved(), loaded=(pins.site_pins, pins.pin_exits), exits=session._site_exits, current=session._current,
                        groups={name: group.members for name, group in session._groups.items()}, state=session._state,
                        health={node.name: (row := session._health.get(node.key)) and (row.ok, row.code) for node in session._live},
                        waiting=found.pins._waiting, chosen=session._chosen)
        begun = time.monotonic()

        def soon(ready, what):
            try:
                until(ready, 30)
            except AssertionError:
                self.fail(f'{what}: {about()}')
            finally:
                print(f'{time.monotonic() - begun:6.2f} {what}')
        self.assertFalse(opens('shop.example'))
        act('add', text=self.far('Second', host=host))
        names.update({row['name']: row['id'] for row in act('state')['nodes']})
        moved = job('sites.retry', site='shop.example')
        self.assertEqual((moved['changed'], moved['current']), (True, names['Second']))
        soon(lambda: opens('shop.example'), 'the site opens through the second server')
        # The pin closes only this site, because its server refuses it.
        act('site.pin', site='shop.example', id=names['First'])
        soon(lambda: not opens('shop.example'), 'the pinned server refuses the site')
        soon(lambda: opens(OTHER), 'another site is not hit by the pin')
        act('site.pin.answer', site='shop.example', choice='switch', id=names['Second'])
        soon(lambda: opens('shop.example'), 'the site opens through the server to which it was changed')
        act('site.unpin', site='shop.example')
        soon(lambda: not session.loaded.site_pins, 'the pin is gone')
        act('site.pin', site=OTHER, id=names['First'])
        soon(lambda: opens(OTHER), 'a pin to the server that is not in use opens too')
        act('stop')
        until(lambda: act('state')['session']['phase'] == 'stopped', 30)


if __name__ == '__main__':
    unittest.main()
