"""On-demand selection of a fixed explanation by a resident local Ollama model."""
from __future__ import annotations

import contextlib
import http.client
import json
import re
import socket
import threading
import time

from proxy_workbench.base import diagnostics


_NAME = re.compile(r'[a-z0-9][a-z0-9._-]{0,62}:[a-z0-9][a-z0-9._-]{0,31}')
_DIGEST = re.compile(r'(?:sha256:)?[0-9a-f]{64}')
_MAX_INFO = 1024 * 1024
_MAX_RESPONSE = 64 * 1024


def valid_model(name):
    return bool(type(name) is str and _NAME.fullmatch(name)
                and not any(word in name for word in ('cloud', 'remote', '..')))


class Refused(Exception):
    pass


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError
    return value


def _invalid(_value):
    raise ValueError


def _document(text):
    value = json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid)
    if type(value) is not dict:
        raise ValueError
    return value


def _reject_remote(entry):
    for key, value in entry.items():
        if ('remote' in key.lower() or 'cloud' in key.lower()) and value not in (None, '', False):
            raise Refused('ollama_not_local')
    details = entry.get('details')
    if (type(details) is not dict or details.get('format') != 'gguf'
            or any('remote' in key.lower() or 'cloud' in key.lower() for key in details)):
        raise Refused('ollama_not_local')


def _digest(data, model):
    rows = data.get('models')
    if type(rows) is not list:
        raise ValueError
    selected = [row for row in rows if type(row) is dict and row.get('name') == model]
    if len(selected) != 1:
        raise Refused('ollama_not_running')
    row = selected[0]
    _reject_remote(row)
    digest = row.get('digest')
    if (row.get('model', model) != model or type(row.get('size')) is not int or row['size'] <= 0
            or type(digest) is not str or not _DIGEST.fullmatch(digest)):
        raise Refused('ollama_not_local')
    return digest


