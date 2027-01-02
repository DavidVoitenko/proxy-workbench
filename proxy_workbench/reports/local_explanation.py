"""Optional explanation via macOS FoundationModels or an explicitly selected local Ollama.

This module is strictly opt-in, offline and privacy-preserving:

* the default Apple backend opens no sockets. Only a manual Ollama request uses
  the fixed loopback endpoint. Neither backend reads API keys or installs models;
* only a closed failure code, a closed failure category and ``ru``/``en`` leave
  Python — never raw proxy addresses, target URLs, credentials, headers,
  bodies, paths or free-form error text;
* in source mode it executes only an explicit, user-selected local helper binary
  whose SHA-256 fingerprint matches ``--helper-sha256`` / ``helper_sha256``;
  in a frozen macOS ``.app`` bundle it executes only the bundled helper;
* Ollama ranks fixed help choices. A separate dictionary fallback is labelled
  explicitly for both engines, never reported as a successful model response.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import errno
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from typing import Any

from proxy_workbench.desktop import host as _desktop
from proxy_workbench.base import i18n
from proxy_workbench.proxies.health import local_failures
from . import local_ollama

SCHEMA = 'proxy-workbench/local-explanation'
HELPER_SCHEMA = 'proxy-workbench/local-explanation-helper'
VERSION = 1

BUNDLE_SUBFOLDER = 'local-explanation'
HELPER_NAME = 'proxy-workbench-local-explanation'
BACKEND_NAME = 'apple_foundation_models'
OLLAMA = 'ollama'
valid_ollama_model = local_ollama.valid_model

DEFAULT_TIMEOUT_S = 15.0
MIN_TIMEOUT_S = 1.0
MAX_TIMEOUT_S = 60.0
MAX_HELPER_OUTPUT_BYTES = 64 * 1024
MAX_FIELD_CHARS = 400
_READ_CHUNK = 1024 * 1024

LANGUAGES = ('ru', 'en')

CATEGORIES = (
    'proxy_auth',
    'proxy_rejected',
    'rate_limit',
    'target_unavailable',
    'blocked',
    'http_status',
    'format',
    'size_rule',
    'latency',
    'budget',
    'incomplete',
    'device_network',
    'dns',
    'tcp',
    'handshake',
    'protocol',
    'tls',
    'timeout',
    'other',
)

FAILURE_CATALOG: dict[str, str] = {
    'AUTH_FAILED': 'proxy_auth',
    'HTTP_407': 'proxy_auth',
    'E_SECRET_UPSTREAM_AUTH_FAILED': 'proxy_auth',
    'E_SECRET_UPSTREAM_AUTH_REQUIRED': 'proxy_auth',
    'E_SECRET_NOT_PROVIDED': 'proxy_auth',
    'E_SECRET_VAULT_LOCKED': 'proxy_auth',
    'PROXY_REJECTED': 'proxy_rejected',
    'HTTP_429': 'rate_limit',
    'RATE_LIMITED': 'rate_limit',
    'HTTP_502': 'target_unavailable',
    'HTTP_503': 'target_unavailable',
    'HTTP_504': 'target_unavailable',
    'HTTP_5XX': 'target_unavailable',
    'TARGET_UNAVAILABLE': 'target_unavailable',
    'TARGET_OUTAGE': 'target_unavailable',
    'HTTP_403': 'blocked',
    'VERIFICATION_REQUIRED': 'blocked',
    'HTTP_3XX': 'http_status',
    'HTTP_400': 'http_status',
    'HTTP_401': 'http_status',
    'HTTP_404': 'http_status',
    'HTTP_4XX': 'http_status',
    'HTTP_500': 'http_status',
    'CONTENT_MISMATCH': 'format',
    'HASH_MISMATCH': 'format',
    'CONTENT_TYPE': 'format',
    'JSON_ASSERT': 'format',
    'REDIRECT_LOOP': 'format',
    'REDIRECT_TOO_MANY': 'format',
    'BODY_TOO_SMALL': 'size_rule',
    'BODY_TOO_LARGE': 'size_rule',
    'E_TARGET_LATENCY_EXCEEDED': 'latency',
    'E_STATE_LATENCY': 'latency',
    'BUDGET_EXHAUSTED': 'budget',
    'E_LIMIT_BUDGET': 'budget',
    'CONTENT_TRUNCATED': 'incomplete',
    'CONNECTION_SHORT': 'incomplete',
    'CONNECTION_CLOSED': 'incomplete',
    'INSUFFICIENT_SAMPLE': 'incomplete',
    'DEVICE_NETWORK_DOWN': 'device_network',
    'LOCAL_NETWORK_UNAVAILABLE': 'device_network',
    'DNS_ERROR': 'dns',
    'DNS_TIMEOUT': 'dns',
    'DEVICE_DNS_FAILURE': 'dns',
    'UNREACHABLE': 'tcp',
    'TCP_TIMEOUT': 'tcp',
    'CONNECT_TIMEOUT': 'tcp',
    'TCP_REFUSED': 'tcp',
    'TCP_RESET': 'tcp',
    'E_PROBE_CONNECT': 'tcp',
    'HANDSHAKE_ERROR': 'handshake',
    'HANDSHAKE_TIMEOUT': 'handshake',
    'HANDSHAKE_PROTOCOL': 'handshake',
    'PROTOCOL_ERROR': 'protocol',
    'TLS_ERROR': 'tls',
    'TLS_CERT_INVALID': 'tls',
    'TLS_CERT_FORGED': 'tls',
    'TIMEOUT': 'timeout',
    'READ_TIMEOUT': 'timeout',
    'WHOLE_PROBE_TIMEOUT': 'timeout',
    'UNKNOWN_FAILURE': 'other',
}

FAILURE_CODES = tuple(FAILURE_CATALOG)

ALLOWED_CODE_CATEGORIES: dict[str, tuple[str, ...]] = {
    code: (
        ('proxy_auth', 'handshake') if code == 'AUTH_FAILED' else
        ('rate_limit', 'blocked') if code in ('HTTP_429', 'RATE_LIMITED') else
        ('target_unavailable', 'proxy_rejected', 'http_status')
        if code in ('HTTP_502', 'HTTP_503', 'HTTP_504', 'HTTP_5XX') else
        ('blocked', 'http_status') if code == 'HTTP_403' else
        ('http_status', 'blocked') if code in ('HTTP_401', 'HTTP_4XX') else
        ('size_rule', 'format') if code == 'BODY_TOO_SMALL' else
        ('size_rule', 'budget') if code == 'BODY_TOO_LARGE' else
        ('handshake', 'proxy_rejected')
        if code in ('HANDSHAKE_ERROR', 'HANDSHAKE_TIMEOUT', 'HANDSHAKE_PROTOCOL') else
        (category,)
    )
    for code, category in FAILURE_CATALOG.items()
}

SERVICE_REFUSAL_CATEGORIES = frozenset({'blocked', 'rate_limit'})
SERVICE_REFUSAL_CODES = frozenset({
    'HTTP_403', 'HTTP_429', 'RATE_LIMITED', 'VERIFICATION_REQUIRED', 'HTTP_401', 'HTTP_4XX',
})

REASON_CODES = (
    'ok',
    'available',
    'unsupported_platform',
    'unsupported_os',
    'sdk_unavailable',
    'device_not_eligible',
    'apple_intelligence_not_enabled',
    'model_not_ready',
    'model_unavailable',
    'unsupported_language',
    'assets_unavailable',
    'guardrail_violation',
    'rate_limited',
    'context_window_exceeded',
    'decoding_failure',
    'refusal',
    'generation_failed',
    'timeout',
    'helper_not_configured',
    'helper_fingerprint_required',
    'invalid_helper_fingerprint',
    'helper_fingerprint_mismatch',
    'helper_missing',
    'helper_untrusted',
    'helper_override_forbidden',
    'helper_failed',
    'invalid_output',
    'unsafe_output',
    'invalid_request',
    'unknown_code',
    'unknown_category',
    'category_mismatch',
    'unsupported_lang',
    'attempt_unavailable',
)

_REASON_SET = frozenset(REASON_CODES)
_UNAVAILABLE_REASONS = frozenset({
    'unsupported_platform',
    'unsupported_os',
    'sdk_unavailable',
    'device_not_eligible',
    'apple_intelligence_not_enabled',
    'model_not_ready',
    'model_unavailable',
    'unsupported_language',
    'assets_unavailable',
    'helper_not_configured',
    'helper_missing',
})
_INPUT_REASONS = frozenset({
    'invalid_model',
    'invalid_request',
    'unknown_code',
    'unknown_category',
    'category_mismatch',
    'unsupported_lang',
})
_TRUST_REASONS = frozenset({
    'helper_not_configured',
    'helper_fingerprint_required',
    'invalid_helper_fingerprint',
    'helper_fingerprint_mismatch',
    'helper_missing',
    'helper_untrusted',
    'helper_override_forbidden',
})

_MESSAGES: dict[str, tuple[str, str]] = {
    'ok': (
        'Объяснение сформировано локальной моделью без обращения к сети.',
        'Explanation generated locally without network access.',
    ),
    'available': (
        'Локальная модель Apple FoundationModels доступна на этом Mac.',
        'Local Apple FoundationModels is available on this Mac.',
    ),
    'unsupported_platform': (
        'Локальные объяснения через Apple FoundationModels доступны только на macOS.',
        'Local explanations via Apple FoundationModels are only supported on macOS.',
    ),
    'unsupported_os': (
        'Для Apple FoundationModels требуется более новая версия macOS (26 или новее).',
        'Apple FoundationModels requires macOS 26 or newer.',
    ),
    'sdk_unavailable': (
        'Этот помощник собран без фреймворка Apple FoundationModels.',
        'This helper was built without the Apple FoundationModels framework.',
    ),
    'device_not_eligible': (
        'Это устройство не поддерживает локальную модель Apple FoundationModels.',
        'This Mac is not eligible for Apple FoundationModels.',
    ),
    'apple_intelligence_not_enabled': (
        'Apple Intelligence отключена в системных настройках macOS и не включается автоматически.',
        'Apple Intelligence is disabled in macOS Settings and is never enabled automatically.',
    ),
    'model_not_ready': (
        'Локальная модель macOS ещё не готова. Приложение не запускает её загрузку или подготовку.',
        'The local macOS model is not ready. Workbench does not download or prepare the model.',
    ),
    'model_unavailable': (
        'Локальная модель Apple FoundationModels сейчас недоступна.',
        'The local Apple FoundationModels model is currently unavailable.',
    ),
    'unsupported_language': (
        'Локальная модель на этом Mac не поддерживает выбранный язык.',
        'The local model on this Mac does not support the requested language.',
    ),
    'assets_unavailable': (
        'Локальные ресурсы модели недоступны на этом Mac.',
        'Local model assets are unavailable on this Mac.',
    ),
    'guardrail_violation': (
        'Запрос отклонён встроенными ограничениями локальной модели.',
        'The request was blocked by the local model guardrails.',
    ),
    'rate_limited': (
        'Локальная модель временно ограничила частоту обращений.',
        'The local model temporarily rate-limited generation.',
    ),
    'context_window_exceeded': (
        'Превышен контекстный предел локальной модели.',
        'The local model context limit was exceeded.',
    ),
    'decoding_failure': (
        'Локальная модель не смогла сформировать структурированный ответ.',
        'The local model failed to produce a valid structured response.',
    ),
    'refusal': (
        'Локальная модель отказалась формировать объяснение.',
        'The local model refused to generate an explanation.',
    ),
    'generation_failed': (
        'Локальная модель завершила генерацию с ошибкой.',
        'Local model generation failed.',
    ),
    'timeout': (
        'Превышено время ожидания ответа локальной модели.',
        'The local model helper timed out.',
    ),
    'helper_not_configured': (
        'Локальный помощник не выбран: в режиме из исходников укажите путь и отпечаток SHA-256.',
        'Local helper not selected: in source mode, specify a trusted binary path and SHA-256 fingerprint.',
    ),
    'helper_fingerprint_required': (
        'Для запуска локального помощника из исходников обязателен отпечаток SHA-256.',
        'A SHA-256 fingerprint is required to run a local helper from source mode.',
    ),
    'invalid_helper_fingerprint': (
        'Неверный формат отпечатка SHA-256: ожидается 64 шестнадцатеричных символа.',
        'Invalid SHA-256 fingerprint format: expected 64 hexadecimal characters.',
    ),
    'helper_fingerprint_mismatch': (
        'Отпечаток SHA-256 локального помощника не совпал с указанным; запуск отклонён.',
        'The local helper SHA-256 fingerprint did not match; execution was refused.',
    ),
    'helper_missing': (
        'Предварительно собранный бинарь локального помощника не найден.',
        'The prebuilt local helper binary was not found.',
    ),
    'helper_untrusted': (
        'Указанный исполняемый файл помощника не прошёл проверку доверия и прав.',
        'The specified helper executable failed trust and permission checks.',
    ),
    'helper_override_forbidden': (
        'В собранном приложении нельзя подменять встроенный бинарь помощника.',
        'Overriding the bundled helper binary is forbidden in packaged builds.',
    ),
    'helper_failed': (
        'Локальный помощник завершился с ошибкой или вернул некорректный формат.',
        'The local helper failed or returned an unreadable response.',
    ),
    'invalid_output': (
        'Ответ локальной модели не соответствует ожидаемой структуре.',
        'The local model output did not match the expected structure.',
    ),
    'unsafe_output': (
        'Ответ локальной модели отклонён проверкой безопасности текста.',
        'The local model output was rejected by the safety filter.',
    ),
    'invalid_request': (
        'Некорректный запрос к локальному объяснению.',
        'Invalid local explanation request.',
    ),
    'unknown_code': (
        'Код отказа не входит в закрытый словарь обычной проверки.',
        'The failure code is outside the closed check-failure vocabulary.',
    ),
    'unknown_category': (
        'Категория отказа не входит в закрытый список.',
        'The failure category is outside the closed category list.',
    ),
    'category_mismatch': (
        'Категория отказа не соответствует указанному коду.',
        'The failure category does not match the specified failure code.',
    ),
    'unsupported_lang': (
        'Поддерживаются только языки ru и en.',
        'Only languages ru and en are supported.',
    ),
    'attempt_unavailable': (
        'Подходящая сохранённая ошибка попытки недоступна для объяснения.',
        'No eligible saved failed attempt is available for explanation.',
    ),
}

_SHA256_HEX = re.compile(r'^[0-9a-fA-F]{64}$')
_CONTROL_CHARS = re.compile(r'[\x00-\x1f\x7f]')
_HTML_TAG = re.compile(r'<\s*/?\s*[a-zA-Z][^>\n]*>')
_MARKDOWN_SYNTAX = re.compile(
    r'(?:```|`|^\s{0,3}#{1,6}\s|^\s{0,3}>\s|^\s{0,3}(?:[-*+]|\d+\.)\s'
    r'|!\[[^\]]*\]\([^)]*\)|\[[^\]]+\]\([^)]*\)|\*\*|__|~~|\*[^*\n]+\*)',
    re.MULTILINE,
)
_URL_OR_SCHEME = re.compile(r'(?:https?|socks(?:4|5|5h)?|file|ftp)://|\bwww\.[A-Za-z0-9.-]+', re.IGNORECASE)
_POSIX_OR_WIN_PATH = re.compile(r'(?:^|\s)(?:~?/(?:[A-Za-z0-9._-]+/)+[A-Za-z0-9._-]*|[A-Za-z]:\\[^\s]+)')
_IPV4_LITERAL = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
_IPV6_LITERAL = re.compile(r'(?:^|[\s(\[])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?:$|[\s)\]])')
_CLI_OR_COMMAND = re.compile(
    r'(?:^|\s)--[a-z][a-z0-9-]*\b'
    r'|\b(?:curl|wget|python3?|pip3?|sudo|chmod|chown|ssh|nc|ncat|nmap|dig|nslookup|'
    r'ping|traceroute|proxy-workbench|proxytool|explain-local|swiftc)\b',
    re.IGNORECASE,
)
_UNSAFE_ADVICE = re.compile(
    r'(?:'
    r'\b(?:bypass|circumvent|evade|evasion|work\s*around|workaround)\b'
    r'|\b(?:switch|change|rotate|swap|pick|use)\s+(?:to\s+)?(?:another|a\s+different|a\s+new|the)?\s*(?:ip|ips|proxy|proxies|exit\s+node|exit\s+region|identity|user-?agent)\b'
    r'|\b(?:spoof|fake|forge|randomize)\s+(?:headers?|fingerprint|user-?agent|identity)\b'
    r'|\b(?:solve|auto-?solve|skip)\s+(?:the\s+)?captcha\b'
    r'|обойти|(?<!без )обход\w*'
    r'|смени(?:те|ть)?\s+(?:ip|айпи|прокси|адрес\s+выхода|выходной\s+узел|идентичност\w*|заголовк\w*|user-?agent)'
    r'|переключ\w+\s+на\s+(?:другой\s+)?(?:ip|айпи|прокси|выход\w*)'
    r'|друго(?:й|го|му)\s+(?:ip|айпи|прокси|выходн\w+)'
    r'|ротаци\w+\s+(?:ip|айпи|прокси)'
    r'|подмен\w+\s+(?:идентичност\w*|заголовк\w*|отпечат\w*|user-?agent)'
    r'|реши(?:те|ть)?\s+капч\w*'
    r')',
    re.IGNORECASE,
)


class LocalExplanationError(ValueError):
    """Raised on closed-vocabulary or request validation failures."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class _VerifiedHelper:
    path: Path
    sha256: str
    dev: int
    ino: int
    size: int
    mtime_ns: int


