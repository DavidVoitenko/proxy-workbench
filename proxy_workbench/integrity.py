"""Offline integrity rule, bundle and report for the user's own HTTPS service.

Three commands, no network activity:

* ``rule`` reads a local reference file (bounded) and prints a ``--config``
  JSON for ``proxytool check``/``test``: one HTTPS target with the standard
  ``sha256`` rule and an exact known length (``min_body_bytes`` =
  ``max_body_bytes``).  Optional BOM/newline normalization describes what the
  service actually serves when the file on disk differs only in encoding form.
* ``bundle`` reads up to 8 local reference files (for example text + JS)
  paired with explicit HTTPS URLs via repeatable ``--pair URL FILE`` and
  writes one ``--config`` JSON with unambiguous ``sha256`` and exact length for
  each target, with no automatic downloading, no execution and no partial write.
* ``report`` compares the reference with a saved local response sample and/or
  saved check results (``reference_checks`` / ``samples[].reference`` with
  ``matched``/``mismatch``/``unverified``) and explains the difference: length,
  kind of change, BOM, newline style, missing or incomplete facts.  The
  checker's confirmed length evidence (``reference_length_checks`` /
  ``samples[].reference_length``: ``longer``/``shorter``) is reported on its
  own; those attempts stay ``unverified`` and are never counted as mismatches.

Response bodies, file names and proxy addresses never appear in the output:
only sizes, offsets, digests and counters.  JSON input is parsed with
:mod:`json`; nothing is evaluated or executed.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import ipaddress
import json
import os
import re
import stat
import tempfile
from itertools import islice
import sys
import zlib
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

from .paths import snapshot_time_ns
from .i18n import tr


DEFAULT_MAX_BYTES = 1_048_576
# The checker's per-target body rule is capped at 8 MiB (probes.validate_target).
MAX_REFERENCE_BYTES = 8 * 1024 * 1024
MAX_BUNDLE_FILES = 8
DEFAULT_BUNDLE_TOTAL_BYTES = 8 * 1024 * 1024
MAX_BUNDLE_TOTAL_BYTES = 64 * 1024 * 1024
MAX_RESULTS_BYTES = 64 * 1024 * 1024
# A compressed representation can be slightly larger than the original body.
MAX_ENCODED_BYTES = MAX_REFERENCE_BYTES + 64 * 1024
SAMPLE_ENCODINGS = {'gzip': 16 + zlib.MAX_WBITS, 'deflate': zlib.MAX_WBITS}
REFERENCE_STATES = ('matched', 'mismatch', 'unverified')
LENGTH_DIRECTIONS = ('longer', 'shorter')

EXIT_CONSISTENT, EXIT_DIFFERENCE, EXIT_ERROR, EXIT_INSUFFICIENT = 0, 1, 2, 3

_BOMS = (  # longest first: UTF-32 LE starts with the UTF-16 LE mark
    ('utf-32-le', b'\xff\xfe\x00\x00'), ('utf-32-be', b'\x00\x00\xfe\xff'),
    ('utf-8', b'\xef\xbb\xbf'), ('utf-16-le', b'\xff\xfe'), ('utf-16-be', b'\xfe\xff'),
)
_SECRET_QUERY = re.compile(
    r'(?:^|[_.-])(?:token|secret|password|passwd|pass|apikey|api_key|key|auth|signature|sig|session|sid|'
    r'access_token|credential|credentials|bearer|authorization|cookie|jwt)$', re.IGNORECASE)
_SCHEME_PREFIX = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]+:')
_UNRESERVED = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~')


class IntegrityError(ValueError):
    """A refused input. The message never contains file contents."""


# --------------------------------------------------------------------------- reading

def read_limited(path, max_bytes):
    """Return ``(data, complete)`` reading at most ``max_bytes`` of a regular file."""
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_RESULTS_BYTES:
        raise IntegrityError(tr('лимит чтения вне допустимого диапазона', 'read limit is out of range'))
    try:
        with open(path, 'rb') as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise IntegrityError(tr('ожидается обычный файл', 'a regular file is required'))
            data = handle.read(max_bytes + 1)
    except OSError as exc:
        raise IntegrityError(tr(f'файл недоступен ({exc.strerror or type(exc).__name__})',
                                f'file is not readable ({exc.strerror or type(exc).__name__})')) from None
    return data[:max_bytes], len(data) <= max_bytes


def _read_stable(path, limit):
    """For encoded comparisons require a complete local file, unchanged during the read."""
    try:
        if '\0' in str(path) or '://' in str(path) or str(path).replace('\\', '/').startswith('//'):
            raise OSError
        before = os.lstat(path)
        if not stat.S_ISREG(before.st_mode):
            raise OSError
        if before.st_size > limit:
            raise IntegrityError(tr('файл больше лимита чтения', 'file exceeds the read limit'))
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as handle:
            if not os.path.samestat(before, os.fstat(handle.fileno())):
                raise OSError
            data = handle.read(before.st_size + 1)
            for after in (os.fstat(handle.fileno()), os.lstat(path)):
                if (not os.path.samestat(before, after) or len(data) != before.st_size
                        or after.st_size != before.st_size or before.st_mtime_ns != after.st_mtime_ns
                        or snapshot_time_ns(before) != snapshot_time_ns(after)):
                    raise OSError
        return data
    except OSError:
        raise IntegrityError(tr('нужен доступный обычный файл, неизменный во время чтения',
                                'a readable regular file unchanged during the read is required')) from None


def read_reference(path, max_bytes=DEFAULT_MAX_BYTES, *, stable=False):
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_REFERENCE_BYTES:
        raise IntegrityError(tr(f'--max-bytes: от 1 до {MAX_REFERENCE_BYTES}', f'--max-bytes: 1..{MAX_REFERENCE_BYTES}'))
    data, complete = (_read_stable(path, max_bytes), True) if stable else read_limited(path, max_bytes)
    if not complete:
        raise IntegrityError(tr(f'эталон больше лимита {max_bytes} байт: правило по части файла не строится',
                                f'reference exceeds the {max_bytes} byte limit; no rule is built from a partial file'))
    if not data:
        raise IntegrityError(tr('эталон пуст: проверять нечего', 'reference is empty; nothing to verify'))
    return data


def _is_local_path(path):
    try:
        text = os.fspath(path)
    except (TypeError, ValueError):
        return False
    if isinstance(text, bytes):
        text = os.fsdecode(text)
    if not text or '\0' in text or '\r' in text or '\n' in text:
        return False
    if '://' in text or text.replace('\\', '/').startswith('//'):
        return False
    if _SCHEME_PREFIX.match(text):
        return False
    return True


def _read_bundle_reference(path, *, max_bytes, remaining_total, index):
    """Read one local regular non-symlink reference file safely without leaking paths."""
    if not _is_local_path(path):
        raise IntegrityError(tr(f'пара #{index}: нужен локальный путь к файлу (без URL и UNC)',
                                f'pair #{index}: a local file path (no URL or UNC path) is required'))
    try:
        before = os.lstat(path)
    except (OSError, ValueError):
        raise IntegrityError(tr(f'пара #{index}: файл эталона недоступен',
                                f'pair #{index}: reference file is unavailable')) from None
    if stat.S_ISLNK(before.st_mode):
        raise IntegrityError(tr(f'пара #{index}: символические ссылки запрещены',
                                f'pair #{index}: symbolic links are refused'))
    if not stat.S_ISREG(before.st_mode):
        raise IntegrityError(tr(f'пара #{index}: ожидается обычный файл',
                                f'pair #{index}: a regular file is required'))
    if before.st_size == 0:
        raise IntegrityError(tr(f'пара #{index}: эталон пуст: проверять нечего',
                                f'pair #{index}: reference is empty; nothing to verify'))
    if before.st_size > max_bytes:
        raise IntegrityError(tr(f'пара #{index}: файл больше лимита {max_bytes} байт',
                                f'pair #{index}: file exceeds the {max_bytes} byte limit'))
    if before.st_size > remaining_total:
        raise IntegrityError(tr(f'пара #{index}: превышен суммарный лимит объёма (--max-total-bytes)',
                                f'pair #{index}: total size limit (--max-total-bytes) exceeded'))
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        fd = os.open(path, flags)
    except (OSError, ValueError):
        raise IntegrityError(tr(f'пара #{index}: файл эталона не читается',
                                f'pair #{index}: reference file is not readable')) from None
    try:
        with os.fdopen(fd, 'rb') as handle:
            opened = os.fstat(handle.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
                raise IntegrityError(tr(f'пара #{index}: файл изменился или не является обычным файлом',
                                        f'pair #{index}: file changed or is not a regular file'))
            data = handle.read(before.st_size + 1)
            for after in (os.fstat(handle.fileno()), os.lstat(path)):
                if (not os.path.samestat(before, after) or len(data) != before.st_size
                        or after.st_size != before.st_size or before.st_mtime_ns != after.st_mtime_ns
                        or snapshot_time_ns(before) != snapshot_time_ns(after)):
                    raise IntegrityError(tr(f'пара #{index}: файл изменился во время чтения',
                                            f'pair #{index}: file changed during reading'))
    except IntegrityError:
        raise
    except (OSError, ValueError):
        raise IntegrityError(tr(f'пара #{index}: ошибка чтения файла эталона',
                                f'pair #{index}: failed to read reference file')) from None
    if not data:
        raise IntegrityError(tr(f'пара #{index}: эталон пуст: проверять нечего',
                                f'pair #{index}: reference is empty; nothing to verify'))
    return data


def decode_sample(data, encoding, max_bytes=DEFAULT_MAX_BYTES):
    """Decode one complete, checksummed HTTP content coding under a hard output cap."""
    if type(encoding) is not str or encoding not in SAMPLE_ENCODINGS:
        raise IntegrityError(tr('поддерживаются только gzip и deflate', 'only gzip and deflate are supported'))
    if (type(data) is not bytes or len(data) > MAX_ENCODED_BYTES
            or type(max_bytes) is not int or not 1 <= max_bytes <= MAX_REFERENCE_BYTES):
        raise IntegrityError(tr('некорректный образец или лимит', 'invalid sample or size limit'))
    decoder = zlib.decompressobj(SAMPLE_ENCODINGS[encoding])
    try:
        # max_length bounds allocation. Never flush an unfinished stream:
        # flush(length) sets an initial buffer size, not an upper bound.
        body = decoder.decompress(data, max_bytes + 1)
    except zlib.error:
        raise IntegrityError(tr('сжатый образец повреждён или кодировка не совпадает',
                                'corrupt compressed sample or wrong encoding')) from None
    if len(body) > max_bytes:
        raise IntegrityError(tr('распакованный образец больше --max-bytes',
                                'decoded sample exceeds --max-bytes'))
    if not decoder.eof or decoder.unconsumed_tail or decoder.unused_data:
        raise IntegrityError(tr('нужен один полный сжатый поток без дополнительных данных',
                                'expected one complete compressed stream with no trailing data'))
    return body


# --------------------------------------------------------------------------- facts

def bom_of(data):
    for name, mark in _BOMS:
        if data.startswith(mark):
            return name
    return None


def strip_bom(data):
    name = bom_of(data)
    return data[len(dict(_BOMS)[name]):] if name else data


def newline_style(data):
    """``none``, ``lf``, ``crlf``, ``cr`` or ``mixed`` with counts."""
    crlf = data.count(b'\r\n')
    lf = data.count(b'\n') - crlf
    cr = data.count(b'\r') - crlf
    present = [name for name, count in (('lf', lf), ('crlf', crlf), ('cr', cr)) if count]
    style = 'none' if not present else present[0] if len(present) == 1 else 'mixed'
    return style, dict(lf=lf, crlf=crlf, cr=cr)


def normalize(data, *, bom='keep', newlines='keep'):
    if bom not in ('keep', 'strip') or newlines not in ('keep', 'lf', 'crlf'):
        raise IntegrityError('normalize: bom=keep|strip, newlines=keep|lf|crlf')
    if bom == 'strip':
        data = strip_bom(data)
    if newlines != 'keep':
        if bom_of(data) in ('utf-16-le', 'utf-16-be', 'utf-32-le', 'utf-32-be'):
            raise IntegrityError(tr('перевод строк в UTF-16/32 побайтно не нормализуется',
                                    'newlines in UTF-16/32 cannot be normalized byte-wise'))
        data = data.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
        if newlines == 'crlf':
            data = data.replace(b'\n', b'\r\n')
    return data


def describe(data):
    style, counts = newline_style(data)
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), bom=bom_of(data),
                newlines=style, newline_counts=counts)


def _variants(data):
    """Digests of the reference under each standard normalization."""
    seen = {}
    for bom in ('keep', 'strip'):
        for newlines in ('keep', 'lf', 'crlf'):
            try:
                value = normalize(data, bom=bom, newlines=newlines)
            except IntegrityError:
                continue
            seen.setdefault(hashlib.sha256(value).hexdigest(), dict(bom=bom, newlines=newlines, bytes=len(value)))
    return seen


def compare(reference, sample, *, sample_complete=True):
    """Explain how ``sample`` differs from ``reference`` by sizes and offsets only."""
    result = dict(reference_bytes=len(reference), sample_bytes=len(sample), sample_complete=sample_complete)
    if not sample_complete:
        shared = min(len(reference), len(sample))
        offset = next((i for i in range(shared) if reference[i] != sample[i]), None)
        if offset is not None:
            result.update(kind='changed', first_difference=offset)
        elif len(sample) >= len(reference):
            # The unread tail exists, so the sample is longer than the reference.
            result.update(kind='extended', first_difference=len(reference))
        else:
            result['kind'] = 'incomplete'
        return result
    if sample == reference:
        result['kind'] = 'identical'
        return result
    if not sample:
        result['kind'] = 'empty_sample'
        return result
    bom_equal = strip_bom(sample) == strip_bom(reference)
    try:
        lines_equal = normalize(sample, newlines='lf') == normalize(reference, newlines='lf')
        both_equal = normalize(sample, bom='strip', newlines='lf') == normalize(reference, bom='strip', newlines='lf')
    except IntegrityError:
        lines_equal = both_equal = False
    if bom_equal:
        result.update(kind='bom_only', reference_bom=bom_of(reference), sample_bom=bom_of(sample))
    elif lines_equal or both_equal:
        result.update(kind='newlines_only' if lines_equal else 'bom_and_newlines',
                      reference_newlines=newline_style(reference)[0], sample_newlines=newline_style(sample)[0],
                      reference_bom=bom_of(reference), sample_bom=bom_of(sample))
    elif reference.startswith(sample):
        result.update(kind='truncated', missing_bytes=len(reference) - len(sample))
    elif sample.startswith(reference):
        result.update(kind='extended', extra_bytes=len(sample) - len(reference))
    elif sample.endswith(reference):
        result.update(kind='prefixed', extra_bytes=len(sample) - len(reference))
    else:
        prefix = 0
        shared = min(len(reference), len(sample))
        while prefix < shared and reference[prefix] == sample[prefix]:
            prefix += 1
        suffix = 0
        while (suffix < shared - prefix and reference[-1 - suffix] == sample[-1 - suffix]):
            suffix += 1
        result.update(kind='same_length_changed' if len(sample) == len(reference) else 'changed',
                      first_difference=prefix, common_prefix=prefix, common_suffix=suffix,
                      changed_reference_bytes=len(reference) - prefix - suffix,
                      changed_sample_bytes=len(sample) - prefix - suffix)
    return result


# --------------------------------------------------------------------------- rule

def validate_url(url, *, label='--url'):
    if (not isinstance(url, str) or not url or len(url) > 2048 or '\\' in url
            or any(ord(ch) < 0x20 or ord(ch) == 0x7f or ch.isspace() for ch in url)):
        raise IntegrityError(tr(f'{label}: нужен явный HTTPS URL своего сервиса',
                                f'{label}: an explicit HTTPS URL of your own service is required'))
    if '#' in url:
        raise IntegrityError(tr(f'{label}: фрагмент #… не отправляется серверу, уберите его',
                                f'{label}: a #fragment is never sent to the server; remove it'))
    try:
        parts = urlsplit(url)
    except ValueError:
        raise IntegrityError(tr(f'{label}: некорректный URL', f'{label}: invalid URL')) from None
    if '@' in parts.netloc or parts.username is not None or parts.password is not None:
        raise IntegrityError(tr(f'{label}: учётные данные в URL запрещены',
                                f'{label}: credentials in the URL are refused'))
    authority = parts.netloc.rsplit('@', 1)[-1]
    if authority.startswith('['):
        closing = authority.find(']')
        suffix = authority[closing + 1:] if closing >= 0 else ''
        if closing < 0 or suffix == ':' or (suffix and not suffix.startswith(':')):
            raise IntegrityError(tr(f'{label}: некорректный порт', f'{label}: invalid port'))
    elif authority.count(':') == 1 and authority.endswith(':'):
        raise IntegrityError(tr(f'{label}: некорректный порт', f'{label}: invalid port'))
    try:
        port = parts.port
    except ValueError:
        raise IntegrityError(tr(f'{label}: некорректный порт', f'{label}: invalid port')) from None
    if port is not None and not 1 <= port <= 65535:
        raise IntegrityError(tr(f'{label}: некорректный порт', f'{label}: invalid port'))
    hostname = parts.hostname
    if parts.scheme != 'https' or not hostname:
        raise IntegrityError(tr(f'{label}: поддерживается только https://',
                                f'{label}: only https:// is supported'))
    if hostname.startswith('.') or '..' in hostname or '%' in hostname:
        raise IntegrityError(tr(f'{label}: некорректный hostname', f'{label}: invalid hostname'))
    host = hostname[:-1].lower() if hostname.endswith('.') else hostname.lower()
    if not host:
        raise IntegrityError(tr(f'{label}: некорректный hostname', f'{label}: invalid hostname'))
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if any(ch in host for ch in '[]:'):
            raise IntegrityError(tr(f'{label}: некорректный hostname', f'{label}: invalid hostname')) from None
        try:
            host = host.encode('idna').decode('ascii').lower()
        except (UnicodeError, ValueError):
            raise IntegrityError(tr(f'{label}: некорректный hostname', f'{label}: invalid hostname')) from None
    if not host or len(host) > 253:
        raise IntegrityError(tr(f'{label}: некорректный hostname', f'{label}: invalid hostname'))
    if any(_SECRET_QUERY.search(name) for name, _ in parse_qsl(parts.query, keep_blank_values=True)):
        raise IntegrityError(tr(f'{label}: параметр запроса похож на секрет; конфиг не должен его хранить',
                                f'{label}: a query parameter looks like a secret; the config must not store it'))
    return url


def _normalize_percent_encoding(value):
    out = []
    i = 0
    length = len(value)
    while i < length:
        ch = value[i]
        if ch == '%':
            if i + 2 >= length:
                raise IntegrityError(tr('URL: некорректная %-кодировка', 'URL: invalid percent-encoding'))
            hex_pair = value[i + 1:i + 3]
            if not re.fullmatch(r'[0-9A-Fa-f]{2}', hex_pair):
                raise IntegrityError(tr('URL: некорректная %-кодировка', 'URL: invalid percent-encoding')) from None
            decoded = chr(int(hex_pair, 16))
            out.append(decoded if decoded in _UNRESERVED else f'%{hex_pair.upper()}')
            i += 3
        else:
            out.append(ch)
            i += 1
    return ''.join(out)


def _remove_dot_segments(path):
    output = []
    while path:
        if path.startswith('../'):
            path = path[3:]
        elif path.startswith('./'):
            path = path[2:]
        elif path.startswith('/./'):
            path = '/' + path[3:]
        elif path == '/.':
            path = '/'
        elif path.startswith('/../'):
            path = '/' + path[4:]
            if output:
                output.pop()
        elif path == '/..':
            path = '/'
            if output:
                output.pop()
        elif path in ('.', '..'):
            path = ''
        else:
            start = 1 if path.startswith('/') else 0
            slash = path.find('/', start)
            if slash < 0:
                output.append(path)
                path = ''
            else:
                output.append(path[:slash])
                path = path[slash:]
    return ''.join(output)


def canonical_url_key(url):
    """Canonical tuple for duplicate and equivalent HTTPS URL detection."""
    url = validate_url(url, label='URL')
    parts = urlsplit(url)
    hostname = parts.hostname[:-1].lower() if parts.hostname.endswith('.') else parts.hostname.lower()
    try:
        host = ipaddress.ip_address(hostname).compressed
    except ValueError:
        host = hostname.encode('idna').decode('ascii').lower()
    port = parts.port if parts.port is not None else 443
    path = _remove_dot_segments(_normalize_percent_encoding(parts.path or '/')) or '/'
    query = _normalize_percent_encoding(parts.query)
    return ('https', host, port, path, query)


def build_bundle(pairs, *, bom='keep', newlines='keep', statuses=(200,),
                 max_bytes=DEFAULT_MAX_BYTES, max_total_bytes=DEFAULT_BUNDLE_TOTAL_BYTES):
    """Build one validated multi-target ``--config`` from local ``(url, path)`` pairs."""
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_REFERENCE_BYTES:
        raise IntegrityError(tr(f'--max-bytes: от 1 до {MAX_REFERENCE_BYTES}', f'--max-bytes: 1..{MAX_REFERENCE_BYTES}'))
    if type(max_total_bytes) is not int or not 1 <= max_total_bytes <= MAX_BUNDLE_TOTAL_BYTES:
        raise IntegrityError(tr(f'--max-total-bytes: от 1 до {MAX_BUNDLE_TOTAL_BYTES}',
                                f'--max-total-bytes: 1..{MAX_BUNDLE_TOTAL_BYTES}'))
    if bom not in ('keep', 'strip') or newlines not in ('keep', 'lf', 'crlf'):
        raise IntegrityError('normalize: bom=keep|strip, newlines=keep|lf|crlf')
    if isinstance(statuses, (str, bytes)) or not hasattr(statuses, '__iter__'):
        raise IntegrityError(tr('--status: нужен непустой список HTTP-кодов',
                                '--status: a non-empty list of HTTP status codes is required'))
    clean_statuses = []
    for status in statuses:
        if type(status) is not int or not 100 <= status <= 599:
            raise IntegrityError(tr('--status: ожидаются целые коды 100..599',
                                    '--status: integer HTTP codes 100..599 are expected'))
        if status not in clean_statuses:
            clean_statuses.append(status)
    if not clean_statuses:
        raise IntegrityError(tr('--status: нужен хотя бы один HTTP-код',
                                '--status: at least one HTTP status code is required'))
    if isinstance(pairs, (str, bytes)) or not hasattr(pairs, '__iter__'):
        raise IntegrityError(tr('--pair: ожидается от 1 до 8 пар URL FILE',
                                '--pair: expected 1 to 8 URL FILE pairs'))
    pair_list = list(islice(pairs, MAX_BUNDLE_FILES + 1))
    if not 1 <= len(pair_list) <= MAX_BUNDLE_FILES:
        raise IntegrityError(tr(f'--pair: поддерживается от 1 до {MAX_BUNDLE_FILES} файлов за запуск',
                                f'--pair: 1 to {MAX_BUNDLE_FILES} files per run are supported'))

    validated_pairs = []
    seen_urls = {}
    for index, pair in enumerate(pair_list, 1):
        if isinstance(pair, (str, bytes)) or not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise IntegrityError(tr(f'пара #{index}: ожидается (URL, FILE)',
                                    f'pair #{index}: expected (URL, FILE)'))
        raw_url, path = pair
        url = validate_url(raw_url, label=f'#{index}')
        key = canonical_url_key(url)
        if key in seen_urls:
            raise IntegrityError(tr(f'пары #{seen_urls[key]} и #{index}: дублирующийся или эквивалентный HTTPS URL',
                                    f'pairs #{seen_urls[key]} and #{index}: duplicate or equivalent HTTPS URL'))
        seen_urls[key] = index
        validated_pairs.append((url, path))

    total_source_bytes = 0
    total_rule_bytes = 0
    targets = []
    target_facts = []
    for index, (url, path) in enumerate(validated_pairs, 1):
        reference = _read_bundle_reference(
            path, max_bytes=max_bytes, remaining_total=max_total_bytes - total_source_bytes, index=index)
        total_source_bytes += len(reference)
        try:
            body = normalize(reference, bom=bom, newlines=newlines)
        except IntegrityError:
            raise IntegrityError(tr(f'пара #{index}: перевод строк в UTF-16/32 побайтно не нормализуется',
                                    f'pair #{index}: newlines in UTF-16/32 cannot be normalized byte-wise')) from None
        if not body:
            raise IntegrityError(tr(f'пара #{index}: после нормализации эталон пуст',
                                    f'pair #{index}: reference is empty after normalization'))
        if len(body) > max_bytes:
            raise IntegrityError(tr(f'пара #{index}: нормализованный эталон ({len(body)} байт) больше лимита {max_bytes}',
                                    f'pair #{index}: normalized reference ({len(body)} bytes) exceeds the {max_bytes} limit'))
        if total_rule_bytes + len(body) > max_total_bytes:
            raise IntegrityError(tr(f'пара #{index}: суммарный объём правил превышает лимит {max_total_bytes}',
                                    f'pair #{index}: total rule size exceeds the {max_total_bytes} limit'))
        total_rule_bytes += len(body)
        digest = hashlib.sha256(body).hexdigest()
        targets.append(dict(
            name=f'integrity {index} {digest[:12]}',
            url=url,
            method='GET',
            statuses=list(clean_statuses),
            sha256=digest,
            min_body_bytes=len(body),
            max_body_bytes=len(body),
        ))
        target_facts.append(dict(
            index=index,
            url=url,
            source=describe(reference),
            rule=describe(body),
            exact_length=True,
            checker_max_bytes=len(body),
        ))

    config = dict(targets=targets)
    check_config(config, max_bytes=max_bytes)
    facts = dict(
        count=len(targets),
        total_source_bytes=total_source_bytes,
        total_rule_bytes=total_rule_bytes,
        normalization=dict(bom=bom, newlines=newlines),
        exact_length=True,
        checker_max_bytes=max(item['checker_max_bytes'] for item in target_facts),
        targets=target_facts,
    )
    return config, facts


def build_rule(reference, url, *, bom='keep', newlines='keep', exact_length=True, statuses=(200,),
               max_bytes=DEFAULT_MAX_BYTES):
    """Return ``(config, facts)``; ``config`` passes the app's own target validation."""
    url = validate_url(url)
    body = normalize(reference, bom=bom, newlines=newlines)
    if not body:
        raise IntegrityError(tr('после нормализации эталон пуст', 'reference is empty after normalization'))
    if len(body) > max_bytes:
        raise IntegrityError(tr(f'нормализованный эталон ({len(body)} байт) больше лимита {max_bytes}',
                                f'normalized reference ({len(body)} bytes) exceeds the {max_bytes} limit'))
    digest = hashlib.sha256(body).hexdigest()
    target = dict(name=f'integrity {digest[:12]}', url=url, method='GET', statuses=list(statuses), sha256=digest)
    if exact_length:
        target.update(min_body_bytes=len(body), max_body_bytes=len(body))
    config = dict(targets=[target])
    check_config(config, max_bytes=max_bytes)
    facts = dict(source=describe(reference), rule=describe(body), normalization=dict(bom=bom, newlines=newlines),
                 exact_length=exact_length, checker_max_bytes=len(body))
    return config, facts


