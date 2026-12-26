"""Integration suite run explicitly in the two Linux containers and with a local pinned core."""
import ipaddress
import json
import os
import socket
import subprocess
import time
import unittest

from proxy_workbench.unblock.nodes import profile, store
from proxy_workbench.unblock.servers import strong_plan
from . import test_unblock_server as local


class ThreeEntrances(unittest.TestCase):
    setUp = local.LiveCore.setUp
    start = local.LiveCore.start
    fetch = staticmethod(local.LiveCore.fetch)

    def test_imported_routes(self):
        # gVisor correctly rejects 127/8 as an inner destination. Use the container itself.
        self.host = socket.gethostbyname(socket.gethostname())
        ip = ipaddress.ip_address(self.host)
        self.assertTrue(ip.is_private and not ip.is_loopback)
        origin = local.serve(self, b'via server', address=self.host)
        cover = local.serve(self, b'', local.Site(self.folder).context)
        item = strong_plan.create('127.0.0.1', local.COVER, local.free_port(), local.free_port(socket.SOCK_DGRAM))
        config, awg, _, _ = strong_plan.render([item])
        for listener in config['listeners']:
            listener['listen'] = '127.0.0.1'
        config['listeners'][0]['reality-config']['dest'] = f'127.0.0.1:{cover}'
        # The local origin plays the public internet in this network.
        config['rules'].insert(0, f'AND,((IP-CIDR,{self.host}/32),(DST-PORT,{origin})),DIRECT')
        config['dns']['fallback-filter']['ipcidr'].remove('127.0.0.0/8')
        awg['deny'] = [net for net in awg['deny'] if ip not in ipaddress.ip_network(net)]
        path = self.folder / 'awg.json'
        path.write_text(json.dumps(awg))
        server = unittest.TestCase()
        server.folder, server.core = self.folder, self.core
        self.addCleanup(server.doCleanups)
        local.LiveCore.start(server, 'server', config, [item.plan.port])
        checks = []
        for device in strong_plan.DEVICES:
            payload, _ = item.transfer(device)
            personal = store.Store(self.folder / ('store-' + device))
            personal.add_text(payload)
            nodes = personal.nodes(source='personal')
            self.assertEqual(len(nodes), 3)
            options = profile.Options(strategy='fallback', test_url=f'http://{self.host}:{origin}/', interval=10)
            client = profile.build(nodes, options, mixed_port=local.free_port())
            proxies = client['proxies']
            ports = {row['name']: local.free_port() for row in proxies}
            ports['Open'] = local.free_port()
            rejects = {}
            if device == 'computer':
                wrong = strong_plan.create('127.0.0.1', local.COVER).nodes(device)
                for name, node in (
                    ('wrong-hybrid', nodes[0].replace(encryption=wrong[0].options['encryption'])),
                    ('wrong-obfs', nodes[1].replace(obfs_password=wrong[1].options['obfs-password'])),
                    ('wrong-peer', nodes[2].replace(private_key=wrong[2].options['private-key'])),
                ):
                    proxies.append(node.outbound(name))
                    rejects[name] = local.free_port()
            self.start(device, {
                'mode': 'rule', 'log-level': 'silent', 'geo-auto-update': False, 'rules': ['MATCH,REJECT'],
                'proxies': proxies, 'proxy-groups': client['proxy-groups'],
                'listeners': [dict(name=f'in-{name}', type='mixed', listen='127.0.0.1', port=port, proxy=name,
                                   udp=name == 'AmneziaWG')
                              for name, port in (ports | rejects).items()]}, ports.values())
            for name in ('Reality', 'Hysteria 2', 'Open'):
                with self.subTest(device=device, entrance=name):
                    self.through(ports[name], origin)
            checks.append((device, ports, rejects))

        # Open has already served both clients before AWG even starts.
        process = subprocess.Popen([os.environ['PWB_TEST_AWG'], path], stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait, 5)
        self.addCleanup(process.terminate)
        for device, ports, rejects in checks:
            with self.subTest(device=device, entrance='AmneziaWG'):
                self.through(ports['AmneziaWG'], origin)
                self.assertIsNone(process.poll())
                self.datagram(ports['AmneziaWG'])
            for name, port in rejects.items():
                with self.subTest(rejected=name):
                    self.assertIsNone(self.fetch(port, origin, self.host))

        # Closing TCP Reality and UDP Hysteria leaves only AmneziaWG.
        self.assertTrue(server.doCleanups())
        for device, ports, _ in checks:
            with self.subTest(device=device, entrance='fallback'):
                self.through(ports['Open'], origin, timeout=45)

    def datagram(self, port):
        # SOCKS5 UDP into the real client, then out through the AWG userspace stack and back.
        with socket.socket(type=socket.SOCK_DGRAM) as origin, socket.socket(type=socket.SOCK_DGRAM) as client:
            origin.bind((self.host, 0))
            client.bind(('127.0.0.1', 0))
            origin.settimeout(8)
            client.settimeout(8)
            header = b'\0\0\0\1' + socket.inet_aton(self.host) + origin.getsockname()[1].to_bytes(2, 'big')
            client.sendto(header + b'question', ('127.0.0.1', port))
            data, peer = origin.recvfrom(1024)
            self.assertEqual(data, b'question')
            origin.sendto(b'reply', peer)
            self.assertEqual(client.recv(1024), header + b'reply')

    def through(self, port, origin, timeout=12):
        until = time.monotonic() + timeout
        while self.fetch(port, origin, self.host) != b'via server':
            self.assertLess(time.monotonic(), until, 'origin unreachable')
            time.sleep(0.1)
