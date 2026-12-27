"""Opt-in desktop VPN DNS. Only catalog IDs and transport names go on disk."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import sys

from proxy_workbench.base import paths
from proxy_workbench.unblock.nodes.model import UnblockError


FILE = 'vpn-dns.txt'
# Use services with numeric endpoints. No lookup is needed to verify the resolver itself.
SERVICES = ('cloudflare', 'google', 'quad9')
SCHEMES = {'doh': 'https', 'doh3': 'h3', 'doq': 'quic', 'dot': 'tls'}
LEAK_ZONE = 'bash.ws'
PORTS = (53, 853, 5353, 5355, 137)
# Dedicated browser endpoints only. Never block a shared CDN by its address.
BROWSER_NAMES = ('dns.google', 'cloudflare-dns.com', 'one.one.one.one', 'dns.quad9.net', 'dns10.quad9.net',
                 'dns.nextdns.io', 'dns.adguard-dns.com', 'doh.opendns.com', 'doh.cleanbrowsing.org',
                 'doh.dns.sb', 'dns.mullvad.net', 'dns.controld.com')
BROWSER_IPS = ('1.1.1.1', '1.0.0.1', '8.8.8.8', '8.8.4.4', '9.9.9.9', '149.112.112.112',
               '2606:4700:4700::1111', '2606:4700:4700::1001', '2001:4860:4860::8888', '2001:4860:4860::8844',
               '2620:fe::fe', '2620:fe::9')
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')


def suffixes(values):
    """Network-supplied suffixes become literal names in both cores' rules."""
    names = {}
    for value in values:
        if type(value) is str and 0 < len(value) <= 253 and value.isascii():
            name = value.lower().removesuffix('.')
            if not name.rpartition('.')[2].isdigit() and all(_LABEL.fullmatch(s) for s in name.split('.')):
                names[name] = None
                if len(names) == 32:
                    break
    return tuple(names)


def search_domains():
    """Read the current search list before capture and again on a network change."""
    from . import system
    try:
        if sys.platform == 'win32':
            script = '''
            (Get-DnsClientGlobalSetting).SuffixSearchList | Select-Object -First 32
            [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().DomainName
            Get-DnsClient | Select-Object -First 32 -ExpandProperty ConnectionSpecificSuffix
            '''
            result = system.powershell(lambda args, **_: system.run(args, timeout=4), script, {})
            return suffixes(result.out[:16384].splitlines()) if result.code == 0 else ()
        if sys.platform == 'darwin':
            result = system.run(['/usr/sbin/scutil', '--dns'], timeout=3)
            if result.code == 0:
                return suffixes(re.findall(r'(?m)^\s*search domain\[\d+\]\s*:\s*(\S+)', result.out[:65536]))
        with os.fdopen(os.open('/etc/resolv.conf', os.O_RDONLY | os.O_NONBLOCK), 'rb') as stream:
            if not paths.regular_file(os.fstat(stream.fileno())):
                return ()
            lines = stream.read(65536).decode('ascii', 'replace').splitlines()
        rows = [line.partition('#')[0].partition(';')[0].split() for line in lines]
        return suffixes(word for row in rows if row and row[0] in ('search', 'domain') for word in row[1:])
    except (OSError, UnblockError):
        return ()


def addresses(service, protocol, ipv6=False):
    from . import system
    if service not in SERVICES or type(protocol) is not str or protocol not in SCHEMES:
        raise UnblockError('invalid_dns_options')
    entry = system.load().resolvers.get(service)
    if entry is None or not getattr(entry, 'doh' if protocol == 'doh3' else protocol):
        raise UnblockError('protocol_not_offered')
    urls = tuple(f'{SCHEMES[protocol]}://{ip}' if ':' not in ip else f'{SCHEMES[protocol]}://[{ip}]'
                 for ip in entry.addresses if ipv6 or ':' not in ip)
    if not 1 <= len(urls) <= 8:
        raise UnblockError('invalid_dns_catalog')
    return urls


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
        if raw != f'{service} {protocol}\n'.encode('ascii'):
            raise ValueError
        addresses(service, protocol)
        return service, protocol
    except (ValueError, OSError):
        raise UnblockError('invalid_dns_options') from None


def save(data, service=None, protocol='doh'):
    from proxy_workbench.base.vault import atomic_write_private
    value = 'off'
    if service is not None:
        addresses(service, protocol)
        value = f'{service} {protocol}'
    atomic_write_private(Path(data) / FILE, (value + '\n').encode('ascii'))
    return value


def _notice(ru):
    if ru:
        print('Служба видит имена. Чтобы найти сервер VPN, программа может спросить её напрямую с шифрованием.')
        print('Системный прокси защищает только запросы через него. Поиск устройств и отдельный DNS браузера могут перестать работать.')
    else:
        print('The service sees names. To find the VPN server, the app may ask it directly over an encrypted connection.')
        print('The system proxy covers only requests sent through it. Device discovery and separate browser DNS may stop working.')


def main(argv=None):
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
                item = system.load().resolvers.get(key)
                if not item:
                    continue
                text = (('блокирует опасные сайты', 'blocks harmful sites') if item.filtering == 'malware'
                        else ('без фильтра', 'no filter'))
                protocols = [name for name in SCHEMES if getattr(item, 'doh' if name == 'doh3' else name)]
                print(key, item.name, text[0 if args.ru else 1], *protocols)
            print('Начните с doh. Для doh3 и doq нужен сервер с поддержкой UDP.' if args.ru else
                  'Start with doh. Your VPN server must support UDP for doh3 and doq.')
            _notice(args.ru)
            return 0
        data = args.data or paths.default_data()
        if args.command == 'status':
            print(' '.join(read(data) or ('off',)))
            return 0
        if args.command == 'on':
            _notice(args.ru)
            value = save(data, args.service, args.protocol)
        else:
            value = save(data)
        print(value, 'Изменение вступит в силу при следующем подключении.' if args.ru else
              'The change takes effect on the next connection.')
        if args.command == 'on':
            print('Для проверки нажмите «Скорость и чистота» в разделе «Интернет». Для отмены используйте off.' if args.ru else
                  'To check, press Speed and cleanliness under Internet. Use off to undo.')
        return 0
    except (OSError, UnblockError) as error:
        code = error.code if isinstance(error, UnblockError) else 'storage_error'
        if code == 'protocol_not_offered':
            print('У этой службы нет такого способа. Посмотрите список командой list.' if args.ru else
                  'This service does not offer that method. Use list to see the choices.')
        elif code == 'invalid_dns_options':
            print('Не удалось прочитать выбор DNS. Выберите службу заново или выполните off.' if args.ru else
                  'Cannot read the DNS choice. Choose a service again or use off.')
        else:
            print(code)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
