"""One proxy for installed developer tools, with independent offline undo."""
import argparse
import json
import os
from pathlib import Path
import sys

from proxy_workbench.base import maintenance, paths
from proxy_workbench.base.i18n import tr
from proxy_workbench.integrations.dev import (
    clients,
    docker_guide,
    emulator,
    proxy_auth,
    tool_files,
    tools,
    watch_proxy,
    winhttp,
)

_ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError, RecursionError)


def _add_endpoint_args(item):
    source = item.add_mutually_exclusive_group()
    source.add_argument('--vpn', dest='source', action='store_const', const='vpn',
                        help=tr('только подключённый VPN', 'only the connected VPN'))
    source.add_argument('--port', type=int, help=tr('порт шлюза', 'gateway port'))


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench tools', allow_abbrev=False, description=tr(
        'Локальный прокси для инструментов разработчика.', 'Local proxy for developer tools.'))
    actions = parser.add_subparsers(dest='action', required=True)
    for name, help_text in (
        ('list', tr('показать установленные программы', 'show installed tools')),
        ('on', tr('показать изменения и спросить разрешение', 'preview changes and ask first')),
        ('off', tr('вернуть прежние настройки без сети', 'restore previous settings offline')),
        ('status', tr('проверить порт и настройки', 'check the port and settings')),
        ('run', tr('запустить один раз, например run -- codex', 'run once, for example run -- codex')),
        ('docker', tr('показать настройку службы Docker и Compose', 'show Docker daemon and Compose setup')),
        ('scope', tr('показать, какой прокси на что действует', 'show what each proxy layer affects')),
        ('winhttp', tr('просмотр и настройка WinHTTP на Windows', 'inspect and manage WinHTTP on Windows')),
        ('check-proxy', tr('проверить ответ 407 (NTLM / Negotiate) без пароля', 'check 407 (NTLM / Negotiate) without a password')),
        ('emulator', tr('настроить эмулятор Android через 10.0.2.2', 'configure an Android emulator via 10.0.2.2')),
    ):
        item = actions.add_parser(name, allow_abbrev=False, help=help_text, description=help_text)
        if name in ('list', 'scope'):
            continue
        if name == 'check-proxy':
            item.add_argument('--proxy', required=True, help=tr('адрес http://HOST:PORT без пароля',
                                                              'address http://HOST:PORT without credentials'))
            item.add_argument('--timeout', type=float, default=proxy_auth.DEFAULT_TIMEOUT,
                              help=tr('таймаут в секундах (0.5..15)', 'timeout in seconds (0.5..15)'))
            item.add_argument('--json', action='store_true', help=tr('вывод в JSON', 'JSON output'))
            continue
        item.add_argument('--data', type=Path, help=tr('папка данных', 'data folder'))
        if name == 'docker':
            item.add_argument('--section', choices=('all', 'daemon', 'compose'), default='all',
                              help=tr('что показать: all, daemon или compose', 'what to show: all, daemon or compose'))
            _add_endpoint_args(item)
            continue
        if name == 'winhttp':
            item.add_argument('winhttp_action', choices=('status', 'on', 'off'))
            item.add_argument('--yes', action='store_true', help=tr('без вопроса', 'skip confirmation'))
            _add_endpoint_args(item)
            continue
        if name == 'emulator':
            item.add_argument('emulator_action', choices=('status', 'on', 'off'))
            item.add_argument('--serial', help=tr('имя эмулятора, например emulator-5554',
                                                  'emulator serial, for example emulator-5554'))
            item.add_argument('--yes', action='store_true', help=tr('без вопроса', 'skip confirmation'))
            _add_endpoint_args(item)
            continue
        if name != 'run':
            item.add_argument('names', metavar='TOOL', nargs='*', help=', '.join(tools.NAMES))
            item.add_argument('--tool', choices=tools.NAMES, action='append', default=[])
        if name == 'run':
            item.add_argument('--watch', action='store_true',
                              help=tr('показать только имена узлов, размеры и время (без расшифровки TLS)',
                                      'show only host names, sizes and time (no TLS decryption)'))
        if name in ('on', 'off'):
            item.add_argument('--yes', action='store_true', help=tr('без вопроса', 'skip confirmation'))
        if name != 'off':
            _add_endpoint_args(item)
    return parser


def _confirm(prompt):
    try:
        return input(prompt).strip().lower() in ('y', 'yes', 'д', 'да')
    except EOFError:
        return False


def _problem(name):
    print(name, tr('Файл недоступен, изменён, содержит ссылку или непонятную настройку. '
                   'Проверьте его и повторите команду. Другие файлы можно вернуть через tools off.',
                   'File unavailable, changed, linked or not understood. Check it and try again. '
                   'Use tools off to restore other files.'), file=sys.stderr)


