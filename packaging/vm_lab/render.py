"""Private, in-memory fixture documents for the disposable NIC-less Linux guest only.

No sockets, subprocesses or file access. The guest harness is responsible for
isolation and for running only non-forwarding responders on the local ports.
"""
import json
import re


def _encode(document):
    return (json.dumps(document, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def wrong_password(password):
    """Keep the frame length and username unchanged for the negative control."""
    return ('1' if password[0] == '0' else '0') + password[1:]


def render_lab(secret: str, password: str) -> dict[str, bytes]:
    """Return private guest files. Only the two synthetic credentials are variable."""
    if any(type(value) is not str or not re.fullmatch('[0-9a-f]{32}', value) for value in (secret, password)):
        raise ValueError('invalid_lab_credentials')

    # The guest places one provider at a time beside /run/pwb/config.json
    # as approved.json. No subscription endpoint, health probe or direct exit.
    def provider(name, port):
        return _encode({'proxies': [{
            'name': name, 'type': 'http', 'server': '127.0.0.1', 'port': port,
            'username': 'fixture', 'password': password, 'tls': False,
        }]})

    def socks(name, credential):
        return _encode({'proxies': [{
            'name': name, 'type': 'socks5', 'server': '127.0.0.1', 'port': 19883,
            'username': 'fixture', 'password': credential, 'udp': False,
        }]})

    destination = '192.0.2.1/32'
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        # Let the guest kernel allocate the port on bind. Never probe the host.
        'external-controller': '127.0.0.1:0', 'secret': secret,
        # The guest checks per-flow rule decisions in its private RAM log.
        'log-level': 'info', 'geo-auto-update': False, 'profile': {'store-selected': False},
        # Route just one documentation IPv6 address to test an explicit denial.
        'ipv6': True, 'dns': {'enable': False}, 'sniffer': {'enable': False},
        'tun': {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': [destination, '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        },
        'proxy-providers': {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        },
        'proxy-groups': [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}],
        'rules': [
            'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
            f'IP-CIDR,{destination},Personal,no-resolve', 'MATCH,REJECT',
        ],
    }
    return {
        'config.json': _encode(config),
        'provider-a.json': provider('lab-a', 19881),
        'provider-b.json': provider('lab-b', 19882),
        'provider-socks-bad.json': socks('lab-socks-bad', wrong_password(password)),
        'provider-socks-good.json': socks('lab-socks-good', password),
    }