def check_config(config, *, max_bytes=DEFAULT_MAX_BYTES):
    """Run the same validation as ``proxytool.target_config`` without side effects."""
    from . import proxytool
    if not isinstance(config, dict) or not isinstance(config.get('targets'), list) or not config['targets']:
        raise IntegrityError(tr('config: нужен непустой список targets', 'config: a non-empty targets list is required'))
    args = SimpleNamespace(max_bytes=max_bytes, attempts=1, timeout=10.0)
    try:
        proxytool.validate_targets(copy.deepcopy(config['targets']), args,
                                   request_profile=config.get('request_profile'))
    except Exception as exc:  # ValueError or probes.ProbeError: both are refusals
        raise IntegrityError(tr(f'конфиг не прошёл проверку приложения: {exc}',
                                f'config failed the application validation: {exc}')) from None
    return config


# --------------------------------------------------------------------------- saved results

def _rows(document):
    if isinstance(document, list):
        return document
    if isinstance(document, dict):
        for key in ('items', 'results', 'rows'):
            if isinstance(document.get(key), list):
                return document[key]
        if any(key in document for key in ('reference_checks', 'samples', 'targets', 'reference')):
            return [document]
    raise IntegrityError(tr('результаты: ожидается список строк или объект с items/results',
                            'results: expected a list of rows or an object with items/results'))