def _lang_or_default(lang: str | None) -> str:
    if lang is None:
        return i18n.LANG if i18n.LANG in LANGUAGES else 'en'
    if not isinstance(lang, str) or lang not in LANGUAGES:
        raise LocalExplanationError('unsupported_lang')
    return lang


def _pick_message(reason: str, lang: str) -> str:
    ru, en = _MESSAGES.get(reason, _MESSAGES['helper_failed'])
    return ru if lang == 'ru' else en


def _validate_timeout(timeout_s: Any) -> float:
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)):
        raise LocalExplanationError('invalid_request')
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise LocalExplanationError('invalid_request')
    value = float(timeout_s)
    if not math.isfinite(value) or not (MIN_TIMEOUT_S <= value <= MAX_TIMEOUT_S):
        raise LocalExplanationError('invalid_request')
    return value


def catalog() -> dict[str, Any]:
    """Return the closed vocabulary of codes, categories and languages."""
    return {
        'schema': SCHEMA,
        'version': VERSION,
        'languages': list(LANGUAGES),
        'categories': list(CATEGORIES),
        'codes': {
            code: {
                'category': category,
                'allowed_categories': list(ALLOWED_CODE_CATEGORIES[code]),
                'service_refusal': code in SERVICE_REFUSAL_CODES,
            }
            for code, category in FAILURE_CATALOG.items()
        },
        'service_refusal_codes': sorted(SERVICE_REFUSAL_CODES),
        'service_refusal_categories': sorted(SERVICE_REFUSAL_CATEGORIES),
    }


