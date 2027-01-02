"""Terminal diagnostics. Only public option names, constants and counts reach the user."""

import argparse
import errno
import math
import re
import socket
import sqlite3
import ssl
import sys

import httpx

from proxy_workbench.base import diagnostics
from proxy_workbench.base.i18n import tr


class Parser(argparse.ArgumentParser):
    """Keep argparse's grammar and exit status, discard its copies of argv."""

    def error(self, message):
        # argparse embeds rejected values even in errors about an unrelated flag.
        # Never try to redact that text. Resolve only the declared argument name.
        name = re.match(r'^[^:]*? (--[\w-]+(?:/--[\w-]+)*|command):', message)
        option = name[1].split('/')[0] if name else None
        action = self._option_string_actions.get(option)
        if action is None:
            hint = tr('Проверьте команду и параметры в --help. Для проверки базы есть scan, '
                      'для списка адресов — test, для источника — source check.',
                      'Check the command and options with --help. Use scan for stored addresses, '
                      'test for a list of addresses or source check for a source.')
        elif action.choices:
            choices = ', '.join(str(item) for item in action.choices if item)
            hint = tr(f'{option} принимает одно из значений ({choices}).',
                      f'Choose one of these values for {option} ({choices}).')
        elif action.type is int:
            hint = tr(f'Укажите целое число для {option}.', f'Supply an integer for {option}.')
        elif action.type is float:
            hint = tr(f'Укажите число для {option}. Дробную часть отделите точкой.',
                      f'Supply a number for {option}. Use a decimal point.')
        elif action.nargs == 0:
            hint = tr(f'Укажите {option} без значения. Проверьте совместимость параметров в --help.',
                      f'Use {option} without a value. Check compatible options in --help.')
        else:
            hint = tr(f'Проверьте значение {option} и совместимость параметров в --help.',
                      f'Check the value for {option} and compatible options in --help.')
        self.reject(hint)

    def reject(self, hint):
        """Only for trusted, already translated diagnostics, never exception text."""
        self.print_usage(sys.stderr)
        self.exit(2, tr(f'{self.prog}: ошибка: {hint}\n', f'{self.prog}: error: {hint}\n'))


def numeric_options(p, args, limits):
    positive = ['attempts', 'workers', 'max_bytes', 'timeout', 'connect_timeout',
                'source_timeout', 'prefilter_timeout', 'max_per_host', 'judge_concurrency',
                'collect_max_items', 'collect_max_requests', 'collect_max_bytes']
    nonnegative = ['top', 'rate', 'max_latency', 'want', 'prefilter', 'min_host_interval', 'watch', 'deadline']
    if args.command in ('collect', 'run', 'scan', 'test'):
        nonnegative.extend(('max_requests', 'run_max_bytes'))
    for field in positive + nonnegative:
        value = getattr(args, field)
        if value is None:
            continue
        minimum = field in positive
        if (isinstance(value, float) and not math.isfinite(value)) or value < 0 or (minimum and value == 0):
            option = '--' + field.replace('_', '-')
            bound = '> 0' if minimum else '≥ 0'
            p.reject(tr(f'Укажите для {option} конечное число {bound}.',
                        f'Supply a finite number {bound} for {option}.'))
    for field, (low, high) in limits.items():
        if not low <= getattr(args, field) <= high:
            option = '--' + field.replace('_', '-')
            p.reject(tr(f'Укажите для {option} значение от {low} до {high}.',
                        f'Choose a value from {low} to {high} for {option}.'))


def busy():
    return tr('Рабочая папка или коллекция уже используется другим запуском. Дождитесь завершения активного задания и повторите команду.',
              'The data folder or collection is already used by another run. Wait for the active job to finish and retry.')


def storage():
    return tr('Не удалось открыть или сохранить данные. Проверьте --data, права доступа и свободное место. Сохраните имеющиеся файлы.',
              'Could not open or save data. Check --data, permissions and free space. Keep the existing files intact.')


def network():
    return tr('Не удалось подключиться. Проверьте сеть, адрес сервиса и доступ к нему.',
              'Connection failed. Check your network, the service address and your access to it.')


def timeout():
    return tr('Истекло время ожидания. Проверьте доступность сервиса и тайм-аут запроса.',
              'The request timed out. Check service availability and the request timeout.')


def dns():
    return tr('Не удалось определить адрес сервиса. Проверьте имя узла и доступность DNS.',
              'Could not resolve the service address. Check the hostname and DNS availability.')


def tls():
    return tr('Не удалось установить защищённое соединение. Проверьте сертификат и часы устройства.',
              'TLS connection failed. Check the certificate and the device clock.')


