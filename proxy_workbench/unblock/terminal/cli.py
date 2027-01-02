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

from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.base import project_sign
from proxy_workbench.base.i18n import tr, utf8_output
from ..nodes.model import UnblockError, port
from ..connection import remote_access
from ..service.jobs import ALIASES
from ..servers import unit as server_unit
from . import commands as service_commands, leave as service_leave, openvpn as service_openvpn, vault as service_vault
from .shared import Client, Failed, Parser, agree, certificate, foreground, hold, latency, pause, private_input, say, secret
from .texts import ADVICE, FINDINGS, PHASES, STEPS, TEXT


def _connecting(add):
    """The options of a connection."""
    add('--mode', choices=('all', 'blocked', 'except'), help=tr('что вести через сервер', 'what goes through the server'))
    add('--strategy', choices=('auto', 'fallback', 'balance', 'manual'), help=tr('как выбирать ключ', 'how to choose a key'))
    add('--node', metavar='ID', help=tr('использовать этот ключ', 'use this key'))
    add('--site', action='append', metavar='HOST', help=tr('сайт для режима blocked', 'a site for the blocked mode'))
    add('--direct', action='append', metavar='HOST', help=tr('сайт напрямую для режима except', 'a direct site for the except mode'))
    add('--only-app', action='append', metavar='PATH', help=tr(
        'вести через VPN только эти программы (нужен --device). Остальные идут напрямую. Можно указать несколько раз',
        'send only these programs through the VPN (needs --device). Everything else goes directly. May be repeated'))
    add('--apps-mode', choices=('direct', 'only'), help=tr(
        'как применять список программ: direct (без VPN) или only (только они через VPN, нужен --device)',
        'how to apply the program list: direct (without the VPN) or only (only them through the VPN, needs --device)'))
    add('--chain', metavar='ID,ID', help=tr('два или больше серверов подряд', 'two or more servers in a row'))
    add('--system-proxy', action=argparse.BooleanOptionalAction, help=tr('включить для всего компьютера', 'use for the whole computer'))
    add('--auto', action='store_true', help=tr('найти способ самому, даже без ключа', 'find a way by itself, even without a key'))
    add('--found', action='store_true', help=tr('через найденные прокси и только через них', 'through the found proxies and only them'))
    add('--own', action='store_true', help=tr('только через своё; вместе с --found найденные прокси будут запасными',
                                              'only through what is yours; with --found the found proxies are the reserve'))
    add('--change-every', type=float, metavar='MINUTES', help=tr('менять сервер по кругу каждые столько минут',
                                                                 'take the next server in turn every so many minutes'))
    add('--agree', action='store_true', help=tr('согласиться на чужие серверы', 'agree to servers of strangers'))
    add('--tor', action='store_true', default=None, help=tr(
        'с --auto: если всё быстрое закрыто, скачать Tor и подключиться через него',
        'with --auto: when everything faster is closed, download Tor and connect through it'))
    add('--accept-warp-terms', action='store_true', default=None, help=tr(
        'с --auto: пробовать и Cloudflare WARP. Вы принимаете условия https://www.cloudflare.com/application/terms/',
        'with --auto: also try Cloudflare WARP. You accept the terms at https://www.cloudflare.com/application/terms/'))
    add('--must-open', action='append', metavar='SITE', help=tr(
        'подключаться только через то, что открывает этот сайт. Можно до 8 раз', 'connect only through what opens this site. Up to 8 times'))
    add('--for', dest='services', action='append', metavar='NAME', choices=(ai_services.ALL, *(
        preset.preset_id for preset in ai_services.services())), help=tr(
            'подключаться только через то, где работает эта нейросеть: chatgpt, claude, gemini… или ai для всех',
            'connect only through what this AI service works with: chatgpt, claude, gemini… or ai for all'))
    add('--hide-address', action='store_true', default=None, help=tr(
        'только способ, при котором сайты видят другой адрес', 'only a way that shows the sites another address'))
    add('--device', action='store_true', default=None, help=tr('VPN для всего компьютера', 'a VPN for the whole computer'))
    add('--kill-switch', action=argparse.BooleanOptionalAction,
        help=tr('не выходить в сеть, если сервер пропал', 'stay offline when the server is gone'))
    add('--allow-public', action=argparse.BooleanOptionalAction, help=tr('разрешить публичные серверы', 'allow public servers'))
    add('--desync', action=argparse.BooleanOptionalAction,
        help=tr('открывать без сервера, где этого хватает', 'open sites without a server where that is enough'))
    add('--install', action='store_true', help=tr('скачать компонент Mihomo, если его нет', 'download the Mihomo component if it is missing'))
    add('--archive', metavar='FILE', help=tr('взять компонент из скачанного архива', 'take the component from a downloaded archive'))
    add('--listen', type=int, metavar='PORT', help=tr(
        'дать подключение другим устройствам этой сети: порт и пароль', 'lend the connection to other devices of this network: a port and a password'))
    add('--password-file', metavar='FILE', help=tr('файл с паролем для --listen', 'a file with the password for --listen'))
    add('--open-port', type=int, action='append', metavar='PORT', help=tr(
        'с --kill-switch оставить этот порт компьютера доступным из интернета. Порт SSH остаётся сам. Только Linux',
        'with --kill-switch keep this port of the computer reachable from the internet. The SSH port stays by itself. Linux only'))
    add('--try-minutes', type=float, metavar='MINUTES', help=tr(
        'проба: отключиться самому через столько минут', 'a trial: disconnect by itself after so many minutes'))


