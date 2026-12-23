"""Read-only CLI reference. Only fixed codes and translated advice leave this module."""
from __future__ import annotations

from proxy_workbench.base import diagnostics, i18n
from proxy_workbench.base.i18n import tr


# Keep the code that the user saw, even when two components describe the same fault.
_ALIASES = {
    'EACCES': 'STARTUP_ACCESS_DENIED',
    'EPERM': 'STARTUP_ACCESS_DENIED',
    'EROFS': 'STARTUP_ACCESS_DENIED',
    'ENOSPC': 'DISK_LOW',
    'EDQUOT': 'DISK_LOW',
    'EADDRINUSE': 'STARTUP_ADDRESS_IN_USE',
    'ECONNREFUSED': 'TCP_REFUSED',
    'ECONNRESET': 'TCP_RESET',
    'ETIMEDOUT': 'TIMEOUT',
    'STARTUP_DEPENDENCY_MISSING': 'DEPENDENCY_MISSING',
    'STARTUP_DISK_FULL': 'DISK_LOW',
    'STARTUP_DATABASE_NEWER': 'E_DATA_DB_VERSION_AHEAD',
    'STARTUP_DATABASE_FOREIGN': 'DATABASE_FOREIGN',
    'E_DATA_DB_FOREIGN': 'DATABASE_FOREIGN',
    'E_DATA_DB_CORRUPT': 'DATABASE_CORRUPT',
    'LOCAL_NETWORK_UNAVAILABLE': 'DEVICE_NETWORK_DOWN',
    'TARGET_UNAVAILABLE': 'TARGET_OUTAGE',
    'SOURCE_DNS_ERROR': 'DNS_ERROR',
    'SOURCE_RATE_LIMITED': 'RATE_LIMITED',
    'SOURCE_TIMEOUT': 'TIMEOUT',
    'SOURCE_DEADLINE': 'DEADLINE_EXCEEDED',
    'SOURCE_REDIRECT_HOST': 'SOURCE_REDIRECT_*',
    'SOURCE_REDIRECT_INVALID': 'SOURCE_REDIRECT_*',
    'SOURCE_REDIRECT_TOO_MANY': 'SOURCE_REDIRECT_*',
    'SOURCE_REDIRECT_DOWNGRADE': 'SOURCE_REDIRECT_*',
    'SOURCE_BYTE_BUDGET': 'E_LIMIT_BUDGET',
    'SOURCE_REQUEST_BUDGET': 'E_LIMIT_BUDGET',
    'SOURCE_ITEM_BUDGET': 'E_LIMIT_BUDGET',
    'E_SECRET_UPSTREAM_AUTH_FAILED': 'AUTH_FAILED',
    'E_STATE_NO_PROXIES': 'NO_PROXIES',
    'E_GATEWAY_NO_UPSTREAM': 'E_STATE_POOL_EMPTY',
    'E_GATEWAY_DEADLINE': 'TIMEOUT',
}