def resume():
    return tr('Не удалось продолжить задание. Проверьте состояние очереди, исходную коллекцию и профиль. '
              'Повторите исходную команду с теми же параметрами и --data.',
              'Could not resume the job. Check the queue, original collection and profile. '
              'Retry the original command with the same options and --data.')


_CODES = {
    'E_DATA_DB_VERSION_AHEAD': ('База создана более новой версией. Откройте её в совместимой версии приложения.',
                                'A newer version wrote this database. Open it with a compatible app version.'),
    'E_DATA_DB_FOREIGN': ('Эта база принадлежит другой программе. Укажите рабочую папку приложения через --data.',
                          'This database belongs to another application. Point --data at the workbench folder.'),
    'E_DATA_DB_CORRUPT': ('База не читается. Сохраните её копию и проверьте резервную копию перед восстановлением.',
                          'Cannot read the database. Keep a copy and verify your backup before restoring.'),
    'E_IMPORT_FORMAT': ('Проверьте --import-format и структуру файла через import preview.',
                        'Check --import-format and the file layout with import preview.'),
    'E_IMPORT_ENCODING': ('Сохраните файл в UTF-8 и повторите import preview.',
                          'Save the file as UTF-8 and repeat import preview.'),
    'E_IMPORT_SIZE': ('Разделите файл на меньшие части и выполните import preview для каждой.',
                      'Split the file into smaller parts and use import preview on each one.'),
    'E_IMPORT_EMPTY': ('В файле нет подходящих записей. Проверьте --input и --import-format.',
                       'No usable records. Check --input and --import-format.'),
    'E_IMPORT_REVISION': ('Коллекция изменилась. Повторите import preview перед записью.',
                          'The collection changed. Repeat import preview before committing.'),
    'E_IMPORT_PARTIAL': ('Есть отклонённые строки. Посмотрите import preview и исправьте файл.',
                         'Some rows were rejected. Review import preview and correct the file.'),
    'E_IMPORT_CANCELLED': ('Импорт отменён. Проверьте состояние через import list.',
                           'Import cancelled. Check its state with import list.'),
    'E_IMPORT_NO_COLLECTION': ('Укажите действующую коллекцию через --collection.',
                               'Select an active collection with --collection.'),
    'E_VALIDATION_SCHEMA': ('Проверьте сопоставление колонок через import preview.',
                            'Review the column mapping with import preview.'),
    'E_LIMIT_QUEUE': ('Слишком длинная очередь. Сократите выборку и повторите команду.',
                      'The queue is too large. Narrow the selection and retry.'),
}