def _parser():
    # Raw: the usual formatter breaks the address at its hyphen.
    parser = Parser(prog='proxy-workbench unblock', formatter_class=argparse.RawDescriptionHelpFormatter, description=tr(
        'Доступ к открытому интернету: свои ключи, обход без сервера, свой сервер.',
        'Access to the open internet: your own keys, ways without a server, a server of your own.'),
        epilog=project_sign.help_line())
    parser.add_argument('--data', type=Path, help=tr('папка данных', 'data folder'))
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument('--data', type=Path, default=argparse.SUPPRESS, help=tr('папка данных', 'data folder'))
    shared.add_argument('--json', action='store_true', help=tr('ответ для программ', 'an answer for programs'))
    commands = parser.add_subparsers(dest='command', required=True, parser_class=Parser, metavar='COMMAND')

    def command(name, ru, en, parent=commands):
        return parent.add_parser(name, parents=[shared], help=tr(ru, en), description=tr(ru, en))

    def past(item):
        item.add_argument('--agree', action='store_true', help=tr(
            'можно мимо сервера, даже если выбрано скрывать адрес', 'may go past the server although the address is to stay hidden'))

    def group(name, ru, en):
        found = commands.add_parser(name, help=tr(ru, en), description=tr(ru, en))
        return found.add_subparsers(dest='what', required=True, parser_class=Parser, metavar='ACTION')

    source = tr('читать из файла вместо стандартного ввода', 'read a file instead of standard input')
    yes = tr('не спрашивать подтверждение', 'do not ask for a confirmation')

    item = command('add', 'сохранить ключи из стандартного ввода или файла', 'save keys from standard input or a file')
    item.add_argument('--file', help=source)
    item.add_argument('--kind', choices=('socks5', 'http', 'https'), help=tr(
        'какие это прокси, если в строке только адрес и порт', 'the kind of proxies written as an address and a port'))
    item.add_argument('--check', action='store_true', help=tr(
        'сразу проверить свои прокси и назвать причину, если не работают', 'check your proxies at once and say why one does not work'))
    item = command('subscribe', 'сохранить адрес подписки и загрузить её', 'save a subscription address and load it')
    item.add_argument('--file', help=source)
    command('list', 'показать ключи и подписки', 'show the keys and subscriptions')
    item = command('test', 'проверить ключи', 'check the keys')
    item.add_argument('id', nargs='*', help=tr('id из list. Без них проверяются все', 'ids from list. Without them, all'))
    item = command('remove', 'удалить ключи или подписку', 'delete keys or a subscription')
    item.add_argument('id', nargs='+')

    _connecting(command('up', 'подключиться и держать соединение до Ctrl+C', 'connect and keep the connection until Ctrl+C').add_argument)
    _connecting(command('service', 'напечатать службу systemd: подключаться вместе с компьютером. Параметры те же, что у up',
                        'print a systemd service: connect together with the computer. The options are those of up').add_argument)
    command('down', 'отключиться, в том числе из другого терминала', 'disconnect, also from another terminal')
    item = command('install', 'установить компонент Mihomo из сети или из файла', 'install the Mihomo component from the network or a file')
    item.add_argument('--file', metavar='FILE', help=tr('скачанный архив или файл .pwopen', 'a downloaded archive or a .pwopen file'))
    item = command('recover', 'вернуть настройки прокси после сбоя', 'give the proxy settings back after a crash')
    item.add_argument('--keep', action='store_true', help=tr('оставить нынешние настройки', 'keep the current settings'))
    command('status', 'показать состояние', 'show the state')
    item = command('check', 'проверить, пускают ли сайты и нейросети адрес этого компьютера',
                   'check whether sites and AI services let the address of this computer in')
    item.add_argument('site', nargs='*', default=[ai_services.ALL], help=tr(
        'сайт или имя: chatgpt, claude, gemini… Без имён проверяются все нейросети',
        'a site or a name: chatgpt, claude, gemini… Without names, all AI services'))
    past(item)

    item = command('diagnose', 'узнать, почему не открывается сайт', 'find out why a site does not open')
    item.add_argument('host', nargs='?', help=tr('адрес сайта', 'site address'))
    item.add_argument('--country', metavar='CODE', help=tr('страна, список разрешённых сайтов которой проверять',
                                                          'country whose approved sites to try'))
    item.add_argument('--whitelist', action='store_true',
                      help=tr('проверить, открываются ли только разрешённые сайты', 'check whether only approved sites open'))
    past(item)

    sub = group('desync', 'открыть сайт без сервера', 'open a site without a server')
    item = command('find', 'подобрать способ для сайта', 'find a way for a site', sub)
    item.add_argument('host')
    past(item)
    item = command('run', 'держать локальный прокси до Ctrl+C', 'keep the local proxy until Ctrl+C', sub)
    item.add_argument('--strategy', help=tr('способ из desync find', 'a way from desync find'))
    past(item)
    past(command('telegram', 'вернуть Telegram без сервера, до Ctrl+C', 'bring Telegram back without a server, until Ctrl+C'))

    sub = group('server', 'настроить свой сервер', 'set up a server of your own')
    command('key', 'создать ключ SSH для своего сервера', 'make an SSH key for your server', sub)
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
        add('--cover', metavar='SITE', help=tr('сайт для маскировки; без него выберется сам', 'cover site; without it one is chosen'))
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
    item.add_argument('--group', choices=('own', 'strangers', 'servers', 'proxies', 'reserve'),
                      help=tr('вместо ключей: свои, рабочие чужие серверы, бесплатные прокси или резерв',
                              'instead of keys: your own, working servers of strangers, free proxies or the reserve'))
    item.add_argument('--subscription', metavar='ID', help=tr('передать адрес подписки: телефон обновит её сам',
                                                              'hand over the address of a subscription: the phone renews it'))
    item.add_argument('--country', metavar='CC', help=tr('страна App Store телефона, например ru', 'the App Store country of the phone, for example us'))
    item.add_argument('--advise', action='store_true', help=tr('какое приложение поставить на iPhone', 'which application to install on an iPhone'))
    item.add_argument('--find', action='store_true', help=tr('найти рабочие чужие серверы. Согласие: --agree', 'find working servers of strangers. Consent: --agree'))
    item.add_argument('--agree', action='store_true', help=tr(
        'согласиться на чужие серверы для телефона: их владельцам видно, какие сайты вы открываете',
        'agree to servers of strangers for the phone: their owners see which sites you open'))
    item.add_argument('--page', action='store_true', help=tr('показать код и страницу для телефона в этой сети Wi-Fi',
                                                             'show a code and a page for a phone in this Wi-Fi'))
    item.add_argument('--updates', action='store_true', help=tr('чужие серверы списком, который обновляется, пока компьютер включён',
                                                                'servers of strangers as a list that renews while the computer is on'))
    item.add_argument('--wifi', action='store_true', help=tr('дать iPhone подключение этого компьютера без приложения',
                                                             'lend the connection of this computer to an iPhone without an application'))
    item.add_argument('--dns', nargs='?', const='cloudflare', metavar='NAME', help=tr('зашифрованный DNS для iPhone', 'encrypted DNS for an iPhone'))
    item.add_argument('--minutes', type=int, help=tr('сколько ждать телефон', 'how long to wait for the phone'))
    item.add_argument('--accept-public', action='store_true', help=tr('разрешить общую сеть Wi-Fi', 'allow a shared Wi-Fi network'))
    item.add_argument('--output', metavar='FILE', help=tr('сохранить в файл вместо вывода', 'save to a file instead of printing'))

    sub = group('tripkit', 'собрать набор перед поездкой в один клик', 'build a one-click travel kit before a trip')
    for action_name, ru_desc, en_desc in (
        ('plan', 'показать размер и состав набора до скачивания', 'show kit size and contents before downloading'),
        ('build', 'собрать и проверить набор перед поездкой', 'build and verify a travel kit before a trip'),
    ):
        item = command(action_name, ru_desc, en_desc, sub)
        item.add_argument('country', help=tr('код страны из двух букв ISO', 'two-letter ISO country code'))
        item.add_argument('--platform', action='append', default=[],
                          help=tr('добавить установщик (windows-x64, windows-arm64, macos-arm64, macos-x86_64, linux-x86_64, linux-arm64, android-arm64)',
                                  'include an installer (windows-x64, windows-arm64, macos-arm64, macos-x86_64, linux-x86_64, linux-arm64, android-arm64)'))
        item.add_argument('--no-iphone', action='store_true', help=tr('не добавлять профили для iPhone', 'do not include iPhone profiles'))
        item.add_argument('--format', choices=('zip', 'folder'), default='zip', help=tr('архив zip или папка', 'zip archive or folder'))
        item.add_argument('--lang', default='en', help=tr('язык памятки (код из двух букв)', 'memo language (two-letter code)'))
        item.add_argument('--pack', metavar='FILE', help=tr('готовый файл .pwpack вместо загрузки', 'use a local .pwpack file instead of downloading'))
        if action_name == 'build':
            item.add_argument('--yes', action='store_true', help=yes)
    item = command('verify', 'проверить набор перед поездкой без интернета', 'verify a travel kit offline', sub)
    item.add_argument('path', help=tr('путь к папке или архиву .zip', 'path to a folder or .zip archive'))
    item.add_argument('--password-stdin', action='store_true',
                      help=tr('прочитать пароль от .pwopen из стандартного ввода', 'read the .pwopen password from standard input'))

    sub = group('handoff', 'передать приложение и ключи без интернета', 'hand over the application and keys without internet')
    item = command('create', 'собрать файл .pwopen', 'make a .pwopen file', sub)
    item.add_argument('id', nargs='*', help=tr('ключи из list', 'keys from list'))
    item.add_argument('--file', action='append', default=[], help=tr('установщик или архив', 'an installer or an archive'))
    item.add_argument('--component', action='append', default=[], metavar='PLATFORM',
                      help=tr('добавить компонент Mihomo, например windows-amd64', 'add the Mihomo component, for example windows-amd64'))
    item.add_argument('--days', type=int, help=tr('срок действия ключей', 'how long the keys are valid'))
    item = command('join', 'собрать ключи из текстов серии QR-кодов, по одному в строке',
                   'put keys together from the texts of a series of QR codes, one per line', sub)
    item.add_argument('--file', help=tr('файл с текстами вместо ввода', 'a file with the texts instead of standard input'))
    item.add_argument('--password-file', metavar='FILE', help=tr('файл с паролем', 'a file with the password'))
    item = command('open', 'проверить полученный файл. Пароль спрашивается отдельно', 'check a received file. The password is asked for', sub)
    item.add_argument('file')
    item.add_argument('--password-stdin', action='store_true', help=tr('прочитать пароль из стандартного ввода', 'read the password from standard input'))
    item.add_argument('--keep', action='store_true', help=tr('сохранить ключи и файлы', 'save the keys and files'))
    item.add_argument('--allow-unverified', action='store_true', help=tr('сохранить и неподтверждённые файлы', 'save unverified files too'))
    item.add_argument('--mine', action='store_true', help=tr('файл с моего старого компьютера: взять и настройки с подписками',
                                                             'the file is from my old computer: take its choices and subscriptions too'))

    sub = group('sharing', 'поделиться своим интернетом с близким', 'share your internet with someone close')
    item = command('start', 'показать условия и делиться до Ctrl+C', 'show the terms and share until Ctrl+C', sub)
    item.add_argument('--limit-mb', type=int, default=5000, help=tr('трафик в сутки', 'traffic per day'))
    item.add_argument('--days', type=int, default=30)
    item.add_argument('--guests', type=int, default=1)
    item.add_argument('--yes', action='store_true', help=yes)
    item.add_argument('--agree', action='store_true', help=tr(
        'делиться, хотя вы выбрали скрывать свой адрес', 'share although you have chosen to hide your address'))
    command('add', 'новое приглашение вместо отозванного', 'a new invitation in the place of a revoked one', sub).add_argument(
        '--name', help=tr('имя гостя', 'name of the guest'))
    command('stop', 'перестать делиться', 'stop sharing', sub)
    command('status', 'показать гостей', 'show the guests', sub)
    command('invite', 'показать приглашение гостя', 'show the invitation of a guest', sub).add_argument('guest')
    command('revoke', 'отозвать приглашение', 'revoke an invitation', sub).add_argument('guest')

    item = command('public', 'найти публичные серверы', 'find public servers')
    item.add_argument('--restore', action='store_true', help=tr('вернуть удалённые серверы', 'bring removed servers back'))
    item.add_argument(
        '--agree', action='store_true', help=tr('понимаю риск и не буду вводить пароли', 'I understand the risk and will not enter passwords'))
    item = command('tor', 'запустить установленный Tor до Ctrl+C', 'run the installed Tor until Ctrl+C')
    item.add_argument('--country', help=tr('страна выхода, например DE', 'exit country, for example DE'))
    item.add_argument('--approve', action='store_true', help=tr('принять обновлённый Tor', 'accept a Tor that was updated'))
    item.add_argument('--install', action='store_true', help=tr('скачать Tor, если его нет', 'download Tor if it is missing'))
    item.add_argument('--auto', action='store_true', help=tr('подобрать мосты для этой сети', 'choose the bridges for this network'))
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
    item.add_argument('--refresh', action='store_true', help=tr('скачать общую сводку', 'download the shared summary'))
    item.add_argument('--suggest', action='store_true', help=tr('что чаще работает у этого оператора', 'what works more often with this operator'))
    item.add_argument('--output', metavar='FOLDER', help=tr('сохранить отчёт в файл', 'save the report to a file'))
    service_commands.add_parsers(command, group)
    service_leave.add_parsers(command, group)
    service_vault.add_parsers(command, group)
    return parser