def validate_input(code: Any, category: Any = None, lang: Any = 'en') -> tuple[str, str, str]:
    """Validate and normalize ``(code, category, lang)`` against closed sets."""
    resolved_lang = _lang_or_default(lang)
    if not isinstance(code, str) or code not in FAILURE_CATALOG:
        raise LocalExplanationError('unknown_code')
    if category is None:
        resolved_category = FAILURE_CATALOG[code]
    elif not isinstance(category, str) or category not in CATEGORIES:
        raise LocalExplanationError('unknown_category')
    elif category not in ALLOWED_CODE_CATEGORIES[code]:
        raise LocalExplanationError('category_mismatch')
    else:
        resolved_category = category
    return code, resolved_category, resolved_lang


def from_saved_attempt(summary: Any) -> tuple[str, str] | None:
    """Project a sanitized ``attempt_summary`` or ``explain`` dict onto ``(code, category)``."""
    if not isinstance(summary, dict):
        return None
    if summary.get('verdict') == 'positive' or summary.get('kind') == 'passed' or summary.get('result') == 'passed':
        return None

    kind = summary.get('kind')
    if not isinstance(kind, str) or kind not in CATEGORIES:
        return None

    raw_code = summary.get('code')
    if isinstance(raw_code, str) and raw_code in FAILURE_CATALOG:
        if kind in ALLOWED_CODE_CATEGORIES[raw_code]:
            return raw_code, kind
        return raw_code, FAILURE_CATALOG[raw_code]

    status = summary.get('status')
    proxy_status = summary.get('proxy_status')
    integrity = summary.get('integrity')

    if proxy_status == 407 or kind == 'proxy_auth':
        return 'HTTP_407', 'proxy_auth'
    if proxy_status == 429:
        return 'HTTP_429', 'rate_limit'
    if isinstance(proxy_status, int) and proxy_status in (502, 503, 504):
        return f'HTTP_{proxy_status}', 'proxy_rejected'
    if (type(proxy_status) is int and 300 <= proxy_status <= 599) or kind == 'proxy_rejected':
        return 'PROXY_REJECTED', 'proxy_rejected'
    if kind == 'rate_limit':
        return ('HTTP_429' if status == 429 else 'RATE_LIMITED'), 'rate_limit'
    if kind == 'blocked':
        if status == 403:
            return 'HTTP_403', 'blocked'
        if status == 401:
            return 'HTTP_401', 'blocked'
        return 'VERIFICATION_REQUIRED', 'blocked'
    if kind == 'target_unavailable':
        if isinstance(status, int) and status in (502, 503, 504):
            return f'HTTP_{status}', 'target_unavailable'
        return 'TARGET_UNAVAILABLE', 'target_unavailable'
    if kind == 'http_status':
        if isinstance(status, int):
            candidate = f'HTTP_{status}'
            if candidate in FAILURE_CATALOG:
                return candidate, 'http_status'
            if 300 <= status <= 399:
                return 'HTTP_3XX', 'http_status'
            if 400 <= status <= 499:
                return 'HTTP_4XX', 'http_status'
            if 500 <= status <= 599:
                return 'HTTP_5XX', 'http_status'
        return 'HTTP_4XX', 'http_status'
    if kind == 'format':
        return ('HASH_MISMATCH' if integrity == 'hash_mismatch' else 'CONTENT_MISMATCH'), 'format'
    if kind == 'size_rule':
        return ('BODY_TOO_SMALL' if integrity == 'shorter' else 'BODY_TOO_LARGE'), 'size_rule'
    if kind == 'latency':
        return 'E_TARGET_LATENCY_EXCEEDED', 'latency'
    if kind == 'budget':
        return 'BUDGET_EXHAUSTED', 'budget'
    if kind == 'incomplete':
        return 'CONTENT_TRUNCATED', 'incomplete'
    if kind == 'device_network':
        return 'DEVICE_NETWORK_DOWN', 'device_network'
    if kind == 'dns':
        return 'DNS_ERROR', 'dns'
    if kind == 'tcp':
        return 'UNREACHABLE', 'tcp'
    if kind == 'handshake':
        return 'HANDSHAKE_ERROR', 'handshake'
    if kind == 'protocol':
        return 'PROTOCOL_ERROR', 'protocol'
    if kind == 'tls':
        return 'TLS_ERROR', 'tls'
    if kind == 'timeout':
        return 'TIMEOUT', 'timeout'
    return 'UNKNOWN_FAILURE', 'other'


