"""Commands for own hardware, servers and programs: `address`, `modem`, `cloud`, `cdn`, `turn`, `tunnel`, ...

What costs money or interrupts a connection is shown first and asked about. A password, a token
or a provider's link comes from a file, a hidden prompt or standard input, never from an argument.
"""
from __future__ import annotations

import sys

from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.base.i18n import tr
from . import door as service_door, ikev2 as service_ikev2
from .shared import Client, Failed, agree, foreground, hold, latency, say, secret
from .texts import TEXT


def add_parsers(command, group):
    yes = tr('не спрашивать подтверждение', 'do not ask for a confirmation')
    where = tr('файл с секретом вместо ввода', 'a file with the secret instead of typing it')
    node = tr('id ключа из list', 'id of a key from list')

    sub = group('proxies', 'найти прокси и подключиться через них', 'find proxies and connect through them')
    risk = tr('согласиться, что владелец чужого прокси видит, какие сайты вы открываете, и может читать и менять страницы без HTTPS',
              'agree that the owner of a stranger\'s proxy sees which sites you open and can read and change pages without HTTPS')
    item = command('find', 'найти и проверить бесплатные прокси', 'find and check free proxies', sub)
    item.add_argument('--site', help=tr('сайт, который должен открываться. Иначе все из --must-open', 'the site that has to open. Else all of --must-open'))
    item.add_argument('--country', metavar='CODE')
    item.add_argument('--want', type=int, default=20, help=tr('сколько искать', 'how many to look for'))
    item.add_argument('--agree', action='store_true', help=risk)
    item = command('use', 'взять найденные прокси в список', 'take the found proxies into the list', sub)
    item.add_argument('--own', nargs='+', metavar='ID', help=tr('взять свои прокси по id, вместе с сохранённым логином',
                                                                'take your own proxies by id, with their saved login'))
    item.add_argument('--agree', action='store_true', help=risk)
    command('check', 'проверить свои прокси и назвать причину, если не работают',
            'check your own proxies and say why one does not work', sub).add_argument('id', nargs='*')
    item = command('copy', 'адреса рабочих прокси, чтобы вставить в другую программу',
                   'addresses of working proxies to paste into another program', sub)
    item.add_argument('--own', action='store_true', help=tr('свои прокси вместо найденных', 'your own proxies instead of the found ones'))
    item.add_argument('--with-logins', action='store_true', help=tr('вместе с логинами и паролями своих прокси',
                                                                     'together with the logins and passwords of your own proxies'))
    command('own', 'показать «Мои прокси»', 'show "My proxies"', sub)
    command('clear', 'убрать найденные прокси из списка', 'take the found proxies out of the list', sub).add_argument(
        '--own', action='store_true', help=tr('убрать свои', 'take out your own'))
    command('reserve', 'серверы на день, когда откроются только разрешённые сайты',
            'servers for the day when only approved sites open').add_argument(
        '--refresh', action='store_true', help=tr('обновить сейчас', 'renew them now'))
    command('recheck', 'проверить нужные сайты через текущее соединение', 'check the needed sites through the current connection')

    item = command('retry', 'подобрать другой сервер для одного сайта', 'try another server for one site')
    item.add_argument('site', metavar='HOST', help=tr('адрес сайта', 'site address'))

    item = command('slow', 'узнать, кто тормозит: сайт, сервер или сеть', 'find out what is slow: site, server, or network')
    item.add_argument('site', metavar='HOST', help=tr('адрес сайта', 'site address'))

    item = command('media', 'проверить шаблоны CapCut, видеосервисы или адрес каталога',
                   'check CapCut templates, video services, or a catalog URL')
    item.add_argument('target', nargs='*', default=['capcut', 'video'], metavar='TARGET',
                      help=tr('capcut, video, имя сервиса или адрес https://', 'capcut, video, service name, or https:// URL'))
    item.add_argument('--agree', action='store_true',
                      help=tr('можно напрямую, даже если адрес нужно скрывать', 'may check directly even when hiding your address'))

    item = command('pin', 'закрепить один сервер за сайтом или показать закрепления',
                   'pin one server to a site, or list pinned sites')
    item.add_argument('site', nargs='?', metavar='HOST', help=tr('адрес сайта или list', 'site address or list'))
    item.add_argument('--server', metavar='ID', help=tr('id сервера', 'server id'))
    item.add_argument('--unpin', action='store_true', help=tr('снять закрепление', 'remove pin'))
    item.add_argument('--all', action='store_true', help=tr('с --unpin: снять все закрепления', 'with --unpin: remove all pins'))
    item.add_argument('--answer', choices=('wait', 'switch', 'unpin'),
                      help=tr('ответ, если закреплённый сервер пропал', 'answer when a pinned server is gone'))

    item = command('calls', 'проверить UDP и связь для звонков (Telegram, WhatsApp, Discord, Zoom)',
                   'check UDP and signaling for calls (Telegram, WhatsApp, Discord, Zoom)')
    item.add_argument('app', nargs='?', default='all', metavar='APP',
                      help=tr('all, telegram, whatsapp, discord или zoom', 'all, telegram, whatsapp, discord, or zoom'))
    item.add_argument('--switch', action='store_true',
                      help=tr('переключиться на найденный подходящий сервер', 'switch to the found suitable server'))

    sub = group('address', 'сменить адрес мобильного прокси ссылкой провайдера', 'change the address of a mobile proxy by the provider\'s link')
    item = command('save', 'сохранить ссылку смены адреса. Она секретна', 'save the change link. It is a secret', sub)
    item.add_argument('--file', metavar='FILE', help=where)
    item.add_argument('--method', choices=('GET', 'POST', 'PUT', 'PATCH'), default='GET')
    item.add_argument('--interval', type=int, default=60, help=tr('пауза между сменами, секунд', 'pause between changes, seconds'))
    item.add_argument('--allow-http', action='store_true', help=tr('разрешить ссылку без шифрования', 'allow a link without encryption'))
    command('forget', 'забыть сохранённую ссылку', 'forget the saved link', sub)
    command('change', 'взять новый адрес', 'take a new address', sub).add_argument('--yes', action='store_true', help=yes)

    sub = group('modem', 'переподключить свой модем, телефон или роутер', 'reconnect your own modem, phone or router')
    for name, ru, en in (('preview', 'показать, что прервётся', 'show what will be interrupted'),
                         ('change', 'переподключить и сравнить адрес', 'reconnect and compare the address')):
        item = command(name, ru, en, sub)
        item.add_argument('kind', choices=('modemmanager', 'hilink', 'zte', 'android', 'keenetic', 'openwrt'))
        item.add_argument('--url', help=tr('страница устройства', 'page of the device'))
        item.add_argument('--username')
        item.add_argument('--password-file', metavar='FILE', help=where)
        item.add_argument('--ask-password', action='store_true', help=tr('спросить пароль устройства', 'ask for the password of the device'))
        item.add_argument('--interface', help=tr('интерфейс роутера, например wan', 'interface of the router, for example wan'))
        item.add_argument('--serial', help=tr('серийный номер телефона', 'serial number of the phone'))
        item.add_argument('--modem', help=tr('номер модема в ModemManager', 'number of the modem in ModemManager'))
        item.add_argument('--method', help=tr('способ: data, airplane, network, power', 'way: data, airplane, network, power'))
        item.add_argument('--allow-main', action='store_true',
                          help=tr('даже если это единственный выход в сеть', 'even if this is the only way to the internet'))
        if name == 'change':
            item.add_argument('--yes', action='store_true', help=yes)

    sub = group('cloud', 'новый адрес для своего облачного сервера', 'a new address for your own cloud server')
    providers = ('hetzner', 'digitalocean', 'vultr', 'lightsail', 'scaleway')

    def cloud(name, ru, en):
        item = command(name, ru, en, sub)
        item.add_argument('--provider', required=True, choices=providers)
        return item

    item = cloud('token', 'сохранить ключ доступа в связке ключей системы', 'save the access key in the system keyring')
    item.add_argument('--file', metavar='FILE', help=where)
    item.add_argument('--key-id', help=tr('id ключа, только для lightsail', 'id of the key, only for lightsail'))
    item.add_argument('--forget', action='store_true', help=tr('удалить сохранённый ключ', 'delete the saved key'))
    item = cloud('servers', 'показать серверы и их адреса', 'show the servers and their addresses')
    item.add_argument('--place', help=tr('регион или зона для lightsail и scaleway', 'region or zone for lightsail and scaleway'))
    for name, ru, en in (('preview', 'показать, что изменится и сколько стоит', 'show what will change and what it costs'),
                         ('rotate', 'сменить адрес после согласия', 'change the address after a yes')):
        item = cloud(name, ru, en)
        item.add_argument('--server', required=True, help=tr('id или имя сервера', 'id or name of the server'))
        item.add_argument('--address', help=tr('заблокированный адрес, если их несколько', 'the blocked address if there are several'))
        item.add_argument('--place', help=tr('регион или зона для lightsail и scaleway', 'region or zone for lightsail and scaleway'))
        item.add_argument('--keep-old', action='store_true', help=tr('не удалять прежний адрес', 'do not delete the old address'))
        item.add_argument('--max-tries', type=int, default=3)
        if name == 'rotate':
            item.add_argument('--yes', action='store_true', help=yes)
    item = cloud('recover', 'закончить прерванную смену адреса', 'finish an interrupted change of the address')
    item.add_argument('--place', help=tr('регион или зона', 'region or zone'))
    item.add_argument('--yes', action='store_true', help=yes)
    item = command('unfinished', 'показать прерванные смены', 'show interrupted changes', sub)
    item.add_argument('--forget', metavar='ID', help=tr('закрыть запись, которую закончить нельзя', 'close a record that cannot be finished'))

    item = command('cdn', 'найти другой адрес для ключа за CDN', 'find another address for a key behind a CDN')
    item.add_argument('id', help=node)
    item.add_argument('--count', type=int, default=200, help=tr('сколько адресов проверить', 'how many addresses to check'))
    item.add_argument('--add', action='store_true', help=tr('добавить ключ с лучшим адресом', 'add the key with the best address'))
    item.add_argument('--reveal-name', action='store_true',
                      help=tr('проверить, даже если сеть увидит скрытое имя сайта', 'check even if the network sees the hidden site name'))

    item = command('turn', 'провести ключ на UDP через свой сервер TURN, до Ctrl+C', 'carry a UDP key through your TURN server, until Ctrl+C')
    item.add_argument('id', help=node)
    item.add_argument('--url', required=True, help='turn:host:port?transport=tcp, turns:host')
    item.add_argument('--username', default='')
    item.add_argument('--secret-file', metavar='FILE', help=where)
    item.add_argument('--shared-secret', action='store_true', help=tr('это общий секрет coturn, а не пароль', 'this is the shared secret of coturn, not a password'))
    item.add_argument('--streams', type=int, default=1, help=tr('сколько соединений сразу, до 8', 'how many connections at once, up to 8'))
    item.add_argument('--fingerprint', help=tr('SHA-256 своего сертификата', 'SHA-256 of your own certificate'))

    sub = group('tunnel', 'туннель через DNS для сетей, где работает только он', 'a tunnel through DNS for networks where only that works')
    command('resolvers', 'найти подходящие серверы DNS', 'find suitable DNS servers', sub).add_argument('domain')
    item = command('plan', 'показать настройку сервера и домена', 'show the setup of the server and the domain', sub)
    item.add_argument('domain')
    item.add_argument('address', help=tr('адрес сервера', 'server address'))
    item.add_argument('--kind', choices=('ssh', 'socks', 'node'), default='ssh')
    item = command('run', 'держать туннель до Ctrl+C', 'keep the tunnel until Ctrl+C', sub)
    item.add_argument('domain')
    item.add_argument('--program', metavar='FILE', help=tr('ваш dnstt-client, нужен в первый раз', 'your dnstt-client, needed the first time'))
    item.add_argument('--sha256', help=tr('проверенная сумма программы', 'the checksum of the program you have checked'))
    item.add_argument('--public-key', help=tr('открытый ключ сервера туннеля', 'public key of the tunnel server'))
    item.add_argument('--resolver', help=tr('сервер DNS из tunnel resolvers', 'a DNS server from tunnel resolvers'))
    item.add_argument('--transport', choices=('doh', 'dot', 'udp'))
    item.add_argument('--kind', choices=('ssh', 'socks', 'node'))
    item.add_argument('--node', metavar='ID', help=tr('ключ сервера за туннелем', 'the key of the server behind the tunnel'))
    item.add_argument('--yes', action='store_true', help=yes)

    item = command('psiphon', 'запустить свой клиент Psiphon до Ctrl+C', 'run your own Psiphon client until Ctrl+C')
    item.add_argument('--program', metavar='FILE', help=tr('ваша программа, нужна в первый раз', 'your program, needed the first time'))
    item.add_argument('--config', metavar='FILE', help=tr('ваш файл настроек Psiphon', 'your Psiphon configuration file'))
    item.add_argument('--sha256', help=tr('проверенная сумма программы', 'the checksum of the program you have checked'))
    item.add_argument('--region', help=tr('страна выхода, например DE', 'exit country, for example DE'))
    item.add_argument('--yes', action='store_true', help=yes)

    sub = group('volunteer', 'помочь людям за цензурой попасть в Tor', 'help people behind censorship reach Tor')
    item = command('start', 'показать условия и помогать до Ctrl+C', 'show the terms and help until Ctrl+C', sub)
    item.add_argument('--program', metavar='FILE', help=tr('ваш snowflake-proxy, нужен в первый раз', 'your snowflake-proxy, needed the first time'))
    item.add_argument('--capacity', type=int, default=5, help=tr('скольким людям сразу', 'how many people at once'))
    item.add_argument('--hours', metavar='HH:MM-HH:MM')
    item.add_argument('--daily-mb', type=int)
    item.add_argument('--on-battery', action='store_true')
    item.add_argument('--on-metered', action='store_true')
    item.add_argument('--yes', action='store_true', help=yes)
    command('stop', 'отозвать согласие', 'withdraw the consent', sub)
    service_ikev2.add_parsers(command, group)
    service_door.add_parsers(command, group)