def explain(exc, stage):
    """Translate known failure classes and phases without formatting exception data."""
    while isinstance(exc, ExceptionGroup):
        exc = exc.exceptions[0]
    code = getattr(exc, 'code', None)
    if not isinstance(code, str):
        code = None
    delay = getattr(exc, 'retry_after', None)
    if code == 'E_CONFLICT_REVISION' and type(delay) is int and delay > 0:
        return tr(f'Сервис попросил подождать. Повторите команду не раньше чем через {delay} с.',
                  f'The service requested a pause. Wait at least {delay} seconds before retrying.')
    if code in _CODES and (stage == 'import' or code != 'E_VALIDATION_SCHEMA'):
        return tr(*_CODES[code])
    if code == 'E_CONFLICT_BUSY' or getattr(exc, 'sqlite_errorname', None) in ('SQLITE_BUSY', 'SQLITE_LOCKED'):
        return busy()
    if code in ('E_CONFLICT_REVISION', 'E_CONFLICT_IDEMPOTENCY', 'E_STATE_JOB_TRANSITION',
                'E_STATE_JOB_NOT_FOUND', 'E_STATE_ITEM_NOT_FOUND'):
        return resume()
    if isinstance(exc, sqlite3.Error) or (code and code.startswith('E_DATA_')):
        return storage()
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return timeout()
    if isinstance(exc, socket.gaierror) or code == 'SOURCE_DNS_ERROR':
        return dns()
    if isinstance(exc, ssl.SSLError):
        return tls()
    if isinstance(exc, (httpx.HTTPError, ConnectionError)) or (
            isinstance(exc, OSError) and exc.errno in (errno.ENETDOWN, errno.ENETUNREACH, errno.EHOSTUNREACH)):
        return network()
    if stage == 'input':
        return tr('Проверьте --input, права чтения, кодировку UTF-8 и ограничения размера списка.',
                  'Check --input, read permissions, UTF-8 encoding and list size limits.')
    if stage == 'source check':
        return tr('Проверьте ID или адрес источника и --source-format. Список адресов построчно — line, данные JSON — json-records.',
                  'Check the source ID or URL and --source-format. A list with one address in a line is line, JSON data is json-records.')
    if stage == 'config':
        return tr('Проверьте --url, --config или --check-bundle. Нужна доступная цель HTTP(S) без данных входа и корректные правила ответа.',
                  'Check --url, --config or --check-bundle. Supply an HTTP(S) target without credentials and valid response rules.')
    if stage == 'judge':
        return tr('Проверьте доступность сервиса и формат ответа.', 'Check service availability and response format.')
    if stage == 'collect' and isinstance(exc, (ValueError, TypeError, FileNotFoundError, IsADirectoryError)):
        return tr('Проверьте пути --input, --sources или --source-bundle, кодировку UTF-8 и формат списка источников.',
                  'Check --input, --sources or --source-bundle, UTF-8 encoding and the source list format.')
    if stage == 'profile' and isinstance(exc, (FileNotFoundError, UnicodeError)):
        return tr('Не найден читаемый профиль. Проверьте --data и выполните scan или run перед export.',
                  'No readable profile found. Check --data and complete scan or run before export.')
    if stage == 'import' and isinstance(exc, (PermissionError, FileNotFoundError, IsADirectoryError)):
        return tr('Проверьте --input, права чтения файла и доступ к --data.',
                  'Check --input, file read permissions and access to --data.')
    if isinstance(exc, OSError) or stage == 'storage':
        return storage()
    if stage == 'resume':
        return resume()
    if diagnostics.is_known_code(code) and code not in ('E_STATE_SNAPSHOT_STATIC', 'E_VALIDATION_FIELD'):
        info = diagnostics.help_for(code)
        return f'{info.title}. {info.action}'
    if stage == 'import':
        return tr('Проверьте --input, формат файла и коллекцию. Просмотрите import preview перед записью.',
                  'Check --input, file format and collection. Review import preview before committing.')
    if stage in ('export', 'get', 'profile'):
        return tr('Проверьте --data, фильтры и наличие опубликованных результатов. После успешной проверки повторите export.',
                  'Check --data, filters and published results. Repeat export after a successful scan.')
    return tr('Не удалось завершить команду. Проверьте параметры в --help и состояние задания перед повтором.',
              'Could not finish the command. Check options in --help and the job state before retrying.')


def source_failure(error):
    """The report retains the adapter code. Console output accepts only known tokens."""
    if diagnostics.is_known_code(error):
        return error, diagnostics.code_action(error)
    if error == 'SOURCE_DNS_ERROR':
        return error, dns()
    if error in ('ConnectTimeout', 'TimeoutError', 'ReadTimeout', 'WriteTimeout', 'PoolTimeout'):
        return error, timeout()
    if error in ('ConnectError', 'ReadError', 'WriteError', 'RemoteProtocolError', 'SOURCE_HTTP_ERROR'):
        return error, network()
    if error == 'SOURCE_RATE_LIMITED':
        return error, tr('Источник ограничил частоту запросов. Дождитесь окончания паузы.',
                         'The source limited requests. Wait for its retry window.')
    if error in ('SOURCE_TOO_LARGE', 'SOURCE_LINE_TOO_LARGE', 'SOURCE_TRUNCATED', 'SOURCE_PAGE_LIMIT',
                 'SOURCE_CANDIDATE_LIMIT', 'SOURCE_RECORD_LIMIT', 'SOURCE_BYTE_BUDGET',
                 'SOURCE_REQUEST_BUDGET', 'SOURCE_ITEM_BUDGET'):
        return error, tr('Достигнут лимит сбора. Проверьте размер списка и ограничения источника.',
                         'Collection limit reached. Check the list size and source limits.')
    if error in ('SOURCE_PRIVATE_DESTINATION', 'SOURCE_URL_INVALID', 'SOURCE_REDIRECT_HOST',
                 'SOURCE_REDIRECT_INVALID', 'SOURCE_REDIRECT_TOO_MANY', 'SOURCE_REDIRECT_DOWNGRADE'):
        return error, tr('Проверьте адрес и перенаправления источника.', 'Check the source URL and redirects.')
    if error not in ('SOURCE_INVALID_UTF8', 'SOURCE_ADAPTER_ERROR', 'SOURCE_INVALID_JSON'):
        error = tr('сбой', 'failed')
    return error, tr('Проверьте доступность и формат списка источника.', 'Check source availability and list format.')
