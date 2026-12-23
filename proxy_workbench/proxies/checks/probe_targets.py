"""Validate probe settings and target profiles and calculate per-attempt budgets."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .probe_contract import (
    E_VALIDATION_SCHEMA, E_VALIDATION_FIELD, E_VALIDATION_UNKNOWN_FIELD, E_VALIDATION_SCOPE,
    E_VALIDATION_TARGET_UNSAFE, ProbeError,
)


# --------------------------------------------------------------------------
# parameters with units, limits and one validation for every client
# --------------------------------------------------------------------------

DNS_MODES = ('proxy', 'local')
SCOPES = ('public', 'trusted')
METHODS = ('GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE')
IDEMPOTENT_METHODS = ('GET', 'HEAD')
MAX_TARGETS = 20
MAX_BASIC_PROBES = 3
MAX_REDIRECTS = 5


@dataclass(frozen=True)
class Limit:
    """One parameter's unit and range, in a single place."""

    unit: str
    minimum: float
    maximum: float
    kind: str = 'float'

    def describe(self) -> str:
        return f'{self.minimum:g}..{self.maximum:g} {self.unit}'.strip()


LIMITS = {
    'connect_timeout_s': Limit('с', 0.1, 30.0),
    'handshake_timeout_s': Limit('с', 0.1, 30.0),
    'read_timeout_s': Limit('с', 0.1, 120.0),
    'whole_probe_timeout_s': Limit('с', 0.5, 600.0),
    'attempts': Limit('попыток', 1, 10, 'int'),
    'backoff_s': Limit('с', 0.0, 30.0),
    'backoff_factor': Limit('×', 1.0, 5.0),
    'backoff_max_s': Limit('с', 0.0, 60.0),
    'max_body_bytes': Limit('байт', 1, 8 * 1024 * 1024, 'int'),
    'max_redirects': Limit('переходов', 0, MAX_REDIRECTS, 'int'),
    'judge_max_bytes': Limit('байт', 1024, 1024 * 1024, 'int'),
    # Match the saved GUI profile range. SPEED_LIMITS still requires at least
    # 1 MiB to report a speed, independently of the permitted download cap.
    'speed_max_bytes': Limit('байт', 10_000, 200_000_000, 'int'),
}

DEFAULT_OPTIONS = {
    'connect_timeout_s': 4.0,
    'handshake_timeout_s': 6.0,
    'read_timeout_s': 8.0,
    'whole_probe_timeout_s': 30.0,
    'attempts': 2,
    'backoff_s': 0.5,
    'backoff_factor': 2.0,
    'backoff_max_s': 8.0,
    'max_body_bytes': 262_144,
    'max_redirects': 0,
}

# F07 presets: "быстро / баланс / тщательно / экономно".  A preset is a full
# set of values, not a patch: switching from "тщательно" to "быстро" cannot
# leave a previous scenario's backoff or redirect limit behind.
# Explicit keys always win over the preset and are reported in ``overrides``.
PRESETS = {
    'fast': {
        'connect_timeout_s': 2.0, 'handshake_timeout_s': 3.0, 'read_timeout_s': 4.0,
        'whole_probe_timeout_s': 12.0, 'attempts': 1, 'backoff_s': 0.0,
        'backoff_factor': 1.0, 'backoff_max_s': 0.0, 'max_body_bytes': 65_536,
        'max_redirects': 0,
    },
    'balanced': dict(DEFAULT_OPTIONS),
    'thorough': {
        'connect_timeout_s': 6.0, 'handshake_timeout_s': 10.0, 'read_timeout_s': 20.0,
        'whole_probe_timeout_s': 90.0, 'attempts': 3, 'backoff_s': 1.0,
        'backoff_factor': 2.0, 'backoff_max_s': 10.0, 'max_body_bytes': 1_048_576,
        'max_redirects': 2,
    },
    # "экономно": the least traffic and time a pass/fail answer needs, which
    # is what matters when the target is somebody else's server.
    'frugal': {
        'connect_timeout_s': 3.0, 'handshake_timeout_s': 4.0, 'read_timeout_s': 6.0,
        'whole_probe_timeout_s': 20.0, 'attempts': 1, 'backoff_s': 0.0,
        'backoff_factor': 1.0, 'backoff_max_s': 0.0, 'max_body_bytes': 32_768,
        'max_redirects': 0,
    },
}