# Commands ----------------------------------------------------------------------

def _add(args):
    text = private_input(args.file, tr('Вставьте ключи и нажмите Ctrl+D.', 'Paste the keys and press Ctrl+D.'))
    if service_openvpn.openvpn.looks(text):
        return service_openvpn.add(args, text)
    with Client(args) as client:
        reply, failed = client.act('add', text=text, kind=args.kind), []
        if reply['detecting']:
            found = client.wait_here(reply['detecting'])
            reply['added'] += found['added']
            reply['skipped'] += found['unknown']
        for ident in reply['subscriptions']:
            try:
                reply['added'] += client.job('refresh', id=ident)['added']
            except Failed as exc:
                failed.append(dict(id=ident, code=exc.code))
        lines = [tr(f'Добавлено ключей: {reply["added"]}. Уже были: {reply["duplicates"]}.',
                    f'Keys added: {reply["added"]}. Already saved: {reply["duplicates"]}.')]
        lines += [tr(f'Строка {row["line"] or "?"}: {say(TEXT, row["code"])}',
                     f'Line {row["line"] or "?"}: {say(TEXT, row["code"])}') for row in reply['skipped'][:20]]
        lines += [f'{row["id"]}: {say(TEXT, row["code"])}' for row in failed]
        checked = None
        if args.check:
            try:
                checked = client.job('proxies.check')
                lines += service_commands.proxy_rows(checked)
            except Failed as exc:
                if exc.code != 'no_nodes':
                    raise
        client.show(dict(added=reply['added'], duplicates=reply['duplicates'], skipped=reply['skipped'], failed=failed,
                         **({'checked': checked} if checked else {})), *lines)


def _subscribe(args):
    url = private_input(args.file, tr('Вставьте адрес подписки и нажмите Ctrl+D.', 'Paste the subscription address and press Ctrl+D.'))
    with Client(args) as client:
        result = client.job('subscribe', url=url.strip())
        client.show(result, tr(f'Ключей в подписке: {result["total"]}, новых: {result["added"]}.',
                               f'Keys in the subscription: {result["total"]}, new: {result["added"]}.'))


def _rows(state):
    current = (state['session']['current'] or {}).get('id')
    for row in state['nodes']:
        last = row['last']
        mark = '*' if row['id'] == current else '-' if not row['enabled'] else ' '
        health = tr('не проверен', 'not checked') if last is None else latency(last['latency_ms']) if last['ok'] else last['code']
        source = tr(', публичный', ', public') if row['source'] == 'public' else ''
        place = f'  {row["country"]}' if row['country'] and row['country'] not in row['name'] else ''
        if row['other_country']:
            place += tr(f' (обещали {row["promised"]})', f' (promised {row["promised"]})')
        yield (f'{mark} {row["id"]}  {health or "ok":>12}  {row["kind"]}/{row["transport"]}/{row["security"]}{source}  '
               f'{row["name"]}{place}')


def _list(args):
    with Client(args) as client:
        state = client.act('state')
        lines = [*_rows(state)] or [say(TEXT, 'no_nodes')]
        for row in state['subscriptions']:
            error = f', {say(TEXT, row["error"])}' if row['error'] else ''
            lines.append(tr(f'Подписка {row["id"]}  {row["host"]}: ключей {row["count"]}{error}',
                            f'Subscription {row["id"]}  {row["host"]}: {row["count"]} keys{error}'))
        client.show(dict(nodes=state['nodes'], subscriptions=state['subscriptions']), *lines)


def _test(args):
    with Client(args) as client:
        _component(client, args)
        result = client.job('test', ids=args.id or None)
        state = client.act('state')
        rows = [row for row in state['nodes'] if not args.id or row['id'] in args.id]
        client.show(dict(result, nodes=rows), *_rows(dict(state, nodes=rows)),
                    tr(f'Работают: {result["ok"]}, не отвечают: {result["failed"]}.',
                       f'Working: {result["ok"]}, not answering: {result["failed"]}.'))
        return 0 if result['ok'] else 1


def _remove(args):
    with Client(args) as client:
        reply = client.act('remove', ids=args.id)
        client.show(dict(removed=reply['removed']), tr(f'Удалено ключей: {reply["removed"]}.', f'Keys deleted: {reply["removed"]}.'))


def _component(client, args):
    """The core is downloaded only after an explicit yes."""
    core = client.act('state')['core']
    if core['installed']:
        return
    archive = getattr(args, 'archive', None)
    if not archive and not getattr(args, 'install', False) and core['download_bytes']:     # Nothing: it is in the package.
        size = round(core['download_bytes'] / 1e6)
        if client.json or not sys.stdin.isatty():
            raise Failed('core_missing')
        agree(args, tr(f'Скачать компонент Mihomo с GitHub, {size} МБ?', f'Download the Mihomo component from GitHub, {size} MB?'))
    client.job('core.install', confirm=True, archive=archive)


def _turn(state, args):
    """The id of the next server for `--change-every`: the one after the current one that has not failed."""
    wanted = None if args.found == args.own else 'public' if args.found else 'personal'
    rows = [row for row in state['nodes'] if row['enabled'] and wanted in (None, row['source'])]
    ids, current = [row['id'] for row in rows], (state['session']['current'] or {}).get('id')
    if current in ids:
        rows = rows[ids.index(current) + 1:] + rows[:ids.index(current)]
    return next((row['id'] for row in rows if row['last'] and row['last']['ok']), None)


PASSWORD = 'PROXY_WORKBENCH_VPN_PASSWORD'


def _listen(args):
    """The port and the password for other devices, or None. A password never comes from an argument."""
    if args.listen is None:
        return None
    port(args.listen)
    password = secret(args.password_file, '') if args.password_file else os.environ.get(PASSWORD, '')
    if not password and sys.stdin.isatty() and not args.json:
        password = secret(None, tr('Пароль для устройств сети:', 'Password for the devices of the network:'))
    if not password:
        raise Failed('lan_needs_password')
    return dict(port=args.listen, password=password)