def load_results(path, max_bytes=MAX_RESULTS_BYTES):
    data, complete = read_limited(path, max_bytes)
    if not complete:
        raise IntegrityError(tr(f'файл результатов больше {max_bytes} байт', f'results file exceeds {max_bytes} bytes'))
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise IntegrityError(tr('результаты: ожидается UTF-8 JSON', 'results: UTF-8 JSON expected')) from None
    try:
        return _rows(json.loads(text))
    except json.JSONDecodeError:
        pass
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                raise IntegrityError(tr(f'результаты: строка {number} не JSON', f'results: line {number} is not JSON')) from None
    return rows


def _counts(holder):
    """Counters from ``reference_checks`` or, for raw rows, from samples."""
    if not isinstance(holder, dict):
        return None
    saved = holder.get('reference_checks')
    if isinstance(saved, dict):
        counts = {state: saved.get(state, 0) for state in REFERENCE_STATES}
        if all(type(value) is int and value >= 0 for value in counts.values()):
            return counts
        return None
    samples = holder.get('samples')
    if isinstance(samples, list):
        states = [sample.get('reference') for sample in samples if isinstance(sample, dict)]
        if any(state in REFERENCE_STATES for state in states):
            return {state: states.count(state) for state in REFERENCE_STATES}
    if holder.get('reference') in REFERENCE_STATES:
        return {state: int(holder['reference'] == state) for state in REFERENCE_STATES}
    return None