PRESET_ALIASES = {
    'fast': 'fast', 'быстро': 'fast', 'quick': 'fast', 'быстрый': 'fast',
    'balanced': 'balanced', 'баланс': 'balanced', 'normal': 'balanced', 'обычный': 'balanced',
    'thorough': 'thorough', 'тщательно': 'thorough', 'detailed': 'thorough', 'полный': 'thorough',
    'frugal': 'frugal', 'экономно': 'frugal', 'economy': 'frugal', 'экономный': 'frugal',
    'light': 'frugal',
}

PRESET_NAMES = ('fast', 'balanced', 'thorough', 'frugal')


def resolve_preset(name):
    """Normalize a preset name; an unknown one is an error, never a silent default."""
    if not isinstance(name, str) or not name.strip():
        raise ProbeError(E_VALIDATION_FIELD,
                         f'Пресет проверки: ожидается одно из {", ".join(PRESET_NAMES)}.')
    key = PRESET_ALIASES.get(name.strip().lower().replace(' ', '_'))
    if key is None:
        raise ProbeError(E_VALIDATION_FIELD,
                         f'Неизвестный пресет проверки: {name}. Доступно: {", ".join(PRESET_NAMES)}.')
    return key


def presets_manifest():
    """The four presets with their units and limits, for every client."""
    limits = {name: LIMITS[name].describe() for name in DEFAULT_OPTIONS}
    items = []
    for name in PRESET_NAMES:
        values = PRESETS[name]
        budget = TimeBudget(values['connect_timeout_s'], values['handshake_timeout_s'],
                            values['read_timeout_s'], values['whole_probe_timeout_s'])
        items.append({
            'name': name, 'values': dict(values), 'limits': limits,
            'worst_case_s': round(budget.worst_case_s, 3), 'fits': budget.worst_case_s <= values['whole_probe_timeout_s'],
            'attempts': values['attempts'],
        })
    return {'presets': items, 'fields': limits, 'aliases': dict(sorted(PRESET_ALIASES.items()))}


def _number(value, name, limit, *, integer=False, default=None, required=False):
    if value is None:
        if required or default is None:
            raise ProbeError(E_VALIDATION_FIELD, f'{name}: значение обязательно.')
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: ожидается число.')
    if isinstance(value, float) and not math.isfinite(value):
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: значение должно быть конечным.')
    if integer and int(value) != value:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: ожидается целое число.')
    value = int(value) if integer else float(value)
    if not limit.minimum <= value <= limit.maximum:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: допустимо {limit.describe()}.')
    return value


def _choice(value, name, allowed, default=None, *, required=False):
    if value is None:
        if required:
            raise ProbeError(E_VALIDATION_FIELD, f'{name}: значение обязательно.')
        return default
    if not isinstance(value, str) or value not in allowed:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: допустимо {", ".join(allowed)}.')
    return value


def _reject_unknown(data, allowed, name):
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise ProbeError(E_VALIDATION_UNKNOWN_FIELD,
                         f'{name}: неизвестные параметры {", ".join(unknown)}. Молча игнорировать их нельзя.')


@dataclass(frozen=True)
class ProbeOptions:
    """Connection, timeout and retry policy shared by every mode."""

    connect_timeout_s: float = DEFAULT_OPTIONS['connect_timeout_s']
    handshake_timeout_s: float = DEFAULT_OPTIONS['handshake_timeout_s']
    read_timeout_s: float = DEFAULT_OPTIONS['read_timeout_s']
    whole_probe_timeout_s: float = DEFAULT_OPTIONS['whole_probe_timeout_s']
    attempts: int = DEFAULT_OPTIONS['attempts']
    backoff_s: float = DEFAULT_OPTIONS['backoff_s']
    backoff_factor: float = DEFAULT_OPTIONS['backoff_factor']
    backoff_max_s: float = DEFAULT_OPTIONS['backoff_max_s']
    max_body_bytes: int = DEFAULT_OPTIONS['max_body_bytes']
    max_redirects: int = DEFAULT_OPTIONS['max_redirects']
    preset: str = 'balanced'

    def to_public(self) -> dict:
        """Only the values that are measured, so a preset name never mints identity."""
        return {name: getattr(self, name) for name in DEFAULT_OPTIONS}

    def describe(self) -> dict:
        return {name: LIMITS[name].describe() for name in DEFAULT_OPTIONS}

    def visible_overrides(self, supplied=()) -> dict:
        """What the user set on top of the preset, so nothing is applied invisibly."""
        return {name: getattr(self, name) for name in DEFAULT_OPTIONS if name in set(supplied)}