def _reachable(args, saved):
    """The TCP ports that stay reachable. Raises when the person would lose the way he has come in by."""
    device = saved['device'] if args.device is None else args.device
    closed = saved['kill_switch'] if args.kill_switch is None else args.kill_switch
    if not device:
        return []
    ports = remote_access.kept([port(item) for item in args.open_port or ()], closed)
    if closed and not args.json and sys.platform == 'linux':
        shown = ', '.join(map(str, ports))
        print(tr(f'Вход на этот компьютер остаётся открытым: порт {shown}. Его ответы идут мимо VPN.',
                 f'The way into this computer stays open: port {shown}. Its answers go past the VPN.') if ports else
              tr('Сервер SSH здесь не найден, и из интернета на этот компьютер будет не войти. Если вход нужен, назовите '
                 'порт: --open-port 22',
                 'No SSH server was found here, and nobody will get into this computer from the internet. If you need a way '
                 'in, name its port: --open-port 22'), file=sys.stderr, flush=True)
    return ports


def _service(args):
    """Print the unit. The words are those of `up`, so what was tried by hand is what the service does."""
    if sys.platform != 'linux':
        raise Failed('linux_required')
    if args.listen is not None and not args.password_file:
        raise Failed('lan_needs_password')          # The service has nobody to ask.
    if args.try_minutes is not None:
        raise Failed('try_is_for_up')
    for item in (args.listen, *(args.open_port or ())):
        if item is not None:
            port(item)                              # A service with a wrong word would only fail again and again.
    words = server_unit.words(args.words)
    with Client(args) as client:
        state = client.act('state')
        device = state['options']['device'] if args.device is None else args.device
        if device and server_unit.user() is not None:
            raise Failed('unit_needs_root')         # The keys and the SSH port of another account would be the wrong ones.
        if not (state['nodes'] or args.auto or args.found or args.desync):
            raise Failed('no_nodes')
        ports = _reachable(args, state['options'])
        words += [word for port in ports if port not in (args.open_port or ()) for word in ('--open-port', str(port))]
        text = server_unit.unit(words, data=client.data, device=device, user=None if device else server_unit.user())
        if client.json:
            return client.show(dict(name=server_unit.NAME, unit=text))
        print(text, end='', flush=True)
        notes = server_unit.steps(words)
        if not state['core']['installed'] and not args.install:
            notes.insert(0, tr('Сначала установите компонент: proxy-workbench unblock install',
                               'Install the component first: proxy-workbench unblock install'))
        print('\n' + '\n'.join(notes), file=sys.stderr, flush=True)


def _up(args):
    if args.try_minutes is not None and not .05 <= args.try_minutes <= 1440:
        raise Failed('invalid_try_minutes')
    listen = _listen(args)
    if args.change_every is not None and not (.05 <= args.change_every <= 1440 and not args.node and not args.chain):
        raise Failed('invalid_minutes')
    project_sign.banner()
    if args.only_app and args.apps_mode == 'direct':
        raise Failed('invalid_option')
    options = dict(mode=args.mode, strategy='manual' if args.node else args.strategy, domains=args.site,
                   direct_domains=args.direct, chain=[item.strip() for item in args.chain.split(',')] if args.chain else None,
                   system_proxy=args.system_proxy, kill_switch=args.kill_switch, allow_public=args.allow_public,
                   use_desync=args.desync, must_open=[*(args.must_open or ()), *(args.services or ())] or None,
                   device=args.device, apps_mode='only' if args.only_app else args.apps_mode,
                   direct_apps=args.only_app,
                   hide_address=args.hide_address, remember=False)
    if args.found and args.own:             # One's own first, in the order of the list. Strangers only when all are gone.
        options.update(strategy='fallback', allow_public=True)
    elif args.found:
        options.update(only='found', allow_public=True)
    elif args.own:
        options.update(allow_public=False)
    with Client(args, control=True) as client:
        state = client.act('state')
        nodes, ports = state['nodes'], _reachable(args, state['options'])
        if args.change_every and state['options']['shield'] == 'tor':
            raise Failed('shield_on')           # There is no other server to go to, and nothing would change.
        options.update(answer_ports=[str(port) for port in ports] or None, listen=listen)
        if not nodes and not args.desync and not args.found and not args.auto:
            raise Failed('no_nodes')
        _component(client, args)
        if args.found:
            service_commands.stranger(client, args)
            if not any(row['group'] == 'found' for row in nodes):
                client.job('proxies.use', consent=True)
        named = [row for row in nodes if row['id'] in (args.node, *(options['chain'] or ()))]
        if any(row['source'] == 'public' for row in named) and not (
                args.allow_public or client.act('state')['options']['allow_public'] and args.allow_public is None):
            service_commands.stranger(client, args)     # Without the consent another server would be taken in silence.
            options.update(allow_public=True)
        if args.node:
            client.act('select', id=args.node)
        before = frozenset(json.dumps(row) for row in client.act('state')['events'])
        seen, shown, whole, climbed, noted, due, far = set(before), None, False, [], False, None, None
        auto_job = None
        if args.auto:
            if args.own and not args.found:     # Only the own servers were asked for, also when `--agree` stands beside it.
                args.agree = False
            elif not args.agree and not client.json and sys.stdin.isatty():
                with suppress(Failed):          # A no leaves the ways without strangers.
                    service_commands.stranger(client, args)
                    args.agree = True
            wanted = ('system_proxy', 'must_open', 'device', 'kill_switch', 'hide_address', 'remember', 'apps_mode',
                      'direct_apps', 'answer_ports', 'listen')
            more = dict(use_tor=args.tor, use_warp=args.accept_warp_terms)
            auto_job = client.act('auto.start', allow_public=args.agree, **{name: options[name] for name in wanted},
                                  **{name: value for name, value in more.items() if value is not None}).get('job')
        else:
            client.act('start', **options)

        def computer(session):
            """Say what has just changed in the settings of the computer."""
            nonlocal whole
            if bool(session['system_proxy']) == whole:      # None while the system is still being asked.
                return
            whole = bool(session['system_proxy'])
            if not client.json:
                print(tr(f'Настройки прокси этого компьютера изменены на 127.0.0.1:{session["port"]}. '
                         'Прежние вернутся при отключении.',
                         f'The proxy settings of this computer were changed to 127.0.0.1:{session["port"]}. '
                         'The previous ones return when you disconnect.') if whole else
                      tr('Прежние настройки прокси компьютера возвращены.',
                         'The previous proxy settings of the computer are back.'), flush=True)

        end = None if args.try_minutes is None else time.monotonic() + args.try_minutes * 60

        def alive(state):
            if end is not None and time.monotonic() >= end:
                raise KeyboardInterrupt             # The same way back as Ctrl+C.
            return state['session']['running'] or any(
                row['action'] == 'auto.start' and row['state'] == 'running' for row in state['jobs'])

        def tick(state):
            nonlocal shown, climbed, due, noted, far
            session = state['session']
            if args.change_every and session['phase'] == 'connected':
                due = due or time.monotonic() + args.change_every * 60
                if time.monotonic() >= due:
                    due = None
                    if state['shield']['level'] != 'one':       # One server would be less than the chosen protection.
                        with suppress(Failed):
                            client.act('countries.other')
                    elif ident := _turn(state, args):
                        with suppress(Failed):      # The list has just changed. The next turn takes the new one.
                            client.act('select', id=ident)
            steps = [(row['way'], row['state'], row['code']) for row in state['auto']['steps']]
            for way, status, code in steps:
                if (way, status, code) not in climbed and status != 'waiting' and not client.json:
                    print('  ' + service_commands.step(way, status, code), flush=True)
            climbed = steps
            if (line := service_commands.progress(state['auto']['steps'])) != far and not client.json:
                far = line                      # Tor takes a minute or two. A line now and then says that it goes on.
                if line:
                    print('    ' + line, flush=True)
            now = session['phase'], (session['current'] or {}).get('id'), bool(session['system_proxy']), session['code']
            for row in state['events']:
                if json.dumps(row) not in seen:
                    seen.add(json.dumps(row))
                    if row['code'].startswith('system_proxy') and not client.json:
                        shown_code = _precise_code(row['code'], row.get('reason'))
                        print(say(TEXT, shown_code) + f' ({row.get("reason") or row["code"]})', flush=True)
                    elif row['code'] in ('entry_blocked', 'entry_down', 'exit_down', 'name_rejected', 'whitelist_off') \
                            and not client.json:
                        print(say(STEPS, row['code']) + ' proxy-workbench unblock relay status', flush=True)
                    elif row['code'] == 'site_stopped_opening' and not client.json:
                        print(tr(f'{row["site"]} перестал открываться, пробую другой сервер.',
                                 f'{row["site"]} stopped opening, trying another server.'), flush=True)
                    elif row['code'] == 'local_helper_needs_bypass' and not client.json:
                        print(f'{row["name"]}: {say(TEXT, row["code"])}', flush=True)
                    elif row['code'] == 'proxies_running_low' and not client.json:
                        print(tr('Рабочих прокси почти не осталось. Найти новые: unblock proxies find',
                                 'Few working proxies are left. Find new ones: unblock proxies find'), flush=True)
            if now == shown:
                return
            shown = now
            line = say(PHASES, session['phase'])
            if session['phase'] == 'connected' and session['current']:
                line += f': {session["current"]["name"]} {latency(session["current"]["latency_ms"])}'.rstrip()
            lines = [line, *([say(TEXT, 'auth')] if session['code'] == 'auth' else [])]
            if session['phase'] == 'connected' and session['address_hidden'] is False:
                lines.append(tr('Сайты видят ваш настоящий адрес. Нужен другой: up --auto --hide-address',
                                'Sites see your real address. For another one: up --auto --hide-address'))
            if session['phase'] == 'connected':
                address = f'127.0.0.1:{session["port"]}'
                if listen:
                    if session['port'] != listen['port']:
                        _off(client)
                        raise Failed('listen_port_taken')
                    lines.append(tr(f'Прокси для устройств этой сети: адрес этого компьютера, порт {listen["port"]}, HTTP или SOCKS5, '
                                    'имя workbench и ваш пароль. Пароль идёт по сети без шифрования.',
                                    f'Proxy for devices of this network: the address of this computer, port {listen["port"]}, HTTP or SOCKS5, '
                                    'user workbench and your password. The password crosses the network unencrypted.'))
                lines.append(tr(f'Прокси для программ на этом компьютере: {address}, HTTP или SOCKS5. Отключиться: Ctrl+C.',
                                f'Proxy for programs on this computer: {address}, HTTP or SOCKS5. Disconnect: Ctrl+C.'))
                if not noted and any(row.get('service') for row in session['checks']):
                    noted = True
                    lines += [tr(*ai_services.NOTES[name]) for name in ('address', 'terms')]
            client.show(dict(session=session), *lines)
            computer(session)
            if session['phase'] == 'connected' and not client.json:
                project_sign.thank(client.data)

        try:
            state = hold(client, alive, lambda: _off(client), tick)
        finally:
            if args.change_every:           # The next connection chooses by itself again.
                with suppress(Failed):
                    client.act('select', id='auto')
        if state is not None:
            if code := state['session']['code']:
                events = [row for row in state['events'] if row['code'] == code]
                if (rows := state['session']['checks']) and not client.json:
                    print('\n'.join(service_commands.checks(rows)), file=sys.stderr, flush=True)
                own = [row['id'] for row in named if row['source'] == 'personal']
                if code in ('no_working_node', 'auth', 'node_unavailable') and not args.found and (own or not named):
                    service_commands.why(client, own)
                raise Failed(code, events[-1].get('reason') if events else None)
            if auto_job and (failed := next((row for row in state['jobs'] if row['id'] == auto_job
                                             and row['state'] == 'failed' and row.get('code')), None)):
                raise Failed(failed['code'], failed.get('reason'))
        session = client.act('state')['session']
        computer(session)
        client.show(dict(session=session), say(PHASES, 'stopped'))