def _length_counts(holder, counts):
    """Confirmed ``longer``/``shorter`` counts from the same source as ``counts``.

    Saved counters are read next to saved ``reference_checks``; otherwise the
    per-attempt ``reference_length`` of the samples that gave the states.  The
    two sources are never added together.  Returns ``None`` when the evidence
    contradicts the digest states (a length change can only accompany an
    ``unverified`` digest), so that inconsistent rows are ignored, not guessed.
    """
    lengths = dict.fromkeys(LENGTH_DIRECTIONS, 0)
    if isinstance(holder.get('reference_checks'), dict):
        saved = holder.get('reference_length_checks')
        if saved is None:
            return lengths
        if not isinstance(saved, dict) or set(saved) - set(LENGTH_DIRECTIONS):
            return None
        for direction in LENGTH_DIRECTIONS:
            value = saved.get(direction, 0)
            if type(value) is not int or value < 0:
                return None
            lengths[direction] = value
    else:
        samples = holder.get('samples')
        attempts = ([sample for sample in samples if isinstance(sample, dict)] if isinstance(samples, list)
                    and any(isinstance(s, dict) and s.get('reference') in REFERENCE_STATES for s in samples)
                    else [holder])
        for sample in attempts:
            direction = sample.get('reference_length')
            if direction is None:
                continue
            if direction not in LENGTH_DIRECTIONS or sample.get('reference') != 'unverified':
                return None
            lengths[direction] += 1
    if sum(lengths.values()) > counts['unverified']:
        return None
    return lengths


