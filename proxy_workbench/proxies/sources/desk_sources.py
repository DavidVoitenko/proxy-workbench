"""User source identity, secret references and redaction of source metadata."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import urlsplit, urlunsplit


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------


class SourceDeskError(ValueError):
    """A refused operation with a stable ``E_*`` code from the shared contract."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


# --------------------------------------------------------------------------
# Secret references and redaction
# --------------------------------------------------------------------------

REF_RE = re.compile(r"\A(ref|href|url|auth)-[0-9a-f]{16}\Z")
SAFE_PATH_SEGMENT_RE = re.compile(r"\A[A-Za-z0-9._~-]{1,32}\Z")
# Anything longer than this in a path is treated as a capability, not a word:
# hex ids, base64 tokens and UUIDs all land here, and a redacted path segment
# costs the user nothing they can see anyway.
SECRET_SEGMENT_LENGTH = 12


def make_ref(prefix, *parts):
    """Return an opaque, stable reference id.

    The digest is taken over the parts so the same logical secret always maps
    to the same reference, and the reference itself reveals nothing: it is a
    prefix plus a truncated hash, never the value.
    """
    if not isinstance(prefix, str) or prefix not in ('ref', 'href', 'url', 'auth'):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Некорректный тип ссылки на секрет.')
    if not parts or any(not isinstance(part, str) or not part for part in parts):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ссылка на секрет требует непустых частей.')
    digest = hashlib.sha256('\0'.join(parts).encode('utf-8')).hexdigest()[:16]
    return f'{prefix}-{digest}'


def is_ref(value):
    return isinstance(value, str) and bool(REF_RE.match(value))


def redact_url(value):
    """Return a URL that is safe to persist, display and serialize.

    Query, fragment and userinfo are dropped outright.  A path segment that
    looks like a capability is replaced with an ellipsis, because subscription
    URLs routinely carry the token in the path.
    """
    if not isinstance(value, str) or not value.strip():
        return ''
    raw = value.strip()
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except (TypeError, ValueError):
        return ''
    host = (parsed.hostname or '').lower()
    if ':' in host and not host.startswith('['):
        host = f'[{host}]'
    authority = host + (f':{port}' if port else '')
    segments = []
    for segment in parsed.path.split('/'):
        if not segment:
            continue
        if len(segment) >= SECRET_SEGMENT_LENGTH or not SAFE_PATH_SEGMENT_RE.match(segment):
            segments.append('…')
        else:
            segments.append(segment)
    path = '/' + '/'.join(segments) if segments else ''
    return urlunsplit((parsed.scheme.lower(), authority, path, '', ''))


def redact_headers(headers):
    """Header names stay visible, header values never do.

    A value can be a capability (Authorization, Cookie, X-Auth-Token), and
    there is no honest way to tell a harmless one from a harmful one, so the
    contract is unconditional: no header value ever leaves this module.
    """
    if not isinstance(headers, Mapping):
        return {}
    return {str(name): '<redacted>' for name in sorted(headers, key=str)}


def resolve_url(ref, resolver):
    """Materialize a URL reference for the fetch layer only."""
    if not is_ref(ref) or not ref.startswith('url-'):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидалась ссылка вида url-<16 hex>.')
    if not callable(resolver):
        raise SourceDeskError('E_SECRET_VAULT_LOCKED', 'Нужен резолвер секретов.')
    try:
        value = resolver(ref)
    except Exception:
        # A vault that has no entry for the reference and a vault that returns
        # a wrong type are the same situation for the caller: not provided.
        value = None
    if not isinstance(value, str) or not value.strip():
        raise SourceDeskError('E_SECRET_NOT_PROVIDED', 'Ссылка на секрет не разрешилась в значение.')
    return value.strip()


def resolve_headers(refs, resolver):
    """Materialize header references into a request header mapping."""
    if not isinstance(refs, Mapping):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался словарь ссылок на заголовки.')
    if not callable(resolver):
        raise SourceDeskError('E_SECRET_VAULT_LOCKED', 'Нужен резолвер секретов.')
    headers = {}
    for name in sorted(refs, key=str):
        ref = refs[name]
        if not is_ref(ref) or not ref.startswith('href-'):
            raise SourceDeskError('E_VALIDATION_FIELD', f'Ожидалась ссылка на заголовок: {name}.')
        try:
            value = resolver(ref)
        except Exception:
            value = None
        if not isinstance(value, str) or not value.strip():
            raise SourceDeskError('E_SECRET_NOT_PROVIDED', f'Ссылка на заголовок не разрешилась: {name}.')
        headers[str(name)] = value
    return headers


def _walk_strings(value, path=''):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, bytes):
        yield path, value.decode('utf-8', 'replace')
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from _walk_strings(key, f'{path}/<key>')
            yield from _walk_strings(item, f'{path}/{key}')
    elif isinstance(value, (list, tuple, set, frozenset)):
        for index, item in enumerate(value):
            yield from _walk_strings(item, f'{path}/{index}')


def find_secret_leaks(value, needles):
    """Return the paths where any needle appears inside a structure.

    Used by the tests as the mechanical form of "a canary secret must not
    reach the database, a log, argv, a file or JSON", and available to the API
    layer as a last-line audit before a payload is published.
    """
    if isinstance(needles, str):
        needles = (needles,)
    wanted = [needle for needle in (needles or ()) if isinstance(needle, str) and needle]
    if not wanted:
        return []
    leaks = []
    for path, text in _walk_strings(value):
        for needle in wanted:
            if needle in text:
                leaks.append((path, needle))
                break
    return leaks


