"""`proxy-workbench antidetect`: a proxy list for an antidetect browser, as a file or through its API."""
from __future__ import annotations

import argparse
import asyncio
import getpass
from pathlib import Path
import sys

from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.unblock.nodes.model import UnblockError


def _parser():
    from proxy_workbench.proxies.export import antidetect, antidetect_push
    parser = argparse.ArgumentParser(prog='proxy-workbench antidetect', allow_abbrev=False, description=tr(
        'Список прокси для антидетект-браузера: файл для окна импорта или запись через API браузера.',
        'Proxy list for an antidetect browser: a file for its import window, or records through its API.'))
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('browsers', allow_abbrev=False, help=tr(
        'показать браузеры и что они принимают', 'show the browsers and what they accept'))
    save = actions.add_parser('file', allow_abbrev=False, help=tr(
        'сохранить файл для импорта', 'save a file for the import window'))
    push = actions.add_parser('send', allow_abbrev=False, help=tr(
        'создать записи через API браузера; без --confirm только показать, что изменится',
        'create records through the API of the browser; without --confirm only show what would change'))
    for command, choices in ((save, antidetect.FORMATS), (push, antidetect_push.SERVICES)):
        add = command.add_argument
        add('--browser', required=True, choices=tuple(choices), help=tr('браузер', 'browser'))
        add('--data', type=Path, help=tr('папка данных приложения', 'data folder of the app'))
        source = command.add_mutually_exclusive_group(required=True)
        source.add_argument('--input', metavar='FILE', help=tr(
            'файл со своими прокси, по одному в строке, или - для ввода из канала',
            'file with your proxies, one per line, or - for standard input'))
        source.add_argument('--results', action='store_true', help=tr(
            'рабочие адреса последней проверки из --data', 'working addresses of the last check in --data'))
        source.add_argument('--groups', action='store_true', help=tr(
            'порты групп из --data; работают, пока приложение открыто',
            'group ports from --data; they work while the app is open'))
        add('--limit', type=int, default=100, help=tr(
            'сколько адресов взять из результатов; по умолчанию 100', 'addresses to take from the results; default 100'))
        add('--type', choices=antidetect.SCHEMES, help=tr(
            'только этот тип прокси', 'only this type of proxy'))
        add('--prefix', metavar='NAME', help=tr(
            'назвать записи NAME 1, NAME 2 и так далее', 'name the records NAME 1, NAME 2 and so on'))
    save.add_argument('--output', type=Path, required=True, metavar='FILE', help=tr('куда сохранить', 'where to save'))
    save.add_argument('--with-passwords', action='store_true', help=tr(
        'записать в файл логины и пароли открытым текстом', 'write logins and passwords to the file as plain text'))
    push.add_argument('--key-stdin', action='store_true', help=tr(
        'прочитать ключ API из стандартного ввода', 'read the API key from standard input'))
    push.add_argument('--address', help=tr(
        'другой локальный порт или зеркало API', 'another local port or a mirror of the API'))
    push.add_argument('--via', metavar='PROXY', help=tr(
        'прокси для связи с облачным API', 'proxy for reaching a cloud API'))
    push.add_argument('--profile', action='append', metavar='ID', help=tr(
        'назначить прокси этому свободному профилю, по порядку строк; можно несколько раз',
        'give a proxy to this free profile, in row order; repeatable'))
    push.add_argument('--confirm', metavar='CODE', help=tr(
        'код из предпросмотра: создать записи', 'code from the preview: create the records'))
    return parser


def _rows(args):
    from proxy_workbench.proxies.export import antidetect
    from proxy_workbench.web import antidetect_panel
    if args.input is None and args.data is None:
        raise UnblockError('data_required')
    if not 1 <= args.limit <= antidetect.MAX_ROWS:
        raise UnblockError('too_many_rows')
    if args.results:
        from types import SimpleNamespace
        from proxy_workbench.web.api.server import Exports
        rows = antidetect_panel.published(SimpleNamespace(export_reader=Exports(args.data / 'exports')), args.limit)
    elif args.groups:
        from proxy_workbench.gateway import group_metrics
        if args.type is not None and args.type not in ('http', 'socks5'):
            raise UnblockError('unsupported_scheme')
        state, groups, _ = group_metrics.read_snapshot(args.data)
        if state != group_metrics.OK:
            raise UnblockError('groups_unavailable')
        rows = [antidetect.local_row(group['port'], scheme=args.type or 'socks5', label=group['name'],
                                     country=group.get('country') or '') for group in groups]
    else:
        from proxy_workbench.proxies.own import desk as personal
        try:
            if args.input == '-':
                text = sys.stdin.read(personal.MAX_INPUT + 1)
            else:
                with open(args.input, encoding='utf-8-sig') as stream:
                    text = stream.read(personal.MAX_INPUT + 1)
            entries, report = personal.parse_list(text)
        except (OSError, UnicodeError):
            raise UnblockError('input_unreadable') from None
        except personal.PersonalError as error:
            raise UnblockError(error.code) from None
        for issue in report['issues']:
            print(tr(f'Строка {issue["line"]} пропущена: {issue["code"]}', f'Line {issue["line"]} skipped: {issue["code"]}'),
                  file=sys.stderr)
        rows = [antidetect_panel.endpoint_row(entry.endpoint.canonical, '', entry.username or '', entry.password or '')
                for entry in entries]
    if not rows:
        raise UnblockError('no_rows')
    return rows