def summarize_results(rows, target_index=None):
    """Aggregate reference counters per row; addresses are never copied."""
    totals = dict.fromkeys(REFERENCE_STATES, 0)
    length_totals = dict.fromkeys(LENGTH_DIRECTIONS, 0)
    rows_by_length = dict(longer_only=0, shorter_only=0, both=0)
    length_inconsistent = 0
    outcomes = {}
    rows_by_state = dict(matched_only=0, mismatch_only=0, mixed=0, unverified_only=0, without_facts=0)
    malformed = 0
    for row in rows:
        if not isinstance(row, dict):
            malformed += 1
            continue
        holder = row
        if target_index is not None:
            targets = row.get('targets') or row.get('probe_targets') or []
            if not isinstance(targets, list):
                malformed += 1
                continue
            indexed = [t for t in targets if isinstance(t, dict) and 'index' in t]
            matches = [t for t in indexed if type(t['index']) is int and t['index'] == target_index]
            holder = matches[0] if len(matches) == 1 else None
            if (not indexed and targets is row.get('probe_targets')
                    and 0 <= target_index < len(targets)):
                holder = targets[target_index]
        counts = _counts(holder)
        if isinstance(holder, dict) and isinstance(holder.get('outcomes'), dict):
            for name in ('hash_mismatch', 'response_limit', 'assertion'):
                value = holder['outcomes'].get(name)
                if type(value) is int and value > 0:
                    outcomes[name] = outcomes.get(name, 0) + value
        if counts is None:
            rows_by_state['without_facts'] += 1
            continue
        for state in REFERENCE_STATES:
            totals[state] += counts[state]
        lengths = _length_counts(holder, counts)
        if lengths is None:
            length_inconsistent += 1
        elif lengths['longer'] or lengths['shorter']:
            for direction in LENGTH_DIRECTIONS:
                length_totals[direction] += lengths[direction]
            rows_by_length['both' if lengths['longer'] and lengths['shorter']
                           else 'longer_only' if lengths['longer'] else 'shorter_only'] += 1
        if counts['matched'] and counts['mismatch']:
            rows_by_state['mixed'] += 1
        elif counts['matched']:
            rows_by_state['matched_only'] += 1
        elif counts['mismatch']:
            rows_by_state['mismatch_only'] += 1
        elif counts['unverified']:
            rows_by_state['unverified_only'] += 1
        else:
            rows_by_state['without_facts'] += 1
    return dict(rows=len(rows), malformed_rows=malformed, reference_checks=totals, rows_by_state=rows_by_state,
                reference_length_checks=length_totals, rows_by_length=rows_by_length,
                unverified_without_length=totals['unverified'] - sum(length_totals.values()),
                length_inconsistent_rows=length_inconsistent, outcomes=outcomes, target_index=target_index)


# --------------------------------------------------------------------------- report

def _finding(code, severity, ru, en, **facts):
    return dict(code=code, severity=severity, message=tr(ru, en), **facts)


def build_report(reference, *, sample=None, sample_complete=True, results=None, config=None,
                 expected_bytes=None, target_index=None, sample_encoding=None, max_bytes=DEFAULT_MAX_BYTES):
    if target_index is not None and (type(target_index) is not int or target_index < 0):
        raise IntegrityError('--target-index >= 0')
    findings = []
    if sample_encoding is not None:
        if sample is None or sample_complete is not True:
            raise IntegrityError(tr('--sample-encoding требует полный --sample',
                                    '--sample-encoding requires a complete --sample'))
        encoded = sample
        sample = decode_sample(encoded, sample_encoding, max_bytes)
        findings.append(_finding('sample_decoded', 'info',
                                 f'{sample_encoding}: сохранено {len(encoded)} байт, распаковано {len(sample)}.',
                                 f'{sample_encoding}: {len(encoded)} bytes saved, {len(sample)} decoded.'))
    ref = describe(reference)
    report = dict(reference=ref, findings=findings)

    if expected_bytes is not None:
        if expected_bytes == len(reference):
            findings.append(_finding('length_ok', 'info', f'Длина эталона совпадает с известной: {expected_bytes} байт.',
                                     f'Reference length matches the known length: {expected_bytes} bytes.'))
        else:
            findings.append(_finding('length_differs', 'difference',
                                     f'Эталон {len(reference)} байт, известная длина {expected_bytes} байт: '
                                     f'разница {len(reference) - expected_bytes:+d}. Эталон или известная длина устарели.',
                                     f'Reference is {len(reference)} bytes, known length {expected_bytes}: '
                                     f'difference {len(reference) - expected_bytes:+d}. The reference or the known length is stale.',
                                     expected_bytes=expected_bytes))
    if ref['bom']:
        findings.append(_finding('reference_bom', 'info', f'Эталон начинается с BOM ({ref["bom"]}); байты BOM входят в SHA256.',
                                 f'Reference starts with a BOM ({ref["bom"]}); BOM bytes are part of SHA256.'))
    if ref['newlines'] == 'mixed':
        findings.append(_finding('reference_mixed_newlines', 'info', 'В эталоне смешаны переводы строк (LF/CRLF/CR).',
                                 'Reference mixes newline styles (LF/CRLF/CR).', newline_counts=ref['newline_counts']))

    if config is not None:
        variants = _variants(reference)
        targets = config.get('targets', ())
        if target_index is not None and target_index >= len(targets):
            raise IntegrityError(tr('Нет такой цели в конфигурации.', 'Target index is outside the configuration.'))
        rules = [(index, target) for index, target in enumerate(targets)
                 if (target_index is None or index == target_index)
                 and isinstance(target, dict) and target.get('sha256')]
        if not rules:
            findings.append(_finding('config_without_sha256', 'insufficient',
                                     'Для выбранных целей нет sha256.',
                                     'No selected target has a sha256 rule.'))
        for index, target in rules:
            match = variants.get(str(target['sha256']).lower())
            length = target.get('max_body_bytes') if target.get('max_body_bytes') == target.get('min_body_bytes') else None
            if match is None:
                findings.append(_finding('config_rule_differs', 'difference',
                                         f'Цель {index}: sha256 правила не равен эталону ни в исходном виде, ни после '
                                         'нормализации BOM/переводов строк. Правило построено по другому содержимому.',
                                         f'Target {index}: the rule sha256 matches the reference neither as is nor after '
                                         'BOM/newline normalization. The rule was built from different content.',
                                         target=index))
            elif match['bom'] == 'keep' and match['newlines'] == 'keep':
                findings.append(_finding('config_rule_matches', 'info', f'Цель {index}: sha256 правила совпадает с эталоном.',
                                         f'Target {index}: the rule sha256 matches the reference.', target=index))
            else:
                findings.append(_finding('config_rule_normalized', 'info',
                                         f'Цель {index}: sha256 правила совпадает с эталоном после нормализации '
                                         f'(BOM {match["bom"]}, переводы строк {match["newlines"]}).',
                                         f'Target {index}: the rule sha256 matches the reference after normalization '
                                         f'(BOM {match["bom"]}, newlines {match["newlines"]}).',
                                         target=index, normalization=dict(bom=match['bom'], newlines=match['newlines'])))
            if match is not None and length is not None and length != match['bytes']:
                findings.append(_finding('config_length_differs', 'difference',
                                         f'Цель {index}: точная длина правила {length} байт, а эталон {match["bytes"]} байт.',
                                         f'Target {index}: the rule exact length is {length} bytes, the reference is {match["bytes"]}.',
                                         target=index))

    sample_kind = None
    if sample is not None:
        comparison = compare(reference, sample, sample_complete=sample_complete)
        if sample_encoding is not None:
            comparison.update(encoding=sample_encoding, encoded_bytes=len(encoded))
        report['sample'] = comparison
        sample_kind = comparison['kind']
        findings.append(_sample_finding(comparison))
        if expected_bytes is not None and sample_complete and len(sample) != expected_bytes:
            findings.append(_finding('sample_length_differs', 'difference',
                                     f'Образец ответа {len(sample)} байт при известной длине {expected_bytes}.',
                                     f'Response sample is {len(sample)} bytes, known length {expected_bytes}.',
                                     expected_bytes=expected_bytes))

    if results is not None:
        summary = summarize_results(results, target_index)
        report['results'] = summary
        findings.extend(_results_findings(summary, sample_kind))
    if sample is None and results is None:
        findings.append(_finding('no_observations', 'insufficient',
                                 'Нет ни образца ответа, ни сохранённых проверок: о работе сервиса и прокси вывода нет.',
                                 'Neither a response sample nor saved checks: no conclusion about the service or proxies.'))

    severities = {finding['severity'] for finding in findings}
    report['status'] = ('difference' if 'difference' in severities
                        else 'insufficient' if 'insufficient' in severities else 'consistent')
    return report


