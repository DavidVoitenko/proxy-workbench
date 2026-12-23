"""`proxy-workbench ipv6-prefix`: files for a personal proxy on your server's IPv6 prefix. Changes no server."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from proxy_workbench.network import ipv6_prefix
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers.portmap import load_private, save_private


SAVED = 'plan.json'


def _options(parser):
    add = parser.add_argument
    add('--prefix', required=True, help=tr(
        'префикс сервера, например 2001:db8:1:2::/64, или строка из ip -6 address',
        'prefix of the server, for example 2001:db8:1:2::/64, or a line of ip -6 address'))
    add('--interface', required=True, help=tr('сетевой интерфейс сервера, например eth0',
                                              'network interface of the server, for example eth0'))
    add('--address', help=tr('собственный IPv6-адрес сервера, если его нет в --prefix',
                             'the server\'s own IPv6 address when --prefix does not hold it'))
    add('--gateway', help=tr('адрес шлюза из ip -6 route show default', 'router address from ip -6 route show default'))
    routed = parser.add_mutually_exclusive_group()
    routed.add_argument('--routed', dest='on_link', action='store_false', default=None, help=tr(
        'провайдер направляет весь префикс на сервер', 'the provider routes the whole prefix to the server'))
    routed.add_argument('--on-link', dest='on_link', action='store_true', help=tr(
        'сервер сам отвечает за адреса префикса (ndppd)', 'the server answers for the addresses itself (ndppd)'))
    add('--listen', action='append', help=tr(
        'адрес, на котором принимать подключения, можно несколько раз; по умолчанию 127.0.0.1 для туннеля SSH',
        'address to accept connections on, repeatable; 127.0.0.1 for an SSH tunnel by default'))
    add('--port', type=int, default=1080, help=tr('порт; по умолчанию 1080', 'port; default 1080'))
    add('--mode', choices=ipv6_prefix.server.MODES, default='random', help=tr(
        'как выбирать адрес для нового соединения', 'how the address of a new connection is chosen'))
    add('--ttl', type=int, default=600, help=tr(
        'сколько секунд сессия держит один адрес; по умолчанию 600', 'seconds a session keeps one address; default 600'))
    add('--ipv4', choices=ipv6_prefix.server.IPV4, default='off', help=tr(
        'что делать с сайтами без IPv6; direct показывает им обычный адрес сервера',
        'sites without IPv6; direct shows them the usual address of the server'))
    add('--tls', action='store_true', help=tr('шифровать подключение к прокси', 'encrypt the connection to the proxy'))


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench ipv6-prefix', allow_abbrev=False, description=tr(
        'Личный прокси, который выходит с разных адресов IPv6-префикса вашего сервера. '
        'Команда готовит файлы и ничего не меняет на сервере.',
        'A personal proxy that uses many addresses of the IPv6 prefix of your server. '
        'The command prepares files and changes nothing on the server.'))
    actions = parser.add_subparsers(dest='action', required=True)
    show = actions.add_parser('plan', allow_abbrev=False, help=tr(
        'показать, что изменится на сервере', 'show what will change on the server'))
    _options(show)
    files = actions.add_parser('files', allow_abbrev=False, help=tr(
        'сохранить install.sh и rollback.sh', 'save install.sh and rollback.sh'))
    _options(files)
    files.add_argument('--output', type=Path, required=True, metavar='FOLDER', help=tr(
        'папка для файлов; в них пароль прокси', 'folder for the files; they hold the proxy password'))
    entry = actions.add_parser('entry', allow_abbrev=False, help=tr(
        'показать строку для «Моих прокси»; в ней пароль', 'show the line for "My proxies"; it holds the password'))
    entry.add_argument('--folder', type=Path, required=True, help=tr(
        'папка, созданная командой files', 'folder made by the files command'))
    entry.add_argument('--address', default='127.0.0.1', help=tr(
        'адрес прокси для этого компьютера; по умолчанию 127.0.0.1, то есть туннель SSH',
        'proxy address for this computer; 127.0.0.1, an SSH tunnel, by default'))
    entry.add_argument('--port', type=int, help=tr('другой локальный порт туннеля', 'another local port of the tunnel'))
    entry.add_argument('--session', metavar='NAME', help=tr(
        'держать один адрес для этого имени; буквы, цифры, _ и .', 'keep one address for this name; letters, digits, _ and .'))
    return parser


WARNINGS = {
    'open_firewall_port': ('Порт нужно открыть в брандмауэре сервера и провайдера.',
                           'Open the port in the firewall of the server and of the provider.'),
    'cleartext_password': ('Без --tls пароль прокси идёт по сети открытым текстом.',
                           'Without --tls the proxy password crosses the network as plain text.'),
    'own_link_prefix_only': ('Префикс должен быть только вашим: соседи по общей сети /64 потеряли бы свои адреса.',
                             'The prefix must be yours alone: neighbours in a shared /64 would lose their addresses.'),
    'server_ipv4_visible': ('Сайты без IPv6 увидят обычный IPv4-адрес сервера.',
                            'Sites without IPv6 will see the usual IPv4 address of the server.'),
}
ERRORS = {
    'invalid_prefix': ('Неверный IPv6-префикс.', 'The IPv6 prefix is not valid.'),
    'invalid_prefix_length': ('Длина префикса должна быть от /16 до /112.', 'The prefix length must be from /16 to /112.'),
    'prefix_not_public': ('Это не публичный IPv6-префикс.', 'This is not a public IPv6 prefix.'),
    'invalid_interface': ('Неверное имя сетевого интерфейса.', 'The interface name is not valid.'),
    'invalid_listen': ('Неверный адрес в --listen.', 'An address in --listen is not valid.'),
    'invalid_port': ('Укажите порт от 1 до 65535.', 'Choose a port from 1 to 65535.'),
    'no_free_block': ('В префиксе не осталось свободных адресов.', 'The prefix has no free block of addresses.'),
    'invalid_session': ('В имени сессии допустимы буквы, цифры, _ и точка.',
                        'A session name uses letters, digits, _ and a dot.'),
    'invalid_server': ('Неверный адрес прокси.', 'The proxy address is not valid.'),
    'save_failed': ('Не удалось сохранить файлы.', 'The files could not be saved.'),
    'storage_failed': ('Не удалось прочитать plan.json в этой папке.', 'plan.json in this folder could not be read.'),
    'server_file_missing': ('В этой сборке нет файла сервера.', 'This build has no server file.'),
}
_SAVED = ('prefix', 'interface', 'address', 'gateway', 'on_link', 'listen', 'port', 'mode', 'ttl', 'ipv4', 'tls')


def _make(values):
    values = dict(values)
    return ipv6_prefix.plan(values.pop('prefix'), values.pop('interface'), **values)


def _show(plan):
    print(json.dumps(plan.public(), ensure_ascii=False, indent=2))
    for code in plan.warnings:
        print(tr('Важно:', 'Note:'), tr(*WARNINGS[code]), file=sys.stderr)


def _run(args):
    if args.action == 'entry':
        saved = load_private(args.folder / SAVED)
        if type(saved) is not dict or saved.keys() != {*_SAVED, 'password'}:
            raise UnblockError('storage_failed')
        plan = _make(saved)
        print(ipv6_prefix.client_entry(plan, args.address, port=args.port, session=args.session,
                                       scheme='https' if plan.tls else 'socks5h'))
        return 0
    values = {name: getattr(args, name) for name in _SAVED}
    values['listen'] = values['listen'] or '127.0.0.1'
    plan = _make(values)
    if args.action == 'plan':
        _show(plan)
        return 0
    paths = ipv6_prefix.save(plan, args.output)
    # The entry for "My proxies" needs the same password later.
    save_private(args.output / SAVED, dict(values, password=plan.password))
    _show(plan)
    for path in (*paths, args.output / SAVED):
        print(path)
    print(tr("Прочитайте install.sh и запустите его на своём сервере:", 'Read install.sh and run it on your server:'))
    print(f"  ssh root@SERVER 'sh -s' < {paths[0]}")
    print(tr('Строка для «Моих прокси»:', 'The line for "My proxies":'),
          f'proxy-workbench ipv6-prefix entry --folder {args.output}')
    return 0


def main(argv=None):
    utf8_output()
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except UnblockError as error:
        text = ERRORS.get(error.code, ('Проверьте параметры.', 'Check the options.'))
        print(tr('Ошибка:', 'Error:'), tr(*text), file=sys.stderr)
        return 2
