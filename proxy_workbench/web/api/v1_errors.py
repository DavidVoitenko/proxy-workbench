"""Control API errors, status codes and safe translation of service refusals."""
from __future__ import annotations

import re

from proxy_workbench.base.i18n import tr


# --- error codes: the shared contract, plus the three this surface adds.
ERROR_DOMAIN_STATUS = {
    'AUTH': 401, 'VALIDATION': 400, 'CONFLICT': 409, 'STATE': 409, 'TIME': 409,
    'DATA': 409, 'IMPORT': 400, 'SECRET': 409, 'LIMIT': 413, 'GATEWAY': 502,
}
CODE_STATUS = {
    'E_VALIDATION_METHOD': 405,
    'E_STATE_NOT_FOUND': 404,
    'E_AUTH_ORIGIN': 403,
    'E_LIMIT_QUEUE': 429,
    'E_LIMIT_CONCURRENCY': 429,
    'E_SERVICE_UNAVAILABLE': 503,
}
MESSAGES = {
    'E_AUTH_MISSING': (
        'Требуется ключ: передайте его в заголовке Authorization: Bearer.',
        'a key is required: send it in the Authorization: Bearer header'),
    'E_AUTH_INVALID': ('Ключ не найден или неверный.', 'the key is unknown or wrong'),
    'E_AUTH_EXPIRED': ('Срок действия ключа истёк.', 'the key has expired'),
    'E_AUTH_REVOKED': ('Ключ отозван.', 'the key has been revoked'),
    'E_AUTH_DISABLED': ('Ключ отключён администратором.', 'the key is disabled by an administrator'),
    'E_AUTH_PERMISSION': ('У ключа нет права на эту операцию.',
                           'the key has no permission for this operation'),
    'E_AUTH_SCOPE': ('Ключ не ограничен этим объектом.', 'the key is not scoped to this object'),
    'E_AUTH_RATE_LIMITED': ('Превышен лимит запросов для этого ключа.',
                            'the request rate limit for this key is exceeded'),
    'E_AUTH_ORIGIN': ('Заголовок Host или Origin не соответствует сетевой модели.',
                      'the Host or Origin header does not match the network model'),
    'E_AUTH_ROTATION_GRACE': ('Это прежний секрет ключа: для управления ключами нужен новый.',
                              'this is the previous secret of the key: managing keys needs the new one'),
    'E_VALIDATION_SCHEMA': ('Тело запроса должно быть объектом JSON.',
                            'the request body must be a JSON object'),
    'E_VALIDATION_FIELD': ('Поле не прошло проверку.', 'a field did not pass validation'),
    'E_VALIDATION_UNKNOWN_FIELD': ('Неизвестное поле: молча игнорировать параметр нельзя.',
                                   'unknown field: a parameter is never ignored silently'),
    'E_VALIDATION_METHOD': ('Метод не поддерживается для этого пути.',
                            'this method is not supported for this path'),
    'E_CONFLICT_REVISION': ('Ревизия устарела. Перечитайте объект и повторите.',
                            'the revision is stale: read the object again and retry'),
    'E_CONFLICT_IDEMPOTENCY': ('Idempotency-Key уже использован с другим телом.',
                               'the Idempotency-Key was already used with a different body'),
    'E_CONFLICT_BUSY': ('База занята другим исполнителем.', 'another writer holds the database'),
    'E_STATE_NOT_FOUND': ('Объект не найден или недоступен для этого ключа.',
                          'the object does not exist or is not available to this key'),
    'E_STATE_NO_SNAPSHOT': ('Нет опубликованного снимка.', 'no published snapshot exists'),
    'E_STATE_SNAPSHOT_STALE': ('Снимок истёк.', 'the snapshot has expired'),
    'E_STATE_JOB_RUNNING': ('Задание уже выполняется.', 'the job is already running'),
    'E_STATE_KEY_NOT_REVOKED': ('Удалить можно только отозванный ключ.',
                                'only a revoked key can be deleted'),
    'E_TIME_UNKNOWN': ('Время измерения неизвестно.', 'the measurement time is unknown'),
    'E_DATA_DB_VERSION_AHEAD': ('База создана более новой версией программы.',
                                'the database was created by a newer program version'),
    'E_SECRET_UPSTREAM_AUTH_REQUIRED': ('Для этого endpoint нужны учётные данные.',
                                        'this endpoint needs upstream credentials'),
    'E_LIMIT_BODY': ('Тело запроса больше допустимого.', 'the request body is too large'),
    'E_LIMIT_QUEUE': ('Очередь заполнена.', 'the queue is full'),
    'E_LIMIT_CONCURRENCY': ('Достигнут лимит одновременных операций.',
                            'the concurrency limit is reached'),
    'E_LIMIT_BUDGET': ('Бюджет задания исчерпан.', 'the job budget is exhausted'),
    'E_SERVICE_UNAVAILABLE': ('Сервисный слой не отвечает или вернул неверный ответ.',
                              'the service layer is unavailable or returned an invalid answer'),
}
STATUS_ERROR_CODE = {
    400: 'E_VALIDATION_FIELD', 401: 'E_AUTH_MISSING', 403: 'E_AUTH_PERMISSION',
    404: 'E_STATE_NOT_FOUND', 405: 'E_VALIDATION_METHOD', 409: 'E_CONFLICT_REVISION',
    410: 'E_STATE_SNAPSHOT_STALE', 413: 'E_LIMIT_BODY', 429: 'E_LIMIT_QUEUE',
    500: 'E_SERVICE_UNAVAILABLE', 502: 'E_GATEWAY_NO_UPSTREAM', 504: 'E_GATEWAY_DEADLINE',
}