_RISK = ('Владелец чужого прокси видит, какие сайты вы открываете, и может читать и менять страницы без HTTPS. Пароли на таких '
         'страницах не вводите.',
         'The owner of a stranger\'s proxy sees which sites you open and can read and change pages without HTTPS. Never type '
         'passwords on such pages.')


def stranger(client, args):
    """Say what a stranger's proxy can do, and ask."""
    if args.agree:
        return
    if not client.json:
        print(tr(*_RISK), flush=True)
    agree(args, tr('Продолжить?', 'Continue?'))


def proxy_rows(result):
    """One line for each checked proxy: the time and the country, or what to do."""
    for row in result['rows']:
        name = row['name'] if f':{row["port"]}' in row['name'] else f'{row["name"]}, ' + tr('порт', 'port') + f' {row["port"]}'
        if not row['ok']:
            yield f'  {name}: {say(TEXT, row["code"])}'
            continue
        line = f'  {name}: ' + tr('работает', 'works') + f', {latency(row["latency_ms"])}'
        if row['country']:
            line += tr(', сайты видят страну ', ', sites see the country ') + row['country']
        if row['other_country']:
            line += f'. {say(TEXT, "other_country")}: {row["promised"]}'
        yield line
    if result['mine']:
        yield tr(f'Ваш адрес для списка у продавца: {result["mine"]}', f'Your address for the list of the seller: {result["mine"]}')
    yield tr(f'Работают: {result["working"]} из {len(result["rows"])}.', f'Working: {result["working"]} of {len(result["rows"])}.')


