"""`proxy-workbench unblock`: the open-internet service from a terminal.

    pbpaste | proxy-workbench unblock add
    proxy-workbench unblock up --system-proxy

Keys, subscription addresses and bridges come from standard input or a file, never
from an argument: the list of processes is readable for every program. When the
desktop application or another terminal already owns the data folder, a command goes
to that owner, so `status` and `down` work from anywhere.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import signal
import sys
import time

from ..i18n import tr, utf8_output
from .model import UnblockError
from .service import Service


_POLL = .3

# What happened and what to do next. A code without a text is shown as it is.
_TEXT = {
    'no_nodes': ('Нет ключей. Добавьте ключ: proxy-workbench unblock add', 'No keys yet. Add one: proxy-workbench unblock add'),
    'core_missing': ('Нужен компонент Mihomo. Повторите с --install, чтобы скачать его.',
                     'The Mihomo component is required. Repeat with --install to download it.'),
    'invalid_link': ('Это не похоже на ключ. Скопируйте его целиком.', 'This does not look like a key. Copy all of it.'),
    'not_a_link': ('это не похоже на ключ', 'this does not look like a key'),
    'no_working_node': ('Ни один ключ не ответил. Узнайте причину: proxy-workbench unblock diagnose САЙТ',
                        'No key answered. Find out why: proxy-workbench unblock diagnose SITE'),
    'node_unavailable': ('Выбранный ключ не отвечает.', 'The chosen key does not answer.'),
    'offline': ('Нет интернета.', 'There is no internet.'),
    'public_nodes_need_consent': ('Остались только публичные серверы. Прочитайте о риске: proxy-workbench unblock public',
                                  'Only public servers are left. Read about the risk: proxy-workbench unblock public'),
    'domains_required': ('Для режима blocked назовите сайты: --site example.org',
                         'Name the sites for the blocked mode: --site example.org'),
    'subscription_failed': ('Подписка не загрузилась. Прежние ключи сохранены.',
                            'The subscription did not load. The previous keys are kept.'),
    'https_required': ('Адрес подписки должен начинаться с https://', 'The subscription address must start with https://'),
    'unknown_node': ('Нет такого ключа. Посмотрите id: proxy-workbench unblock list',
                     'There is no such key. See the ids: proxy-workbench unblock list'),
    'already_running': ('Это уже работает.', 'This is already running.'),
    'busy': ('Папку данных занял другой процесс. Дождитесь его или закройте приложение.',
             'Another process uses the data folder. Wait for it or close the application.'),
    'system_proxy_failed': ('Настройки прокси компьютера не изменились. Укажите адрес в программах сами.',
                            'The proxy settings of the computer did not change. Set the address in your programs.'),
    'system_proxy_changed': ('Кто-то изменил настройки прокси компьютера. Они оставлены как есть.',
                             'Somebody changed the proxy settings of the computer. They are left as they are.'),
    'tor_missing': ('Tor не найден. Установите Tor Browser с torproject.org.',
                    'Tor was not found. Install Tor Browser from torproject.org.'),
    'tor_failed': ('Tor не запустился.', 'Tor did not start.'),
    'terms_required': ('Прочитайте условия Cloudflare и повторите с --accept-terms:\n'
                       'https://www.cloudflare.com/application/terms/',
                       'Read the terms of Cloudflare and repeat with --accept-terms:\n'
                       'https://www.cloudflare.com/application/terms/'),
    'consent_required': ('Сначала согласитесь: --agree', 'Agree first: --agree'),
    'confirm_required': ('Без подтверждения ничего не изменено.', 'Nothing was changed without a confirmation.'),
    'port_map_failed': ('Роутер не открыл порт.', 'The router did not open a port.'),
    'carrier_nat': ('Провайдер не даёт подключиться к этому компьютеру снаружи.',
                    'The provider does not let others connect to this computer.'),
    'cover_unsuitable': ('Этот сайт не подходит для маскировки. Выберите другой крупный сайт.',
                         'This cover site is not suitable. Choose another large site.'),
    'server_unavailable': ('Сервер не отвечает.', 'The server does not answer.'),
    'invalid_domain': ('Введите адрес сайта, например example.org', 'Enter a site address, for example example.org'),
    'invalid_server': ('Введите адрес сайта, например example.org', 'Enter a site address, for example example.org'),
    'cancelled': ('Отменено.', 'Cancelled.'),
    'unavailable': ('Не получилось. Повторите.', 'It did not work. Try again.'),
}
_PHASES = {
    'stopped': ('Отключено', 'Disconnected'), 'starting': ('Подключаемся…', 'Connecting…'),
    'checking': ('Проверяем ключи…', 'Checking the keys…'), 'connected': ('Подключено', 'Connected'),
    'reconnecting': ('Связь прервалась, подбираем другой ключ…', 'Connection lost, looking for another key…'),
    'blocked': ('Ни один ключ не отвечает. Интернет приостановлен, как вы просили.',
                'No key answers. The internet is paused, as you asked.'),
}
_FINDINGS = {
    'ok': ('Сайт открывается.', 'The site opens.'),
    'dns_poisoned': ('Сеть подменяет адрес сайта.', 'The network gives a false address for the site.'),
    'ip_blocked': ('Сеть блокирует адрес сайта.', 'The network blocks the address of the site.'),
    'sni_blocked': ('Сеть узнаёт сайт по имени и рвёт соединение.', 'The network cuts the connection by the name of the site.'),
    'throttled': ('Сайт начинает загружаться, и сеть его обрывает.', 'The site starts to load and the network cuts it off.'),
    'tls_intercepted': ('Кто-то вскрывает защищённые соединения. Не вводите здесь пароли.',
                        'Somebody opens protected connections. Do not enter passwords here.'),
    'block_page': ('Вместо сайта показывают страницу о блокировке.', 'A page about the block is shown instead of the site.'),
    'quic_blocked': ('Сеть блокирует QUIC.', 'The network blocks QUIC.'),
    'whitelist_only': ('Открываются только разрешённые сайты.', 'Only approved sites open here.'),
    'site_refused': ('Сеть в порядке, отказывает сам сайт.', 'The network is fine, the site itself refuses.'),
    'site_rate_limited': ('Сайт получил слишком много запросов с этого адреса.', 'The site got too many requests from this address.'),
    'offline': ('Нет интернета.', 'There is no internet.'),
    'unknown': ('Точная причина не ясна.', 'The exact reason is not clear.'),
}
_ADVICE = {
    'encrypted_dns': ('зашифрованный DNS: proxy-workbench unblock dns on', 'encrypted DNS: proxy-workbench unblock dns on'),
    'desync': ('обход без сервера: proxy-workbench unblock desync find САЙТ', 'without a server: proxy-workbench unblock desync find SITE'),
    'use_node': ('подключиться через сервер: proxy-workbench unblock up', 'connect through a server: proxy-workbench unblock up'),
    'use_tcp_node': ('ключ, который работает по TCP', 'a key that works over TCP'),
    'use_reality': ('ключ с Reality', 'a key with Reality'), 'cdn_front': ('ключ за CDN', 'a key behind a CDN'),
    'chain': ('два сервера подряд: up --chain ID,ID', 'two servers in a row: up --chain ID,ID'),
    'dns_tunnel': ('туннель через DNS', 'a tunnel through DNS'), 'turn_relay': ('сервер TURN', 'a TURN server'),
    'change_exit_ip': ('другой адрес выхода', 'another exit address'),
    'wait_retry_after': ('подождать и повторить', 'wait and try again'),
}


# The wizard of `relay`: findings, things to do and buttons.
_STEPS = {
    'network_not_checked': ('Проверьте, действует ли в этой сети белый список.', 'Check whether this network opens only approved sites.'),
    'entry_not_needed': ('Здесь решает имя сайта: хватит ключа с разрешённым именем.', 'Here the site name decides: a key with an approved name is enough.'),
    'whitelist_off_now': ('Ограничений сейчас нет, проверка ничего не доказывает.', 'There are no limits now, so the check proves nothing.'),
    'server_silent': ('Сервер молчит. Возможно, он выключен.', 'The server is silent. It may be off.'),
    'chain_works': ('Путь через оба сервера работает.', 'The way through both servers works.'),
    'whitelist_off': ('Сейчас ограничений нет, хватит обычного ключа.', 'There are no limits now, an ordinary key is enough.'),
    'vpn_is_on': ('Включён VPN, поэтому измеряется он, а не сеть.', 'A VPN is on, so it is measured and not the network.'),
    'network_unclear': ('По ответам ничего нельзя сказать. Повторите.', 'The answers prove nothing. Repeat.'),
    'offline': ('Нет интернета.', 'There is no internet.'),
    'exit_needed': ('Нужен ваш сервер за границей.', 'A server of yours abroad is needed.'),
    'owner_identified': ('Хостинг в стране знает, кто арендует сервер. Решите, подходит ли это вам.',
                         'A provider inside the country knows who rents the server. Decide whether this suits you.'),
    'choose_hosting': ('Арендуйте сервер внутри страны. Список — только подсказка.', 'Rent a server inside the country. The list is only a hint.'),
    'address_not_checked': ('Проверьте адрес из сети с белым списком.', 'Check the address from the network with the approved list.'),
    'address_passed': ('Адрес проходит.', 'The address passes.'),
    'address_answers': ('Адрес отвечает, соединение проходит.', 'The address answers, a connection passes.'),
    'address_silent': ('Адрес не проходит.', 'The address does not pass.'),
    'greeting_lost': ('Адрес открыт, но защищённое соединение обрывается.', 'The address opens, but a protected connection is cut.'),
    'compare_fingerprint': ('Сверьте отпечаток с консолью сервера.', 'Compare the fingerprint with the console of the server.'),
    'review_needed': ('Посмотрите, что изменится на сервере.', 'See what will change on the server.'),
    'review_changes': ('Вот что изменится на сервере.', 'This will change on the server.'),
    'chain_not_checked': ('Проверьте путь через оба сервера.', 'Check the way through both servers.'),
    'check_from_limited_network': ('Проверьте ещё раз из сети с белым списком.', 'Check once more from the network with the approved list.'),
    'entry_passes': ('Вход виден из сети с белым списком.', 'The entry is seen from the limited network.'),
    'ready': ('Готово.', 'Ready.'),
    'entry_blocked': ('Адрес входа перестал проходить.', 'The address of the entry no longer passes.'),
    'entry_down': ('Вход не отвечает.', 'The entry does not answer.'),
    'exit_down': ('Сервер за границей не отвечает.', 'The server abroad does not answer.'),
    'name_rejected': ('Имя сайта больше не проходит.', 'The site name no longer passes.'),
    'waiting_for_phone': ('Ждём ответ телефона.', 'Waiting for the answer of the phone.'),
    'connect_hotspot': ('подключите компьютер к раздаче с телефона', 'connect the computer to the hotspot of the phone'),
    'turn_off_vpn': ('выключите VPN', 'turn off the VPN'),
    'use_ordinary_network': ('перейдите в обычную сеть', 'use an ordinary network'),
    'rent_by_the_hour': ('берите почасовую оплату', 'rent by the hour'),
    'paste_ssh_key': ('добавьте показанный ключ SSH при создании сервера', 'add the shown SSH key when you create the server'),
    'copy_address': ('скопируйте адрес сервера', 'copy the address of the server'),
    'get_new_before_delete': ('сначала получите новый адрес, потом удаляйте старый', 'get a new address before you delete the old one'),
    'send_task_privately': ('отправьте задание личным сообщением', 'send the task in a private message'),
    'open_port_in_panel': ('откройте порт 443 в панели хостинга', 'open port 443 in the panel of the provider'),
    'check_server_in_panel': ('проверьте сервер в панели хостинга', 'check the server in the panel of the provider'),
    'replace_exit': ('замените сервер за границей', 'replace the server abroad'),
    'check_by_computer': ('Проверить с этого компьютера', 'Check from this computer'),
    'check_by_phone': ('Проверить телефоном', 'Check with a phone'), 'check_by_friend': ('Попросить друга', 'Ask a friend'),
    'prepare_anyway': ('Подготовить заранее', 'Prepare in advance'), 'add_exit': ('Указать сервер за границей', 'Name the server abroad'),
    'i_understand': ('Понимаю', 'I understand'), 'address_is_ready': ('Адрес получен', 'The address is ready'),
    'another_address': ('Другой адрес', 'Another address'), 'another_hosting': ('Другой хостинг', 'Another provider'),
    'begin_installation': ('Начать установку', 'Begin the installation'), 'look_at_server': ('Прочитать отпечаток', 'Read the fingerprint'),
    'it_is_the_same': ('Отпечаток совпадает', 'The fingerprint is the same'), 'show_changes': ('Показать изменения', 'Show the changes'),
    'install': ('Установить', 'Install'), 'change_name': ('Сменить имя сайта', 'Change the site name'),
    'connect': ('Подключиться', 'Connect'), 'enter_answer': ('Ввести ответ', 'Enter the answer'), 'back': ('Назад', 'Back'),
}


class _Failed(Exception):
    def __init__(self, code, reason=None):
        super().__init__(code)
        self.code, self.reason = code, reason


def _say(table, code):
    text = table.get(code)
    return tr(*text) if text else code


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **options):
        super().__init__(*args, allow_abbrev=False, **options)

    def error(self, message):
        # argparse repeats the wrong argument, and that can be a key pasted into the wrong place.
        shown = message if message.startswith('the following arguments are required') else tr(
            'Проверьте команду. Ключи передаются через стандартный ввод или файл, не аргументом.',
            'Check the command. Keys are passed through standard input or a file, not as an argument.')
        self.exit(2, f'{self.format_usage()}{shown}\n')


def _parser():
    parser = _Parser(prog='proxy-workbench unblock', description=tr(
        'Доступ к открытому интернету: свои ключи, обход без сервера, свой сервер.',
        'Access to the open internet: your own keys, ways without a server, a server of your own.'))
    parser.add_argument('--data', type=Path, help=tr('папка данных', 'data folder'))
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument('--data', type=Path, default=argparse.SUPPRESS, help=tr('папка данных', 'data folder'))
    shared.add_argument('--json', action='store_true', help=tr('ответ для программ', 'an answer for programs'))
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser, metavar='COMMAND')

    def command(name, ru, en, parent=commands):
        return parent.add_parser(name, parents=[shared], help=tr(ru, en), description=tr(ru, en))

    def group(name, ru, en):
        found = commands.add_parser(name, help=tr(ru, en), description=tr(ru, en))
        return found.add_subparsers(dest='what', required=True, parser_class=_Parser, metavar='ACTION')

    source = tr('читать из файла вместо стандартного ввода', 'read a file instead of standard input')
    yes = tr('не спрашивать подтверждение', 'do not ask for a confirmation')

    item = command('add', 'сохранить ключи из стандартного ввода или файла', 'save keys from standard input or a file')
    item.add_argument('--file', help=source)
    item = command('subscribe', 'сохранить адрес подписки и загрузить её', 'save a subscription address and load it')
    item.add_argument('--file', help=source)
    command('list', 'показать ключи и подписки', 'show the keys and subscriptions')
    item = command('test', 'проверить ключи', 'check the keys')
    item.add_argument('id', nargs='*', help=tr('id из list. Без них проверяются все', 'ids from list. Without them, all'))
    item = command('remove', 'удалить ключи или подписку', 'delete keys or a subscription')
    item.add_argument('id', nargs='+')

    item = command('up', 'подключиться и держать соединение до Ctrl+C', 'connect and keep the connection until Ctrl+C')
    add = item.add_argument
    add('--mode', choices=('all', 'blocked', 'except'), help=tr('что вести через сервер', 'what goes through the server'))
    add('--strategy', choices=('auto', 'fallback', 'balance', 'manual'), help=tr('как выбирать ключ', 'how to choose a key'))
    add('--node', metavar='ID', help=tr('использовать этот ключ', 'use this key'))
    add('--site', action='append', metavar='HOST', help=tr('сайт для режима blocked', 'a site for the blocked mode'))
    add('--direct', action='append', metavar='HOST', help=tr('сайт напрямую для режима except', 'a direct site for the except mode'))
    add('--chain', metavar='ID,ID', help=tr('два или больше серверов подряд', 'two or more servers in a row'))
    add('--system-proxy', action=argparse.BooleanOptionalAction, help=tr('включить для всего компьютера', 'use for the whole computer'))
    add('--kill-switch', action=argparse.BooleanOptionalAction,
        help=tr('не выходить в сеть, если сервер пропал', 'stay offline when the server is gone'))
    add('--allow-public', action=argparse.BooleanOptionalAction, help=tr('разрешить публичные серверы', 'allow public servers'))
    add('--desync', action=argparse.BooleanOptionalAction,
        help=tr('открывать без сервера, где этого хватает', 'open sites without a server where that is enough'))
    add('--install', action='store_true', help=tr('скачать компонент Mihomo, если его нет', 'download the Mihomo component if it is missing'))
    add('--archive', metavar='FILE', help=tr('взять компонент из скачанного архива', 'take the component from a downloaded archive'))
    command('down', 'отключиться, в том числе из другого терминала', 'disconnect, also from another terminal')
    command('status', 'показать состояние', 'show the state')

    item = command('diagnose', 'узнать, почему не открывается сайт', 'find out why a site does not open')
    item.add_argument('host', nargs='?', help=tr('адрес сайта', 'site address'))
    item.add_argument('--whitelist', action='store_true',
                      help=tr('проверить, открываются ли только разрешённые сайты', 'check whether only approved sites open'))

    sub = group('desync', 'открыть сайт без сервера', 'open a site without a server')
    command('find', 'подобрать способ для сайта', 'find a way for a site', sub).add_argument('host')
    item = command('run', 'держать локальный прокси до Ctrl+C', 'keep the local proxy until Ctrl+C', sub)
    item.add_argument('--strategy', help=tr('способ из desync find', 'a way from desync find'))
    command('telegram', 'вернуть Telegram без сервера, до Ctrl+C', 'bring Telegram back without a server, until Ctrl+C')

    sub = group('server', 'настроить свой сервер', 'set up a server of your own')
    item = command('host-key', 'показать отпечаток сервера для сверки с панелью хостинга',
                   'show the fingerprint of the server to compare with the hosting panel', sub)
    item.add_argument('host')
    item.add_argument('--ssh-port', type=int, default=22)
    for name, ru, en in (('preview', 'показать, что изменится', 'show what will change'),
                         ('install', 'показать изменения и выполнить их после согласия', 'show the changes and make them after a yes')):
        item = command(name, ru, en, sub)
        add = item.add_argument
        add('--host', required=True, help=tr('адрес сервера', 'server address'))
        add('--user', default='root')
        add('--ssh-port', type=int, default=22)
        add('--identity', required=True, metavar='FILE', help=tr('файл своего ключа SSH', 'file with your SSH key'))
        add('--host-key', required=True, metavar='KEY', help=tr('открытый ключ сервера: ssh-ed25519 AAAA…',
                                                                 'public key of the server: ssh-ed25519 AAAA…'))
        add('--cover', required=True, metavar='SITE', help=tr('сайт для маскировки', 'cover site'))
        add('--domain', help=tr('свой домен за CDN, если есть', 'your domain behind a CDN, if you have one'))
        add('--no-hysteria', action='store_true', help=tr('без второго входа по UDP', 'without the second way over UDP'))
        if name == 'install':
            add('--yes', action='store_true', help=yes)
    command('status', 'проверить сервер', 'check the server', sub)
    command('remove', 'убрать всё, что установило приложение', 'remove everything the application installed',
            sub).add_argument('--yes', action='store_true', help=yes)

    sub = group('relay', 'вход внутри страны для сетей с белым списком', 'an entry inside a country with an approved list')
    command('status', 'показать текущий шаг', 'show the current step', sub)
    item = command('step', 'выполнить кнопку шага', 'press a button of the step', sub)
    item.add_argument('name', help=tr('имя из relay status', 'a name from relay status'))
    item.add_argument('--set', action='append', default=[], metavar='NAME=VALUE')
    item.add_argument('--node', metavar='ID', help=tr('ключ сервера за границей для set_exit', 'the key of the server abroad for set_exit'))
    command('answer', 'измерить из этой сети по заданию из стандартного ввода', 'measure from this network by a task from standard input', sub)
    command('use', 'сохранить оба сервера и правила', 'save both servers and the rules', sub)

    item = command('share', 'передать ключи приложению на телефоне', 'hand keys to an application on a phone')
    item.add_argument('id', nargs='*')
    item.add_argument('--client', help=tr('приложение из --clients', 'an application from --clients'))
    item.add_argument('--clients', action='store_true', help=tr('показать приложения', 'show the applications'))
    item.add_argument('--output', metavar='FILE', help=tr('сохранить в файл вместо вывода', 'save to a file instead of printing'))

    sub = group('sharing', 'поделиться своим интернетом с близким', 'share your internet with someone close')
    item = command('start', 'показать условия и делиться до Ctrl+C', 'show the terms and share until Ctrl+C', sub)
    item.add_argument('--limit-mb', type=int, default=5000, help=tr('трафик в сутки', 'traffic per day'))
    item.add_argument('--days', type=int, default=30)
    item.add_argument('--guests', type=int, default=1)
    item.add_argument('--yes', action='store_true', help=yes)
    command('stop', 'перестать делиться', 'stop sharing', sub)
    command('status', 'показать гостей', 'show the guests', sub)
    command('invite', 'показать приглашение гостя', 'show the invitation of a guest', sub).add_argument('guest')
    command('revoke', 'отозвать приглашение', 'revoke an invitation', sub).add_argument('guest')

    command('public', 'найти публичные серверы', 'find public servers').add_argument(
        '--agree', action='store_true', help=tr('понимаю риск и не буду вводить пароли', 'I understand the risk and will not enter passwords'))
    item = command('tor', 'запустить установленный Tor до Ctrl+C', 'run the installed Tor until Ctrl+C')
    item.add_argument('--country', help=tr('страна выхода, например DE', 'exit country, for example DE'))
    item.add_argument('--bridges', metavar='FILE', help=tr('файл с мостами, - для стандартного ввода', 'a file with bridges, - for standard input'))
    item = command('warp', 'получить ключ Cloudflare WARP', 'get a Cloudflare WARP key')
    item.add_argument('--accept-terms', action='store_true', help=tr('принимаю условия Cloudflare', 'I accept the terms of Cloudflare'))
    item.add_argument('--forget', action='store_true', help=tr('удалить регистрацию', 'delete the registration'))

    sub = group('dns', 'зашифрованный DNS для компьютера', 'encrypted DNS for the computer')
    command('check', 'проверить, какие серверы DNS работают', 'check which DNS servers work', sub).add_argument('--region', default='default')
    item = command('on', 'показать изменения и включить после согласия', 'show the changes and turn on after a yes', sub)
    item.add_argument('--region', default='default', help=tr('код страны, например RU', 'country code, for example RU'))
    item.add_argument('--resolver', help=tr('id из dns check', 'an id from dns check'))
    item.add_argument('--method', help=tr('способ: native, connection, profile или local', 'method: native, connection, profile or local'))
    item.add_argument('--yes', action='store_true', help=yes)
    command('off', 'вернуть прежние настройки', 'put the previous settings back', sub)
    command('status', 'показать состояние', 'show the state', sub)

    item = command('report', 'обезличенный отчёт о том, что сработало. Никуда не отправляется',
                   'a report without personal data about what worked. Nothing is sent')
    item.add_argument('--operator', help=tr('оператор из --list, например ru-mts', 'an operator from --list, for example ru-mts'))
    item.add_argument('--region')
    item.add_argument('--network', choices=('mobile', 'home'), default='mobile')
    item.add_argument('--list', action='store_true', help=tr('показать операторов и регионы', 'show the operators and regions'))
    item.add_argument('--suggest', action='store_true', help=tr('что чаще работает у этого оператора', 'what works more often with this operator'))
    item.add_argument('--output', metavar='FOLDER', help=tr('сохранить отчёт в файл', 'save the report to a file'))
    return parser


# Talking to the service --------------------------------------------------------

class _Client:
    """The service of the data folder, here or in the process that already owns it."""

    def __init__(self, args, *, control=False):
        from .. import paths
        self.data = (args.data or paths.default_data()).expanduser().resolve()
        self.json = getattr(args, 'json', False)
        self.service = Service(self.data, control=control)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        # A second Ctrl+C must not interrupt the return of the computer's settings.
        with suppress(ValueError):
            for name in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK'):
                if hasattr(signal, name):
                    signal.signal(getattr(signal, name), signal.SIG_IGN)
        self.service.close()

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **{key: value for key, value in fields.items() if value is not None}})
        if not reply['ok']:
            raise _Failed(reply['code'], reply.get('reason'))
        return reply

    def job(self, action, **fields):
        """Run a job to its end and return the result. Ctrl+C cancels it."""
        reply = self.act(action, **fields, **{'async': True})
        shown = None
        try:
            while True:
                row = next((row for row in self.act('state')['jobs'] if row['id'] == reply['job']), None)
                if row is None:
                    raise _Failed('job_missing')
                if row['state'] != 'running':
                    break
                if row['total'] and (row['done'], row['total']) != shown and not self.json and sys.stderr.isatty():
                    shown = row['done'], row['total']
                    print(f'\r{shown[0]} / {shown[1]} ', end='', file=sys.stderr, flush=True)
                time.sleep(_POLL)
        except KeyboardInterrupt:
            with suppress(_Failed):
                self.act('cancel', job=reply['job'])
            raise
        finally:
            if shown:
                print(file=sys.stderr)
        if row['state'] != 'done':
            raise _Failed(row['code'] or 'unavailable', row['reason'])
        return row['result'] or {}

    def show(self, body, *lines):
        if self.json:
            print(json.dumps(dict(ok=True, **body), ensure_ascii=False), flush=True)
        else:
            for line in lines:
                print(line, flush=True)


def _input(path, prompt):
    """Private text from a file or standard input."""
    try:
        if path and path != '-':
            return Path(path).expanduser().read_text('utf-8-sig')
        if sys.stdin.isatty():
            print(prompt, file=sys.stderr, flush=True)
        return sys.stdin.read()
    except (OSError, UnicodeError):
        raise _Failed('file_unreadable') from None


def _agree(args, question):
    """A yes in the terminal. Programs have to pass the flag."""
    if getattr(args, 'yes', False):
        return
    if args.json or not sys.stdin.isatty():
        raise _Failed('confirm_required')
    if input(f'{question} [y/N] ').strip().lower() not in ('y', 'yes', 'д', 'да'):
        raise _Failed('confirm_required')


def _hold(client, alive, stop, tick=None):
    """Stay in the foreground while `alive(state)` says so. Any end of the process runs `stop`."""
    try:
        while True:
            state = client.act('state')
            if not alive(state):
                return state
            if tick is not None:
                tick(state)
            time.sleep(_POLL)
    except KeyboardInterrupt:
        stop()
        return None


def _latency(value):
    return '' if value is None else tr(f'{value} мс', f'{value} ms')


# Commands ----------------------------------------------------------------------

def _add(args):
    text = _input(args.file, tr('Вставьте ключи и нажмите Ctrl+D.', 'Paste the keys and press Ctrl+D.'))
    with _Client(args) as client:
        reply, failed = client.act('add', text=text), []
        for ident in reply['subscriptions']:
            try:
                reply['added'] += client.job('refresh', id=ident)['added']
            except _Failed as exc:
                failed.append(dict(id=ident, code=exc.code))
        lines = [tr(f'Добавлено ключей: {reply["added"]}. Уже были: {reply["duplicates"]}.',
                    f'Keys added: {reply["added"]}. Already saved: {reply["duplicates"]}.')]
        lines += [tr(f'Строка {row["line"] or "?"}: {_say(_TEXT, row["code"])}',
                     f'Line {row["line"] or "?"}: {_say(_TEXT, row["code"])}') for row in reply['skipped'][:20]]
        lines += [f'{row["id"]}: {_say(_TEXT, row["code"])}' for row in failed]
        client.show(dict(added=reply['added'], duplicates=reply['duplicates'], skipped=reply['skipped'], failed=failed), *lines)


def _subscribe(args):
    url = _input(args.file, tr('Вставьте адрес подписки и нажмите Ctrl+D.', 'Paste the subscription address and press Ctrl+D.'))
    with _Client(args) as client:
        result = client.job('subscribe', url=url.strip())
        client.show(result, tr(f'Ключей в подписке: {result["total"]}, новых: {result["added"]}.',
                               f'Keys in the subscription: {result["total"]}, new: {result["added"]}.'))


def _rows(state):
    current = (state['session']['current'] or {}).get('id')
    for row in state['nodes']:
        last = row['last']
        mark = '*' if row['id'] == current else '-' if not row['enabled'] else ' '
        health = tr('не проверен', 'not checked') if last is None else _latency(last['latency_ms']) if last['ok'] else last['code']
        source = tr(', публичный', ', public') if row['source'] == 'public' else ''
        yield f'{mark} {row["id"]}  {health or "ok":>12}  {row["kind"]}/{row["transport"]}/{row["security"]}{source}  {row["name"]}'


def _list(args):
    with _Client(args) as client:
        state = client.act('state')
        lines = [*_rows(state)] or [_say(_TEXT, 'no_nodes')]
        for row in state['subscriptions']:
            error = f', {_say(_TEXT, row["error"])}' if row['error'] else ''
            lines.append(tr(f'Подписка {row["id"]}  {row["host"]}: ключей {row["count"]}{error}',
                            f'Subscription {row["id"]}  {row["host"]}: {row["count"]} keys{error}'))
        client.show(dict(nodes=state['nodes'], subscriptions=state['subscriptions']), *lines)


def _test(args):
    with _Client(args) as client:
        _component(client, args)
        result = client.job('test', ids=args.id or None)
        state = client.act('state')
        rows = [row for row in state['nodes'] if not args.id or row['id'] in args.id]
        client.show(dict(result, nodes=rows), *_rows(dict(state, nodes=rows)),
                    tr(f'Работают: {result["ok"]}, не отвечают: {result["failed"]}.',
                       f'Working: {result["ok"]}, not answering: {result["failed"]}.'))
        return 0 if result['ok'] else 1


def _remove(args):
    with _Client(args) as client:
        reply = client.act('remove', ids=args.id)
        client.show(dict(removed=reply['removed']), tr(f'Удалено ключей: {reply["removed"]}.', f'Keys deleted: {reply["removed"]}.'))


def _component(client, args):
    """The core is downloaded only after an explicit yes."""
    core = client.act('state')['core']
    if core['installed']:
        return
    archive = getattr(args, 'archive', None)
    if not archive and not getattr(args, 'install', False):
        size = round(core['download_bytes'] / 1e6)
        if client.json or not sys.stdin.isatty():
            raise _Failed('core_missing')
        _agree(args, tr(f'Скачать компонент Mihomo с GitHub, {size} МБ?', f'Download the Mihomo component from GitHub, {size} MB?'))
    client.job('core.install', confirm=True, archive=archive)


def _up(args):
    options = dict(mode=args.mode, strategy='manual' if args.node else args.strategy, domains=args.site,
                   direct_domains=args.direct, chain=args.chain.split(',') if args.chain else None,
                   system_proxy=args.system_proxy, kill_switch=args.kill_switch, allow_public=args.allow_public,
                   use_desync=args.desync, remember=False)
    with _Client(args, control=True) as client:
        if not client.act('state')['nodes'] and not args.desync:
            raise _Failed('no_nodes')
        _component(client, args)
        if args.node:
            client.act('select', id=args.node)
        before = frozenset(json.dumps(row) for row in client.act('state')['events'])
        seen, shown, whole = set(before), None, False
        client.act('start', **options)

        def computer(session):
            """Say what has just changed in the settings of the computer."""
            nonlocal whole
            if session['system_proxy'] == whole:
                return
            whole = session['system_proxy']
            if not client.json:
                print(tr(f'Настройки прокси этого компьютера изменены на 127.0.0.1:{session["port"]}. '
                         'Прежние вернутся при отключении.',
                         f'The proxy settings of this computer were changed to 127.0.0.1:{session["port"]}. '
                         'The previous ones return when you disconnect.') if whole else
                      tr('Прежние настройки прокси компьютера возвращены.',
                         'The previous proxy settings of the computer are back.'), flush=True)

        def tick(state):
            nonlocal shown
            session = state['session']
            now = session['phase'], (session['current'] or {}).get('id'), session['system_proxy']
            for row in state['events']:
                if json.dumps(row) not in seen:
                    seen.add(json.dumps(row))
                    if row['code'].startswith('system_proxy') and not client.json:
                        print(_say(_TEXT, row['code']) + f' ({row.get("reason") or row["code"]})', flush=True)
            if now == shown:
                return
            shown = now
            line = _say(_PHASES, session['phase'])
            if session['phase'] == 'connected' and session['current']:
                line += f': {session["current"]["name"]} {_latency(session["current"]["latency_ms"])}'.rstrip()
            lines = [line]
            if session['phase'] == 'connected':
                address = f'127.0.0.1:{session["port"]}'
                lines.append(tr(f'Прокси для программ: {address}. Отключиться: Ctrl+C.',
                                f'Proxy for programs: {address}. Disconnect: Ctrl+C.'))
            client.show(dict(session=session), *lines)
            computer(session)

        state = _hold(client, lambda state: state['session']['running'], lambda: _off(client), tick)
        if state is not None:
            if code := state['session']['code']:
                events = [row for row in state['events'] if row['code'] == code]
                raise _Failed(code, events[-1].get('reason') if events else None)
        session = client.act('state')['session']
        computer(session)
        client.show(dict(session=session), _say(_PHASES, 'stopped'))


def _off(client):
    client.act('stop')
    end = time.monotonic() + 60
    while (session := client.act('state')['session'])['running'] and time.monotonic() < end:
        time.sleep(_POLL)
    return session


def _down(args):
    with _Client(args) as client:
        if not client.act('state')['session']['running']:
            return client.show(dict(session=client.act('state')['session']), tr('Подключения нет.', 'There is no connection.'))
        client.show(dict(session=_off(client)), _say(_PHASES, 'stopped'))


def _status(args):
    with _Client(args) as client:
        state = client.act('state')
        session, lines = state['session'], []
        current = session['current'] or {}
        lines.append(' '.join(filter(None, (_say(_PHASES, session['phase']), current.get('name'), _latency(current.get('latency_ms'))))))
        if session['running'] and session['port']:
            lines.append(tr(f'Адрес: 127.0.0.1:{session["port"]}, для всего компьютера: {"да" if session["system_proxy"] else "нет"}',
                            f'Address: 127.0.0.1:{session["port"]}, whole computer: {"yes" if session["system_proxy"] else "no"}'))
            lines.append(tr(f'Получено {session["down"]} байт, отправлено {session["up"]} байт',
                            f'Received {session["down"]} bytes, sent {session["up"]} bytes'))
        lines += [f'{name}: {tool.get("port") or tr("работает", "running")}' for name, tool in state['tools'].items() if tool.get('running')]
        if state['recovery']:
            lines.append(_say(_TEXT, 'system_proxy_failed'))
        lines.append(tr(f'Ключей: {len(state["nodes"])}', f'Keys: {len(state["nodes"])}'))
        client.show({key: value for key, value in state.items() if key not in ('ok', 'nodes', 'subscriptions')}, *lines)


def _diagnose(args):
    if bool(args.host) == args.whitelist:
        raise _Failed('invalid_domain')
    with _Client(args) as client:
        if args.whitelist:
            result = client.job('whitelist.check')
            return client.show(result, _say(_FINDINGS, 'whitelist_only') if result['active'] else tr(
                'Белого списка в этой сети нет.', 'This network has no approved list.'))
        result = client.job('diagnose', host=args.host)
        lines = [_say(_FINDINGS, result['code'])]
        lines += ['- ' + _say(_ADVICE, row['action']) for row in result['advice']]
        client.show(result, *lines, tr(f'Уверенность: {result["confidence"]}', f'Confidence: {result["confidence"]}'))


def _desync(args):
    if args.what == 'find':
        with _Client(args) as client:
            result = client.job('desync.find', host=args.host)
            text = {'direct': ('Сайт открывается и так.', 'The site opens as it is.'),
                    'found': (f'Способ найден: {result["strategy"]}. Включить: proxy-workbench unblock desync run',
                              f'Found a way: {result["strategy"]}. Turn it on: proxy-workbench unblock desync run')}
            client.show(result, tr(*text.get(result['code'], ('Ни один способ не помог. Нужен сервер.', 'No way worked. A server is needed.'))))
            return 0 if result['code'] in text else 1
    return _tool(args, 'desync', lambda client: client.act('desync.start', strategy=args.strategy), lambda reply: tr(
        f'Прокси для программ: 127.0.0.1:{reply["port"]}. Остановить: Ctrl+C.',
        f'Proxy for programs: 127.0.0.1:{reply["port"]}. Stop: Ctrl+C.'))


def _tool(args, name, start, text):
    """Start one tool and keep it until Ctrl+C or until somebody else stops it."""
    with _Client(args, control=True) as client:
        reply = start(client)
        client.show({key: value for key, value in reply.items() if key != 'ok'}, text(reply))
        _hold(client, lambda state: state['tools'][name].get('running'), lambda: client.act(f'{name}.stop'))


def _telegram(args):
    return _tool(args, 'telegram', lambda client: client.act('telegram.start'), lambda reply: tr(
        f'Откройте ссылку на этом компьютере, пока программа работает:\n{reply["link"]}\nОстановить: Ctrl+C.',
        f'Open the link on this computer while the program is running:\n{reply["link"]}\nStop: Ctrl+C.'))


def _server(args):
    with _Client(args) as client:
        if args.what == 'host-key':
            result = client.job('server.host_key', host=args.host, ssh_port=args.ssh_port)
            return client.show(result, result['host_key'], tr(f'Отпечаток: {result["fingerprint"]}. Сверьте его с панелью хостинга.',
                                                              f'Fingerprint: {result["fingerprint"]}. Compare it with the hosting panel.'))
        if args.what == 'status':
            return client.show(client.job('server.status'), tr('Сервер работает.', 'The server works.'))
        if args.what == 'remove':
            _agree(args, tr('Убрать с сервера всё, что установило приложение?', 'Remove everything the application installed on the server?'))
            return client.show(client.job('server.remove'), tr('Убрано.', 'Removed.'))
        shown = client.act('server.preview', host=args.host, user=args.user, ssh_port=args.ssh_port, identity=args.identity,
                           host_key=args.host_key, cover=args.cover, domain=args.domain, hysteria=not args.no_hysteria)
        lines = ['- ' + line for line in shown['changes']] or [tr('Менять нечего.', 'There is nothing to change.')]
        if args.what == 'preview':
            return client.show(dict(changes=shown['changes'], warnings=shown['warnings'], fingerprint=shown['fingerprint']), *lines)
        if not client.json:
            print('\n'.join(lines), flush=True)
        _agree(args, tr('Выполнить эти изменения?', 'Make these changes?'))
        result = client.job('server.install', confirm=shown['confirm'])
        client.show(result, tr(f'Готово. Добавлено ключей: {result["nodes"]}.', f'Done. Keys added: {result["nodes"]}.'))


def _screen(client, screen):
    """One step of the wizard: what was found, what to do and which buttons there are."""
    lines = [_say(_TEXT, screen['problem'])] if screen.get('problem') else []
    lines += [_say(_STEPS, screen['code']), *('- ' + _say(_STEPS, code) for code in screen['todo'])]
    for name, value in screen['data'].items():
        if type(value) in (str, int) or type(value) is list and value and type(value[0]) is str:
            lines.append(f'  {name}: {value if type(value) is not list else ", ".join(value)}')
    for change in screen['data'].get('changes', ()):
        lines.append('  + ' + ' '.join(str(change[key]) for key in ('action', 'path', 'name', 'command') if change.get(key)))
    for button in filter(None, [screen['button'], *screen['more']]):
        lines.append(f'{_say(_STEPS, button["label"])}: relay ' + ' '.join(_button(button)))
    client.show(dict(entry=screen), *lines)


def _button(button):
    if button['action'] == 'connect':
        return ['use']
    given = [f'--set {name}={value}' for name, value in button['values'].items() if name not in button['needs']]
    return ['step', button['action'], *(f'--set {name}=…' for name in button['needs']), *given]


def _relay(args):
    with _Client(args) as client:
        if args.what == 'status':
            return _screen(client, client.act('entry.state')['entry']['step'])
        if args.what == 'step':
            values = dict(item.partition('=')[::2] for item in args.set)
            values = {name: int(value) if value.isdigit() else {'true': True, 'false': False}.get(value, value) for name, value in values.items()}
            if args.name == 'accept_phone_result' and 'text' not in values:
                values['text'] = _input(None, tr('Вставьте ответ телефона и нажмите Ctrl+D.', 'Paste the answer of the phone and press Ctrl+D.')).strip()
            if args.node:
                values['id'] = args.node
            screen = client.job('entry.act', step=args.name, values=values)
            _screen(client, screen)
            return 1 if screen['problem'] else 0
        if args.what == 'answer':
            task = _input(None, tr('Вставьте задание и нажмите Ctrl+D.', 'Paste the task and press Ctrl+D.')).strip()
            result = client.job('entry.answer_task', task=task)
            return client.show(result, result['answer'])
        reply = client.act('entry.use')
        client.show(dict(ids=reply['ids']), tr('Серверы и правила сохранены. Подключиться: proxy-workbench unblock up',
                                               'The servers and rules are saved. Connect: proxy-workbench unblock up'))


def _share(args):
    with _Client(args) as client:
        if args.clients:
            rows = client.act('share.clients')['clients']
            return client.show(dict(clients=rows), *(f'{row["id"]:24} {row["platform"]:8} {row["name"]}  {row["install_url"]}' for row in rows))
        if not args.id or not args.client:
            raise _Failed('unknown_client' if args.id else 'no_nodes')
        reply = client.act('share', ids=args.id, client=args.client)
        text = (reply['file'] or {}).get('content') or '\n'.join(reply['links'] or ())
        if not text:
            raise _Failed((reply['skipped'] or [{'code': 'unsupported_node'}])[0]['code'])
        if args.output:
            _write(Path(args.output).expanduser(), text, (reply['file'] or {}).get('encoding'))
            return client.show(dict(path=args.output, skipped=reply['skipped']), args.output)
        client.show({key: value for key, value in reply.items() if key != 'ok'}, text.rstrip('\n'))


def _write(path, text, encoding):
    """A new file with keys, readable only by its owner."""
    import base64
    data = base64.b64decode(text) if encoding == 'base64' else text.encode()
    try:
        with open(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
            stream.write(data)
    except FileExistsError:
        raise _Failed('file_exists') from None
    except OSError:
        raise _Failed('file_unwritable') from None


def _sharing(args):
    if args.what == 'start':
        with _Client(args, control=True) as client:
            _component(client, args)
            shown = client.act('sharing.preview', limit_mb=args.limit_mb, days=args.days, guests=args.guests)
            if not client.json:
                print(tr('Всё, что гости делают в сети, будет выглядеть как ваше. Делитесь только с теми, кому доверяете.',
                         'Everything guests do online will look as if you did it. Share only with people you trust.'))
                print(tr('Порты на роутере: ', 'Ports on the router: ') + ', '.join(shown['ports']), flush=True)
            _agree(args, tr('Начать делиться?', 'Start sharing?'))
            reply = client.act('sharing.start', confirm=shown['confirm'])
            client.show(dict(invites=reply['invites']), tr('Приглашение. Отправьте его личным сообщением:',
                                                           'The invitation. Send it in a private message:'),
                        reply['invite'], tr('Перестать делиться: Ctrl+C.', 'Stop sharing: Ctrl+C.'))
            _hold(client, lambda state: state['tools']['sharing']['running'], lambda: client.act('sharing.stop'))
        return None
    with _Client(args) as client:
        if args.what == 'invite':
            reply = client.act('sharing.invite', guest=args.guest)
            return client.show(dict(invite=reply['invite'], expires=reply['expires']), reply['invite'])
        if args.what != 'status':
            client.act(f'sharing.{args.what}', **({'guest': args.guest} if args.what == 'revoke' else {}))
        sharing = client.act('state')['tools']['sharing']
        client.show(dict(sharing=sharing), tr(f'Делитесь: {"да" if sharing["running"] else "нет"}, гостей: {sharing["guests"]}',
                                              f'Sharing: {"yes" if sharing["running"] else "no"}, guests: {sharing["guests"]}'),
                    *(f'{row["id"]}  {row["name"]}  {row["status"]}' for row in sharing.get('list', ())))
    return None


def _public(args):
    with _Client(args) as client:
        if not args.agree:
            risks = client.act('public.risks')['risks']
            client.show(dict(risks=risks), tr(
                'Публичные серверы держат незнакомые люди. Владелец видит, какие сайты вы открываете, и читает незащищённые '
                'страницы. Не вводите через них пароли и не открывайте банк. Согласиться: --agree',
                'Strangers run public servers. The owner sees which sites you open and reads unprotected pages. Do not enter '
                'passwords or open a bank through them. To agree: --agree'))
            return 1
        result = client.job('public.collect', consent=True)
        client.act('save_options', allow_public=True)
        client.show(result, tr(f'Найдено серверов: {result["nodes"]}.', f'Servers found: {result["nodes"]}.'))
    return None


def _tor(args):
    bridges = _input(args.bridges, tr('Вставьте мосты и нажмите Ctrl+D.', 'Paste the bridges and press Ctrl+D.')) if args.bridges else None
    with _Client(args, control=True) as client:
        client.act('tor.start', country=args.country, bridges=bridges)
        shown = None

        def tick(state):
            nonlocal shown
            view = state['tools']['tor']
            node = next((row for row in state['nodes'] if row['kind'] == 'socks5' and row['name'] == 'Tor'), None)
            now = view.get('progress'), node and node['port']
            if now != shown:
                shown = now
                client.show(dict(tor=view, port=now[1]), tr(f'Tor готов: SOCKS5 127.0.0.1:{now[1]}. Остановить: Ctrl+C.',
                                                            f'Tor is ready: SOCKS5 127.0.0.1:{now[1]}. Stop: Ctrl+C.')
                            if now[1] else f'Tor: {now[0]}%')

        state = _hold(client, lambda state: state['tools']['tor']['running'], lambda: client.act('tor.stop'), tick)
        failed = next((row for row in reversed((state or {}).get('events', ())) if row['code'].startswith('tor_') and row['code'] != 'tor_ready'), None)
        if failed:
            raise _Failed(failed['code'], failed.get('reason'))


def _warp(args):
    with _Client(args) as client:
        if args.forget:
            return client.show(client.job('warp.forget'), tr('Регистрация удалена.', 'The registration is deleted.'))
        result = client.job('warp.register', accept_terms=args.accept_terms)
        client.show(result, tr('Ключ добавлен. Подключиться: proxy-workbench unblock up', 'The key is added. Connect: proxy-workbench unblock up'))


def _dns(args):
    with _Client(args, control=args.what == 'on') as client:
        if args.what == 'check':
            result = client.job('dns.check', region=args.region)
            return client.show(result, *(f'{row["id"]:20} {row["protocol"]}  {row["code"]} {_latency(row["latency_ms"])}'.rstrip()
                                         for row in result['results']))
        if args.what == 'status':
            reply = client.act('dns.status')
            return client.show(dict(state=reply['state'], method=reply['method'], choice=reply['choice']), reply['state'])
        if args.what == 'off':
            result = client.job('dns.restore')
            return client.show(result, result['state'])
        plan = client.act('dns.preview', region=args.region, resolver=args.resolver, method=args.method)
        if not client.json:
            print('\n'.join([f'{plan["choice"]["name"]}, {plan["method"]}', *plan['commands']]), flush=True)
        _agree(args, tr('Выполнить эти изменения?', 'Make these changes?'))
        result = client.job('dns.apply', confirm=plan['confirm'])
        client.show(result, result['state'])
        if plan['method'] == 'local':
            if not client.json:
                print(tr('Вернуть прежние настройки: Ctrl+C.', 'Put the previous settings back: Ctrl+C.'), flush=True)
            _hold(client, lambda state: state['tools'].get('dns', {}).get('running'), lambda: client.job('dns.restore'))


def _report(args):
    with _Client(args) as client:
        if args.list:
            choices = {key: value for key, value in client.act('report.choices').items() if key != 'ok'}
            return client.show(choices, json.dumps(choices, ensure_ascii=False, indent=1))
        if not args.operator:
            raise _Failed('invalid_operator')
        place = dict(operator=args.operator, region=args.region, network=args.network)
        if args.suggest:
            reply = client.act('report.suggest', **place)
            return client.show(dict(options=reply['options'], notes=reply['notes'], date=reply['date']), *(
                f'{row["method"]}: {row["works"]}/{row["reports"]}' for row in reply['options']), *([] if reply['options'] else [
                    tr('Отчётов об этом операторе пока нет.', 'There are no reports about this operator yet.')]))
        reply = client.act('report.preview', **place)
        lines = [reply['text'].rstrip('\n'), tr('Ничего не отправлено. Это весь текст отчёта.', 'Nothing was sent. This is the whole text of the report.')]
        if args.output:
            path = Path(args.output).expanduser() / reply['file']['name']
            _write(path, reply['text'], None)
            lines.append(str(path))
        client.show(dict(text=reply['text'], file=reply['file']['name'], github=reply['github']), *lines)


_COMMANDS = dict(add=_add, subscribe=_subscribe, list=_list, test=_test, remove=_remove, up=_up, down=_down, status=_status,
                 diagnose=_diagnose, desync=_desync, telegram=_telegram, server=_server, relay=_relay, share=_share,
                 sharing=_sharing, public=_public, tor=_tor, warp=_warp, dns=_dns, report=_report)


def _interrupt(number, frame):
    raise KeyboardInterrupt


def main(argv=None):
    utf8_output()
    args = _parser().parse_args(argv)
    # A closed terminal or `kill` must give the settings of the computer back like Ctrl+C does.
    previous = {}
    for name in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK'):
        with suppress(ValueError, OSError, AttributeError):
            previous[name] = signal.signal(getattr(signal, name), _interrupt)
    try:
        return _COMMANDS[args.command](args) or 0
    except KeyboardInterrupt:
        return 130
    except (_Failed, UnblockError) as exc:
        reason = getattr(exc, 'reason', None)
        if args.json:
            print(json.dumps(dict(ok=False, code=exc.code, **({'reason': reason} if reason else {}))), flush=True)
        else:
            detail = f' ({reason or exc.code})' if exc.code in _TEXT else ''
            print(_say(_TEXT, exc.code) + detail, file=sys.stderr, flush=True)
        return 1
    finally:
        for name, handler in previous.items():
            signal.signal(getattr(signal, name), handler)


if __name__ == '__main__':
    raise SystemExit(main())