# --------------------------------------------------------------------------
# User sources and subscriptions
# --------------------------------------------------------------------------

SUBSCRIPTION_FORMATS = ('clash', 'singbox')
ADAPTER_KINDS = ('line', 'json-records', 'fields', 'page-json', 'html-table')
USER_SOURCE_FORMATS = ('text', 'line', 'json-records', 'fields', 'page-json', 'html-table') + SUBSCRIPTION_FORMATS
URL_SCHEMES = ('http', 'https')
CONTROL_CHAR_RE = re.compile(r"[\x00-\x20\x7f\\]")


@dataclass(frozen=True)
class UserSource:
    """A user-supplied feed.  ``url_ref`` and ``header_refs`` are references,
    never values; ``public_url`` is the only URL shape allowed out of here."""

    id: str
    name: str
    url_ref: str
    public_url: str
    format: str
    header_refs: tuple = ()
    access_ref: str | None = None
    access_id: str | None = None
    access_revision: int = 1

    def public_view(self):
        """The only representation that may be serialized or shown to a user."""
        return {
            'id': self.id,
            'name': self.name,
            'public_url': self.public_url,
            'url_ref': self.url_ref,
            'header_refs': {name: ref for name, ref in self.header_refs},
            'header_values': redact_headers({name: '' for name, _ in self.header_refs}),
            'format': self.format,
            'access_id': self.access_id,
            'access_revision': self.access_revision,
            'has_credentials': bool(self.access_ref),
        }


def user_source_id(binding_id, url, source_format):
    """Stable id for a user feed: the same URL in the same binding is the same
    source, and editing the URL creates a new one instead of re-pointing the
    old id at different data."""
    return make_ref('ref', 'source', str(binding_id), redact_url(url), str(source_format))


def _validate_source_url(value):
    if not isinstance(value, str) or not value.strip():
        raise SourceDeskError('E_VALIDATION_FIELD', 'Нужен HTTP/HTTPS URL источника.')
    raw = value.strip()
    if CONTROL_CHAR_RE.search(raw):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Некорректный URL источника.')
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except (TypeError, ValueError):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Некорректный URL или порт источника.') from None
    if parsed.scheme.lower() not in URL_SCHEMES:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Нужен HTTP/HTTPS URL источника.')
    if parsed.username is not None or parsed.password is not None or '@' in raw.split('//', 1)[-1]:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Логин и пароль в URL источника запрещены.')
    if '#' in raw or parsed.fragment:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Fragment в URL источника запрещен.')
    host = (parsed.hostname or '').lower().rstrip('.')
    if not host or '..' in host or host.startswith('.'):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Некорректный hostname источника.')
    if port is not None and not 1 <= port <= 65535:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Некорректный порт источника.')
    return raw


def user_source(*, binding_id, url, name=None, source_format='text', headers=None,
                header_put=None, access_ref=None, access_id=None):
    """Build a :class:`UserSource` from a URL the user typed.

    ``headers`` maps a header name to its *value*.  The value is handed to
    ``header_put(name, value)`` -- the secret store -- and only the returned
    reference is kept.  Without a ``header_put`` callable a raw value is
    refused rather than silently retained, because there is no later point at
    which the desk could redact it.
    """
    if not isinstance(binding_id, str) or not binding_id:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Нужен идентификатор привязки источника.')
    if source_format not in USER_SOURCE_FORMATS:
        raise SourceDeskError('E_VALIDATION_FIELD', f'Неподдерживаемый формат источника: {source_format!r}.')
    raw_url = _validate_source_url(url)
    if access_ref is not None and not is_ref(access_ref):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидалась ссылка вида auth-<16 hex> на учётные данные.')
    if access_ref is not None and not access_id:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Учётные данные требуют access_id.')
    refs = []
    for header_name in sorted(headers or {}):
        if not isinstance(header_name, str) or not header_name.strip():
            raise SourceDeskError('E_VALIDATION_FIELD', 'Пустое имя заголовка запрещено.')
        if CONTROL_CHAR_RE.search(header_name):
            raise SourceDeskError('E_VALIDATION_FIELD', 'Некорректное имя заголовка.')
        if not callable(header_put):
            raise SourceDeskError('E_SECRET_VAULT_LOCKED',
                                  'Заголовок со значением требует хранилища секретов (header_put).')
        ref = header_put(header_name, headers[header_name])
        if not is_ref(ref) or not ref.startswith('href-'):
            raise SourceDeskError('E_VALIDATION_FIELD',
                                  f'Хранилище секретов вернуло некорректную ссылку для {header_name}.')
        refs.append((header_name, ref))
    return UserSource(
        id=user_source_id(binding_id, raw_url, source_format),
        name=name if isinstance(name, str) and name.strip() else redact_url(raw_url),
        url_ref=make_ref('url', binding_id, raw_url),
        public_url=redact_url(raw_url),
        format=source_format,
        header_refs=tuple(refs),
        access_ref=access_ref,
        access_id=access_id,
        access_revision=1,
    )