def _check(data, source, port):
    try:
        source, port = tools.endpoint(data, source, port)
    except (tools.Unavailable, clients.DevClientError) as exc:
        print(str(exc), tr('Без работающего порта программы могут потерять связь. Поможет tools off.',
                           'Tools may lose access without a working port. Use tools off.'), file=sys.stderr)
        return None
    print(f'{source} http://127.0.0.1:{port}', file=sys.stderr)
    return source, port


def _manage(args, data, folder, requested):
    action = args.action
    selected = list(requested)
    failed = False
    endpoint = None
    if action == 'on':
        selected = []
        for name in requested or tools.NAMES:
            if not requested and not tools.plain(name) and tools.installed(name):
                print(tr('docker пропущен: на Linux контейнер не видит 127.0.0.1 этого компьютера. '
                         'Если сборки идут с --network host, назовите его: tools on docker',
                         'docker skipped: on Linux a container cannot reach 127.0.0.1 of this computer. '
                         'For builds with --network host name it: tools on docker'))
            elif tools.installed(name):
                selected.append(name)
            elif requested:
                print(name, tr('не установлен', 'not installed'), file=sys.stderr)
                failed = True
        if not selected:
            return 1
        endpoint = _check(data, args.source or ('gateway' if args.port is not None else None), args.port)
        if not endpoint:
            return 1

    edits, checked = [], set()
    names = [name for name in tools.FILES if not selected or name in selected]
    shared = [name for name in selected if name in (*tools.ENV, 'env')]
    if shared or not selected:
        names.extend(tool_files.SHELLS)
    for name in names:
        try:
            if endpoint:
                source, port = endpoint
                shell = tools.export(name, tools.environment(shared, port)) if name in tool_files.SHELLS else None
                edit = tool_files.inspect(folder, name, port, source, shell, shared if shell else [name])
            else:
                edit = tool_files.inspect(folder, name)
            if edit is None:
                continue
            saved = edit.record
            if edit.left and action != 'off':
                print(name, tr('Нашей настройки в файле уже нет или вы её изменили. Выполните tools off, '
                               'затем при желании tools on.',
                               'Our setting is gone or you changed it. Run tools off, then tools on if wanted.'),
                      file=sys.stderr)
                failed = True
                continue
            current = (saved['source'], saved['port'])
            if (name in tool_files.SHELLS and edit.saved[0] is not None and shared
                    and ('env' not in shared or action == 'on')):
                if not set(shared).intersection(saved['owners']) and action != 'on':
                    continue
                if action != 'status' and set(saved['owners']) != set(shared):
                    print(name, tr('Общий файл уже используется. Для всех программ сразу выполните tools off env.',
                                   'Shared file in use. Run tools off env for all terminal tools.'), file=sys.stderr)
                    failed = True
                    continue
            if edit.saved[0] is not None and action != 'off':
                if action == 'status' and current not in checked:
                    checked.add(current)
                    if not _check(data, *current):
                        failed = True
                if edit.before[0] == edit.after and saved['before'] != saved['after']:
                    print(name, tr('Изменение не завершено. Выполните tools off.',
                                   'Incomplete change. Run tools off.'), file=sys.stderr)
                    failed = True
                elif endpoint and current != endpoint:
                    print(name, tr('Уже выбран другой порт. Сначала выполните tools off.',
                                   'Another port is saved. Run tools off first.'), file=sys.stderr)
                    failed = True
                else:
                    print(name, tr('уже настроено', 'already set'), edit.path)
                continue
            if name in tool_files.SHELLS:
                print(', '.join(shared) if shared else 'env',
                      tr('общий файл для терминала', 'shared terminal file'), edit.path)
            else:
                print(name, edit.path)
            if edit.replacing:
                print(tr('  Заменит существующую настройку прокси. Прежнее значение сохранится для tools off.',
                         '  Replaces an existing proxy setting. The previous value is saved for tools off.'))
            if name == 'docker' and endpoint:
                tools.docker_notice(port)
            if edit.left:
                print(tr('  Вы изменили или убрали настройку сами: она оставлена как есть.',
                         '  You changed or removed the setting yourself: it is left as it is.'))
                for key, value in edit.left:
                    if value is not None:
                        print(tr('  До tools on было:', '  Before tools on it was:'), key, value)
            edits.append(edit)
        except _ERRORS:
            _problem(name)
            failed = True
    if action == 'status':
        if not checked:
            print(tr('Нет сохранённых настроек.', 'No saved settings.'))
        if not checked or args.port is not None or args.source:
            if not _check(data, args.source or ('gateway' if args.port is not None else None), args.port):
                failed = True
    if edits and endpoint:
        if shared:
            print(tr('Загрузите файл для своей оболочки вручную. Он действует на весь терминал:',
                     'Load the file for your shell yourself. It affects the whole terminal:'))
            for shell, command in (('sh', '.'), ('fish', 'source'), ('ps1', '.')):
                print(f'  {command} "{folder / ("proxy." + shell)}"')
            already = [key for key in tools.environment(shared, endpoint[1]) if os.environ.get(key)]
            if already:
                print(tr('Файл заменит уже заданные в этом терминале переменные:',
                         'The file replaces variables already set in this terminal:'), ', '.join(already))
        if not args.yes and not _confirm(tr('Применить изменения? [д/Н] ', 'Apply changes? [y/N] ')):
            return 1
        if not _check(data, *endpoint):
            return 1
    if edits:
        sys.stdout.flush()
        lock = tool_files.safe_path(folder / 'settings.lock', create=True)
        tool_files.read(lock)
        with maintenance.exclusive_lock(lock):
            for edit in edits:
                try:
                    edit.apply()
                except _ERRORS:
                    _problem(edit.journal.stem)
                    failed = True
        print(tr('Проверьте результат через tools status.', 'Check the result with tools status.') if endpoint else
              tr('Закройте терминалы, где загружали файл прокси.', 'Close terminals that loaded the proxy file.'))
    return int(failed)


