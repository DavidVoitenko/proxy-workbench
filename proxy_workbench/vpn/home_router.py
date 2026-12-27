"""Offline import files for a router and a server of your own."""
from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
import ipaddress
import json
import os
import socket
import sys

from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.base.local_files import local_path, publish_private_file
from proxy_workbench.unblock.nodes import formats, links, profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing import share
from .wireguard import profile as wg


def _instructions():
    return {
        'openwrt': tr('LuCI → Сеть → Интерфейсы → Добавить → WireGuard → Загрузить конфигурацию.',
                      'LuCI → Network → Interfaces → Add → WireGuard → Load configuration.'),
        'keenetic': tr('Другие подключения → WireGuard → Загрузить из файла.',
                       'Other connections → WireGuard → Import from file.'),
        'mikrotik': '/interface/wireguard/wg-import config-file=home.conf',
        'asus-merlin': tr('VPN → VPN-клиент → WireGuard → Импорт.', 'VPN → VPN Client → WireGuard → Import.'),
        'gl-inet': tr('VPN → Клиент WireGuard → Добавить вручную → Загрузить файл.',
                      'VPN → WireGuard Client → Add manually → Upload file.'),
        'fritzbox': tr('Интернет → Доступ → VPN (WireGuard) → Добавить соединение → Импорт.',
                       'Internet → Permit Access → VPN (WireGuard) → Add connection → Import.'),
    }


def _guide(target, clash):
    steps = tr('Сначала сохраните резервную копию настроек роутера. Создайте новый профиль.',
               'Save a backup of the router settings first. Create a new profile.')
    use, undo = _instructions()[target], tr(
        'Вернуть как было. Снимите правило для устройства, выключите новый профиль и удалите его. '
        'Верните прежние DNS и маршруты из копии.',
        'Undo. Remove the device rule, disable and delete the new profile. Restore the previous DNS and routes from backup.')
    if clash:
        use = 'OpenClash → Config Manage → Upload → home.yaml'
        undo = tr('Вернуть как было. Остановите OpenClash, выберите прежний файл и прежний режим, удалите home.yaml.',
                  'Undo. Stop OpenClash, select the previous file and mode, then remove home.yaml.')
    elif target == 'mikrotik':
        steps += tr(' В Files создайте защищённую паролем копию before-home.backup и скачайте её. '
                    'Загрузите home.conf в Files и выполните в терминале RouterOS.',
                    ' In Files, create a password-protected before-home.backup and download it. '
                    'Upload home.conf to Files and run this in the RouterOS terminal.')
        use += '\n/file/remove [find where name="home.conf"]'
        undo = tr('Вернуть как было. Уберите добавленные правила и маршруты. Проверьте имя нового интерфейса. '
                  'Только если это wireguard1, отключите его первой командой. Для полного восстановления из своей копии '
                  'с перезагрузкой служит вторая команда.',
                  'Undo. Remove the added rules and routes. Check the new interface name. '
                  'Only if it is wireguard1, disable it with the first command. The second command restores '
                  'your entire backup and reboots the router.') + (
            '\n/interface/wireguard/disable [find where name="wireguard1"]\n/system/backup/load name=before-home.backup')
    elif target == 'openwrt':
        use += tr(' Назовите новый интерфейс pwhome. Проверьте маршруты и зону файрвола.',
                  ' Name the new interface pwhome. Check routes and the firewall zone.')
        undo += tr(' Для нового интерфейса pwhome сначала выполните команду',
                   ' For the new interface pwhome, run this command first') + '\nifdown pwhome'
    elif target == 'keenetic':
        use += tr(' В приоритетах подключений выберите, какие устройства используют профиль.',
                  ' Choose which devices use the profile in Connection priorities.')
    elif target == 'asus-merlin':
        use += tr(' В VPN Director задайте правило для одного устройства.',
                  ' Add a rule for one device in VPN Director.')
    elif target == 'gl-inet':
        use += tr(' В панели VPN выберите профиль и устройства.',
                  ' Select the profile and devices in VPN Dashboard.')
    elif target == 'fritzbox':
        use += tr(' Выберите соединение с сетью и готовую настройку удалённой стороны.',
                  ' Choose a network connection and an existing configuration for the remote side.')
    caution = tr('Проверьте правила, DNS и защиту при обрыве до включения. IPv6 может идти мимо VPN.',
                 'Check routing, DNS and leak protection before enabling. IPv6 may go past the VPN.')
    return '\n\n'.join((steps, use, caution, undo)) + '\n'


class _EndpointError(ValueError):
    pass


def _local_endpoint_error():
    return _EndpointError(tr(
        'Endpoint указывает на сам роутер или в никуда. Такой файл лишит роутер интернета.',
        'Endpoint points to the router itself or nowhere. This file would cut the router off from the internet.'))


def _has_local_endpoint(raw):
    # Check before wg.parse rejects unspecified addresses with a generic code.
    text = raw.decode('utf-8', 'ignore') if isinstance(raw, (bytes, bytearray)) else str(raw)
    in_peer = False
    for line in text.splitlines():
        clean = line.partition('#')[0].strip()
        if clean.startswith('['):
            in_peer = clean == '[Peer]'
        elif in_peer:
            key, sep, value = clean.partition('=')
            if sep and key.strip() == 'Endpoint':
                val = value.strip()
                host, sep, _ = val[1:].partition(']:') if val.startswith('[') else val.rpartition(':')
                if sep and local_endpoint(host):
                    return True
    return False