def why(client, ids=None):
    """After a failed connection: ask its proxies one by one, or all own ones. Keys of other kinds have no such answer."""
    if not client.json:
        try:
            print('\n'.join(proxy_rows(client.job('proxies.check', ids=ids or None))), file=sys.stderr, flush=True)
        except Failed:
            return


def _proxies(args):
    with Client(args) as client:
        if args.what == 'check':
            result = client.job('proxies.check', ids=args.id or None)
            client.show(result, *proxy_rows(result))
            return 0 if result['working'] else 1
        if args.what == 'copy':
            args.own = args.own or args.with_logins     # Only own proxies have a login.
            reply = client.act('proxies.addresses', source='own' if args.own else 'found', with_logins=args.with_logins)
            rows, secret = reply['addresses'], reply['with_login']
            if secret and not client.json:
                print(tr(f'С логином: {secret}. Показать и их вместе с паролями: --with-logins',
                         f'With a login: {secret}. To show them too, with their passwords: --with-logins'), file=sys.stderr)
            if not rows and not secret:
                raise Failed('no_own_proxies' if args.own else 'no_free_proxies')
            return client.show(dict(addresses=rows, with_login=secret), *rows)
        if args.what == 'own':
            rows = client.act('proxies.own')['rows']
            return client.show(dict(rows=rows), *(f'{row["id"]}  {row["proxy"]}  {row["status"]}' for row in rows))
        if args.what == 'clear':
            client.act('proxies.clear', source='own' if args.own else None)
            return client.show({}, tr('Убрано.', 'Done.'))
        if args.what == 'find':
            stranger(client, args)
            try:
                result = client.job('proxies.find', consent=True, site=args.site, country=args.country, want=args.want)
            except Failed as exc:
                raise Failed('no_proxies_there') if args.country and exc.code == 'no_free_proxies' else exc
            return client.show(result, tr(f'Найдено: {result["found"]}. Проверить их и взять рабочие: unblock proxies use',
                                          f'Found: {result["found"]}. Check them and take the working ones: unblock proxies use'))
        if args.own:
            if not args.agree:
                agree(args, tr('Взять эти прокси вместе с сохранёнными логинами?', 'Take these proxies with their saved logins?'))
            result = client.job('proxies.use', consent=True, source='own', ids=args.own)
        else:
            stranger(client, args)
            result = client.job('proxies.use', consent=True)
        client.show(result, tr(f'Проверено: {result["tested"]}, работает: {result["working"]}.',
                               f'Checked: {result["tested"]}, working: {result["working"]}.'), *([] if args.own else [tr(
                                   'Подключиться: unblock up --found. Адреса для других программ: unblock proxies copy',
                                   'Connect: unblock up --found. Addresses for other programs: unblock proxies copy')]))
        return 0 if result['working'] else 1