def _local_advice(code):
    # No exception objects, filenames or actual machine state are needed for a lookup.
    reinstall = tr('Переустановите программу в этом окружении.', 'Reinstall the application in this environment.')
    check_folder = tr('Проверьте путь --data, права на папку и свободное место.',
                      'Check the --data path, directory permissions and free space.')
    preserve = tr('Закройте другие копии программы. Сохраните базу и журналы рядом с ней. '
                  'Запустите doctor на локальной копии.',
                  'Close other instances. Preserve the database and its journal files. '
                  'Run doctor on a local copy.')
    ports = tr('Закройте другую копию программы или выберите порт через --port, --api-port или --gateway-port.',
               'Close the other instance or choose a free port with --port, --api-port or --gateway-port.')
    resume = tr('В CLI повторите исходную команду run с теми же параметрами и папкой данных. '
                'В API проверьте задание по исходному ID. Только для состояния paused используйте '
                'POST /v1/jobs/{id}/resume.',
                'For the CLI, repeat the original run command with the same options and data folder. '
                'For the API, check the original job ID. Use POST /v1/jobs/{id}/resume only for a paused job.')
    return {
        'E_DATA_WRITE': (tr('Не удалось сохранить ход сбора или проверки.',
                            'Could not save collection or check progress.'), check_folder + ' ' + resume),
        'E_DATA_READ': (tr('Не удалось прочитать данные.', 'Could not read the data.'), check_folder),
        'E_STATE_JOB_INTERRUPTED': (tr('Задание прервано.', 'The job was interrupted.'), resume),
        'E_STATE_JOB_TRANSITION': (
            tr('Не удалось изменить состояние задания или его очереди.', 'The job or queue could not change state.'),
            tr('Проверьте текущее состояние задания и доступ к базе. Не запускайте вторую копию активного задания.',
               'Check the current job state and database access. Avoid duplicating an active job.')),
        'E_STATE_JOB_NOT_FOUND': (tr('Задание не найдено.', 'Job not found.'),
                                  tr('Проверьте ID задания и папку данных.', 'Check the job ID and data folder.')),
        'E_STATE_NO_OBSERVATION': (
            i18n.code_text('E_STATE_NO_OBSERVATION'),
            tr('Проверьте причину остановки и остаток лимита. Повторите незавершённые проверки.',
               'Check the stop reason and remaining budget. Retry the unfinished checks.')),
        'DEADLINE_EXCEEDED': (tr('Время выполнения истекло.', 'The run reached its time limit.'),
                              tr('Уменьшите объём задания или пересмотрите лимит времени.',
                                 'Reduce the job size or review the time limit.')),
        'E_LIMIT_BODY': (
            tr('Данные превышают допустимый размер.', 'The data exceeds the size limit.'),
            tr('Уменьшите объём запроса или выберите меньший источник. Проверьте лимит байтов.',
               'Reduce the request size or choose a smaller source. Check the byte limit.')),
        'SOURCE_INVALID_JSON': (
            tr('Источник не вернул корректный JSON.', 'The source did not return valid JSON.'),
            tr('Проверьте формат источника и выбранный способ разбора.',
               'Check the source format and selected parser.')),
        'SOURCE_HTTP_ERROR': (tr('Сервер источника вернул ошибку HTTP.', 'The source returned an HTTP error.'),
                              tr('Проверьте адрес источника и код ответа. Соблюдайте время ожидания Retry-After.',
                                 'Check the source address and response status. Respect Retry-After.')),
        'SOURCE_URL_INVALID': (tr('Некорректный адрес источника.', 'Invalid source address.'),
                               tr('Проверьте схему и имя сервера источника.', 'Check the source scheme and hostname.')),
        'STARTUP_ACCESS_DENIED': (
            tr('Система запретила доступ к файлу, папке или порту.', 'Access to a file, folder or port was denied.'),
            tr('Проверьте права на папку --data и возможность открывать локальные порты.',
               'Check permissions for the --data folder and local ports.')),
        'STARTUP_ADDRESS_IN_USE': (tr('Локальный порт уже занят.', 'A local port is in use.'), ports),
        'STARTUP_DATABASE': (tr('Не удалось открыть базу.', 'Could not open the database.'), preserve),
        'PYTHON_VERSION': (tr('Устаревшая версия Python.', 'Python is too old.'),
                           tr('Установите Python 3.11 или новее.', 'Install Python 3.11 or newer.')),
        'DEPENDENCY_MISSING': (tr('Не найден обязательный компонент.', 'A required component is missing.'), reinstall),
        'DEPENDENCY_VERSION': (tr('Установлена другая версия компонента.', 'Dependency version mismatch.'), reinstall),
        'RESOURCES_INVALID': (tr('Файлы программы повреждены или отсутствуют.',
                                 'Application files are missing or damaged.'), reinstall),
        'PORT_UNAVAILABLE': (tr('Не удалось открыть локальный порт.', 'Could not bind a local port.'), ports),
        'DISK_LOW': (tr('Недостаточно места на диске.', 'Insufficient disk space.'),
                     tr('Освободите место на диске с данными.', 'Free space on the data disk.')),
        'DISK_UNAVAILABLE': (tr('Объём свободного места неизвестен.', 'Free space is unknown.'), check_folder),
        'DATA_UNAVAILABLE': (tr('Папка данных не определена.', 'Cannot resolve the data folder.'), check_folder),
        'DATA_UNWRITABLE': (tr('Запись в папку данных невозможна.', 'Cannot write to the data folder.'), check_folder),
        'DATABASE_READ_ONLY': (tr('База доступна только для чтения.', 'The database is read-only.'), check_folder),
        'DATABASE_INVALID': (tr('Файл базы пуст или имеет неверный тип.', 'Empty or invalid database file.'), preserve),
        'DATABASE_BUSY': (tr('Есть незавершённый журнал SQLite.', 'A SQLite journal is pending.'), preserve),
        'DATABASE_UNREADABLE': (tr('Не удалось прочитать базу SQLite.', 'Cannot read the SQLite database.'), preserve),
        'DATABASE_SCHEMA': (tr('В базе нет обязательных таблиц.', 'Required database tables are missing.'), preserve),
        'DATABASE_CHECK_INCOMPLETE': (tr('Время проверки SQLite истекло.', 'SQLite check timed out.'), preserve),
        'DATABASE_CORRUPT': (tr('База не прошла проверку целостности.', 'Database integrity check failed.'), preserve),
        'DATABASE_FOREIGN': (tr('В папке данных лежит база другой программы.',
                                'The database belongs to another application.'),
                             tr('Выберите другую папку через --data.', 'Choose another folder with --data.')),
        'DATABASE_VERSION': (tr('Версия схемы базы не совпадает с ожидаемой.', 'Database schema version mismatch.'),
                             tr('Сохраните резервную копию и проверьте совместимость версии программы.',
                                'Back up the data and check application compatibility.')),
        'E_DATA_MIGRATION_FAILED': (tr('Не удалось обновить базу.', 'Database migration failed.'), preserve),
        'E_DATA_BACKUP_FAILED': (
            tr('Не удалось создать или проверить резервную копию.', 'Could not create or verify the backup.'),
            tr('Сохраните исходные файлы. Проверьте права, свободное место и целостность копии перед восстановлением.',
               'Keep the original files. Check permissions, free space and backup integrity before restoring.')),
        'E_IMPORT_REVISION': (tr('Предпросмотр импорта устарел.', 'The import preview is out of date.'),
                              tr('Заново откройте предпросмотр.', 'Review a fresh preview before importing.')),
        'E_IMPORT_PARTIAL': (tr('Импорт выполнен частично.', 'Only part of the import completed.'),
                             tr('Изучите отклонённые строки перед повтором.', 'Review rejected rows before retrying.')),
        'E_STATE_SNAPSHOT_SCHEMA': (tr('Неверный формат снимка.', 'Invalid snapshot format.'),
                                    tr('Проверьте версию программы и создайте новый снимок.',
                                       'Check the application version and create a fresh snapshot.')),
        'E_GATEWAY_SLOT_UNAVAILABLE': (tr('Нет свободного места для подключения к шлюзу.', 'No gateway slot is free.'),
                                       tr('Дождитесь свободного места.', 'Wait for a free connection slot.')),
        'E_GATEWAY_TRANSPORT_UNSUPPORTED': (tr('Шлюз не поддерживает этот протокол.', 'Unsupported gateway transport.'),
                                            tr('Проверьте протокол клиента.', 'Check the client protocol.')),
    }.get(code)