def _hash_fd(fd: int) -> str:
    digest = hashlib.sha256()
    while True:
        chunk = os.read(fd, _READ_CHUNK)
        if not chunk:
            break
        digest.update(chunk)
    return digest.hexdigest()


def _safe_parent_dir(parent: Path) -> bool:
    try:
        st = os.lstat(parent)
    except OSError:
        return False
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
        return False
    uid = os.getuid()
    if st.st_uid not in (0, uid):
        return False
    if (st.st_mode & 0o002) and not (st.st_mode & 0o1000):
        return False
    return True


def _validate_abs_path(raw_path: Any) -> Path | None:
    if isinstance(raw_path, Path):
        text = str(raw_path)
    elif isinstance(raw_path, str):
        text = raw_path
    else:
        return None
    if not text or _CONTROL_CHARS.search(text) or '://' in text:
        return None
    candidate = Path(text)
    if not candidate.is_absolute():
        return None
    if '..' in candidate.parts:
        return None
    return candidate


def _verify_binary(
    path: Path,
    *,
    expected_sha256: str | None = None,
    allowed_root: Path | None = None,
) -> tuple[_VerifiedHelper | None, str | None]:
    if not _safe_parent_dir(path.parent):
        return None, 'helper_untrusted'
    if allowed_root is not None:
        try:
            resolved_root = allowed_root.resolve(strict=True)
            resolved_parent = path.parent.resolve(strict=True)
            resolved_parent.relative_to(resolved_root)
        except (OSError, ValueError):
            return None, 'helper_untrusted'

    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None, 'helper_missing'
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            return None, 'helper_untrusted'
        if exc.errno == errno.ENOENT:
            return None, 'helper_missing'
        return None, 'helper_untrusted'

    try:
        st = os.fstat(fd)
        uid = os.getuid()
        if not stat.S_ISREG(st.st_mode):
            return None, 'helper_untrusted'
        if st.st_mode & 0o002:
            return None, 'helper_untrusted'
        if not (st.st_mode & 0o111):
            return None, 'helper_untrusted'
        if st.st_uid not in (0, uid):
            return None, 'helper_untrusted'
        digest = _hash_fd(fd)
    finally:
        os.close(fd)

    if expected_sha256 is not None and not hmac.compare_digest(digest, expected_sha256.lower()):
        return None, 'helper_fingerprint_mismatch'

    return _VerifiedHelper(
        path=path,
        sha256=digest,
        dev=st.st_dev,
        ino=st.st_ino,
        size=st.st_size,
        mtime_ns=st.st_mtime_ns,
    ), None