_WAYS = {
    'own': ('ваши ключи', 'your own keys'), 'without_server': ('без сервера', 'without a server'),
    'public': ('публичные серверы', 'public servers'), 'warp': ('Cloudflare WARP', 'Cloudflare WARP'),
    'proxies': ('бесплатные прокси', 'free proxies'),
    'reserve': ('резерв для сетей с белым списком', 'the reserve for networks with an approved list'), 'tor': ('Tor', 'Tor'),
}
_STATES = {'trying': ('проверяю', 'trying'), 'failed': ('не подошло', 'did not work'), 'chosen': ('подошло', 'works'),
           'skipped': ('пропущено', 'skipped')}


def step(way, state, code):
    """One line about a step of the automatic search."""
    return f'{tr(*_WAYS[way])}: {tr(*_STATES[state])}' + (f' ({say(TEXT, code)})' if code else '')


def progress(steps):
    """A line about a step that takes long, each quarter of the way, or None."""
    row = next((row for row in steps if row['state'] == 'trying' and row.get('stage') in ('download', 'connect')), None)
    if row is None or not row.get('total'):
        return None
    share = 25 * (4 * row['done'] // row['total'])
    return tr(f'скачиваю Tor: {share}%', f'downloading Tor: {share}%') if row['stage'] == 'download' else tr(
        f'подключаюсь к сети Tor: {share}%', f'connecting to the Tor network: {share}%')


def _reserve(args):
    with Client(args) as client:
        if args.refresh:
            client.job('reserve.refresh')
        found = client.act('state')['reserve']
        client.show(dict(reserve=found), tr('Резерв пуст.', 'The reserve is empty.') if found is None else tr(
            f'В резерве живых серверов: {found["count"]}, из них с разрешёнными адресами: {found["approved"]}. Откроются ли они '
            'в сети с белым списком, станет известно только там.',
            f'Live servers in the reserve: {found["count"]}, at approved addresses: {found["approved"]}. Whether they open in '
            'a network with an approved list can only be found out there.'))


def checks(rows):
    """Lines about the sites the person needs."""
    return [f'  {row["site"]}: ' + (tr('открывается', 'opens') if row['ok'] else tr('проверяется', 'being checked')
                                    if row['ok'] is None else say(TEXT, row['code'])) for row in rows]


def _country_name(code):
    """Display name of a two-letter country code in the current language."""
    from proxy_workbench.base import i18n
    from proxy_workbench.proxies.checks.geography import geo
    upper = str(code or '').upper()
    info = next((item for item in geo.COUNTRIES if item.code == upper), None)
    if info is None:
        return upper
    return info.name_ru if i18n.LANG == 'ru' else info.name_en


def _check(args):
    """The sites as this computer gets them now. Changes nothing."""
    with Client(args) as client:
        result = client.job('sites.check', sites=args.site, agree=args.agree)
        where = f' ({result["country"]})' if result['country'] else ''
        check_lines = checks(result['checks'])
        opens = None
        if ai_services.chosen(row['site'] for row in result['checks']):
            opens = client.act('ai.services').get('opens')
            if opens and opens.get('services'):
                svc_opens = opens['services']
                for index, row in enumerate(result['checks']):
                    sid = row.get('service')
                    if sid and sid in svc_opens:
                        info = svc_opens[sid]
                        check_lines[index] += tr(
                            f' (открывается в {info["opened"]} из {info["total"]} стран)',
                            f' (opens in {info["opened"]} of {info["total"]} countries)',
                        )
        lines = [tr('Через соединение', 'Through the connection') + where if result['through'] else
                 tr('Напрямую, без соединения', 'Directly, without a connection') + where, *check_lines]
        if ai_services.chosen(row['site'] for row in result['checks']):
            if opens and opens.get('services'):
                svc_opens = opens['services']
                known_services = list(dict.fromkeys(
                    row['service'] for row in result['checks']
                    if row.get('service') in svc_opens
                ))
                opts = client.act('state').get('options') or {}
                chosen_country = (opts.get('country') or '').upper()
                avoid = {str(code).upper() for code in (opts.get('avoid_countries') or ())}
                if chosen_country and any(chosen_country in svc_opens[sid]['refused'] for sid in known_services):
                    good = [
                        code for code in svc_opens[known_services[0]]['good']
                        if code != chosen_country and code not in avoid
                        and all(code in svc_opens[sid]['good'] for sid in known_services)
                    ][:2]
                    if good:
                        names = ', '.join(_country_name(code) for code in good)
                        lines.append(tr(
                            f'Не работает в выбранной стране. Попробуйте: {names}',
                            f'Not in the chosen country. Try: {names}',
                        ))
                    else:
                        lines.append(tr(
                            'Не работает в выбранной стране.',
                            'Not in the chosen country.',
                        ))
            lines += [tr(*ai_services.NOTES[name]) for name in ('terms', 'free')]
        shown = dict(result, opens=opens) if opens else result
        client.show(shown, *lines)
        return 0 if all(row['ok'] for row in result['checks']) else 1


def _recheck(args):
    with Client(args) as client:
        rows = client.job('recheck')['checks']
        client.show(dict(checks=rows), *checks(rows) or [tr('Список нужных сайтов пуст: up --must-open САЙТ',
                                                            'The list of needed sites is empty: up --must-open SITE')])
        return 1 if any(row['ok'] is False for row in rows) else 0


_SLOW_WORDS = {
    'site': ('Причина в самом сайте: он отказывает, просит проверку на робота или отвечает медленно, пока контрольный запрос быстрый.',
             'The site itself is the cause: it refuses, asks for a robot check, or answers slowly while the reference is fast.'),
    'server': ('Причина в сервере: контрольный запрос через него медленный или не проходит, а другой недавний сервер отвечал быстро.',
               'The server is the cause: the reference is slow or fails through it, while another recent server was fast.'),
    'network': ('Причина в сети: контрольный запрос медленный или не проходит, и другие недавние серверы тоже замедлились.',
                'The network is the cause: the reference is slow or fails, and other recent servers were slow too.'),
    'ok': ('И сайт, и контрольный запрос ответили быстро.',
           'Both the site and the reference answered quickly.'),
    'unknown': ('Недостаточно данных, чтобы уверенно назвать причину.',
                'There is not enough evidence to blame one side.'),
}


def _retry(args):
    with Client(args) as client:
        result = client.job('sites.retry', site=args.site)
        before = say(TEXT, result['before']) if result['before'] else tr('открывается', 'opens')
        outcome = (tr('Теперь подключён другой сервер, через него сайт открывается. До замены работал прежний.',
                      'Another server is connected now, and the site opens through it. The old one worked until then.')
                   if result['changed'] else tr('Сервер прежний.', 'The server is unchanged.') if result['before'] is None else tr(
                       'Подходящей замены нет. Сервер прежний.', 'No suitable replacement. The server is unchanged.'))
        client.show(result, f"{result['site']} ({result['previous']}): {before}.", outcome)
        return 0 if (result['changed'] or result['before'] is None) else 1


def _slow(args):
    with Client(args) as client:
        result = client.job('sites.slow', site=args.site)
        verdict = tr(*_SLOW_WORDS.get(result['code'], _SLOW_WORDS['unknown']))
        stats = f"{result['code']} site_ms={result['site_ms']} reference_ms={result['reference_ms']} status={result['status']} bytes={result['bytes']}"
        client.show(result, verdict, stats)
        return 0


def _media(args):
    targets = list(args.target) if args.target else ['capcut', 'video']
    with Client(args) as client:
        result = client.job('media.check', targets=targets, agree=bool(args.agree))
        lines = [
            f"{row['site']}{row['part']}: " + (tr('открывается', 'opens') if row['ok'] else say(TEXT, row['code']))
            for row in result['checks']
        ]
        client.show(result, *lines)
        return 0 if all(row['ok'] for row in result['checks']) else 1


def _pin(args):
    from ..service.one_site import fit_more
    args.command = 'pin'
    args.target = args.site
    if args.all and (not args.unpin or args.site or args.answer or args.server):
        raise Failed('invalid_request')
    with Client(args) as client:
        return fit_more.cli_run(args, client)


def _calls(args):
    from ..service.one_site import fit_more
    args.command = 'calls'
    args.target = args.app or 'all'
    with Client(args) as client:
        return fit_more.cli_run(args, client)


def _changed(client, result):
    texts = dict(changed=tr('Адрес сменился', 'The address has changed'),
                 unchanged=tr('Адрес прежний', 'The address is the same'),
                 same_ip=tr('Оператор дал тот же адрес', 'The operator gave the same address'),
                 other_exit=tr('Проверка идёт не через это устройство', 'The check does not go through this device'),
                 unverified=tr('Новый адрес проверить не удалось', 'The new address could not be checked'),
                 wait=tr('Нужно подождать', 'It is necessary to wait'), busy=tr('Смена уже идёт', 'A change is already running'),
                 refused=tr('Провайдер отказал', 'The provider refused'),
                 unreachable=tr('Провайдер не отвечает', 'The provider does not answer'))
    parts = [texts.get(result['state'], result['state'])]
    if result['old'] or result['new']:
        parts.append(f'{result["old"] or "?"} -> {result["new"] or "?"}')
    if result['retry_after']:
        parts.append(tr(f'повторить через {result["retry_after"]} с', f'repeat in {result["retry_after"]} s'))
    client.show(result, ', '.join(parts))
    return 0 if result['state'] in ('changed', 'unverified') else 1


def _address(args):
    with Client(args) as client:
        if args.what == 'save':
            client.act('address.save_link', url=secret(args.file, tr('Ссылка смены адреса:', 'The change link:')),
                       method=args.method, interval=args.interval, allow_http=args.allow_http)
            return client.show({}, tr('Ссылка сохранена. Сменить адрес: unblock address change',
                                      'The link is saved. Change the address: unblock address change'))
        if args.what == 'forget':
            client.act('address.forget_link')
            return client.show({}, tr('Ссылка удалена.', 'The link is forgotten.'))
        agree(args, tr('Соединения через этот прокси прервутся. Сменить адрес?',
                       'Connections through this proxy will break. Change the address?'))
        return _changed(client, client.job('address.change'))


def _modem(args):
    options = {name: value for name in ('url', 'username', 'interface', 'serial', 'modem', 'method')
               if (value := getattr(args, name)) is not None}
    if args.password_file or args.ask_password:
        options['password'] = secret(args.password_file, tr('Пароль устройства:', 'Password of the device:'))
    with Client(args) as client:
        shown = client.act('modem.preview', kind=args.kind, options=options, allow_main=args.allow_main)
        confirm = shown.pop('confirm')
        losses = dict(connections=tr('открытые соединения', 'open connections'), internet=tr('интернет', 'the internet'),
                      everyone=tr('интернет у всех за этим роутером', 'the internet of everybody behind this router'),
                      phone=tr('звонки и сообщения телефона', 'calls and messages of the phone'),
                      modem=tr('страница модема', 'the page of the modem'))
        low, high = shown['seconds']
        lines = [tr('Прервутся: ', 'Will be interrupted: ') + ', '.join(losses.get(code, code) for code in shown['loses']),
                 tr(f'Обычно на {low}–{high} с.', f'Usually for {low}-{high} s.')]
        if shown['needs_allow_main']:
            lines.append(tr('Другого выхода в сеть нет или он не виден. Чтобы продолжить, нужен --allow-main.',
                            'There is no other way to the internet, or it is not visible. To go on, add --allow-main.'))
        if args.what == 'preview':
            return client.show({key: value for key, value in shown.items() if key != 'ok'}, *lines)
        if not client.json:
            print('\n'.join(lines), flush=True)
        agree(args, tr('Переподключить?', 'Reconnect?'))
        return _changed(client, client.job('modem.change', confirm=confirm))


def _price(plan):
    price = plan['price']
    return tr('цена неизвестна', 'the price is unknown') if price is None else f'{price["amount"]} {price["currency"]} / {price["per"]}'


def _cloud(args):
    with Client(args) as client:
        if args.what == 'token':
            if args.forget:
                client.act('cloud.forget_token', provider=args.provider)
                return client.show({}, tr('Ключ доступа удалён.', 'The access key is deleted.'))
            token = secret(args.file, tr('Ключ доступа к API:', 'The API access key:'))
            client.act('cloud.save_token', provider=args.provider, token=token, key_id=args.key_id)
            return client.show({}, tr('Ключ доступа сохранён в связке ключей.', 'The access key is saved in the keyring.'))
        if args.what == 'servers':
            rows = client.job('cloud.servers', provider=args.provider, place=args.place)['servers']
            return client.show(dict(servers=rows), *([f'{row["id"]}  {row["name"]}  {", ".join(row["addresses"])}' for row in rows]
                                                     or [tr('Серверов нет.', 'There are no servers.')]))
        if args.what == 'unfinished':
            if args.forget:
                client.act('cloud.forget', id=args.forget)
            rows = client.act('cloud.unfinished')['records']
            return client.show(dict(records=rows), *([f'{row["id"]}  {row["provider"]}' for row in rows] or [
                tr('Прерванных смен нет.', 'There are no interrupted changes.')]))
        if args.what == 'recover':
            agree(args, tr('Закончить прерванную смену? Лишние адреса будут удалены.',
                           'Finish the interrupted change? Extra addresses will be deleted.'))
            results = client.job('cloud.recover', provider=args.provider, place=args.place)['results']
            return client.show(dict(results=results), *([_rotated(row) for row in results] or [
                tr('Заканчивать нечего.', 'There is nothing to finish.')]))
        plan = client.act('cloud.preview', provider=args.provider, server=args.server, address=args.address,
                          place=args.place, keep_old=args.keep_old, max_tries=args.max_tries)
        confirm = plan.pop('confirm')
        lines = [tr(f'Сервер {plan["server"]["name"]}, адрес {plan["old"]}.', f'Server {plan["server"]["name"]}, address {plan["old"]}.'),
                 tr(f'Будет создано адресов: до {plan["creates"]["at_most"]}, останется один. Стоимость: {_price(plan)}.',
                    f'Addresses to create: up to {plan["creates"]["at_most"]}, one stays. Cost: {_price(plan)}.')]
        if plan['deletes']:
            lines.append(tr('Будет удалён без возврата: ', 'Will be deleted for good: ') + ', '.join(plan['deletes']))
        lines += ['! ' + say(_NOTES, code) for code in plan['notes']]
        if args.what == 'preview':
            return client.show({key: value for key, value in plan.items() if key != 'ok'}, *lines)
        if not client.json:
            print('\n'.join(lines), flush=True)
        agree(args, tr('Сменить адрес?', 'Change the address?'))
        result = client.job('cloud.rotate', confirm=confirm)
        client.show(result, _rotated(result), *(tr(
            f'Остался платный адрес {row["ip"]}. Удалите его в панели.', f'The paid address {row["ip"]} is left. Delete it in the panel.')
            for row in result['leftovers']))
        return 0 if result['ok'] else 1


_NOTES = {
    'server_restarts': ('сервер будет перезапущен', 'the server will restart'),
    'address_needs_os_setup': ('новый адрес нужно прописать внутри сервера', 'the new address has to be set up inside the server'),
    'address_may_need_os_setup': ('возможно, новый адрес нужно прописать внутри сервера', 'the new address may need a setup inside the server'),
    'connections_drop': ('соединения с сервером прервутся', 'connections to the server will break'),
    'old_address_belongs_to_server': ('прежний адрес останется у сервера', 'the old address stays with the server'),
    'old_address_cannot_return': ('прежний адрес вернуть нельзя', 'the old address cannot come back'),
    'old_address_protected': ('прежний адрес защищён от удаления', 'the old address is protected from deletion'),
    'old_address_stays': ('прежний адрес останется и может стоить денег', 'the old address stays and may cost money'),
    'price_unknown': ('провайдер не сообщает цену', 'the provider does not tell the price'),
}


def _rotated(result):
    if result['ok']:
        return tr(f'Готово: {result["old"]} -> {result["active"]}. Ключи обновлены.',
                  f'Done: {result["old"]} -> {result["active"]}. The keys are updated.')
    code = result['code']
    detail = f' ({code})' if code in TEXT else ''
    return tr(f'{say(TEXT, code)}{detail} Сейчас адрес: {result["active"] or "неизвестен"}.',
              f'{say(TEXT, code)}{detail} The address now: {result["active"] or "unknown"}.')


def _cdn(args):
    with Client(args) as client:
        result = client.job('cdn.scan', id=args.id, count=args.count, reveal_name=args.reveal_name)
        edges = result['edges']
        lines = [f'{row["address"]:40} {latency(row["latency_ms"])}' for row in edges] or [
            tr('Ни один адрес не ответил.', 'No address answered.')]
        if args.add and edges:
            result['id'] = client.act('cdn.apply', id=args.id, address=edges[0]['address'])['id']
            lines.append(tr(f'Добавлен ключ {result["id"]}.', f'The key {result["id"]} is added.'))
        client.show(result, *lines)
        return 0 if edges else 1


def _started(reply):
    return tr(f'Ключ {reply["id"]} добавлен, пока это работает. Подключиться: unblock up в другом терминале. Остановить: Ctrl+C.',
              f'The key {reply["id"]} is in the list while this runs. Connect: unblock up in another terminal. Stop: Ctrl+C.')


def _turn(args):
    value = secret(args.secret_file, tr('Пароль или секрет TURN:', 'Password or secret of TURN:'))
    kind = 'secret' if args.shared_secret else 'password'
    return foreground(args, 'turn', lambda client: client.job(
        'turn.start', id=args.id, url=args.url, username=args.username, streams=args.streams,
        fingerprint=args.fingerprint, **{kind: value}), _started)


def _approved(client, args, action, **fields):
    """Start a program of the person. The first time its checksum is shown and asked about."""
    reply = client.job(action, sha256=args.sha256, **fields)
    if reply['started']:
        return reply
    if not client.json:
        print(tr(f'SHA-256 программы: {reply["sha256"]}', f'SHA-256 of the program: {reply["sha256"]}'), flush=True)
    agree(args, tr('Сверьте сумму с источником программы. Запустить её?', 'Compare it with the source of the program. Run it?'))
    return client.job(action, sha256=reply['sha256'], **fields)


def _tunnel(args):
    if args.what == 'run':
        return foreground(args, 'tunnel', lambda client: _approved(
            client, args, 'tunnel.start', domain=args.domain, public_key=args.public_key, resolver=args.resolver,
            transport=args.transport, kind=args.kind, program=args.program, id=args.node), _started)
    with Client(args) as client:
        if args.what == 'plan':
            reply = client.act('tunnel.server_plan', domain=args.domain, address=args.address, kind=args.kind)
            return client.show(dict(text=reply['text']), reply['text'])
        rows = client.job('tunnel.resolvers', domain=args.domain)['resolvers']
        client.show(dict(resolvers=rows), *(f'{row["transport"]:4} {row["address"]}  {row["code"]}  {latency(row["ms"])}' for row in rows))


def _psiphon(args):
    return foreground(args, 'psiphon', lambda client: _approved(
        client, args, 'psiphon.start', program=args.program, config=args.config, region=args.region), _started)


def _volunteer(args):
    with Client(args, control=True) as client:
        if args.what == 'stop':
            client.job('volunteer.stop')
            return client.show({}, tr('Согласие отозвано.', 'The consent is withdrawn.'))
        shown = client.act('volunteer.preview', program=args.program, capacity=args.capacity, hours=args.hours,
                           daily_mb=args.daily_mb, on_battery=args.on_battery, on_metered=args.on_metered)
        if not client.json:
            print(tr('Незнакомые люди попадут в Tor через этот компьютер. Они увидят ваш адрес, сайты увидят не его, а выход '
                     'Tor. Расходуется ваш трафик. Помощь продолжится при следующем запуске приложения, пока вы её не остановите.',
                     'Strangers will reach Tor through this computer. They see your address, sites see the exit of Tor instead. '
                     'Your traffic is used. The help goes on with the next start of the application until you stop it.'), flush=True)
        agree(args, tr('Начать?', 'Start?'))
        client.job('volunteer.start', confirm=shown['confirm'])
        client.show({}, tr('Работает. Остановить сейчас: Ctrl+C. Отозвать согласие: unblock volunteer stop',
                           'Running. Stop now: Ctrl+C. Withdraw the consent: unblock volunteer stop'))
        hold(client, lambda state: 'volunteer' in state['tools'], lambda: None)     # Closing stops the bridge.


COMMANDS = dict(reserve=_reserve, proxies=_proxies, recheck=_recheck, retry=_retry, slow=_slow, media=_media, pin=_pin, calls=_calls,
                check=_check, address=_address, modem=_modem, cloud=_cloud, cdn=_cdn, turn=_turn, tunnel=_tunnel, psiphon=_psiphon,
                volunteer=_volunteer, ikev2=service_ikev2.handle, door=service_door.handle)