REASONS = {
    'unsupported_scheme': ('браузер не принимает этот тип прокси', 'the browser does not accept this type of proxy'),
    'other_scheme': ('другой тип прокси, ему нужен отдельный файл', 'another type of proxy, it needs its own file'),
    'other_layout': ('строки с логином и без логина нужны в разных файлах', 'rows with and without a login need separate files'),
    'ipv6_not_documented': ('браузер не описывает адреса IPv6', 'the browser does not document IPv6 addresses'),
    'incomplete_account': ('есть только логин или только пароль', 'only a login or only a password is present'),
    'reserved_character': ('в логине или пароле есть знак, который браузер прочтёт как разделитель',
                           'the login or password has a character that the browser reads as a separator'),
    'formula': ('таблица приняла бы логин или пароль за формулу', 'a spreadsheet would read the login or password as a formula'),
    'duplicate': ('повтор', 'duplicate'),
    'exists': ('уже есть в браузере', 'already in the browser'),
    'password_hidden': ('уже есть в браузере, но сервис не показывает пароль: он может быть другим',
                        'already in the browser, but the service hides its password: it may differ'),
    'profile_unavailable': ('браузер не нашёл этот профиль', 'the browser did not find this profile'),
    'profile_has_proxy': ('у профиля уже есть прокси', 'the profile already has a proxy'),
    'timeout': ('браузер не ответил вовремя', 'the browser did not answer in time'),
    'connection_lost': ('связь с браузером прервалась', 'the connection to the browser was lost'),
    'rate_limited': ('браузер просит подождать, повторите позже', 'the browser asks to wait, try again later'),
    'rejected': ('браузер отклонил запрос', 'the browser refused the request'),
    'service_error': ('ошибка на стороне браузера', 'an error on the side of the browser'),
    'bad_response': ('непонятный ответ браузера', 'an unclear answer from the browser'),
    'forbidden': ('браузер не разрешил это этому ключу API', 'the browser does not allow this to the API key'),
    'row_skipped': ('его прокси пропущен', 'its proxy was skipped'),
    'proxy_missing': ('его прокси не создан', 'its proxy was not created'),
}
ERRORS = {
    'data_required': ('Для --results и --groups укажите --data.', '--results and --groups need --data.'),
    'no_rows': ('Подходящих прокси нет.', 'There are no suitable proxies.'),
    'too_many_rows': ('За один раз допускается не больше 5000 строк.', 'At most 5000 rows are accepted at once.'),
    'groups_unavailable': ('В этой папке нет сохранённых портов групп.', 'This folder has no saved group ports.'),
    'input_unreadable': ('Не удалось прочитать файл со списком.', 'The list could not be read.'),
    'output_failed': ('Не удалось сохранить файл.', 'The file could not be saved.'),
    'key_required': ('Нужен ключ API этого браузера: --key-stdin.', 'This browser needs an API key: --key-stdin.'),
    'bad_key': ('Браузер не принял ключ API.', 'The browser did not accept the API key.'),
    'invalid_key': ('В ключе API есть лишние знаки. Скопируйте его ещё раз.',
                    'The API key has characters that do not belong there. Copy it again.'),
    'plan_required': ('Ваш тариф в браузере не даёт доступа к API.', 'Your plan in the browser has no API access.'),
    'not_running': ('Браузер не запущен или его локальный API выключен.',
                    'The browser is not running, or its local API is off.'),
    'api_missing': ('В этой версии браузера нет нужного API. Обновите браузер.',
                    'This version of the browser has no such API. Update the browser.'),
    'unreachable': ('Нет связи с сервером браузера.', 'The server of the browser cannot be reached.'),
    'confirm_changed': ('Список в браузере или прокси изменились. Сделайте предпросмотр ещё раз.',
                        'The list in the browser or the proxies have changed. Make the preview again.'),
    'confirm_required': ('Неверный код подтверждения. Возьмите его из предпросмотра.',
                         'The confirmation code is not valid. Take it from the preview.'),
    'address_not_allowed': ('Адрес API должен быть на этом компьютере или официальным зеркалом.',
                            'The API address must be on this computer or an official mirror.'),
    'invalid_port': ('Порт — это число от 1 до 65535.', 'A port is a number from 1 to 65535.'),
    'invalid_via': ('Адрес прокси в --via неверный.', 'The proxy address in --via is not valid.'),
    'invalid_profile': ('Неверный номер профиля.', 'The id of a profile is not valid.'),
    'duplicate_profile': ('Один профиль указан дважды.', 'One profile is given twice.'),
    'profile_without_proxy': ('Профилей больше, чем прокси.', 'There are more profiles than proxies.'),
    'already_running': ('Это уже выполняется.', 'This is already running.'),
}