def _unchanged(data, endpoint, current, read):
    # The prompt can outlive either the local port or the setting we offered to replace.
    try:
        if tools.endpoint(data, *endpoint) == endpoint and read() == current:
            return True
    except (tools.Unavailable, clients.DevClientError):
        pass
    print(tr('Порт или настройки прокси изменились. Повторите команду.',
             'The port or proxy settings changed. Run the command again.'), file=sys.stderr)
    return False


def _winhttp(args, folder):
    sub = args.winhttp_action
    try:
        if sub == 'status':
            current = winhttp.show_proxy()
            if current['direct']:
                print(tr('WinHTTP: напрямую (без прокси).', 'WinHTTP: direct access (no proxy server).'))
            else:
                print(tr('WinHTTP: прокси', 'WinHTTP: proxy'), current['server'])
                if current['bypass']:
                    print(tr('  Обход:', '  Bypass:'), current['bypass'])
            saved = tool_files.read(folder / 'winhttp.json')
            if saved[0] is not None:
                print(tr('Есть сохранённая запись для tools winhttp off.',
                         'A saved undo record is present for tools winhttp off.'))
            return 0
        if sub == 'on':
            endpoint = _check(folder.parent, args.source or ('gateway' if args.port is not None else None), args.port)
            if not endpoint:
                return 1
            plan = winhttp.plan_on(folder, endpoint[1], endpoint[0])
            if plan.already_set:
                print(tr('WinHTTP уже настроен на этот порт.', 'WinHTTP is already set to this port.'))
                return 0
            print(tr('Будет выполнена команда:', 'Command to run:'), ' '.join(plan.command))
            if plan.replacing:
                print(tr('  Заменит текущую настройку WinHTTP. Прежнее значение сохранится для tools winhttp off.',
                         '  Replaces the current WinHTTP setting. Previous values are saved for tools winhttp off.'))
            if not args.yes and not _confirm(tr('Применить изменения? [д/Н] ', 'Apply changes? [y/N] ')):
                return 1
            if not _unchanged(folder.parent, endpoint, plan.current, winhttp.show_proxy):
                return 1
            winhttp.apply_on(plan)
            print(tr('Готово. Проверить: tools winhttp status. Вернуть: tools winhttp off.',
                     'Done. Check: tools winhttp status. Restore: tools winhttp off.'))
            return 0
        plan = winhttp.plan_off(folder)
        if plan is None:
            print(tr('Нет сохранённых настроек WinHTTP.', 'No saved WinHTTP settings.'))
            return 0
        if plan.left_alone:
            print(tr('WinHTTP изменён вручную: текущее значение оставлено как есть.',
                     'WinHTTP was changed manually: current value left as it is.'))
            before = plan.record['before']
            print(tr('  До tools winhttp on было:', '  Before tools winhttp on it was:'),
                  tr('напрямую', 'direct') if before['direct'] else before['server'])
            if before.get('bypass'):
                print(tr('  Обход:', '  Bypass:'), before['bypass'])
        elif plan.command is not None:
            print(tr('Восстановление:', 'Restoring:'), ' '.join(plan.command))
        winhttp.apply_off(plan)
        return 0
    except winhttp.WinHTTPError as exc:
        print(str(exc), file=sys.stderr)
        return 1