@contextlib.contextmanager
def _loopback(timeout):
    """A single pinned HTTP connection, with a total deadline even for a slow response."""
    deadline = time.monotonic() + timeout
    conn = http.client.HTTPConnection('127.0.0.1', 11434, timeout=timeout)
    # Do not reconnect to a replacement server between inspection and inference.
    conn.auto_open = False
    with contextlib.closing(conn), socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(('127.0.0.1', 11434))
        conn.sock = sock

        def request(path, body=None):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            if conn.sock is not sock:
                raise Refused('ollama_unavailable')
            sock.settimeout(remaining)
            raw = json.dumps(body, separators=(',', ':')).encode('ascii') if body is not None else None
            conn.request('GET' if raw is None else 'POST', path, body=raw,
                         headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
            with conn.getresponse() as response:
                # http.client never follows redirects and does not consult system proxies.
                if (response.status != 200 or response.getheader('Location') is not None
                        or response.headers.get_content_type() != 'application/json'
                        or response.getheader('Content-Encoding', 'identity') != 'identity'):
                    raise Refused('ollama_unavailable')
                limit = _MAX_RESPONSE if path == '/api/generate' else _MAX_INFO
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError
                return _document(data.decode('utf-8'))

        # A duplicate keeps shutdown effective even if HTTPConnection releases
        # its socket after receiving a Connection: close header.
        with sock.dup() as guard:
            def stop():
                with contextlib.suppress(OSError):
                    guard.shutdown(socket.SHUT_RDWR)

            timer = threading.Timer(max(0, deadline - time.monotonic()), stop)
            timer.daemon = True
            timer.start()
            try:
                yield request
            finally:
                timer.cancel()
                timer.join()
                if time.monotonic() >= deadline:
                    raise TimeoutError


def select(model, timeout, *, code=None, category=None, lang=None):
    """Return a known choice ID or a fixed refusal. Never surface server strings."""
    from .local_explanation import _validate_timeout, validate_input

    if not valid_model(model):
        return None, 'invalid_model'
    try:
        timeout = _validate_timeout(timeout)
        if code is not None:
            code, category, lang = validate_input(code, category, lang)
            choices = tuple(options(code, category, lang))
        with _loopback(timeout) as request:
            installed = _digest(request('/api/tags'), model)
            if _digest(request('/api/ps'), model) != installed:
                raise Refused('ollama_not_local')
            details = request('/api/show', {'model': model, 'verbose': False})
            _reject_remote(details)
            info = details.get('model_info')
            if (type(info) is not dict or not info.get('general.architecture')
                    or type(info.get('general.parameter_count')) is not int
                    or info['general.parameter_count'] <= 0):
                raise Refused('ollama_not_local')
            if code is None:
                return None, 'ollama_available'
            # Only proceed with the exact installed model still resident.
            if _digest(request('/api/ps'), model) != installed:
                raise Refused('ollama_not_local')
            result = request('/api/generate', {
                'model': model, 'stream': False,
                'system': 'Choose the most useful first check for the recorded failure. '
                          'Use recorded_code when the evidence is insufficient. Return one JSON choice.',
                'prompt': json.dumps({'code': code, 'category': category, 'lang': lang}),
                'format': {'type': 'object', 'properties': {'choice': {'type': 'string', 'enum': list(choices)}},
                           'additionalProperties': False, 'required': ['choice']},
                'options': {'temperature': 0, 'num_predict': 96},
            })
            if (result.get('done') is not True or result.get('done_reason') != 'stop'
                    or result.get('model') != model or result.get('error')
                    or any(key in result for key in ('remote_model', 'remote_host', 'tool_calls'))
                    or type(result.get('response')) is not str or len(result['response']) > 256):
                raise ValueError
            parsed = _document(result['response'])
            if set(parsed) != {'choice'} or type(parsed['choice']) is not str or parsed['choice'] not in choices:
                raise Refused('unsafe_output')
            return parsed['choice'], 'ollama_ok'
    except Refused as exc:
        return None, exc.args[0]
    except TimeoutError:
        return None, 'timeout'
    except (OSError, http.client.HTTPException):
        return None, 'ollama_unavailable'
    except (ValueError, RecursionError, OverflowError, TypeError):
        return None, 'invalid_output'


# The model ranks only instructions applicable to the observed category.
# Neither its message nor any server-supplied text becomes display content.
_GUIDANCE = {
    'proxy_auth': ('access_settings', 'Проверьте, действует ли доступ в настройках поставщика.',
                   'Check whether the provider still grants access.'),
    'proxy_rejected': ('tunnel_permission', 'Уточните у владельца шлюза, разрешено ли соединение с этим сервисом.',
                       'Ask the gateway owner whether a connection to this service is permitted.'),
    'rate_limit': ('retry_window', 'Дождитесь окончания паузы сервиса. Снизьте частоту последующих запросов.',
                   'Wait for the service retry window and reduce the frequency of subsequent requests.'),
    'target_unavailable': ('service_status', 'Проверьте состояние сервиса. Один отказ не указывает, где произошёл сбой.',
                           'Check the service status. A single failure cannot identify the failing component.'),
    'blocked': ('permission', 'Уточните у владельца сервиса, разрешён ли доступ. До подтверждения остановите проверки.',
                'Ask the service owner whether access is permitted. Pause checks until permission is confirmed.'),
    'http_status': ('expected_status', 'Сопоставьте полученный HTTP-статус с условиями проверки сервиса.',
                    'Compare the HTTP status with the service check criteria.'),
    'format': ('response_rules', 'Сверьте ожидаемый тип и содержимое ответа с правилами проверки.',
               'Compare the expected response type and content with the check rules.'),
    'size_rule': ('response_size', 'Сравните размер ответа с нижней и верхней границами правила.',
                  'Compare the response size with both bounds of the rule.'),
    'latency': ('timing', 'Сравните длительность этапов с порогом задержки в профиле.',
                'Compare stage durations with the latency threshold in the profile.'),
    'budget': ('job_limits', 'Посмотрите, какой лимит задания был исчерпан. Незавершённая попытка не доказывает отказ.',
               'Check which job limit was reached. An incomplete attempt does not prove a failure.'),
    'incomplete': ('transfer', 'Уточните, успела ли завершиться передача до окончания проверки.',
                   'Check whether the transfer completed before the check ended.'),
    'device_network': ('connection', 'Проверьте доступность сети на своём устройстве.',
                       'Check whether this device is connected to its network.'),
    'dns': ('name_resolution', 'Уточните правильность имени и доступность DNS на устройстве.',
            'Check the spelling of the name and DNS availability on this device.'),
    'tcp': ('listener', 'Уточните у владельца сервиса, работает ли указанный порт.',
            'Ask the service owner whether the configured port is in service.'),
    'handshake': ('handshake_settings', 'Сверьте тип подключения с настройками шлюза.',
                  'Compare the connection type with the gateway settings.'),
    'protocol': ('protocol_settings', 'Сверьте протокол в профиле с требованиями сервиса.',
                 'Compare the profile protocol with the service requirements.'),
    'tls': ('certificate', 'Проверьте срок сертификата и часы устройства. Сохраните проверку сертификатов включённой.',
            'Check the certificate dates and device clock. Keep certificate verification enabled.'),
    'timeout': ('stage_timeout', 'Найдите этап, на котором истекло время, и проверьте доступность сервиса.',
                'Locate the stage that timed out and check service availability.'),
    'other': ('saved_evidence', 'Просмотрите этапы сохранённой попытки. Одного кода недостаточно для точного вывода.',
              'Review the saved stages. The code alone cannot establish the exact cause.'),
}


def options(code, category, lang):
    """Build the fallback and the closed choices from local, translated text."""
    entry = diagnostics.help_for(code, lang=lang)
    index = 1 if lang == 'ru' else 2
    check, ru, en = _GUIDANCE[category]
    title = entry.title if entry.known else (
        'Код указывает на незавершённую или неуспешную проверку.' if lang == 'ru'
        else 'The recorded code indicates an incomplete or unsuccessful check.')
    standard = entry.action if entry.known else _GUIDANCE['other'][index]
    if category in ('blocked', 'rate_limit') or code in ('HTTP_401', 'HTTP_403', 'HTTP_4XX', 'HTTP_429',
                                                         'RATE_LIMITED', 'VERIFICATION_REQUIRED'):
        standard = ('Приостановите проверки и уточните условия доступа у владельца сервиса.' if lang == 'ru'
                    else 'Pause checks and confirm access conditions with the service owner.')
    return {'recorded_code': {'probable_cause': title, 'safe_hint': standard},
            check: {'probable_cause': title, 'safe_hint': ru if lang == 'ru' else en}}
