"""One proxy for installed developer tools, with independent offline undo."""
import argparse
import os
from pathlib import Path
import sys

from proxy_workbench.base import maintenance, paths
from proxy_workbench.base.i18n import tr
from proxy_workbench.integrations.dev import clients, tool_files, tools

_ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError, RecursionError)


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
    ):
        item = actions.add_parser(name, allow_abbrev=False, help=help_text, description=help_text)
        if name == 'list':
            continue
        item.add_argument('--data', type=Path, help=tr('папка данных', 'data folder'))
        if name != 'run':
            item.add_argument('names', metavar='TOOL', nargs='*', help=', '.join(tools.NAMES))
            item.add_argument('--tool', choices=tools.NAMES, action='append', default=[])
        if name in ('on', 'off'):
            item.add_argument('--yes', action='store_true', help=tr('без вопроса', 'skip confirmation'))
        if name != 'off':
            source = item.add_mutually_exclusive_group()
            source.add_argument('--vpn', dest='source', action='store_const', const='vpn',
                                help=tr('только подключённый VPN', 'only the connected VPN'))
            source.add_argument('--port', type=int, help=tr('порт шлюза', 'gateway port'))
    return parser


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
            if name in tool_files.SHELLS and edit.saved[0] is not None and shared and 'env' not in shared:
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
        if not args.yes:
            try:
                if input(tr('Применить изменения? [д/Н] ', 'Apply changes? [y/N] ')).strip().lower() not in (
                        'y', 'yes', 'д', 'да'):
                    return 1
            except EOFError:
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
    data = (args.data or paths.default_data()).expanduser().resolve()
    try:
        if args.action == 'run':
            endpoint = _check(data, args.source or ('gateway' if args.port is not None else None), args.port)
            return tools.run(command, endpoint[1]) if endpoint else 1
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