def _off(client):
    client.act('stop')
    end = time.monotonic() + 60
    while True:
        try:
            session = client.act('state')['session']
            if not session['running'] or time.monotonic() >= end:
                return session
        except Failed as exc:               # The other process has disconnected and is ending. Then this one answers itself.
            if exc.code != 'disabled' or time.monotonic() >= end:
                raise
        pause()


def _down(args):
    with Client(args) as client:
        if not client.act('state')['session']['running']:
            return client.show(dict(session=client.act('state')['session']), tr('Подключения нет.', 'There is no connection.'))
        client.show(dict(session=_off(client)), say(PHASES, 'stopped'))


def _install(args):
    with Client(args) as client:
        result = client.job('core.install', confirm=True, archive=args.file)
        client.show(result, tr(f'Компонент Mihomo {result["version"]} установлен.', f'The Mihomo component {result["version"]} is installed.'))


def _recover(args):
    with Client(args) as client:
        result = client.job('recover', keep=args.keep)
        client.show(result, {
            'restored': tr('Прежние настройки возвращены.', 'The previous settings are back.'),
            'released': tr('Нынешние настройки оставлены как есть.', 'The current settings were left as they are.'),
        }.get(result['state'], tr('Возвращать нечего.', 'There is nothing to give back.')))


def _tripkit(args):
    with Client(args) as client:
        if args.what == 'verify':
            password = None
            if args.password_stdin:
                password = secret(None, tr('Пароль (Enter, если его нет):', 'Password (Enter if there is none):'))
            reply = client.act('tripkit.verify', path=args.path, password=password or None)
            return client.show(
                {key: value for key, value in reply.items() if key != 'ok'},
                tr(f'Набор проверен ({reply["country"]}, файлов: {reply["files_checked"]}).',
                   f'Kit verified ({reply["country"]}, files: {reply["files_checked"]}).'),
            )
        common = dict(country=args.country, platforms=args.platform, iphone=not args.no_iphone,
                      format=args.format, language=args.lang, pack=args.pack)
        if args.what == 'plan':
            reply = client.act('tripkit.plan', **common)
            lines = [
                tr(f'Страна: {reply["country"]}, формат: {reply["format"]}, всего: {reply["total_bytes"]} Б, '
                   f'к загрузке: {reply["download_bytes"]} Б ({"точно" if reply["exact"] else "оценка"})',
                   f'Country: {reply["country"]}, format: {reply["format"]}, total: {reply["total_bytes"]} B, '
                   f'to download: {reply["download_bytes"]} B ({"exact" if reply["exact"] else "estimate"})'),
                *(f'  - {row["name"]}: {row["bytes"]} B' for row in reply['items']),
            ]
            return client.show({key: value for key, value in reply.items() if key != 'ok'}, *lines)
        consent = args.yes
        if not consent and sys.stdin.isatty() and not client.json:
            prompt = (
                tr('Собрать набор из файла .pwpack? [y/N]: ', 'Build the kit from the .pwpack file? [y/N]: ')
                if args.pack else
                tr('Скачать файлы и собрать набор? [y/N]: ', 'Download files and build the kit? [y/N]: ')
            )
            answer = input(prompt)
            consent = answer.strip().lower() in ('y', 'yes', 'д', 'да')
        reply = client.act('tripkit.build', consent=consent, **common)
        lines = [
            tr(f'Готово: {reply["path"]} ({reply["size"]} Б, серверов: {reply["servers"]})',
               f'Ready: {reply["path"]} ({reply["size"]} B, servers: {reply["servers"]})'),
            tr(f'Пароль от .pwopen: {reply["password"]}. Сохраните его отдельно.',
               f'Password for .pwopen: {reply["password"]}. Keep it separately.'),
        ]
        return client.show({key: value for key, value in reply.items() if key != 'ok'}, *lines)


def _handoff(args):
    with Client(args) as client:
        if args.what == 'create':
            reply = client.act('handoff.create', ids=args.id, files=args.file, components=args.component, days=args.days)
            lines = [tr(f'Файл: {reply["path"]}', f'File: {reply["path"]}')]
            if reply['password']:
                lines.append(tr(f'Пароль: {reply["password"]}. Передайте его отдельно от файла.',
                                f'Password: {reply["password"]}. Pass it on separately from the file.'))
            if reply['skipped']:
                lines.append(tr(f'Не вошли ключи, которые работают только на этом компьютере: {len(reply["skipped"])}.',
                                f'Left out, because they work only on this computer: {len(reply["skipped"])}.'))
            return client.show({key: value for key, value in reply.items() if key != 'ok'}, *lines)
        if args.what == 'join':
            texts = private_input(args.file, tr('Вставьте тексты кодов и нажмите Ctrl+D.', 'Paste the texts of the codes and press Ctrl+D.')).split()
            password = secret(args.password_file, '') if args.password_file else None
            reply = client.act('handoff.join', texts=texts, password=password)
            return client.show({key: value for key, value in reply.items() if key != 'ok'}, tr(
                f'Добавлено ключей: {reply["added"]}. Уже были: {reply["duplicates"]}.', f'Keys added: {reply["added"]}. Already saved: {reply["duplicates"]}.'))
        password = None
        if args.password_stdin or sys.stdin.isatty() and not client.json:
            password = secret(None, tr('Пароль (Enter, если его нет):', 'Password (Enter if there is none):'))
        reply = client.act('handoff.open', path=args.file, password=password or None, keep=args.keep,
                           allow_unverified=args.allow_unverified, mine=args.mine or None)
        lines = [f'{row["name"]}  {row["status"]}' for row in reply['files']]
        lines.append(tr(f'Ключей: {len(reply["nodes"])}', f'Keys: {len(reply["nodes"])}'))
        lines += service_leave.about_moving(reply, args)
        lines += reply.get('saved', ())
        client.show({key: value for key, value in reply.items() if key != 'ok'}, *lines)