def _api_action(code):
    if code == 'E_DATA_DB_VERSION_AHEAD':
        return tr('Обновите программу или выберите другую папку через --data. Сохраните исходную базу.',
                  'Update the application or choose another folder with --data. Preserve the original database.')
    if code == 'E_AUTH_ORIGIN':
        return tr('Проверьте локальный адрес API и заголовки Host и Origin.',
                  'Check the local API address and the Host and Origin headers.')
    if code.startswith('E_AUTH_'):
        return tr('Проверьте срок действия, права и область ключа API. Не вставляйте ключ в журнал.',
                  'Check the API key expiry, permissions and scope. Keep the key out of logs.')
    if code == 'E_CONFLICT_IDEMPOTENCY':
        return tr('Проверьте результат первого запроса. Для другой операции нужен новый Idempotency-Key.',
                  'Check the first request’s result. Use a new Idempotency-Key for a different operation.')
    if code in ('E_CONFLICT_BUSY', 'E_STATE_JOB_RUNNING', 'E_LIMIT_QUEUE'):
        return tr('Проверьте активные задания. Дождитесь завершения текущей операции.',
                  'Check active jobs. Wait for the current operation to finish.')
    if code == 'E_SECRET_UPSTREAM_AUTH_REQUIRED':
        return tr('Задайте учётные данные в хранилище паролей.', 'Set the credentials in the password store.')
    if code == 'E_SERVICE_UNAVAILABLE':
        return tr('Проверьте состояние локального сервиса и задания перед повтором.',
                  'Check local service and job status before retrying.')
    return tr('Сверьте метод, путь и поля запроса со схемой API.',
              'Check the method, path and fields against the API schema.')


def explain(raw):
    """Match exact names only. The generic diagnostics fallback echoes its input."""
    if not isinstance(raw, str) or not raw or len(raw) > 64 or not raw.isascii():
        return None
    code = raw if raw in diagnostics.EXCEPTION_CODES else raw.upper()
    key = _ALIASES.get(code, code)
    if key in diagnostics.EXCEPTION_CODES:
        key = diagnostics.EXCEPTION_CODES[key][1]
    resolved, _ = diagnostics.resolve_help_code(key)
    if resolved in diagnostics.CODES:
        help_text = diagnostics.CODES[resolved]
        return code, help_text.title(), help_text.action()
    local = _local_advice(key)
    if local:
        return code, *local
    if key in i18n.CODES:
        return (code, i18n.code_text(key),
                tr('Проверьте профиль, фильтры и результат последнего измерения.',
                   'Review the profile, filters and most recent measurement.'))
    if not key.startswith('E_'):
        return None
    # This catalogue is standard-library only. Never pass through an API error's
    # dynamic message, details, or raw exception text.
    from proxy_workbench.web.api.v1 import MESSAGES
    if key in MESSAGES:
        return code, tr(*MESSAGES[key]), _api_action(key)
    return None