_KIND_TEXT = {
    'identical': ('Образец ответа побайтно совпадает с эталоном.', 'The response sample is byte-identical to the reference.'),
    'empty_sample': ('Образец ответа пуст.', 'The response sample is empty.'),
    'bom_only': ('Образец отличается только BOM: содержимое то же, но SHA256 разный.',
                 'The sample differs only by a BOM: same content, different SHA256.'),
    'newlines_only': ('Образец отличается только переводами строк: содержимое то же, но SHA256 разный.',
                      'The sample differs only in newlines: same content, different SHA256.'),
    'bom_and_newlines': ('Образец отличается только BOM и переводами строк.',
                         'The sample differs only by a BOM and newlines.'),
    'truncated': ('Образец — начало эталона: ответ обрезан.', 'The sample is a prefix of the reference: the response is truncated.'),
    'extended': ('Эталон — начало образца: в конце ответа добавлены байты.',
                 'The reference is a prefix of the sample: bytes were appended.'),
    'prefixed': ('Эталон — конец образца: в начале ответа добавлены байты.',
                 'The reference is a suffix of the sample: bytes were prepended.'),
    'same_length_changed': ('Длина та же, содержимое изменено.', 'Same length, changed content.'),
    'changed': ('Содержимое изменено.', 'Content changed.'),
    'incomplete': ('Образец больше лимита чтения; прочитанная часть совпадает с эталоном, полного вывода нет.',
                   'The sample exceeds the read limit; the read part matches the reference, no full conclusion.'),
}


def _sample_finding(comparison):
    kind = comparison['kind']
    ru, en = _KIND_TEXT[kind]
    if 'first_difference' in comparison:
        ru += f' Первое отличие на смещении {comparison["first_difference"]}.'
        en += f' First difference at offset {comparison["first_difference"]}.'
    if comparison['sample_complete']:
        ru += f' Эталон {comparison["reference_bytes"]} байт, образец {comparison["sample_bytes"]} байт.'
        en += f' Reference {comparison["reference_bytes"]} bytes, sample {comparison["sample_bytes"]} bytes.'
    else:
        ru += (f' Эталон {comparison["reference_bytes"]} байт; образец больше лимита, '
               f'прочитано {comparison["sample_bytes"]} байт.')
        en += (f' Reference {comparison["reference_bytes"]} bytes; the sample exceeds the limit, '
               f'{comparison["sample_bytes"]} bytes read.')
    if kind in ('bom_only', 'newlines_only', 'bom_and_newlines'):
        ru += ' Постройте правило с нормализацией (--bom/--newlines) по тому, что реально отдаёт сервис.'
        en += ' Build the rule with normalization (--bom/--newlines) matching what the service actually serves.'
    severity = 'info' if kind == 'identical' else 'insufficient' if kind == 'incomplete' else 'difference'
    return _finding('sample_' + kind, severity, ru, en)


def _results_findings(summary, sample_kind):
    counts, rows = summary['reference_checks'], summary['rows_by_state']
    matched, mismatch, unverified = (counts[state] for state in REFERENCE_STATES)
    lengths = summary['reference_length_checks']
    length_changed = lengths['longer'] + lengths['shorter']
    findings = []
    caveat_ru = ' Сохранённые результаты не содержат хеш правила: убедитесь, что проверка шла с этим же эталоном.'
    caveat_en = ' Saved results do not carry the rule hash: make sure the check used this same reference.'
    if not matched and not mismatch and not unverified:
        findings.append(_finding('results_without_facts', 'insufficient',
                                 'В сохранённых проверках нет сверки с эталоном (нет reference_checks): вывода нет.',
                                 'Saved checks contain no reference comparison (no reference_checks): no conclusion.',
                                 rows=summary['rows']))
        return findings
    if unverified:
        extra_ru = extra_en = ''
        if summary['outcomes'].get('response_limit'):
            extra_ru = f' Из них ответов длиннее лимита/точной длины: {summary["outcomes"]["response_limit"]}.'
            extra_en = f' Responses longer than the limit/exact length: {summary["outcomes"]["response_limit"]}.'
        if length_changed:
            unproven = unverified - length_changed
            findings.append(_finding(
                'results_unverified', 'info',
                f'Не сверено по SHA-256 попыток: {unverified}. Из них с проверенной длиной, отличной от эталона: '
                f'{length_changed} (см. ниже). Остальные {unproven} (ошибка, обрыв, лимит или длина без '
                'подтверждения) не доказывают ни совпадения, ни изменения; обрыв или неполная передача — '
                'не доказательство обрезки.' + extra_ru,
                f'Attempts not verified by SHA-256: {unverified}. With a confirmed length different from the '
                f'reference: {length_changed} (see below). The other {unproven} (error, cut-off, limit or an '
                'unconfirmed length) prove neither a match nor a change; a cut-off or partial transfer is no '
                'proof of truncation.' + extra_en, count=unverified, length_changed=length_changed, unproven=unproven))
        else:
            findings.append(_finding('results_unverified', 'info',
                                     f'Не сверено попыток: {unverified} (ошибка, обрыв, лимит или неверная длина). '
                                     'Они не доказывают ни совпадения, ни изменения.' + extra_ru,
                                     f'Unverified attempts: {unverified} (error, cut-off, limit or wrong length). '
                                     'They prove neither a match nor a change.' + extra_en, count=unverified))
    if length_changed:
        findings.append(_length_finding(summary, sample_kind, caveat_ru, caveat_en))
    if matched and not mismatch and length_changed:
        pass  # the length finding states the matches; "no differences" would be false
    elif matched and not mismatch:
        findings.append(_finding('results_matched', 'info',
                                 f'Совпадений с эталоном: {matched}, расхождений нет.',
                                 f'Matches with the reference: {matched}, no mismatches.', count=matched))
    elif not matched and not mismatch and length_changed:
        pass  # digest unverified everywhere, but the length difference is confirmed
    elif not matched and not mismatch:
        findings.append(_finding('results_unverified_only', 'insufficient',
                                 'Ни одна попытка не была сверена с эталоном: о целостности вывода нет.',
                                 'No attempt was compared with the reference: no integrity conclusion.'))
    elif mismatch and not matched:
        if sample_kind not in (None, 'identical', 'incomplete'):
            ru = ('Все сверенные ответы отличаются от эталона, и локальный образец ответа тоже отличается: '
                  'вероятнее, изменился сервис или устарел эталон, а не прокси.')
            en = ('All compared responses differ from the reference and so does the local sample: '
                  'the service changed or the reference is stale, not the proxies.')
        elif sample_kind == 'identical':
            ru = ('Локальный образец совпадает с эталоном, а все сверенные ответы отличаются. Либо образец снят до '
                  'изменения сервиса, либо ответ зависит от клиента или пути. Сравните время образца и проверок; '
                  'это не доказательство вмешательства прокси.')
            en = ('The local sample matches the reference, yet all compared responses differ. Either the sample predates '
                  'a service change or the response depends on the client or path. Compare the sample and check times; '
                  'this is no evidence of proxy tampering.')
        elif rows['mismatch_only'] > 1:
            ru = (f'Все сверенные ответы ({mismatch}) через {rows["mismatch_only"]} адресов отличаются от эталона. '
                  'Независимые пути дают одно и то же расхождение: вероятнее, устарел эталон или изменился сервис. '
                  'Это не доказательство вмешательства прокси.')
            en = (f'All compared responses ({mismatch}) through {rows["mismatch_only"]} addresses differ from the reference. '
                  'Independent paths agree: the reference is likely stale or the service changed. '
                  'This is no evidence of proxy tampering.')
        else:
            ru = (f'Сверенные ответы ({mismatch}) отличаются от эталона, но сравнить не с чем: по одному адресу '
                  'нельзя отличить изменение сервиса от изменения на пути. Сохраните образец ответа сервиса (--sample).')
            en = (f'Compared responses ({mismatch}) differ from the reference with nothing to compare against: one address '
                  'cannot tell a service change from a change on the path. Save a sample of the service response (--sample).')
        findings.append(_finding('results_mismatch_everywhere', 'difference', ru + caveat_ru, en + caveat_en,
                                 count=mismatch))
    else:
        findings.append(_finding(
            'results_mixed', 'difference',
            f'Совпадений {matched}, расхождений {mismatch}. Адресов только с совпадением: {rows["matched_only"]}, '
            f'только с расхождением: {rows["mismatch_only"]}, с тем и другим: {rows["mixed"]}. Сервис отдавал эталон '
            'хотя бы части проверок; расхождения — повод перепроверить эти адреса, но не доказательство подмены: '
            'ответ мог меняться во времени, по региону или узлу CDN.' + caveat_ru,
            f'Matches {matched}, mismatches {mismatch}. Addresses with matches only: {rows["matched_only"]}, '
            f'mismatches only: {rows["mismatch_only"]}, both: {rows["mixed"]}. The service served the reference to '
            'some checks; mismatches warrant a recheck of those addresses but are no proof of tampering: the response '
            'may vary by time, region or CDN node.' + caveat_en, matched=matched, mismatch=mismatch))
    if summary['malformed_rows'] or rows['without_facts']:
        findings.append(_finding('results_partial', 'info',
                                 f'Строк без сверки или нераспознанных: {rows["without_facts"] + summary["malformed_rows"]}.',
                                 f'Rows without comparison or unrecognized: {rows["without_facts"] + summary["malformed_rows"]}.'))
    if summary['length_inconsistent_rows']:
        count = summary['length_inconsistent_rows']
        findings.append(_finding('results_length_inconsistent', 'info',
                                 f'Строк с противоречивыми счётчиками длины: {count}. Длина в них не учтена: '
                                 'изменение длины бывает только у попытки, не сверенной по SHA-256.',
                                 f'Rows with contradictory length counters: {count}. Their length facts are ignored: '
                                 'a length change can only accompany an attempt not verified by SHA-256.', rows=count))
    return findings