def validate_options(data=None) -> ProbeOptions:
    """The single validation GUI, CLI and API all go through."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ProbeError(E_VALIDATION_SCHEMA, 'Параметры проверки: ожидается объект.')
    _reject_unknown(data, DEFAULT_OPTIONS.keys() | {'preset'}, 'Параметры проверки')
    preset = resolve_preset(data['preset']) if data.get('preset') is not None else 'balanced'
    base = dict(PRESETS[preset])
    values = {}
    for name, default in ((name, base[name]) for name in DEFAULT_OPTIONS):
        values[name] = _number(data.get(name), name, LIMITS[name],
                                integer=LIMITS[name].kind == 'int', default=default)
    options = ProbeOptions(preset=preset, **values)
    time_budget(options)
    return options


@dataclass(frozen=True)
class TimeBudget:
    """The four timeouts of a probe, already checked against each other."""

    connect_s: float
    handshake_s: float
    read_s: float
    whole_s: float

    @property
    def worst_case_s(self) -> float:
        return self.connect_s + self.handshake_s + self.read_s

    def to_public(self) -> dict:
        return {'connect_timeout_s': self.connect_s, 'handshake_timeout_s': self.handshake_s,
                'read_timeout_s': self.read_s, 'whole_probe_timeout_s': self.whole_s,
                'worst_case_s': round(self.worst_case_s, 3)}


def time_budget(options: ProbeOptions) -> TimeBudget:
    """A budget whose worst case still fits the whole-probe limit, or an error."""
    budget = TimeBudget(options.connect_timeout_s, options.handshake_timeout_s,
                        options.read_timeout_s, options.whole_probe_timeout_s)
    if budget.worst_case_s > options.whole_probe_timeout_s:
        raise ProbeError(E_VALIDATION_FIELD,
                         'whole_probe_timeout_s меньше connect+handshake+read: общий срок пробы '
                         f'({options.whole_probe_timeout_s:g} с) короче худшего случая ({budget.worst_case_s:g} с). '
                         'Увеличьте общий срок или уменьшите частные таймауты.')
    return budget


def plan_attempts(options: ProbeOptions) -> tuple[float, ...]:
    """Delays before attempts 2..N, geometric and capped (F07 "attempts/backoff")."""
    delay = float(options.backoff_s)
    waits = []
    for index in range(max(0, options.attempts - 1)):
        waits.append(round(min(delay, float(options.backoff_max_s)), 3))
        delay *= float(options.backoff_factor)
    return tuple(waits)


def body_budget(target: TargetProfile | None, options: ProbeOptions) -> int:
    """The body limit that actually applies to one target.

    ``max_body_bytes`` is a budget, not a suggestion: the options value is the
    ceiling for every request and a target may only lower it.  Before this
    function existed the options value was validated, shown in the plan and
    then thrown away — the request always used the target's own number, so
    setting the option changed nothing (F07: "непредусмотренные параметры не
    игнорируются молча").
    """
    if target is None:
        return int(options.max_body_bytes)
    return min(int(target.max_body_bytes), int(options.max_body_bytes))


# --------------------------------------------------------------------------
# targets
# --------------------------------------------------------------------------

# Credential-bearing headers are refused for public probes.  POST/body/API auth
# is only allowed in an explicitly configured own target profile and only as a
# reference to a stored secret, never as a literal value.
SAFE_HEADERS = frozenset({'accept', 'accept-encoding', 'accept-language', 'cache-control', 'pragma',
                          'user-agent', 'x-client-version', 'x-request-id', 'range', 'if-none-match'})
SECRET_HEADERS = frozenset({'authorization', 'proxy-authorization', 'cookie', 'set-cookie', 'x-api-key',
                            'x-auth-token', 'api-key'})
JSON_OPS = ('exists', 'equals', 'not_equals', 'type', 'contains', 'min', 'max')
JSON_TYPES = ('object', 'array', 'string', 'number', 'boolean', 'null')
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
# RFC 9110 media-type, optionally with parameters ("application/json; charset=utf-8").
_MEDIA_TYPE_RE = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+/[A-Za-z0-9!#$%&'*+.^_`|~-]+(\s*;\s*[^,]+)?")


def build_ssl_context(ca_bundle=None):
    """A verifying TLS context; a custom CA adds a root and never turns checks off.

    ``verify=False`` is not reachable from any option in this module: enabling
    a custom CA, a header, a redirect or an API key never disables TLS
    verification.
    """
    # The offline doctor imports SAFE_HEADERS via the backup guard even
    # when certifi is the missing dependency it needs to diagnose.
    from proxy_workbench.base import tls
    return tls.default_context(ca_bundle)


@dataclass(frozen=True)
class SecretRef:
    """A reference to a stored secret.  The value never enters this module."""

    store: str
    name: str

    def to_public(self) -> dict:
        return {'secret_ref': self.name, 'store': self.store}


@dataclass(frozen=True)
class TargetProfile:
    """One target with its assertions, limits and scope."""

    id: str
    name: str
    url: str
    method: str = 'GET'
    statuses: tuple[int, ...] = (200,)
    headers: tuple[tuple[str, str], ...] = ()
    contains: str | None = None
    not_contains: str | None = None
    sha256: str | None = None
    json_assertions: tuple[dict, ...] = ()
    content_type: str | None = None
    min_body_bytes: int = 1
    max_body_bytes: int = 262_144
    max_redirects: int | None = None
    dns_mode: str = 'proxy'
    scope: str = 'public'
    own: bool = False
    body: bytes | None = None
    auth: SecretRef | None = None
    kind: str = 'custom'
    definition_version: int = 1
    verified_at: str | None = None

    @property
    def credentialed(self) -> bool:
        return self.auth is not None or self.body is not None or self.method not in IDEMPOTENT_METHODS

    def header_map(self) -> dict:
        return dict(self.headers)

    def to_public(self) -> dict:
        """Redacted view: no body content and no secret value, ever."""
        value = {
            'id': self.id, 'name': self.name, 'url': self.url, 'method': self.method,
            'statuses': list(self.statuses), 'headers': dict(self.headers),
            'contains': self.contains, 'not_contains': self.not_contains, 'sha256': self.sha256,
            'json_assertions': [dict(item) for item in self.json_assertions],
            'content_type': self.content_type, 'min_body_bytes': self.min_body_bytes,
            'max_body_bytes': self.max_body_bytes, 'max_redirects': self.max_redirects,
            'dns_mode': self.dns_mode, 'scope': self.scope, 'own': self.own, 'kind': self.kind,
            'body_bytes': len(self.body) if self.body is not None else 0,
            'auth_configured': self.auth is not None,
            'definition_version': self.definition_version, 'verified_at': self.verified_at,
        }
        if self.auth is not None:
            value['auth'] = self.auth.to_public()
        return value


def _validate_url(value, name, *, allow_private=False, schemes=('http', 'https')):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: ожидается http(s) URL.')
    url = value.strip()
    parsed = urlsplit(url)
    if parsed.scheme not in schemes or not parsed.hostname or parsed.username or parsed.password:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: нужен http(s) URL без userinfo.')
    try:
        port = parsed.port
    except ValueError:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: некорректный порт.') from None
    if port is not None and not 1 <= port <= 65535:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: некорректный порт.')
    return url


def _validate_json_assertions(value, name):
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)) or len(value) > 32:
        raise ProbeError(E_VALIDATION_FIELD, f'{name}: ожидается список до 32 утверждений.')
    clean = []
    for item in value:
        if not isinstance(item, dict):
            raise ProbeError(E_VALIDATION_FIELD, f'{name}: утверждение должно быть объектом.')
        _reject_unknown(item, ('path', 'op', 'value'), f'{name}[]')
        path = item.get('path')
        if not isinstance(path, str) or len(path) > 200 or any(not part.strip() for part in path.split('.')):
            raise ProbeError(E_VALIDATION_FIELD, f'{name}.path: ожидается непустой путь до поля JSON.')
        op = _choice(item.get('op'), f'{name}.op', JSON_OPS, required=True)
        entry = {'path': path, 'op': op}
        if op in ('equals', 'not_equals', 'contains'):
            if 'value' not in item:
                raise ProbeError(E_VALIDATION_FIELD, f'{name}.value: операция {op} требует value.')
            if op == 'contains' and item['value'] == '':
                raise ProbeError(E_VALIDATION_FIELD, f'{name}.value: пустая подстрока.')
            try:
                json.dumps(item['value'], allow_nan=False)
            except (TypeError, ValueError, RecursionError):
                raise ProbeError(E_VALIDATION_FIELD, f'{name}.value: ожидается значение JSON.') from None
            entry['value'] = item['value']
        elif op in ('min', 'max'):
            number = item.get('value')
            if type(number) not in (int, float) or (isinstance(number, float) and not math.isfinite(number)):
                raise ProbeError(E_VALIDATION_FIELD, f'{name}.value: ожидается конечное число.')
            entry['value'] = number
        elif op == 'type':
            entry['value'] = _choice(item.get('value'), f'{name}.value', JSON_TYPES, required=True)
        elif 'value' in item:
            raise ProbeError(E_VALIDATION_FIELD, f'{name}.value: операция exists не принимает value.')
        clean.append(entry)
    return tuple(clean)


def validate_target(data, *, own_profile=False) -> TargetProfile:
    """Normalize one target; POST, body and API auth need an own profile."""
    if not isinstance(data, dict):
        raise ProbeError(E_VALIDATION_SCHEMA, 'Цель проверки: ожидается объект.')
    allowed = ('id', 'name', 'url', 'method', 'statuses', 'headers', 'contains', 'not_contains', 'sha256',
               'json_assertions', 'content_type', 'min_body_bytes', 'max_body_bytes', 'max_redirects',
               'dns_mode', 'scope', 'own', 'body', 'auth', 'kind', 'definition_version', 'verified_at',
               # Derived read-only view fields, so a stored or exported target
               # can be fed back in.  A value that contradicts the real profile
               # is refused rather than quietly dropped.
               'body_bytes', 'auth_configured')
    _reject_unknown(data, allowed, 'Цель проверки')
    url = _validate_url(data.get('url'), 'Цель: url')
    method = _choice(str(data.get('method', 'GET')).upper(), 'Цель: method', METHODS)
    if 'own' in data and type(data['own']) is not bool:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: own должен быть логическим.')
    own = bool(data['own']) if 'own' in data else bool(own_profile)
    scope = _choice(data.get('scope'), 'Цель: scope', SCOPES, default='trusted' if own else 'public')
    if own and scope != 'trusted':
        raise ProbeError(E_VALIDATION_SCOPE, 'Собственный target-профиль должен иметь scope=trusted.')
    headers = data.get('headers') or {}
    if not isinstance(headers, dict):
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: headers должен быть объектом.')
    clean_headers = []
    for name, value in headers.items():
        if not isinstance(name, str) or not isinstance(value, str) or '\n' in name + value or '\r' in name + value:
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: headers — только строковые имена и значения без переводов строк.')
        lowered = name.lower()
        if lowered in SECRET_HEADERS and not own:
            raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                             f'Цель: заголовок {name} несёт учётные данные и разрешён только в собственном профиле цели.')
        if lowered not in SAFE_HEADERS and lowered not in SECRET_HEADERS:
            raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                             f'Цель: заголовок {name} не входит в разрешённый список и не может уйти на публичную цель.')
        clean_headers.append((name, value))
    auth = None
    if data.get('auth') is not None:
        if not own:
            raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                             'Цель: API-auth разрешён только в явно настроенном собственном профиле цели.')
        raw = data['auth']
        if not isinstance(raw, dict):
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: auth должен быть объектом со ссылкой на секрет.')
        if any(key in raw for key in ('value', 'token', 'password', 'secret')):
            raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                             'Цель: значение секрета передаётся только ссылкой на хранилище, не литералом.')
        _reject_unknown(raw, ('secret_ref', 'store'), 'Цель: auth')
        store = _choice(raw.get('store'), 'Цель: auth.store', ('vault',), default='vault')
        name = raw.get('secret_ref')
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}', name):
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: auth.secret_ref: имя секрета 1..64 символов A-Z a-z 0-9 . _ -')
        auth = SecretRef(store=store, name=name)
    body = data.get('body')
    if body is not None:
        if not own:
            raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                             'Цель: тело запроса разрешено только в явно настроенном собственном профиле цели.')
        if isinstance(body, str):
            body = body.encode('utf-8')
        if not isinstance(body, (bytes, bytearray)):
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: body должен быть строкой или байтами.')
        if len(body) > 1_048_576:
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: body: максимум 1048576 байт.')
        body = bytes(body)
    if method not in IDEMPOTENT_METHODS and not own:
        raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                         f'Цель: метод {method} изменяет состояние и доступен только в собственном профиле цели.')
    if 'body_bytes' in data and type(data['body_bytes']) is not int:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: body_bytes должен быть целым числом.')
    # ``body`` itself is redacted from :meth:`TargetProfile.to_public`, so a
    # public view carries ``body_bytes`` without the bytes.  The consistency
    # check therefore only applies when the body is actually present.
    if 'body' in data and 'body_bytes' in data and data['body_bytes'] != len(body or b''):
        raise ProbeError(E_VALIDATION_FIELD,
                         f'Цель: body_bytes={data["body_bytes"]} не совпадает с телом запроса '
                         f'({len(body or b"")} байт). Поле только для чтения.')
    if 'auth_configured' in data and type(data['auth_configured']) is not bool:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: auth_configured должен быть логическим.')
    if 'auth_configured' in data and data['auth_configured'] != (auth is not None):
        raise ProbeError(E_VALIDATION_FIELD,
                         'Цель: auth_configured противоречит auth. Поле только для чтения.')
    statuses = data.get('statuses', [200])
    if not isinstance(statuses, (list, tuple)) or not statuses:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: statuses: непустой список HTTP-кодов.')
    clean_statuses = []
    for status in statuses:
        if type(status) is not int or not 100 <= status <= 599:
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: statuses: ожидаются целые коды 100..599.')
        if status not in clean_statuses:
            clean_statuses.append(status)
    contains = data.get('contains')
    not_contains = data.get('not_contains')
    for value, label in ((contains, 'contains'), (not_contains, 'not_contains')):
        if value is not None and (not isinstance(value, str) or len(value) > 4096):
            raise ProbeError(E_VALIDATION_FIELD, f'Цель: {label}: строка до 4096 символов.')
    if contains and not_contains and contains in not_contains:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: not_contains не может содержать подстроку contains.')
    sha256 = data.get('sha256')
    if sha256 is not None and (not isinstance(sha256, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', sha256)):
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: sha256: 64 hex-символа.')
    content_type = data.get('content_type')
    if content_type is not None:
        if (not isinstance(content_type, str) or '\r' in content_type or '\n' in content_type
                or not _MEDIA_TYPE_RE.fullmatch(content_type.strip())):
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: content_type: ожидается media-type, например application/json.')
        content_type = content_type.strip()
    min_body = _number(data.get('min_body_bytes'), 'Цель: min_body_bytes', Limit('байт', 0, 8 * 1024 * 1024, 'int'),
                       integer=True, default=1)
    max_body = _number(data.get('max_body_bytes'), 'Цель: max_body_bytes', Limit('байт', 1, 8 * 1024 * 1024, 'int'),
                       integer=True, default=262_144)
    if min_body > max_body:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: min_body_bytes не может превышать max_body_bytes.')
    redirects = data.get('max_redirects')
    if redirects is not None:
        redirects = _number(redirects, 'Цель: max_redirects', LIMITS['max_redirects'], integer=True)
    dns_mode = _choice(data.get('dns_mode'), 'Цель: dns_mode', DNS_MODES, default='proxy')
    kind = _choice(data.get('kind'), 'Цель: kind', ('basic', 'service', 'custom', 'speed'), default='custom')
    version = _number(data.get('definition_version'), 'Цель: definition_version', Limit('', 1, 1000, 'int'),
                      integer=True, default=1)
    verified_at = data.get('verified_at')
    if verified_at is not None:
        if not isinstance(verified_at, str) or not _DATE_RE.fullmatch(verified_at.strip()):
            raise ProbeError(E_VALIDATION_FIELD, 'Цель: verified_at: дата проверки определения в формате ГГГГ-ММ-ДД.')
        verified_at = verified_at.strip()
    name = data.get('name') or url
    if not isinstance(name, str) or len(name) > 160:
        raise ProbeError(E_VALIDATION_FIELD, 'Цель: name: максимум 160 символов.')
    return TargetProfile(
        id=str(data.get('id') or name)[:160], name=name, url=url, method=method,
        statuses=tuple(clean_statuses), headers=tuple(sorted(clean_headers)), contains=contains,
        not_contains=not_contains, sha256=sha256.lower() if sha256 else None,
        json_assertions=_validate_json_assertions(data.get('json_assertions'), 'Цель: json_assertions'),
        content_type=content_type, min_body_bytes=min_body, max_body_bytes=max_body,
        max_redirects=redirects, dns_mode=dns_mode, scope=scope, own=own, body=body, auth=auth,
        kind=kind, definition_version=version, verified_at=verified_at,
    )