def helper_fingerprint(path: str | Path) -> str:
    """Compute the SHA-256 hex digest of an existing trusted non-symlink executable."""
    candidate = _validate_abs_path(path)
    if candidate is None:
        raise LocalExplanationError('helper_untrusted')
    verified, reason = _verify_binary(candidate)
    if verified is None:
        raise LocalExplanationError(reason or 'helper_untrusted')
    return verified.sha256


def resolve_helper(
    *,
    helper: str | Path | None = None,
    helper_sha256: str | None = None,
    platform_name: str | None = None,
    is_frozen: bool | None = None,
    bundle_path: str | Path | None = None,
) -> tuple[_VerifiedHelper | None, str | None]:
    """Resolve and verify the local Swift helper according to execution mode."""
    plat = sys.platform if platform_name is None else platform_name
    if plat != 'darwin':
        return None, 'unsupported_platform'

    frozen_mode = _desktop.frozen() if is_frozen is None else bool(is_frozen)
    if frozen_mode:
        if helper is not None or helper_sha256 is not None:
            return None, 'helper_override_forbidden'
        if bundle_path is not None:
            candidate = _validate_abs_path(bundle_path)
            if candidate is None:
                return None, 'helper_untrusted'
            return _verify_binary(candidate)
        bundle = _desktop.macos_bundle()
        if bundle is None:
            return None, 'helper_untrusted'
        candidate = bundle / 'Contents' / 'MacOS' / BUNDLE_SUBFOLDER / HELPER_NAME
        return _verify_binary(candidate, allowed_root=bundle / 'Contents' / 'MacOS')

    if helper is None or (isinstance(helper, str) and not helper.strip()):
        return None, 'helper_not_configured'
    candidate = _validate_abs_path(helper)
    if candidate is None:
        return None, 'helper_untrusted'

    if helper_sha256 is None or (isinstance(helper_sha256, str) and not helper_sha256.strip()):
        return None, 'helper_fingerprint_required'
    if not isinstance(helper_sha256, str) or not _SHA256_HEX.fullmatch(helper_sha256):
        return None, 'invalid_helper_fingerprint'

    return _verify_binary(candidate, expected_sha256=helper_sha256)


def _still_matches_verified(verified: _VerifiedHelper) -> bool:
    try:
        st = os.lstat(verified.path)
    except OSError:
        return False
    return (
        not stat.S_ISLNK(st.st_mode)
        and stat.S_ISREG(st.st_mode)
        and (st.st_mode & 0o002) == 0
        and (st.st_mode & 0o111) != 0
        and st.st_dev == verified.dev
        and st.st_ino == verified.ino
        and st.st_size == verified.size
        and st.st_mtime_ns == verified.mtime_ns
    )


def _reject_json_constant(_value: str) -> Any:
    raise ValueError('invalid_json_constant')


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate_json_key')
    return obj


