"""Opt-in desktop VPN DNS. Only catalog IDs and transport names go on disk."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from proxy_workbench.base import paths
from proxy_workbench.unblock.nodes.model import UnblockError


FILE = 'vpn-dns.txt'
# Use services with numeric endpoints. No lookup is needed to verify the resolver itself.
SERVICES = ('cloudflare', 'google', 'quad9')
SCHEMES = {'doh': 'https', 'doh3': 'h3', 'doq': 'quic', 'dot': 'tls'}
PORTS = (53, 853, 5353, 5355, 137)
# Dedicated browser endpoints only. Never block a shared CDN by its address.
BROWSER_NAMES = ('dns.google', 'cloudflare-dns.com', 'one.one.one.one', 'dns.quad9.net', 'dns10.quad9.net',
                 'dns.nextdns.io', 'dns.adguard-dns.com', 'doh.opendns.com', 'doh.cleanbrowsing.org',
                 'doh.dns.sb', 'dns.mullvad.net', 'dns.controld.com')
BROWSER_IPS = ('1.1.1.1', '1.0.0.1', '8.8.8.8', '8.8.4.4', '9.9.9.9', '149.112.112.112',
               '2606:4700:4700::1111', '2606:4700:4700::1001', '2001:4860:4860::8888', '2001:4860:4860::8844',
               '2620:fe::fe', '2620:fe::9')


def addresses(service, protocol, ipv6=False):
    from . import system
    if service not in SERVICES or protocol not in SCHEMES:
        raise UnblockError('invalid_dns_options')
    entry = system.load().resolvers.get(service)
    if entry is None or not getattr(entry, 'doh' if protocol == 'doh3' else protocol):
        raise UnblockError('protocol_not_offered')
    return tuple(f'{SCHEMES[protocol]}://{ip}' if ':' not in ip else f'{SCHEMES[protocol]}://[{ip}]'
                 for ip in entry.addresses if ipv6 or ':' not in ip)


def read(data):
    """Missing means off. Never revert to open DNS on an unreadable or damaged preference."""
    if data is None:
        return None
    path = Path(data) / FILE
    try:
        try:
            before = path.lstat()
        except FileNotFoundError:
            return None
        if not paths.regular_file(before) or before.st_size > 64:
            raise ValueError
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            raw = stream.read(65)
            if not paths.unchanged_read(before, opened, os.fstat(stream.fileno()), path.lstat()) or len(raw) > 64:
                raise ValueError
        if raw == b'off\n':
            return None
        service, protocol = raw.decode('ascii').split()
        addresses(service, protocol)
        return service, protocol
    except (ValueError, OSError):
        raise UnblockError('invalid_dns_options') from None


def main(argv=None):
    from proxy_workbench.base.vault import atomic_write_private
    from . import system
    parser = argparse.ArgumentParser(description='Choose encrypted DNS for the next desktop VPN connection.')
    parser.add_argument('--data', type=Path)
    parser.add_argument('--ru', action='store_true')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('list', 'status', 'off'):
        commands.add_parser(name)
    enable = commands.add_parser('on')
    enable.add_argument('service', choices=SERVICES)
    enable.add_argument('--protocol', choices=SCHEMES, default='doh')
    args = parser.parse_args(argv)
    try:
        if args.command == 'list':
            for key in SERVICES:
                item = system.load().resolvers[key]
                text = (('блокирует опасные сайты', 'blocks harmful sites') if item.filtering == 'malware'
                        else ('без фильтра', 'no filter'))
                print(key, item.name, text[not args.ru], 'doh doh3 dot' + (' doq' if item.doq else ''))
            return 0
        data = args.data or paths.default_data()
        if args.command == 'status':
            print(' '.join(read(data) or ('off',)))
            return 0
        value = 'off'
        if args.command == 'on':
            addresses(args.service, args.protocol)
            value = f'{args.service} {args.protocol}'
        atomic_write_private(Path(data) / FILE, (value + '\n').encode('ascii'))
        print(value, 'Изменение вступит в силу при следующем подключении.' if args.ru else
              'The change takes effect on the next connection.')
        return 0
    except (OSError, UnblockError) as error:
        print(error.code if isinstance(error, UnblockError) else 'storage_error')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