def _say(code):
    found = REASONS.get(code) or ERRORS.get(code)
    return tr(*found) if found else code


def _browsers():
    from proxy_workbench.proxies.export import antidetect, antidetect_push
    for item in antidetect.FORMATS.values():
        api = tr('файл и API', 'file and API') if item.id in antidetect_push.SERVICES else tr('файл', 'file')
        print(f'{item.id:15} {item.title:18} {", ".join(item.schemes):32} {api}')


def _file(args):
    from proxy_workbench.proxies.export import antidetect
    rows = _rows(args)
    made = antidetect.export(rows, args.browser, include_credentials=args.with_passwords, names=args.prefix,
                             scheme=args.type)
    for item in made.skipped:
        print(tr(f'Пропущена строка {item["index"] + 1}: ', f'Row {item["index"] + 1} skipped: ')
              + _say(item['reason']), file=sys.stderr)
    if not made.lines:
        raise UnblockError('no_rows')
    try:
        # A browser that takes 25 lines at a time gets several files.
        for number, part in enumerate(made.parts, 1):
            path = args.output if len(made.parts) == 1 else \
                args.output.with_name(f'{args.output.stem}-{number}{args.output.suffix}')
            print(antidetect.save(path, part))
    except OSError:
        raise UnblockError('output_failed') from None
    print(tr(f'Записано прокси: {len(made.lines)}.', f'Proxies written: {len(made.lines)}.'))
    if made.scheme:
        print(tr(f'В окне импорта выберите тип {made.scheme}.', f'Choose the type {made.scheme} in the import window.'))
    if made.layout:
        print(tr(f'И расположение полей {made.layout}.', f'And the field order {made.layout}.'))
    if not args.with_passwords and any((row['username'] if type(row) is dict else row.username) for row in rows):
        print(tr('Логины и пароли не записаны. Чтобы добавить их, укажите --with-passwords.',
                 'Logins and passwords were left out. Add --with-passwords to include them.'))
    return 0


def _send(args):
    from proxy_workbench.proxies.export import antidetect_push
    key = None
    if args.key_stdin:
        if args.input == '-':       # One stream cannot hold both the list and the key.
            raise UnblockError('input_unreadable')
        try:
            key = getpass.getpass(tr('Ключ API: ', 'API key: ')) if sys.stdin.isatty() else sys.stdin.readline().strip()
        except (EOFError, OSError, UnicodeError):
            raise UnblockError('invalid_key') from None
    rows = _rows(args)
    if args.type:
        rows = [row for row in rows if (row['scheme'] if type(row) is dict else row.scheme) == args.type]
    if not rows:
        raise UnblockError('no_rows')
    options = dict(key=key, profiles=args.profile, names=args.prefix, address=args.address, via=args.via)
    if args.confirm is None:
        found = asyncio.run(antidetect_push.preview(rows, args.browser, **options)).public()
        for item in found['items']:
            if item['action'] != 'create':
                print(tr(f'Строка {item["index"] + 1}: ', f'Row {item["index"] + 1}: ')
                      + _say(item['reason'] or 'exists'), file=sys.stderr)
        for item in found['profiles']:
            if item['action'] == 'skip':
                print(tr(f'Профиль {item["profile"]} пропущен: ', f'Profile {item["profile"]} skipped: ')
                      + _say(item['reason']), file=sys.stderr)
        print(tr(f'Будет создано записей: {found["create"]}, назначено профилям: {found["assign"]}.',
                 f'Records to create: {found["create"]}, profiles to fill: {found["assign"]}.'))
        if found['cloud']:
            print(tr('Прокси и их пароли сохранятся на сервере этого браузера.',
                     'The proxies and their passwords will be stored on the server of this browser.'))
        if found['create'] or found['assign']:
            print(tr('Чтобы выполнить, повторите команду с', 'To carry it out, repeat the command with'),
                  f'--confirm {found["confirm"]}')
        return 0
    done = asyncio.run(antidetect_push.push(rows, args.browser, confirm=args.confirm, **options)).public()
    bad = 0
    for item in [*done['items'], *done['profiles']]:
        if item['status'] in ('failed', 'unknown', 'not_sent'):
            bad += 1
            maybe = tr(', посмотрите в браузере, выполнено ли это', ', look in the browser whether it was done')
            print(tr(f'Строка {item["index"] + 1}: ', f'Row {item["index"] + 1}: ') + _say(item['reason'] or item['status'])
                  + (maybe if item['status'] == 'unknown' else ''), file=sys.stderr)
    print(tr(f'Создано записей: {done["created"]}, назначено профилям: {done["assigned"]}.',
             f'Records created: {done["created"]}, profiles filled: {done["assigned"]}.'))
    return 1 if bad else 0


def main(argv=None):
    utf8_output()
    args = _parser().parse_args(argv)
    try:
        if args.action == 'browsers':
            return _browsers() or 0
        return (_file if args.action == 'file' else _send)(args)
    except UnblockError as error:
        print(tr('Ошибка:', 'Error:'), _say(error.code), file=sys.stderr)
        return 2