def _parse_helper_json(raw: bytes) -> dict[str, Any] | None:
    if not raw or len(raw) > MAX_HELPER_OUTPUT_BYTES:
        return None
    try:
        data = json.loads(
            raw.decode('utf-8'),
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_object,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get('schema') != HELPER_SCHEMA or data.get('version') != VERSION:
        return None
    return data


def _run_helper(
    verified: _VerifiedHelper,
    args: list[str],
    *,
    stdin_payload: dict[str, Any] | None,
    timeout_s: float,
) -> tuple[dict[str, Any] | None, str | None]:
    if not _still_matches_verified(verified):
        return None, 'helper_untrusted'
    stdin_bytes = b''
    if stdin_payload is not None:
        stdin_bytes = json.dumps(stdin_payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    try:
        completed = subprocess.run(
            [str(verified.path), *args],
            input=stdin_bytes,
            capture_output=True,
            shell=False,
            timeout=timeout_s + 2.0,
            cwd=str(verified.path.parent),
            env={'LC_ALL': 'C', 'LANG': 'C', 'PATH': ''},
        )
    except subprocess.TimeoutExpired:
        return None, 'timeout'
    except OSError:
        return None, 'helper_failed'

    parsed = _parse_helper_json(completed.stdout)
    if parsed is None:
        return None, 'helper_failed'
    if completed.returncode == 2:
        if parsed.get('reason') == 'invalid_request':
            return parsed, 'invalid_request'
        return None, 'helper_failed'
    if completed.returncode != 0:
        return None, 'helper_failed'
    return parsed, None


def validate_explanation_output(
    explanation: Any,
    *,
    code: str | None = None,
    category: str | None = None,
) -> tuple[dict[str, str] | None, str | None]:
    """Validate structured helper output: plain text only, no markup, commands or bypass advice."""
    if not isinstance(explanation, dict) or set(explanation) != {'probable_cause', 'safe_hint'}:
        return None, 'invalid_output'

    cleaned: dict[str, str] = {}
    for field in ('probable_cause', 'safe_hint'):
        value = explanation.get(field)
        if not isinstance(value, str):
            return None, 'invalid_output'
        if _CONTROL_CHARS.search(value):
            return None, 'invalid_output'
        text = ' '.join(value.split())
        if not text or len(text) > MAX_FIELD_CHARS:
            return None, 'invalid_output'
        if (
            _HTML_TAG.search(value)
            or _MARKDOWN_SYNTAX.search(value)
            or _URL_OR_SCHEME.search(text)
            or _POSIX_OR_WIN_PATH.search(text)
            or _IPV4_LITERAL.search(text)
            or _IPV6_LITERAL.search(text)
            or _CLI_OR_COMMAND.search(text)
            or _UNSAFE_ADVICE.search(text)
        ):
            return None, 'unsafe_output'
        cleaned[field] = text

    _ = (code, category)
    return cleaned, None


def _base_response(
    *,
    action: str,
    ok: bool,
    available: bool,
    status_name: str,
    reason: str,
    lang: str,
) -> dict[str, Any]:
    return {
        'schema': SCHEMA,
        'version': VERSION,
        'action': action,
        'ok': ok,
        'available': available,
        'status': status_name,
        'reason': reason,
        'message': _pick_message(reason, lang),
        'backend': BACKEND_NAME,
        'network_used': False,
        'lang': lang,
    }


_OLLAMA_MESSAGES = {
    'invalid_model': ('Укажите полное имя локальной модели с тегом, без адреса сервера.',
                      'Specify a local model name with its tag and no server address.'),
    'ollama_available': ('Выбранная модель уже работает локально в Ollama.',
                         'The selected model is already running locally in Ollama.'),
    'ollama_ok': ('Ollama выбрала подсказку из локального справочника.',
                  'Ollama selected guidance from the local reference.'),
    'ollama_not_running': ('Модель с таким тегом отсутствует среди установленных или работающих моделей.',
                           'This exact tag was not found among installed and running models.'),
    'ollama_not_local': ('Локальное происхождение модели не подтверждено. Запрос объяснения отменён.',
                         'Could not verify local model data. The explanation request was cancelled.'),
    'ollama_unavailable': ('Локальная служба Ollama недоступна или её ответ несовместим.',
                           'The local Ollama service is unavailable or returned an incompatible response.'),
}


def _ollama(action, lang, timeout, model, code=None, category=None):
    if not valid_ollama_model(model):
        choice, reason = None, 'invalid_model'
    else:
        choice, reason = local_ollama.select(model, timeout, code=code, category=category, lang=lang)
    ok = reason in ('ollama_ok', 'ollama_available')
    state = ('available' if action == 'status' else 'ok') if ok else (
        'invalid_request' if reason == 'invalid_model' else 'timeout' if reason == 'timeout' else
        'rejected' if reason in ('invalid_output', 'unsafe_output') else 'unavailable')
    result = _base_response(action=action, ok=ok, available=ok, status_name=state, reason=reason, lang=lang)
    result.update(backend=OLLAMA, network_used=reason != 'invalid_model', external_network_used=False,
                  transport='loopback' if reason != 'invalid_model' else 'none')
    if reason in _OLLAMA_MESSAGES:
        result['message'] = _OLLAMA_MESSAGES[reason][0 if lang == 'ru' else 1]
    if action == 'status':
        result['supported_languages'] = list(LANGUAGES) if ok else []
        return result
    result.update(code=code, category=category, explanation=None)
    if ok:
        choices = local_ollama.options(code, category, lang)
        cleaned, bad = validate_explanation_output(choices[choice], code=code, category=category)
        if cleaned:
            result['explanation'] = cleaned
            return result
        result.update(ok=False, available=False, status='rejected', reason=bad, message=_pick_message(bad, lang))
    return _with_reference(result)


def _with_reference(result):
    """Keep a failed model response intact and label the app's own guidance separately."""
    code, category, lang = result['code'], result['category'], result['lang']
    reference = local_ollama.options(code, category, lang)['recorded_code']
    fallback, _ = validate_explanation_output(reference, code=code, category=category)
    if not fallback:
        fallback = dict(probable_cause='Проверка не завершилась успешно.' if lang == 'ru' else 'The check did not succeed.',
                        safe_hint='Просмотрите сохранённые этапы попытки.' if lang == 'ru' else 'Review the saved attempt stages.')
    result['fallback'] = fallback
    return result


def _validate_backend(backend, model, helper, helper_sha256, bundle_path):
    if backend == BACKEND_NAME and model is None:
        return
    if backend == OLLAMA and helper is None and helper_sha256 is None and bundle_path is None:
        return
    raise LocalExplanationError('invalid_request')


def status(
    *,
    lang: str | None = None,
    backend: str = BACKEND_NAME,
    model: str | None = None,
    helper: str | Path | None = None,
    helper_sha256: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    platform_name: str | None = None,
    is_frozen: bool | None = None,
    bundle_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only availability of the selected backend without activation."""
    try:
        resolved_lang = _lang_or_default(lang)
        timeout_val = _validate_timeout(timeout_s)
        _validate_backend(backend, model, helper, helper_sha256, bundle_path)
    except LocalExplanationError as exc:
        fallback_lang = lang if isinstance(lang, str) and lang in LANGUAGES else 'en'
        res = _base_response(
            action='status',
            ok=False,
            available=False,
            status_name='invalid_request',
            reason=exc.code,
            lang=fallback_lang,
        )
        res['supported_languages'] = []
        return res

    if backend == OLLAMA:
        return _ollama('status', resolved_lang, timeout_val, model)
    verified, trust_reason = resolve_helper(
        helper=helper,
        helper_sha256=helper_sha256,
        platform_name=platform_name,
        is_frozen=is_frozen,
        bundle_path=bundle_path,
    )
    if verified is None:
        assert trust_reason is not None
        status_name = 'unavailable' if trust_reason in _UNAVAILABLE_REASONS else 'helper_error'
        res = _base_response(
            action='status',
            ok=False,
            available=False,
            status_name=status_name,
            reason=trust_reason,
            lang=resolved_lang,
        )
        res['supported_languages'] = []
        return res

    raw, run_reason = _run_helper(
        verified,
        ['status', '--timeout', f'{timeout_val:g}', '--lang', resolved_lang],
        stdin_payload=None,
        timeout_s=timeout_val,
    )
    if run_reason is not None:
        res = _base_response(
            action='status',
            ok=False,
            available=False,
            status_name='timeout' if run_reason == 'timeout' else 'helper_error',
            reason=run_reason,
            lang=resolved_lang,
        )
        res['supported_languages'] = []
        return res

    assert raw is not None
    if raw.get('mode') != 'status' or not isinstance(raw.get('available'), bool):
        res = _base_response(
            action='status',
            ok=False,
            available=False,
            status_name='helper_error',
            reason='helper_failed',
            lang=resolved_lang,
        )
        res['supported_languages'] = []
        return res

    langs_raw = raw.get('supported_languages')
    supported = (
        [item for item in langs_raw if isinstance(item, str) and item in LANGUAGES]
        if isinstance(langs_raw, list)
        else []
    )
    raw_reason = raw.get('reason')
    reason = raw_reason if isinstance(raw_reason, str) and raw_reason in _REASON_SET else 'model_unavailable'
    available = raw['available'] is True and raw.get('ok') is True and reason == 'available'
    status_name = 'available' if available else ('unavailable' if reason in _UNAVAILABLE_REASONS else 'helper_error')
    res = _base_response(
        action='status',
        ok=available,
        available=available,
        status_name=status_name,
        reason='available' if available else reason,
        lang=resolved_lang,
    )
    res['supported_languages'] = supported
    return res


def explain(
    code: str,
    *,
    category: str | None = None,
    lang: str | None = None,
    backend: str = BACKEND_NAME,
    model: str | None = None,
    helper: str | Path | None = None,
    helper_sha256: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    platform_name: str | None = None,
    is_frozen: bool | None = None,
    bundle_path: str | Path | None = None,
) -> dict[str, Any]:
    """Explain one closed failure code. A fallback never counts as a model answer."""
    fallback_lang = lang if isinstance(lang, str) and lang in LANGUAGES else (
        i18n.LANG if i18n.LANG in LANGUAGES else 'en'
    )
    try:
        resolved_code, resolved_category, resolved_lang = validate_input(code, category, lang)
        timeout_val = _validate_timeout(timeout_s)
        _validate_backend(backend, model, helper, helper_sha256, bundle_path)
    except LocalExplanationError as exc:
        res = _base_response(
            action='explain',
            ok=False,
            available=False,
            status_name='invalid_request',
            reason=exc.code,
            lang=fallback_lang,
        )
        res.update(
            code=code if isinstance(code, str) and code in FAILURE_CATALOG else None,
            category=category if isinstance(category, str) and category in CATEGORIES else None,
            explanation=None,
        )
        return res

    if backend == OLLAMA:
        return _ollama('explain', resolved_lang, timeout_val, model, resolved_code, resolved_category)
    verified, trust_reason = resolve_helper(
        helper=helper,
        helper_sha256=helper_sha256,
        platform_name=platform_name,
        is_frozen=is_frozen,
        bundle_path=bundle_path,
    )
    if verified is None:
        assert trust_reason is not None
        status_name = 'unavailable' if trust_reason in _UNAVAILABLE_REASONS else 'helper_error'
        res = _base_response(
            action='explain',
            ok=False,
            available=False,
            status_name=status_name,
            reason=trust_reason,
            lang=resolved_lang,
        )
        res.update(code=resolved_code, category=resolved_category, explanation=None)
        return _with_reference(res)

    stdin_payload = {
        'schema': HELPER_SCHEMA,
        'version': VERSION,
        'code': resolved_code,
        'category': resolved_category,
        'lang': resolved_lang,
    }
    raw, run_reason = _run_helper(
        verified,
        ['explain', '--timeout', f'{timeout_val:g}'],
        stdin_payload=stdin_payload,
        timeout_s=timeout_val,
    )
    if run_reason is not None:
        res = _base_response(
            action='explain',
            ok=False,
            available=False,
            status_name='timeout' if run_reason == 'timeout' else 'helper_error',
            reason=run_reason,
            lang=resolved_lang,
        )
        res.update(code=resolved_code, category=resolved_category, explanation=None)
        return _with_reference(res)

    assert raw is not None
    if raw.get('mode') != 'explain' or not isinstance(raw.get('available'), bool):
        res = _base_response(
            action='explain',
            ok=False,
            available=False,
            status_name='helper_error',
            reason='helper_failed',
            lang=resolved_lang,
        )
        res.update(code=resolved_code, category=resolved_category, explanation=None)
        return _with_reference(res)

    raw_reason = raw.get('reason')
    reason = raw_reason if isinstance(raw_reason, str) and raw_reason in _REASON_SET else 'generation_failed'
    available = raw['available'] is True

    if raw.get('ok') is not True:
        if not available and reason in _UNAVAILABLE_REASONS:
            status_name = 'unavailable'
        elif reason == 'timeout':
            status_name = 'timeout'
        else:
            status_name = 'error'
        res = _base_response(
            action='explain',
            ok=False,
            available=available,
            status_name=status_name,
            reason=reason,
            lang=resolved_lang,
        )
        res.update(code=resolved_code, category=resolved_category, explanation=None)
        return _with_reference(res)

    cleaned, output_reason = validate_explanation_output(
        raw.get('explanation'),
        code=resolved_code,
        category=resolved_category,
    )
    if cleaned is None:
        assert output_reason is not None
        res = _base_response(
            action='explain',
            ok=False,
            available=available,
            status_name='rejected',
            reason=output_reason,
            lang=resolved_lang,
        )
        res.update(code=resolved_code, category=resolved_category, explanation=None)
        return _with_reference(res)

    res = _base_response(
        action='explain',
        ok=True,
        available=True,
        status_name='ok',
        reason='ok',
        lang=resolved_lang,
    )
    res.update(code=resolved_code, category=resolved_category, explanation=cleaned)
    return res


def desktop(
    payload: Any,
    *,
    conn: Any = None,
    helper: str | Path | None = None,
    helper_sha256: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    platform_name: str | None = None,
    is_frozen: bool | None = None,
    bundle_path: str | Path | None = None,
) -> dict[str, Any]:
    """Single GUI/HTTP adapter entry point. Rejects arbitrary fields and helper overrides."""
    if type(payload) is not dict:
        res = _base_response(
            action='status',
            ok=False,
            available=False,
            status_name='invalid_request',
            reason='invalid_request',
            lang='en',
        )
        res['supported_languages'] = []
        return res

    lang = payload.get('lang')
    if lang is not None and (not isinstance(lang, str) or lang not in LANGUAGES):
        res = _base_response(
            action='status' if payload.get('action', 'status') == 'status' else 'explain',
            ok=False,
            available=False,
            status_name='invalid_request',
            reason='unsupported_lang',
            lang='en',
        )
        if res['action'] == 'status':
            res['supported_languages'] = []
        else:
            res.update(code=None, category=None, explanation=None)
        return res
    resolved_lang = _lang_or_default(lang)

    selected = {}
    if payload.get('backend') == OLLAMA and 'model' in payload:
        payload = dict(payload)
        selected = {'backend': payload.pop('backend'), 'model': payload.pop('model')}
    action = payload.get('action', 'status')
    if action == 'status':
        if set(payload) - {'action', 'lang'}:
            res = _base_response(
                action='status',
                ok=False,
                available=False,
                status_name='invalid_request',
                reason='invalid_request',
                lang=resolved_lang,
            )
            res['supported_languages'] = []
            return res
        return status(
            **selected,
            lang=resolved_lang,
            helper=helper,
            helper_sha256=helper_sha256,
            timeout_s=timeout_s,
            platform_name=platform_name,
            is_frozen=is_frozen,
            bundle_path=bundle_path,
        )

    if action != 'explain':
        res = _base_response(
            action='status',
            ok=False,
            available=False,
            status_name='invalid_request',
            reason='invalid_request',
            lang=resolved_lang,
        )
        res['supported_languages'] = []
        return res

    keys = set(payload)
    by_code = 'code' in keys
    by_saved = any(k in keys for k in ('job_id', 'item', 'attempt'))
    if by_code and not by_saved and not (keys - {'action', 'code', 'category', 'lang'}):
        return explain(
            payload['code'],
            **selected,
            category=payload.get('category'),
            lang=resolved_lang,
            helper=helper,
            helper_sha256=helper_sha256,
            timeout_s=timeout_s,
            platform_name=platform_name,
            is_frozen=is_frozen,
            bundle_path=bundle_path,
        )

    if by_saved and not by_code and keys - {'lang'} == {'action', 'job_id', 'item', 'attempt'}:
        try:
            summary = local_failures.explain(
                conn,
                {
                    'job_id': payload['job_id'],
                    'item': payload['item'],
                    'attempt': payload['attempt'],
                },
            )
        except local_failures.LocalFailureError as exc:
            reason = 'invalid_request' if exc.code == 'invalid_request' else 'attempt_unavailable'
            res = _base_response(
                action='explain',
                ok=False,
                available=False,
                status_name='invalid_request' if reason == 'invalid_request' else 'unavailable',
                reason=reason,
                lang=resolved_lang,
            )
            res.update(code=None, category=None, explanation=None)
            return res
        mapped = from_saved_attempt(summary)
        if mapped is None:
            res = _base_response(
                action='explain',
                ok=False,
                available=False,
                status_name='unavailable',
                reason='attempt_unavailable',
                lang=resolved_lang,
            )
            res.update(code=None, category=None, explanation=None)
            return res
        code, category = mapped
        return explain(
            code,
            **selected,
            category=category,
            lang=resolved_lang,
            helper=helper,
            helper_sha256=helper_sha256,
            timeout_s=timeout_s,
            platform_name=platform_name,
            is_frozen=is_frozen,
            bundle_path=bundle_path,
        )

    res = _base_response(
        action='explain',
        ok=False,
        available=False,
        status_name='invalid_request',
        reason='invalid_request',
        lang=resolved_lang,
    )
    res.update(code=None, category=None, explanation=None)
    return res


def render(result: dict[str, Any]) -> str:
    """Render status or explanation result as plain text without markup."""
    lang = result.get('lang', 'en')
    action = result.get('action')
    if action == 'status':
        lines = [result['message']]
        langs = result.get('supported_languages') or []
        if langs:
            label = 'Языки модели' if lang == 'ru' else 'Model languages'
            lines.append(f'{label}: {", ".join(langs)}')
        return '\n'.join(lines)

    code = result.get('code')
    category = result.get('category')
    lines: list[str] = []
    if code and category:
        lines.append(f'{code} ({category})')
    explanation = result.get('explanation')
    if result.get('backend') == OLLAMA or not result.get('ok'):
        lines.append(result['message'])
        if not result.get('ok') and result.get('fallback'):
            lines.append('Справочник приложения без участия модели' if lang == 'ru' else 'App reference without model assistance')
            explanation = result['fallback']
    if isinstance(explanation, dict) and (result.get('ok') or result.get('fallback')):
        cause_label = 'Вероятная причина' if lang == 'ru' else 'Probable cause'
        hint_label = 'Безопасная подсказка' if lang == 'ru' else 'Safe hint'
        lines.append(f'{cause_label}: {explanation["probable_cause"]}')
        lines.append(f'{hint_label}: {explanation["safe_hint"]}')
    return '\n'.join(lines)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='proxy-workbench explain-local',
        description='Optional local explanation of saved failures via Apple FoundationModels or an already running Ollama model.',
        allow_abbrev=False,
    )
    parser.add_argument(
        '--status',
        action='store_true',
        help='check the selected local backend without starting it or downloading anything',
    )
    parser.add_argument('--backend', choices=(BACKEND_NAME, OLLAMA), default=BACKEND_NAME,
                        help='default apple_foundation_models, or opt in to Ollama on 127.0.0.1:11434')
    parser.add_argument('--model', help='exact resident local Ollama name:tag, required with --backend ollama')
    parser.add_argument(
        '--code',
        help='closed failure code from a saved Workbench check',
    )
    parser.add_argument(
        '--category',
        choices=CATEGORIES,
        help='optional closed failure category (must match --code)',
    )
    parser.add_argument(
        '--lang',
        choices=LANGUAGES,
        help='output language (ru or en)',
    )
    parser.add_argument(
        '--helper',
        help='absolute path to prebuilt local Swift helper (source checkout mode only)',
    )
    parser.add_argument(
        '--helper-sha256',
        help='expected SHA-256 hex digest of --helper (required with --helper in source mode)',
    )
    parser.add_argument(
        '--timeout',
        type=float,
        default=DEFAULT_TIMEOUT_S,
        help='generation timeout in seconds (1..60, default 15)',
    )
    parser.add_argument(
        '--list-codes',
        action='store_true',
        help='list closed failure codes and categories and exit',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='print JSON output',
    )
    return parser


def main(argv=None) -> int:
    i18n.utf8_output()
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        return code

    mode_count = int(bool(args.list_codes)) + int(bool(args.status)) + int(args.code is not None)
    if mode_count != 1:
        msg = _pick_message('invalid_request', args.lang or (i18n.LANG if i18n.LANG in LANGUAGES else 'en'))
        if args.json:
            res = _base_response(
                action='status',
                ok=False,
                available=False,
                status_name='invalid_request',
                reason='invalid_request',
                lang=args.lang or 'en',
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(msg, file=sys.stderr)
        return 2

    if args.list_codes:
        data = catalog()
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            for code_name, category_name in FAILURE_CATALOG.items():
                print(f'{code_name}\t{category_name}')
        return 0

    if not math.isfinite(args.timeout) or not (MIN_TIMEOUT_S <= args.timeout <= MAX_TIMEOUT_S):
        lang = args.lang or (i18n.LANG if i18n.LANG in LANGUAGES else 'en')
        res = _base_response(
            action='status' if args.status else 'explain',
            ok=False,
            available=False,
            status_name='invalid_request',
            reason='invalid_request',
            lang=lang,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(res['message'], file=sys.stderr)
        return 2

    if args.status:
        result = status(
            backend=args.backend,
            model=args.model,
            lang=args.lang,
            helper=args.helper,
            helper_sha256=args.helper_sha256,
            timeout_s=args.timeout,
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(render(result))
        if result['reason'] in _INPUT_REASONS or result['reason'] in _TRUST_REASONS:
            return 2
        return 0

    result = explain(
        args.code,
        backend=args.backend,
        model=args.model,
        category=args.category,
        lang=args.lang,
        helper=args.helper,
        helper_sha256=args.helper_sha256,
        timeout_s=args.timeout,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result['ok']:
        print(render(result))
    else:
        print(render(result), file=sys.stderr)

    if result['ok']:
        return 0
    if result['reason'] in _INPUT_REASONS or result['reason'] in _TRUST_REASONS:
        return 2
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