def _length_finding(summary, sample_kind, caveat_ru, caveat_en):
    """Confirmed longer/shorter responses: a difference, but no verdict on its cause."""
    lengths, by_length = summary['reference_length_checks'], summary['rows_by_length']
    longer, shorter = lengths['longer'], lengths['shorter']
    addresses = sum(by_length.values())
    matched = summary['reference_checks']['matched']
    ru = (f'Проверенное несовпадение длины с эталоном: длиннее — {longer}, короче — {shorter}; адресов: {addresses}. '
          'Длину подтвердили полученные байты и единственный Content-Length без сжатия. SHA-256 этих ответов '
          'не сверялся: они учтены как не сверенные, а не как расхождения хеша.')
    en = (f'Confirmed length difference from the reference: longer {longer}, shorter {shorter}; addresses: {addresses}. '
          'The length was confirmed by the received bytes and a single Content-Length without content coding. '
          'SHA-256 of these responses was not verified: they count as unverified, not as digest mismatches.')
    if shorter:
        ru += (' «Короче» — полный ответ меньшей длины, а не доказанная обрезка: тело не сохранялось, и неизвестно, '
               'совпадает ли оно с началом эталона. Сравните сохранённый ответ через --sample.')
        en += (' "Shorter" is a complete, smaller response, not proven truncation: the body was not kept, so whether '
               'it is a prefix of the reference is unknown. Compare a saved response with --sample.')
    if sample_kind not in (None, 'identical', 'incomplete'):
        ru += ' Локальный образец ответа тоже отличается от эталона: вероятнее, изменился сервис или устарел эталон.'
        en += ' The local response sample also differs from the reference: the service likely changed or the reference is stale.'
    elif matched:
        ru += f' Другим проверкам ({matched}) сервис отдал эталон: эти адреса стоит перепроверить.'
        en += f' The service served the reference to other checks ({matched}): recheck these addresses.'
    elif addresses > 1:
        ru += ' Независимые адреса дают такое же расхождение: вероятнее, устарел эталон или изменился сервис.'
        en += ' Independent addresses agree: the reference is likely stale or the service changed.'
    else:
        ru += ' По одному адресу нельзя отличить изменение сервиса от изменения на пути.'
        en += ' One address cannot tell a service change from a change on the path.'
    ru += (' Само по себе несовпадение длины не доказывает вмешательства прокси: причиной может быть обновление '
           'сервиса, другое представление ответа или изменение на пути.')
    en += (' A length difference alone is no evidence of proxy tampering: the cause may be a service update, '
           'a different representation or a change along the path.')
    return _finding('results_length_differs', 'difference', ru + caveat_ru, en + caveat_en,
                    longer=longer, shorter=shorter, rows=addresses)


def format_report(report):
    ref = report['reference']
    lines = [tr(f'Эталон: {ref["bytes"]} байт, sha256 {ref["sha256"]}, BOM {ref["bom"] or "нет"}, '
                f'переводы строк {ref["newlines"]}.',
                f'Reference: {ref["bytes"]} bytes, sha256 {ref["sha256"]}, BOM {ref["bom"] or "none"}, '
                f'newlines {ref["newlines"]}.')]
    marks = {'info': '·', 'difference': '!', 'insufficient': '?'}
    lines.extend(f'{marks[f["severity"]]} {f["message"]}' for f in report['findings'])
    lines.append(tr('Итог: ', 'Status: ') + {
        'consistent': tr('расхождений не найдено', 'no difference found'),
        'difference': tr('есть расхождение', 'difference found'),
        'insufficient': tr('фактов недостаточно', 'insufficient facts')}[report['status']])
    return '\n'.join(lines)


# --------------------------------------------------------------------------- CLI

def _parser():
    parser = argparse.ArgumentParser(prog='python -m proxy_workbench.integrity', description=tr(
        'Контроль целостности своего HTTPS-сервиса по локальному эталону. Без сетевых запросов.',
        'Integrity control of your own HTTPS service from a local reference. No network requests.'))
    commands = parser.add_subparsers(dest='command', required=True)
    site = commands.add_parser('site-files', allow_abbrev=False,
                               help=tr('подготовить контрольные файлы для своего сайта',
                                       'prepare static check files for a site you own'))
    site.add_argument('--origin', required=True, help=tr('свой HTTP или HTTPS сайт', 'your HTTP or HTTPS origin'))
    site.add_argument('--out', required=True, help=tr('новый файл ZIP', 'new local ZIP file'))
    rule = commands.add_parser('rule', help=tr('построить --config для проверки', 'build a --config for checks'))
    rule.add_argument('--reference', required=True, help=tr('локальный эталонный файл', 'local reference file'))
    rule.add_argument('--url', required=True, help=tr('явный HTTPS URL своего сервиса', 'explicit HTTPS URL of your service'))
    rule.add_argument('--max-bytes', type=int, default=DEFAULT_MAX_BYTES)
    rule.add_argument('--bom', choices=('keep', 'strip'), default='keep')
    rule.add_argument('--newlines', choices=('keep', 'lf', 'crlf'), default='keep')
    rule.add_argument('--no-exact-length', action='store_true',
                      help=tr('не добавлять min/max_body_bytes', 'do not add min/max_body_bytes'))
    rule.add_argument('--status', type=int, action='append', dest='statuses')
    rule.add_argument('--out', help=tr('записать конфиг в новый файл (не перезаписывает)', 'write the config to a new file (never overwrites)'))
    rule.add_argument('--json', action='store_true', help=tr('вывести конфиг и факты', 'print config and facts'))
    bundle = commands.add_parser(
        'bundle', allow_abbrev=False,
        help=tr('собрать один --config для нескольких локальных эталонов',
                'build one --config from several local reference files'))
    bundle.add_argument('--pair', nargs=2, action='append', required=True, dest='pairs', metavar=('URL', 'FILE'),
                        help=tr('пара явный HTTPS URL и локальный файл (до 8; повторяется)',
                                'explicit HTTPS URL and local file pair (up to 8; repeatable)'))
    bundle.add_argument('--max-bytes', type=int, default=DEFAULT_MAX_BYTES)
    bundle.add_argument('--max-total-bytes', type=int, default=DEFAULT_BUNDLE_TOTAL_BYTES)
    bundle.add_argument('--bom', choices=('keep', 'strip'), default='keep')
    bundle.add_argument('--newlines', choices=('keep', 'lf', 'crlf'), default='keep')
    bundle.add_argument('--status', type=int, action='append', dest='statuses')
    bundle.add_argument('--out', help=tr('записать конфиг в новый файл (не перезаписывает)',
                                        'write the config to a new file (never overwrites)'))
    bundle.add_argument('--json', action='store_true', help=tr('вывести конфиг и факты', 'print config and facts'))
    report = commands.add_parser('report', help=tr('сравнить эталон с образцом и результатами', 'compare reference with sample and results'))
    report.add_argument('--reference', required=True)
    report.add_argument('--sample', help=tr('сохранённый локально образец ответа', 'locally saved response sample'))
    report.add_argument('--sample-encoding', action='append', metavar='{gzip,deflate}',
                        help=tr('кодировка сохранённого тела ответа (один поток)',
                                'content coding of the saved response body (one stream)'))
    report.add_argument('--results', help=tr('сохранённые результаты (JSON/JSONL)', 'saved check results (JSON/JSONL)'))
    report.add_argument('--config', help=tr('конфиг с правилом sha256', 'config with the sha256 rule'))
    report.add_argument('--expected-bytes', type=int)
    report.add_argument('--target-index', type=int)
    report.add_argument('--max-bytes', type=int, default=DEFAULT_MAX_BYTES)
    report.add_argument('--json', action='store_true')
    return parser