def _wireguard(raw):
    # Rebuild from fields so comments and unparsed text cannot become router commands.
    try:
        conf = wg.parse(raw)
    except wg.WireGuardProfileError as exc:
        if (exc.code == 'endpoint_invalid' and all(r['code'] == 'endpoint_invalid' for r in exc.reasons)
                and _has_local_endpoint(raw)):
            raise _local_endpoint_error() from None
        raise
    if local_endpoint(conf.endpoint_host):
        raise _local_endpoint_error()
    if set(wg.audit(raw)['warnings']) - {'ipv6_not_routed', 'ipv6_route_without_address', 'dns_not_set'}:
        raise ValueError
    if (conf.search_domains or '0.0.0.0/0' not in conf.allowed_ips
            or not set(conf.allowed_ips) <= {'0.0.0.0/0', '::/0'}
            or sum(':' not in item for item in conf.addresses) != 1
            or any(':' in item for item in conf.addresses) and '::/0' not in conf.allowed_ips):
        raise ValueError
    host = conf.endpoint_host
    if ':' in host:
        host = f'[{ipaddress.IPv6Address(host)}]'
    lines = ['[Interface]', f'PrivateKey = {conf.private_key}', 'Address = ' + ', '.join(conf.addresses)]
    for key, value in (('DNS', ', '.join(conf.dns_servers)), ('MTU', conf.mtu), ('ListenPort', conf.listen_port)):
        if value:
            lines.append(f'{key} = {value}')
    lines += ['', '[Peer]', f'PublicKey = {conf.public_key}']
    if conf.preshared_key:
        lines.append(f'PresharedKey = {conf.preshared_key}')
    lines += ['AllowedIPs = ' + ', '.join(conf.allowed_ips), f'Endpoint = {host}:{conf.endpoint_port}']
    if conf.persistent_keepalive is not None:
        lines.append(f'PersistentKeepalive = {conf.persistent_keepalive}')
    body = ('\n'.join(lines) + '\n').encode('ascii')
    if wg.parse(body) != conf:
        raise ValueError
    return body


def local_endpoint(address):
    address = address.rstrip('.')
    # Some routers interpret short, octal and hex IPv4 spellings as addresses, without DNS.
    with suppress(OSError, ValueError):
        address = socket.inet_ntoa(socket.inet_aton(address))
    return profile.is_local(address)


def _cleanup_folder(folder, parent, created):
    for path, info in reversed(created):
        with suppress(OSError):
            if os.path.samestat(info, path.lstat()):
                os.unlink(path)
    with suppress(OSError):
        if os.path.samestat(parent, folder.lstat()):
            folder.rmdir()


def _openclash(raw):
    text = raw.decode('utf-8').strip()
    if not text.isprintable():
        raise ValueError
    link = text.partition('#')[0]
    if any(ch.isspace() for ch in link):
        raise ValueError
    node = links.parse_link(link)
    down = (node.options.get('xhttp-opts') or {}).get('download-settings') or {}
    if (node.kind != 'vless' or node.source != 'personal' or node.security not in ('tls', 'reality')
            or node.options.get('skip-cert-verify') or not profile.proven(node) or local_endpoint(node.server)
            or down.get('tls') is False or down.get('skip-cert-verify')
            or down.get('server') and local_endpoint(down['server'])):
        raise ValueError
    parsed = formats.parse(link, 'personal')
    if parsed.kind != 'links' or parsed.skipped or parsed.nodes != (node,):
        raise ValueError
    body = share.export([replace(node, name='Home')], 'router-openclash',
                        options=profile.Options(mode='all', direct_private=False)).file.content
    config = json.loads(body)
    if [row.get('type') for row in config['proxies']] != ['vless'] or config['allow-lan']:
        raise ValueError
    encoded = profile.encode(profile.sealed(config))
    checked = json.loads(encoded)
    groups = checked.get('proxy-groups') or ()
    open_group = next((row for row in groups if row.get('name') == profile.OPEN), None)
    if ([row.get('type') for row in checked['proxies']] != ['vless'] or checked['allow-lan']
            or open_group is None or 'REJECT' not in (open_group.get('proxies') or ())
            or any('DIRECT' in (row.get('proxies') or ()) for row in groups)):
        raise ValueError
    return encoded


def export(target, source, folder):
    if target not in _instructions() or os.name != 'posix':
        raise ValueError
    raw, warnings = wg.read_local_conf(local_path(source))
    if warnings:
        raise ValueError
    clash = raw.strip().startswith(b'vless://')
    if clash and target != 'openwrt':
        raise ValueError
    body = _openclash(raw) if clash else _wireguard(raw)
    folder = local_path(folder)
    created = []
    folder.mkdir(mode=0o700)
    parent = folder.lstat()
    try:
        for name, content in (('steps.txt', _guide(target, clash).encode()),
                              ('home.yaml' if clash else 'home.conf', body)):
            path = folder / name
            publish_private_file(path, content, expected_parent=parent)
            created.append((path, path.lstat()))
    except BaseException:
        _cleanup_folder(folder, parent, created)
        raise


def main(argv=None):
    utf8_output()
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 4 or args[0] != '--own-server' or args[1] not in _instructions():
        print('python -m proxy_workbench.vpn.home_router --own-server {' + ','.join(_instructions()) +
              '} INPUT NEW_FOLDER', file=sys.stderr)
        return 0 if args == ['--help'] else 2
    try:
        export(*args[1:])
    except _EndpointError as exc:
        print(exc, file=sys.stderr)
        return 1
    except (OSError, ValueError, UnblockError, RecursionError, NotImplementedError):
        print(tr('Файл не создан. Проверьте личный профиль, права 0600, тип роутера и новое имя папки.',
                 'No profile written. Check your personal profile, mode 0600, router type and new folder name.'), file=sys.stderr)
        return 1
    print(tr('Профиль готов. Перед импортом прочитайте steps.txt. Роутер не изменён.',
             'Profile ready. Read steps.txt before importing. Router unchanged.'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