def _status(args):
    with Client(args) as client:
        state = client.act('state')
        session, lines = state['session'], []
        current = session['current'] or {}
        lines.append(' '.join(filter(None, (say(PHASES, session['phase']), current.get('name'), latency(current.get('latency_ms'))))))
        if session['running'] and session['port']:
            lines.append(tr(f'Адрес: 127.0.0.1:{session["port"]}. ', f'Address: 127.0.0.1:{session["port"]}. ') + (
                tr('Через подключение идёт весь компьютер (VPN).', 'The whole computer uses the connection (VPN).') if session.get('device') else
                tr('Через подключение идут браузер и программы, которые берут прокси из системы.',
                   'The browser and programs that take the proxy of the system use the connection.') if session['system_proxy'] else
                tr('Через подключение идут только программы, где указан этот адрес.',
                   'Only programs with this address in their settings use the connection.')))
            lines.append(tr(f'Получено {session["down"]} байт, отправлено {session["up"]} байт',
                            f'Received {session["down"]} bytes, sent {session["up"]} bytes'))
        lines += [f'{name}: {tool.get("port") or tr("работает", "running")}' for name, tool in state['tools'].items() if tool.get('running')]
        if state['recovery']:
            lines.append(say(TEXT, 'recovery_pending'))
        public = sum(row['source'] == 'public' for row in state['nodes'])
        lines.append(tr(f'Ключей: {len(state["nodes"]) - public}', f'Keys: {len(state["nodes"]) - public}')
                     + (tr(f', публичных серверов: {public}', f', public servers: {public}') if public else ''))
        client.show({key: value for key, value in state.items() if key not in ('ok', 'nodes', 'subscriptions')}, *lines)


def _diagnose(args):
    if bool(args.host) == args.whitelist:
        raise Failed('site_or_whitelist' if args.host else 'invalid_domain')
    with Client(args) as client:
        if args.whitelist:
            result = client.job('whitelist.check', country=args.country)
            return client.show(result, say(FINDINGS, 'whitelist_only') if result['active'] else tr(
                'Белого списка в этой сети нет.', 'This network has no approved list.'))
        result = client.job('diagnose', host=args.host, country=args.country, agree=args.agree)
        lines = [say(FINDINGS, result['code'])]
        if result.get('redirect'):
            lines.insert(0, tr(f'Сайт ведёт на {result["redirect"]}, вывод о нём.',
                               f'The site leads to {result["redirect"]}, the verdict is about it.'))
        lines += ['- ' + say(ADVICE, row['action']) for row in result['advice']]
        if cert := result.get('certificate'):
            lines.append(cert['advice'])
        if url := result.get('ooni_url'):
            lines.append('OONI: ' + url)
        client.show(result, *lines, tr(f'Уверенность: {result["confidence"]}', f'Confidence: {result["confidence"]}'))


def _desync(args):
    if args.what == 'find':
        with Client(args) as client:
            result = client.job('desync.find', host=args.host, agree=args.agree)
            text = {'direct': ('Сайт открывается и так.', 'The site opens as it is.'),
                    'found': (f'Способ найден: {result["strategy"]}. Включить: proxy-workbench unblock desync run',
                              f'Found a way: {result["strategy"]}. Turn it on: proxy-workbench unblock desync run')}
            client.show(result, tr(*text.get(result['code'], ('Ни один способ не помог. Нужен сервер.', 'No way worked. A server is needed.'))))
            return 0 if result['code'] in text else 1
    return foreground(args, 'desync', lambda client: client.act('desync.start', strategy=args.strategy, agree=args.agree), lambda reply: tr(
        f'Прокси для программ: 127.0.0.1:{reply["port"]}. Остановить: Ctrl+C.',
        f'Proxy for programs: 127.0.0.1:{reply["port"]}. Stop: Ctrl+C.'))


def _telegram(args):
    return foreground(args, 'telegram', lambda client: client.act('telegram.start', agree=args.agree), lambda reply: tr(
        f'Откройте ссылку на этом компьютере, пока программа работает:\n{reply["link"]}\nОстановить: Ctrl+C.',
        f'Open the link on this computer while the program is running:\n{reply["link"]}\nStop: Ctrl+C.'))


def _server(args):
    with Client(args) as client:
        if args.what == 'key':
            made = client.act('server.create_key')
            return client.show({name: made[name] for name in ('path', 'public', 'command')},
                               tr('Заказываете сервер? Вставьте эту строку в поле «SSH-ключ»:',
                                  'Ordering a server? Paste this line into its "SSH key" field:'), made['public'],
                               tr('Сервер уже есть? Вставьте эту команду в его консоль в панели хостинга:',
                                  'The server is already there? Paste this command into its console in the hosting panel:'), made['command'],
                               tr(f'Затем: --identity {made["path"]}', f'Then: --identity {made["path"]}'))
        if args.what == 'host-key':
            result = client.job('server.host_key', host=args.host, ssh_port=args.ssh_port)
            return client.show(result, result['host_key'], tr(f'Отпечаток: {result["fingerprint"]}. Сверьте его с панелью хостинга.',
                                                              f'Fingerprint: {result["fingerprint"]}. Compare it with the hosting panel.'))
        if args.what == 'status':
            return client.show(client.job('server.status'), tr('Сервер работает.', 'The server works.'))
        if args.what == 'remove':
            agree(args, tr('Убрать с сервера всё, что установило приложение?', 'Remove everything the application installed on the server?'))
            return client.show(client.job('server.remove'), tr('Убрано.', 'Removed.'))
        shown = client.act('server.preview', host=args.host, user=args.user, ssh_port=args.ssh_port, identity=args.identity,
                           host_key=args.host_key, cover=args.cover, domain=args.domain, hysteria=not args.no_hysteria)
        lines = ['- ' + line for line in shown['changes']] or [tr('Менять нечего.', 'There is nothing to change.')]
        if args.what == 'preview':
            return client.show(dict(changes=shown['changes'], warnings=shown['warnings'], fingerprint=shown['fingerprint']), *lines)
        if not client.json:
            print('\n'.join(lines), flush=True)
        agree(args, tr('Выполнить эти изменения?', 'Make these changes?'))
        result = client.job('server.install', confirm=shown['confirm'])
        client.show(result, tr(f'Готово. Добавлено ключей: {result["nodes"]}.', f'Done. Keys added: {result["nodes"]}.'))


def _screen(client, screen):
    """One step of the wizard: what was found, what to do and which buttons there are."""
    lines = [say(TEXT, screen['problem'])] if screen.get('problem') else []
    lines += [say(STEPS, screen['code']), *('- ' + say(STEPS, code) for code in screen['todo'])]
    for name, value in screen['data'].items():
        if name == 'warnings':
            lines += ['! ' + say(STEPS, code) for code in value]
        elif type(value) in (str, int) or type(value) is list and value and type(value[0]) is str:
            lines.append(f'  {name}: {value if type(value) is not list else ", ".join(value)}')
    for change in screen['data'].get('changes', ()):
        lines.append('  + ' + ' '.join(str(change[key]) for key in ('action', 'path', 'name', 'command') if change.get(key)))
    for button in filter(None, [screen['button'], *screen['more']]):
        lines.append(f'{say(STEPS, button["label"])}: relay ' + ' '.join(_button(button)))
    if task := screen['data'].get('task'):      # Without it there is nothing to send to the phone.
        lines += [tr('Отправьте это задание личным сообщением:', 'Send this task in a private message:'), task['link']]
    client.show(dict(entry=screen), *lines)


def _button(button):
    if button['action'] == 'connect':
        return ['use']
    if button['action'] == 'set_exit':          # A key never goes on the command line.
        return ['step', 'set_exit', '--node ID']
    given = [f'--set {name}={str(value).lower() if type(value) is bool else value}'
             for name, value in button['values'].items() if name not in button['needs']]
    return ['step', button['action'], *(f'--set {name}=…' for name in button['needs']), *given]