def site_files(origin):
    """Build a private configuration and a separate public document root, offline."""
    import io
    import zipfile
    from . import browser_check, personal_reference, proxytool
    try:
        parts, host, port = proxytool._parse_source_url(origin)
        if (origin != origin.strip() or len(origin) > 1024 or parts.path not in ('', '/')
                or '?' in origin or not parts.netloc.isascii() or parts.hostname != host):
            raise ValueError
        browser_check.normalize_domain(host)
    except ValueError:
        raise IntegrityError(tr('Укажите свой домен с http:// или https:// без пути и параметров.',
                                'Supply your own HTTP or HTTPS domain without a path or query.')) from None
    base = f'{parts.scheme}://{host}'
    if port != (443 if parts.scheme == 'https' else 80):
        base += f':{port}'
    targets = []
    output = io.BytesIO()
    with zipfile.ZipFile(output, mode='w') as archive:
        for path, body in personal_reference.SITE_FILES.items():
            archive.writestr(zipfile.ZipInfo('public' + path), body)
            targets.append(dict(url=base + path, name=path.rsplit('/', 1)[-1],
                                method='GET', statuses=[200], sha256=hashlib.sha256(body).hexdigest()))
        archive.writestr(zipfile.ZipInfo('checks.json'), json.dumps({'targets': targets}, indent=2) + '\n')
    return output.getvalue()


def _write_new(path, text):
    if not _is_local_path(path):
        raise IntegrityError(tr('--out: нужен локальный путь к новому файлу',
                                '--out: a local path to a new file is required'))
    # Stage in a private sibling directory. Never unlink the public path on
    # errors, even if a competing writer creates it while we are writing.
    target = os.fsdecode(path)
    try:
        with tempfile.TemporaryDirectory(dir=os.path.dirname(target) or '.') as folder:
            staged = os.path.join(folder, 'config.json')
            fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as handle:
                handle.write(text if isinstance(text, bytes) else text.encode('utf-8'))
                handle.flush()
                os.fsync(handle.fileno())
            os.link(staged, target)
    except FileExistsError:
        raise IntegrityError(tr('--out: файл уже существует', '--out: the file already exists')) from None
    except OSError:
        raise IntegrityError(tr('--out: не удалось записать новый файл',
                                '--out: could not write the new file')) from None


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.command == 'site-files':
            _write_new(args.out, site_files(args.origin))
            print(tr('Готово. Разместите только содержимое public на своём сайте. Сохраните checks.json локально.',
                     'Ready. Host only the contents of public on your site. Keep checks.json local.'))
            return EXIT_CONSISTENT
        if args.command == 'bundle':
            config, facts = build_bundle(
                args.pairs,
                bom=args.bom,
                newlines=args.newlines,
                statuses=tuple(args.statuses or (200,)),
                max_bytes=args.max_bytes,
                max_total_bytes=args.max_total_bytes,
            )
            text = json.dumps(config, ensure_ascii=False, indent=2) + '\n'
            if args.out:
                _write_new(args.out, text)
            if args.json:
                print(json.dumps(dict(config=config, facts=facts), ensure_ascii=False, indent=2))
            elif not args.out:
                sys.stdout.write(text)
            if facts['checker_max_bytes'] > DEFAULT_MAX_BYTES:
                print(tr(f'Запускайте проверку с --max-bytes {facts["checker_max_bytes"]} или больше.',
                         f'Run the check with --max-bytes {facts["checker_max_bytes"]} or more.'), file=sys.stderr)
            return EXIT_CONSISTENT
        encoding = None
        if args.command == 'report' and args.sample_encoding:
            if not args.sample or len(args.sample_encoding) != 1 or args.sample_encoding[0] not in SAMPLE_ENCODINGS:
                raise IntegrityError(tr('укажите --sample и одну кодировку gzip или deflate',
                                        'supply --sample and one encoding, gzip or deflate'))
            encoding = args.sample_encoding[0]
        reference = read_reference(args.reference, args.max_bytes, stable=encoding is not None)
        if args.command == 'rule':
            config, facts = build_rule(reference, args.url, bom=args.bom, newlines=args.newlines,
                                       exact_length=not args.no_exact_length,
                                       statuses=tuple(args.statuses or (200,)), max_bytes=args.max_bytes)
            text = json.dumps(config, ensure_ascii=False, indent=2) + '\n'
            if args.out:
                _write_new(args.out, text)
            if args.json:
                print(json.dumps(dict(config=config, facts=facts), ensure_ascii=False, indent=2))
            elif not args.out:
                sys.stdout.write(text)
            if facts['checker_max_bytes'] > DEFAULT_MAX_BYTES:
                print(tr(f'Запускайте проверку с --max-bytes {facts["checker_max_bytes"]} или больше.',
                         f'Run the check with --max-bytes {facts["checker_max_bytes"]} or more.'), file=sys.stderr)
            return EXIT_CONSISTENT
        if args.expected_bytes is not None and args.expected_bytes < 0:
            raise IntegrityError('--expected-bytes >= 0')
        sample = sample_complete = None
        if encoding is not None:
            sample, sample_complete = _read_stable(args.sample, MAX_ENCODED_BYTES), True
        elif args.sample:
            sample, sample_complete = read_limited(args.sample, args.max_bytes)
        results = load_results(args.results) if args.results else None
        config = None
        if args.config:
            data, complete = read_limited(args.config, 1_048_576)
            if not complete:
                raise IntegrityError(tr('--config: файл больше 1 МиБ', '--config: file exceeds 1 MiB'))
            try:
                config = json.loads(data.decode('utf-8-sig'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise IntegrityError(tr('--config: ожидается JSON', '--config: JSON expected')) from None
            check_config(config, max_bytes=max(args.max_bytes, len(reference)))
        report = build_report(reference, sample=sample, sample_complete=bool(sample_complete), results=results,
                              config=config, expected_bytes=args.expected_bytes, target_index=args.target_index,
                              sample_encoding=encoding, max_bytes=args.max_bytes)
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_report(report))
        return {'consistent': EXIT_CONSISTENT, 'difference': EXIT_DIFFERENCE,
                'insufficient': EXIT_INSUFFICIENT}[report['status']]
    except IntegrityError as exc:
        print(tr('Ошибка: ', 'Error: ') + str(exc), file=sys.stderr)
        return EXIT_ERROR


if __name__ == '__main__':
    sys.exit(main())