def default_status(code):
    """HTTP status of an ``E_*`` code; the code decides it, not the call site."""
    if code in CODE_STATUS:
        return CODE_STATUS[code]
    domain = code.split('_', 2)[1] if code.count('_') >= 2 else 'STATE'
    return ERROR_DOMAIN_STATUS.get(domain, 400)


class ApiError(Exception):
    """One documented error: stable code, localizable text, a recovery action."""

    def __init__(self, code, *, action=None, details=None, status=None,
                 retry_after=None, message=None, allow=None):
        super().__init__(code)
        self.code = code
        self.status = status or default_status(code)
        self.message = message or tr(*MESSAGES.get(code, (code, code)))
        self.action = action
        self.details = details or {}
        self.retry_after = retry_after
        self.allow = allow

    def body(self):
        error = {'code': self.code, 'message': self.message}
        if self.action:
            error['action'] = self.action
        if self.details:
            error['details'] = self.details
        return {'error': error}


class _LoginPaused(ApiError):
    def __init__(self, retry):
        super().__init__('E_AUTH_RATE_LIMITED', status=429, retry_after=retry,
                         message=tr('Слишком много неудачных попыток входа.', 'Too many failed sign-in attempts.'))


def field_error(name, detail, *, code='E_VALIDATION_FIELD', action=None):
    return ApiError(code, action=action, details={'field': name, 'reason': detail})


#: A domain refusal the service layer already decided on, by the domain of its code.
#: An upstream exception can include a URL, a local path or credentials.
#: Only a structured code and a fixed message may cross this boundary.
DOMAIN_STATUS = (
    ('E_AUTH_', 403), ('E_VALIDATION_', 400), ('E_CONFLICT_', 409),
    ('E_SECRET_', 409), ('E_LIMIT_', 429), ('E_TIME_', 409),
    ('E_STATE_', 409), ('E_EXPORT_', 409), ('E_DATA_', 409), ('E_GATEWAY_', 502),
)


def _domain_refusal(exc):
    """Translate a domain error of the service layer into the API's own answer.

    Every exception used to become ``E_SERVICE_UNAVAILABLE`` -- "the operation is
    not wired to the service layer" -- so a refusal the engine had already decided
    on (no snapshot, credentials not granted, nothing to export) reached the
    caller as a broken feature.  A refusal is a refusal, not an outage (F29,
    F24: a defect must not be reported as a missing function).
    """
    code = getattr(exc, 'code', None)
    if not isinstance(code, str) or not re.fullmatch(r'E_[A-Z0-9_]{1,78}', code):
        return None
    status = next((value for prefix, value in DOMAIN_STATUS if code.startswith(prefix)), 409)
    if code in MESSAGES:
        return ApiError(code, status=status)
    return ApiError(code, status=status,
                    message=tr('Операция отклонена. Проверьте код ошибки.',
                               'Operation refused. Check the error code.'))
