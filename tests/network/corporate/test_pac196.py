"""One private test account. Fake DNS and only loopback TCP listeners."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import select
import socket
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac
from proxy_workbench.base import file_vault
from tests.proxies.own import test_pac_gateway187 as gateway
from tests.network.corporate import test_pac_update194 as update


class Compare(unittest.TestCase):
    setUp = update.PersonalUpdate.setUp
    cli = update.PersonalUpdate.cli

    def test_update_binds_both_direct_sets_to_the_review(self):
        new = update.NEW.replace(b'if(dnsDomainIs', b'if(host === "one.team.example") return "DIRECT";\n if(dnsDomainIs')
        self.get.return_value = new
        self.base[self.base.index(update.pin(update.NEW))] = update.pin(new)
        self.cli('direct_not_allowed')
        self.base.extend(['--confirm-direct-host', update.FIRST])
        preview = self.cli('pac_update_preview')
        self.assertEqual(preview['summary']['new_direct'], 1)
        self.assertEqual(preview['rows'][0]['previous_route'], 'proxy')
        self.assertEqual(preview['rows'][0]['route'], 'direct')
        confirm = ['--confirm-update-sha256', preview['update_sha256']]
        self.get.reset_mock()
        self.cli('pac_update_mismatch', self.base[:-2] + confirm)
        self.cli('pac_update_mismatch', self.base[:-1] + [update.SECOND] + confirm)
        self.get.assert_not_called()
        self.assertEqual(self.path.read_bytes(), update.OLD)
        self.cli('pac_updated', self.base + confirm)
        self.assertEqual(self.path.read_bytes(), new)
        self.get.return_value = update.NEW
        self.base = self.base[:-2]
        self.base[self.base.index(update.pin(new))] = update.pin(update.NEW)
        self.base[self.base.index(update.pin(update.OLD))] = update.pin(new)
        self.get.reset_mock()
        self.assertEqual(self.cli('direct_not_allowed')['source'], 'previous_pac')
        self.get.assert_not_called()
        self.base.extend(['--expect-direct-host', update.FIRST])
        self.assertEqual(self.cli('pac_update_preview')['summary']['to_proxy'], 1)

    def test_policy_dispatch_requires_explicit_direct(self):
        raw = b'function FindProxyForURL(url,host){return "DIRECT";}'
        self.path.write_bytes(raw)
        url = 'https://one.team.example/'
        with self.assertRaisesRegex(pac.CorporatePACError, 'direct_not_allowed'):
            pac.dispatch_route(url, pac.PACPolicy(self.path, update.pin(raw)), self.fail)
        self.assertEqual(pac.select_route(url, pac.PACPolicy(self.path, update.pin(raw), allow_direct=True)).decision,
                         'direct')

    def test_compare_single_and_batch_against_actual_connect_scope(self):
        urls = self.data / 'urls'
        urls.write_text('https://one.team.example/secret\nhttps://two.team.example:443/a\n'
                        'http://two.team.example/\nhttps://two.team.example:444/\nhttps://other.team.example/')
        rules = (b'function FindProxyForURL(url,host){if(host==="one.team.example") return "DIRECT";'
                 b'return "HTTPS proxy.corp.example:8443";}')

        def compare(raw, target):
            self.path.write_bytes(raw)
            args = ['pac-review', '--pac', str(self.path), '--confirm-sha256', update.pin(raw),
                    *self.base[-6:], '--confirm-direct-host', update.FIRST, *target]
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                rc = __main__.main(args)
            self.assertEqual(err.getvalue(), '')
            for name in ('example', 'secret', str(self.path)):
                self.assertNotIn(name, out.getvalue())
            report = json.loads(out.getvalue())
            self.assertFalse(report['applied'])
            self.assertEqual(rc, 0 if report['ok'] else 1)
            return report

        result = compare(rules, ['--urls-file', str(urls)])
        self.assertEqual(result['summary'], dict(total=5, direct=1, proxy=1, blocked=3))
        self.assertEqual([r['connect']['code'] for r in result['rows'][2:]],
                         ['https_443_required', 'https_443_required', 'host_not_confirmed'])
        self.assertEqual(result['rows'][-1]['current']['route'], 'proxy')
        target = ['--url', 'https://one.team.example/secret']
        self.assertTrue(compare(rules, target)['ok'])
        row = compare(rules.replace(b'host===', b'url==="x" || host==='), target)['rows'][0]
        self.assertEqual(row['current']['route'], 'direct')
        self.assertEqual(row['connect']['code'], 'pac_url_condition_forbidden')
        self.get.assert_not_called()


DIRECT = 'docs.owned.example'
PROXIED = 'app.owned.example'
PUBLIC = '93.184.216.34'


def answer(address):
    return socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (address, 443)


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class MixedPort(unittest.TestCase):
    setUp = gateway.PersonalPAC.setUp
    free_port = staticmethod(gateway.PersonalPAC.free_port)
    serving = gateway.PersonalPAC.serving
    command = gateway.PersonalPAC.command

    def options(self):
        rule = f'if (name === "{DIRECT}") return "DIRECT";\n' + self.rule
        return [*gateway.PersonalPAC.options(self, rule), '--confirm-owned-host', DIRECT,
                '--confirm-direct-host', DIRECT]

    def request(self, name):
        client = self.enterContext(socket.create_connection(self.address, timeout=3))
        client.sendall(f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode())
        return client

    def test_strict_scope_and_conflicting_decisions(self):
        args = self.options()
        preview = self.command(*self.select, *args, '--preview-pac')
        self.assertEqual([r['route'] for r in preview['rows']], ['proxy', 'direct'])
        self.assertNotIn('owned.example', str(preview))
        for extra, code in (([], 'direct_not_allowed'),
                            (['--confirm-direct-host', PROXIED], 'direct_route_mismatch'),
                            (['--confirm-direct-host', 'other.owned.example'], 'invalid_direct_hosts'),
                            (args[-2:] * 2, 'invalid_direct_hosts')):
            self.command(*self.select, *args[:-2], *extra, '--preview-pac', error=code)
        self.command(*self.select, *args[-2:], error='invalid_arguments')

    def test_both_routes_work_on_one_port_and_are_revoked_together(self):
        service = self.enterContext(socket.socket())
        service.bind(('127.0.0.1', 0))
        service.listen()
        service.settimeout(3)
        dial = asyncio.open_connection
        pins = []

        async def local(address, port, **kwargs):
            if (address, port) == (PUBLIC, 443):
                pins.append(address)
                return await dial(*service.getsockname(), **kwargs)
            return await dial(address, port, **kwargs)

        with (patch.object(asyncio.BaseEventLoop, 'getaddrinfo', return_value=[answer(PUBLIC)]) as dns,
              patch.object(asyncio, 'open_connection', side_effect=local),
              self.serving(error='pac_changed') as resolver):
            self.assertTrue(self.request('other.owned.example').recv(1024).startswith(b'HTTP/1.1 403'))
            dns.assert_not_called()
            direct = self.request(DIRECT)
            self.assertTrue(direct.recv(1024).startswith(b'HTTP/1.1 200'))
            peer = self.enterContext(service.accept()[0])
            peer.settimeout(3)
            direct.sendall(b'marker')
            self.assertEqual(peer.recv(1024), b'marker')
            self.assertEqual(pins, [PUBLIC])
            dns.assert_awaited_once_with(DIRECT + '.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
            resolver.assert_not_called()
            proxied = self.request(PROXIED)
            upstream = self.enterContext(self.upstream.accept()[0])
            upstream.settimeout(3)
            with upstream.makefile('rb') as lines:
                self.assertEqual(lines.readline(), f'CONNECT {PROXIED}:443 HTTP/1.1\r\n'.encode())
                self.assertEqual(lines.readline(), f'Host: {PROXIED}:443\r\n'.encode())
                self.assertTrue(lines.readline().lower().startswith(b'proxy-authorization: basic '))
                self.assertEqual(lines.readline(), b'\r\n')
            upstream.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            self.assertTrue(proxied.recv(1024).startswith(b'HTTP/1.1 200'))
            resolver.assert_awaited_once()
            self.file.write_bytes(self.file.read_bytes() + b' ')
            for sock in (direct, peer, proxied, upstream):
                try:
                    self.assertEqual(sock.recv(1), b'')
                except ConnectionResetError:
                    pass

    def test_dns_policy_and_no_fallback_in_either_direction(self):
        with (patch.object(asyncio.BaseEventLoop, 'getaddrinfo') as dns,
              patch.object(asyncio, 'open_connection', side_effect=ConnectionRefusedError) as dial,
              self.serving(error='pac_changed') as resolver):
            for blocked in ('127.0.0.1', '169.254.169.254', '147.75.207.207'):
                dns.return_value = [answer(PUBLIC), answer(blocked)]
                self.assertTrue(self.request(DIRECT).recv(1024).startswith(b'HTTP/1.1 502'))
            dial.assert_not_called()
            resolver.assert_not_called()
            dns.return_value = [answer(PUBLIC)]
            self.assertTrue(self.request(DIRECT).recv(1024).startswith(b'HTTP/1.1 502'))
            dial.assert_awaited_once()
            resolver.assert_not_called()
            dns.reset_mock()
            resolver.side_effect = OSError
            self.assertTrue(self.request(PROXIED).recv(1024).startswith(b'HTTP/1.1 502'))
            dns.assert_not_called()
            self.file.write_bytes(b'')
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_pac_change_during_direct_lookup_prevents_the_dial(self):
        def changed(*args, **kwargs):
            self.file.write_bytes(b'')
            return [answer(PUBLIC)]

        with (patch.object(asyncio.BaseEventLoop, 'getaddrinfo', side_effect=changed) as dns,
              patch.object(asyncio, 'open_connection') as dial,
              self.serving(error='pac_changed') as resolver):
            try:
                self.assertFalse(self.request(DIRECT).recv(1024).startswith(b'HTTP/1.1 200'))
            except ConnectionResetError:
                pass
            dns.assert_awaited_once()
            dial.assert_not_called()
            resolver.assert_not_called()

    def test_denylist_rechecked_at_preview_and_while_listening(self):
        path = self.data / 'denylist.txt'
        path.write_text(f'https://{DIRECT}:443\n')
        self.command(*self.select, *self.options(), '--preview-pac', error='blocked')
        path.write_text(PUBLIC + '\n')
        with (patch.object(asyncio.BaseEventLoop, 'getaddrinfo', return_value=[answer(PUBLIC)]),
              patch.object(asyncio, 'open_connection') as dial,
              self.serving(error='gateway_unavailable') as resolver):
            self.assertTrue(self.request(DIRECT).recv(1024).startswith(b'HTTP/1.1 502'))
            resolver.assert_not_called()
            dial.assert_not_called()
            path.write_text('')