def _emulator(args, data, folder):
    sub = args.emulator_action
    try:
        if sub == 'status':
            found = emulator.list_emulators()
            if not found:
                print(tr('Нет запущенных эмуляторов Android.', 'No running Android emulators.'))
            for serial in found:
                current = emulator.get_proxy(serial)
                print(serial, current or tr('без прокси', 'no proxy'))
            try:
                _, port = tools.endpoint(data, args.source or ('gateway' if args.port is not None else None), args.port)
                print(tr('Разовый запуск:', 'One-shot launch:'), emulator.launch_hint(port))
            except (tools.Unavailable, clients.DevClientError):
                pass
            return 0
        serial = emulator.choose_emulator(args.serial)
        if sub == 'on':
            endpoint = _check(data, args.source or ('gateway' if args.port is not None else None), args.port)
            if not endpoint:
                return 1
            plan = emulator.plan_on(folder, serial, endpoint[1], endpoint[0])
            if plan.already_set:
                print(serial, tr('уже настроен на', 'already set to'), plan.target)
                return 0
            print(serial, tr('будет установлен http_proxy:', 'will set http_proxy:'), plan.target)
            if plan.current is not None:
                print(tr('  Прежнее значение сохранится для tools emulator off:',
                         '  Previous value is saved for tools emulator off:'), plan.current)
            if not args.yes and not _confirm(tr('Применить изменения? [д/Н] ', 'Apply changes? [y/N] ')):
                return 1
            if not _unchanged(data, endpoint, plan.current, lambda: emulator.get_proxy(serial)):
                return 1
            emulator.apply_on(plan)
            print(tr('Проверить:', 'Check:'), f'adb -s {serial} shell settings get global http_proxy')
            return 0
        plan = emulator.plan_off(folder, serial)
        if plan is None:
            print(serial, tr('нет сохранённой настройки.', 'no saved setting.'))
            return 0
        if plan.left_alone:
            print(serial, tr('настройка изменена вручную: оставлена как есть.',
                             'setting was changed manually: left as it is.'))
            print(tr('  До tools emulator on было:', '  Before tools emulator on it was:'),
                  plan.record['before'] or tr('без прокси', 'no proxy'))
        emulator.apply_off(plan)
        print(serial, tr('готово.', 'done.'))
        return 0
    except emulator.EmulatorError as exc:
        print(str(exc), file=sys.stderr)
        return 1


def _check_proxy(args):
    try:
        diagnosis = proxy_auth.probe_proxy(args.proxy, timeout=args.timeout)
    except (proxy_auth.ProxyAuthError, OSError) as exc:
        message = str(exc) if isinstance(exc, proxy_auth.ProxyAuthError) else tr(
            'Не удалось подключиться к прокси.', 'Could not connect to the proxy.')
        print(message, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(diagnosis.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(diagnosis.summary)
        for step in diagnosis.steps:
            print(f'- {step}')
    return 0


def main(argv):
    boundary = argv.index('--') if '--' in argv else len(argv)
    command = argv[boundary + 1:]
    parser = _parser()
    try:
        args = parser.parse_args(argv[:boundary])
    except SystemExit as exc:
        return exc.code
    if (args.action == 'run') != bool(command) or args.action != 'run' and boundary != len(argv):
        parser.print_usage(sys.stderr)
        return 2
    if args.action == 'list':
        for name in tools.NAMES:
            print(name, tr('есть', 'installed') if tools.installed(name) else tr('нет', 'missing'),
                  tr('файл настроек', 'settings file') if name in tools.FILES else tr('терминал', 'terminal'))
        return 0
    if args.action == 'scope':
        print(winhttp.format_scope(), end='')
        return 0
    if args.action == 'check-proxy':
        return _check_proxy(args)
    data = (args.data or paths.default_data()).expanduser().resolve()
    try:
        if args.action == 'docker':
            endpoint = _check(data, args.source or ('gateway' if args.port is not None else None), args.port)
            if not endpoint:
                return 1
            print(docker_guide.render(endpoint[1], section=args.section), end='')
            return 0
        if args.action == 'winhttp':
            return _winhttp(args, data / 'tools')
        if args.action == 'emulator':
            return _emulator(args, data, data / 'tools')
        if args.action == 'run':
            endpoint = _check(data, args.source or ('gateway' if args.port is not None else None), args.port)
            if not endpoint:
                return 1
            if not args.watch:
                return tools.run(command, endpoint[1])
            watcher = watch_proxy.WatchProxy(endpoint[1])
            watcher.start()
            try:
                return tools.run(command, watcher.port)
            finally:
                watcher.stop()
                print(watcher.format_summary(), file=sys.stderr, flush=True)
        requested = list(dict.fromkeys(args.names + args.tool))
        if not set(requested) <= set(tools.NAMES):
            print(tr('Список программ: tools list', 'See tools list for available names.'), file=sys.stderr)
            return 2
        return _manage(args, data, data / 'tools', requested)
    except clients.DevClientError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (maintenance.DataBusy, *_ERRORS):
        _problem('tools')
        return 1
