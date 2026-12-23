"""Send the Xray import through both real local clients and their existing TLS fixture."""
import json

from tests.vpn import test_personalclient215 as clients


class NativeXrayInput(clients.NativeClients):
    """Reuse the pinned CLI → private export → HTTP CONNECT and SOCKS5 checks."""

    def setUp(self):
        super().setUp()
        outbounds = []
        for port in self.peer['inbounds']:
            kind = port['type']
            server = {'address': port['listen'], 'port': port['listen_port']}
            if kind == 'trojan':
                server['password'] = port['users'][0]['password']
                settings = {'servers': [server]}
            else:
                user = {'id': port['users'][0]['uuid']}
                if kind == 'vmess':
                    user.update(alterId=0, security='auto')
                else:
                    user['encryption'] = 'none'
                server['users'] = [user]
                settings = {'vnext': [server]}
            outbounds.append({
                'protocol': kind, 'settings': settings,
                'streamSettings': {'network': 'tcp', 'security': 'tls',
                                   'tlsSettings': {'serverName': 'proxy.test'}},
            })
        self.conf.write_text(json.dumps({'outbounds': outbounds}), encoding='ascii')