def _relay(args):
    with Client(args) as client:
        if args.what == 'status':
            return _screen(client, client.act('entry.state')['entry']['step'])
        if args.what == 'step':
            values = dict(item.partition('=')[::2] for item in args.set)
            if 'link' in values:
                raise Failed('key_in_argument')
            for name, value in values.items():
                values[name] = int(value) if name == 'port' and value.isdigit() else dict(
                    true=True, false=False).get(value.lower(), value)
            if args.name == 'accept_phone_result' and 'text' not in values:
                values['text'] = private_input(None, tr('Вставьте ответ телефона и нажмите Ctrl+D.', 'Paste the answer of the phone and press Ctrl+D.')).strip()
            if args.node:
                values['id'] = args.node
            elif args.name == 'set_exit':
                values['link'] = private_input(None, tr('Вставьте ключ сервера за границей и нажмите Ctrl+D.',
                                                 'Paste the key of the server abroad and press Ctrl+D.')).strip()
            screen = client.job('entry.act', step=args.name, values=values)
            _screen(client, screen)
            return 1 if screen['problem'] else 0
        if args.what == 'answer':
            task = private_input(None, tr('Вставьте задание и нажмите Ctrl+D.', 'Paste the task and press Ctrl+D.')).strip()
            target = client.act('entry.task', task=task)['target']
            if target and not client.json:
                print(tr(f'Будет проверен адрес {target["address"]}:{target["port"]}.',
                         f'The address {target["address"]}:{target["port"]} will be checked.'), file=sys.stderr, flush=True)
            result = client.job('entry.answer_task', task=task)
            return client.show(result, result['answer'])
        reply = client.act('entry.use')
        client.show(dict(ids=reply['ids']), tr('Серверы и правила сохранены. Подключиться: proxy-workbench unblock up',
                                               'The servers and rules are saved. Connect: proxy-workbench unblock up'))


def _share(args):
    try:
        return _to_phone(args)
    except Failed as exc:
        if exc.code == 'public_nodes_need_consent':     # The same yes, and here `--agree` gives it.
            raise Failed('consent_required') from None
        raise


def _to_phone(args):
    if args.wifi:
        return _shown(args, 'wifi', lambda client: client.act('share.wifi', minutes=args.minutes, accept_public=args.accept_public),
                      tr('Откройте код камерой iPhone в этой же сети Wi-Fi. Первый телефон, который его откроет, и получит доступ.',
                         'Open the code with the camera of the iPhone in the same Wi-Fi. The first phone that opens it gets the access.'))
    if args.dns:
        return _shown(args, 'page', lambda client: client.act('share.dns_page', resolver=args.dns, minutes=args.minutes),
                      tr('Откройте код камерой iPhone. Сайт предупредит о сертификате: это ваш компьютер.',
                         'Open the code with the camera of the iPhone. The browser warns about the certificate: it is your computer.'))
    named = args.id or args.group or args.subscription
    group = args.group if named else 'strangers' if args.updates else 'own'
    chosen = dict(ids=args.id, group=group, country=args.country)

    def asked(client):
        if args.agree:
            client.act('share.agree', consent=True)
        return client
    if args.page or args.updates:
        return _shown(args, 'feed' if args.updates else 'page', lambda client: asked(client).act(
            'share.page', **chosen, client=args.client, subscription=args.subscription, updates=args.updates,
            minutes=args.minutes, accept_public=args.accept_public),
            tr('Откройте код камерой телефона в этой же сети Wi-Fi. Сайт предупредит о сертификате: это ваш компьютер.',
               'Open the code with the camera of the phone in the same Wi-Fi. The browser warns about the certificate: it is your computer.'))
    with Client(args) as client:
        if args.clients:
            rows = client.act('share.clients')['clients']
            return client.show(dict(clients=rows), *(f'{row["id"]:24} {row["platform"]:8} {row["name"]}  {row["install_url"]}' for row in rows))
        if args.find:
            if not args.agree:
                raise Failed('consent_required')
            found = client.job('share.find', consent=True)
            return client.show(found, tr(f'Рабочих чужих серверов: {found["count"]}.', f'Working servers of strangers: {found["count"]}.'), tr(
                'Показать их телефону: proxy-workbench unblock share --group strangers --page',
                'Show them to the phone: proxy-workbench unblock share --group strangers --page'))
        if args.advise or not named and not args.client:        # keys are not printed without a question about them
            rows = asked(client).act('share.advise', **chosen)['clients']
            return client.show(dict(clients=rows), *(
                f'{row["id"]:14} {row["name"]:14} ' + tr(f'ключей: {row["count"]}', f'keys: {row["count"]}') + f'  {row["url"]}' for row in rows),
                tr('Показать телефону код и страницу: добавьте --page', 'Show a code and a page to the phone: add --page'))
        if not args.client and args.id:
            raise Failed('unknown_client')
        reply = asked(client).act('share', **chosen, client=args.client, subscription=args.subscription)
        text = (reply['file'] or {}).get('content') or '\n'.join(reply['links'] or ())
        if not text:
            raise Failed((reply['skipped'] or [{'code': 'unsupported_node'}])[0]['code'])
        if args.output:
            _write(Path(args.output).expanduser(), text, (reply['file'] or {}).get('encoding'))
            return client.show(dict(path=args.output, skipped=reply['skipped']), args.output)
        client.show({key: value for key, value in reply.items() if key != 'ok'}, text.rstrip('\n'))


def _shown(args, tool, start, text):
    """A code for the camera of the phone, until the delivery, the end of the time or Ctrl+C."""
    from ..sharing.share import qr_matrix
    stop = dict(page='share.page_stop', wifi='share.wifi_stop', feed='share.updates_stop')[tool]
    with Client(args, control=True) as client:
        reply = start(client)
        lines = [*(_picture(qr_matrix(reply['url'])) if sys.stdout.isatty() else ()), reply['url'], text, *certificate(reply)]
        if reply.get('name'):
            lines.append(tr(f'Приложение для телефона: {reply["name"]}, серверов: {reply["count"]}.',
                            f'Application for the phone: {reply["name"]}, servers: {reply["count"]}.'))
        client.show({key: value for key, value in reply.items() if key not in ('ok', 'qr_svg')}, *lines,
                    tr('Остановить: Ctrl+C.', 'Stop: Ctrl+C.'))
        ended = hold(client, lambda state: state['tools'].get(tool, {}).get('running'), lambda: client.act(stop))
        words = dict(
            delivered=('Телефон всё получил.', 'The phone has received everything.'),
            expired=('Время вышло. Повторите команду, если телефон не успел.', 'The time is over. Repeat the command if the phone was late.'),
            locked=('Слишком много неверных кодов. Повторите команду.', 'Too many wrong codes. Repeat the command.'),
            lost=('Подключение компьютера пропало, телефону больше нечего дать.', 'The connection of the computer is gone, nothing is left to lend.'))
        if ended and not args.json:             # Whoever holds the connection takes the tool along when it ends.
            state = (ended['tools'].get(tool) or {}).get('state', 'lost' if tool == 'wifi' else None)
            if state in words:
                print(tr(*words[state]), flush=True)


def _picture(rows):
    """Black on white in every terminal, two rows of the code in one line."""
    width = len(rows) + 8
    rows = [[False] * width] * 4 + [[False] * 4 + row + [False] * 4 for row in rows] + [[False] * width] * 5
    for upper, lower in zip(rows[::2], rows[1::2]):
        yield '\033[30;107m' + ''.join(' \u2584\u2580\u2588'[2 * a + b] for a, b in zip(upper, lower)) + '\033[0m'


