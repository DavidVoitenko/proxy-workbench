"""Send every supported private SIP008 entry through both pinned clients on loopback."""
from contextlib import ExitStack
import json
import socket
import ssl
import unittest

from tests.vpn import test_personalclient215 as native
from tests.vpn.clients import test_sipfiles186 as sip


@unittest.skipUnless(native.native_available(), 'native macOS or isolated Linux with pinned clients required')
class NativeSIP008(unittest.TestCase):
    setUp = native.NativeClients.setUp
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch
    denied = native.NativeClients.denied

    def test_import_export_and_https_exchange_for_each_entry(self):
        import httpx

        # The existing fixture trusts only its temporary TLS root and
        # redirects the two .test names to a local HTTPS origin.
        entries = []
        self.peer['inbounds'] = []
        with ExitStack() as ports:
            for row in sip._ROWS:
                sock = ports.enter_context(socket.socket())
                sock.bind((native._HOST, 0))
                port = sock.getsockname()[1]
                entries.append(dict(row, server=native._HOST, server_port=port))
                self.peer['inbounds'].append(dict(type='shadowsocks', tag=str(len(entries)),
                                                   listen=native._HOST, listen_port=port, network='tcp',
                                                   method=row['method'], password=row['password']))
        server = self.home / 'peer.json'
        server.write_text(json.dumps(self.peer))
        self.conf.write_bytes(sip.document(entries))
        trust = ssl.create_default_context(cafile=self.roots)
        with self.launch(server, [row['server_port'] for row in entries]):
            for n, row in enumerate(entries, 1):
                for client in ('mihomo', 'sing-box'):
                    with self.subTest(method=row['method'], client=client):
                        port = native.free_port()
                        output = self.home / f'export-{n}-{client}'
                        flags = ['--export-port', str(n), '--client', client, '--port', str(port),
                                 '--output', str(output)]
                        start = len(self.origin.requests)
                        plan = self.cli(flags)
                        self.assertEqual(len(self.origin.requests), start)
                        report = self.cli([*flags, '--confirm', plan['confirm'], '--confirm-owner',
                                           '--confirm-credentials'])
                        self.assertEqual(report['state'], 'exported')
                        self.assertNotIn(row['password'], repr((plan, report)))
                        profile = output / report['filename']
                        config = json.loads(profile.read_bytes())
                        key = (config['authentication'][0].split(':')[1] if client == 'mihomo'
                               else config['inbounds'][0]['users'][0]['password'])
                        with self.launch(profile, [port]):
                            for protocol in ('http', 'socks5'):
                                proxy = httpx.Proxy(f'{protocol}://{native._HOST}:{port}', auth=('workbench', key))
                                with httpx.Client(proxy=proxy, trust_env=False, timeout=5, verify=trust) as http:
                                    self.assertEqual(http.head('https://site.test/').status_code, 204)
                            self.denied(port, key, host='proxy.test')
                            self.denied(port, key, destination=444)
                            self.denied(port, None)
                        self.assertEqual(self.origin.requests[start:], [('site.test', None)] * 3)