def _write(path, text, encoding):
    """A new file with keys, readable only by its owner."""
    import base64
    data = base64.b64decode(text) if encoding == 'base64' else text.encode()
    try:
        with open(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
            stream.write(data)
    except FileExistsError:
        raise Failed('file_exists') from None
    except OSError:
        raise Failed('file_unwritable') from None


def _sharing(args):
    if args.what == 'start':
        with Client(args, control=True) as client:
            _component(client, args)
            shown = client.act('sharing.preview', limit_mb=args.limit_mb, days=args.days, guests=args.guests)
            hidden = 'guests_see_address' in shown['warnings']
            if not client.json:
                print(tr('Всё, что гости делают в сети, будет выглядеть как ваше. Делитесь только с теми, кому доверяете.',
                         'Everything guests do online will look as if you did it. Share only with people you trust.'))
                if shown['meeting']:
                    print(tr('Порт на роутере не откроется. Гости найдут этот компьютер через точку встречи ',
                             'No port opens on the router. Guests find this computer through the meeting point ') + shown['meeting'])
                else:
                    print(tr('Порты на роутере: ', 'Ports on the router: ') + ', '.join(shown['router']))
                print(tr('Порты на этом компьютере: ', 'Ports on this computer: ') + ', '.join(shown['computer']), flush=True)
                if hidden:
                    print(tr('Вы выбрали скрывать свой адрес. Ваши гости и сайты, которые они открывают, его увидят.',
                             'You have chosen to hide your address. Your guests and the sites they open will see it.'), flush=True)
            agree(args, tr('Начать делиться?', 'Start sharing?'))
            # `--yes` says yes to sharing in general. Whoever hides his address answers the question above or adds `--agree`.
            reply = client.act('sharing.start', confirm=shown['confirm'], agree=hidden and (args.agree or not args.yes))
            client.show(dict(invites=reply['invites']), tr('Приглашение. Отправьте его личным сообщением:',
                                                           'The invitation. Send it in a private message:'),
                        reply['invite'], tr('Перестать делиться: Ctrl+C.', 'Stop sharing: Ctrl+C.'))
            hold(client, lambda state: state['tools']['sharing']['running'], lambda: client.act('sharing.stop'))
        return None
    with Client(args) as client:
        if args.what == 'invite':
            reply = client.act('sharing.invite', guest=args.guest)
            return client.show(dict(invite=reply['invite'], expires=reply['expires']), reply['invite'])
        if args.what == 'add':
            reply = client.act('sharing.add_guest', name=args.name)
            return client.show({key: value for key, value in reply.items() if key != 'ok'}, reply['invite'])
        if args.what != 'status':
            client.act(f'sharing.{args.what}', **({'guest': args.guest} if args.what == 'revoke' else {}))
        sharing = client.act('state')['tools']['sharing']
        client.show(dict(sharing=sharing), tr(f'Делитесь: {"да" if sharing["running"] else "нет"}, гостей: {sharing["guests"]}',
                                              f'Sharing: {"yes" if sharing["running"] else "no"}, guests: {sharing["guests"]}'),
                    *(f'{row["id"]}  {row["name"]}  {row["status"]}' for row in sharing.get('list', ())))
    return None


def _public(args):
    with Client(args) as client:
        if not args.agree:
            risks = client.act('public.risks')['risks']
            client.show(dict(risks=risks), tr(
                'Публичные серверы держат незнакомые люди. Владелец видит, какие сайты вы открываете, и читает незащищённые '
                'страницы. Не вводите через них пароли и не открывайте банк. Согласиться: --agree',
                'Strangers run public servers. The owner sees which sites you open and reads unprotected pages. Do not enter '
                'passwords or open a bank through them. To agree: --agree'))
            return 1
        result = client.job('public.collect', consent=True, restore=args.restore)
        client.act('save_options', allow_public=True)
        client.show(result, tr(f'Найдено серверов: {result["nodes"]}.', f'Servers found: {result["nodes"]}.'))
    return None


def _tor(args):
    bridges = private_input(args.bridges, tr('Вставьте мосты и нажмите Ctrl+D.', 'Paste the bridges and press Ctrl+D.')) if args.bridges else None
    with Client(args, control=True) as client:
        if args.install and not client.act('state')['tools']['tor']['available']:
            client.job('tor.install')
        client.act('tor.start', country=args.country, bridges=bridges or ('auto' if args.auto else None), approve=args.approve)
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

        state = hold(client, lambda state: state['tools']['tor']['running'], lambda: client.act('tor.stop'), tick)
        failed = next((row for row in reversed((state or {}).get('events', ())) if row['code'].startswith('tor_') and row['code'] != 'tor_ready'), None)
        if failed:
            raise Failed(failed['code'], failed.get('reason'))


def _warp(args):
    with Client(args) as client:
        if args.forget:
            return client.show(client.job('warp.forget'), tr('Регистрация удалена.', 'The registration is deleted.'))
        result = client.job('warp.register', accept_terms=args.accept_terms)
        client.show(result, tr('Ключ добавлен. Подключиться: proxy-workbench unblock up', 'The key is added. Connect: proxy-workbench unblock up'))


def _dns_state(state, removing):
    if state != 'waiting_for_user':
        return state
    return tr('Удалите профиль в Системных настройках, тогда шифрованный DNS выключится.',
              'Remove the profile in System Settings, then encrypted DNS turns off.') if removing else tr(
        'Установите профиль в Системных настройках.', 'Install the profile in System Settings.')


def _dns(args):
    with Client(args, control=args.what == 'on') as client:
        if args.what == 'check':
            result = client.job('dns.check', region=args.region)
            return client.show(result, *(f'{row["id"]:20} {row["protocol"]}  {row["code"]} {latency(row["latency_ms"])}'.rstrip()
                                         for row in result['results']))
        if args.what == 'status':
            reply = client.act('dns.status')
            shown = {key: value for key, value in reply.items() if key != 'ok'}
            return client.show(shown, _dns_state(reply['state'], reply.get('removing')))
        if args.what == 'off':
            result = client.job('dns.restore')
            return client.show(result, _dns_state(result['state'], True))
        plan = client.act('dns.preview', region=args.region, resolver=args.resolver, method=args.method)
        if not client.json:
            print('\n'.join([f'{plan["choice"]["name"]}, {plan["method"]}', *plan['commands']]), flush=True)
        agree(args, tr('Выполнить эти изменения?', 'Make these changes?'))
        result = client.job('dns.apply', confirm=plan['confirm'])
        client.show(result, _dns_state(result['state'], False))
        if plan['method'] == 'local':
            if not client.json:
                print(tr('Вернуть прежние настройки: Ctrl+C.', 'Put the previous settings back: Ctrl+C.'), flush=True)
            hold(client, lambda state: state['tools'].get('dns', {}).get('running'), lambda: client.job('dns.restore'))


def _report(args):
    with Client(args) as client:
        if args.list:
            choices = {key: value for key, value in client.act('report.choices').items() if key != 'ok'}
            return client.show(choices, json.dumps(choices, ensure_ascii=False, indent=1))
        if args.refresh:
            result = client.job('report.refresh')
            if not args.operator:
                return client.show(result, tr('Сводка загружена.', 'The summary is downloaded.'))
        if not args.operator:
            raise Failed('invalid_operator')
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


_COMMANDS = dict(install=_install, recover=_recover, tripkit=_tripkit, handoff=_handoff, add=_add, subscribe=_subscribe, list=_list, test=_test, remove=_remove, up=_up, service=_service, down=_down, status=_status,
                 diagnose=_diagnose, desync=_desync, telegram=_telegram, server=_server, relay=_relay, share=_share,
                 sharing=_sharing, public=_public, tor=_tor, warp=_warp, dns=_dns, report=_report,
                 **service_commands.COMMANDS, **service_leave.COMMANDS, **service_vault.COMMANDS)


def _interrupt(number, frame):
    raise KeyboardInterrupt


def _precise_code(code, reason):
    """Pick the specific reason when it has its own message for this error code."""
    if reason in TEXT and (ALIASES.get(reason) == code or (code == 'system_proxy_failed' and reason in ('recovery_pending', 'pac_in_use'))):
        return reason
    return code


def main(argv=None):
    utf8_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    args = _parser().parse_args(argv)
    if args.command == 'service':
        args.words = argv[argv.index('service') + 1:]
    # A closed terminal or `kill` must give the settings of the computer back like Ctrl+C does.
    previous = {}
    for name in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK'):
        with suppress(ValueError, OSError, AttributeError):
            previous[name] = signal.signal(getattr(signal, name), _interrupt)
    try:
        return _COMMANDS[args.command](args) or 0
    except KeyboardInterrupt:
        return 130
    except (Failed, UnblockError) as exc:
        reason = getattr(exc, 'reason', None)
        if args.json:
            print(json.dumps(dict(ok=False, code=exc.code, **({'reason': reason} if reason else {}))), flush=True)
        else:
            # The service folds several causes into one code. The exact one comes first, where it has words of its own.
            code = _precise_code(exc.code, reason)
            print(say(TEXT, code) + (f' ({reason or exc.code})' if code in TEXT else ''), file=sys.stderr, flush=True)
        return 1
    finally:
        for name, handler in previous.items():
            signal.signal(getattr(signal, name), handler)


if __name__ == '__main__':
    raise SystemExit(main())
