"""Bounded, data-only subscription readers for Clash and sing-box."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Mapping

from .desk_sources import SourceDeskError


# --------------------------------------------------------------------------
# Supported subscription imports
# --------------------------------------------------------------------------
#
# A Clash or sing-box document is data, never a program.  Only the endpoint
# list is read: sections that steer traffic (rules, rule-providers, groups,
# providers, scripts, tun, dns, listeners) are recorded as ignored, and a
# group is never recursed into.  No eval, no import, no exec, no subprocess.

CLASH_TYPES = {
    'http': 'http',
    'socks': 'socks5',
    'socks5': 'socks5',
}
# Clash outbounds we deliberately refuse: the address is real, but the
# transport is not one this application can check or export.
CLASH_UNSUPPORTED = ('ss', 'ssr', 'vmess', 'vless', 'trojan', 'snell', 'hysteria',
                     'hysteria2', 'tuic', 'wireguard', 'ssh', 'anytls', 'http-connect',
                     'sniffer', 'mieru', 'juicity')
SINGBOX_TYPES = {
    'http': 'http',
    'socks': 'socks5',
}
SINGBOX_SOCKS_VERSIONS = {'4': 'socks4', '4a': 'socks4', '5': 'socks5'}
SINGBOX_NOT_A_PROXY = ('direct', 'block', 'dns')
# Sections that steer traffic or fetch code.  They are never read and never run.
SCRIPT_SECTIONS = ('script', 'scripts', 'rule-providers', 'proxy-providers', 'script-path',
                   'listeners', 'tun', 'dns', 'sniffer', 'hosts', 'profile')
ALLOWED_META_KEYS = ('country', 'provider', 'anonymity', 'name', 'supports_https')

IMPORT_CODES = (
    'E_IMPORT_FORMAT', 'E_IMPORT_REVISION', 'E_IMPORT_PARTIAL',
    'E_VALIDATION_FIELD', 'E_VALIDATION_SCHEMA', 'E_LIMIT_BODY', 'E_SECRET_CREDENTIALS',
)

MAX_IMPORT_BYTES = 8 * 1024 * 1024
MAX_IMPORT_LINE = 64 * 1024
MAX_IMPORT_DEPTH = 32
MAX_IMPORT_NODES = 400_000
MAX_IMPORT_ENTRIES = 200_000
MAX_IMPORT_STRING = 64 * 1024


@dataclass(frozen=True)
class ImportLimits:
    max_bytes: int = MAX_IMPORT_BYTES
    max_entries: int = MAX_IMPORT_ENTRIES
    max_nodes: int = MAX_IMPORT_NODES
    max_depth: int = MAX_IMPORT_DEPTH
    max_string: int = MAX_IMPORT_STRING

    @classmethod
    def check(cls, value):
        if not isinstance(value, cls):
            raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался ImportLimits.')
        for name in ('max_bytes', 'max_entries', 'max_nodes', 'max_depth', 'max_string'):
            number = getattr(value, name)
            if not isinstance(number, int) or number < 1:
                raise SourceDeskError('E_VALIDATION_FIELD', f'ImportLimits.{name} должен быть положительным целым.')
        return value


@dataclass(frozen=True)
class ImportedEndpoint:
    """One canonical endpoint plus the metadata the document *declared*.

    Declared values are a claim of the document, kept apart from anything the
    application measures (source-system-design 9.1).
    """

    endpoint: str
    declared: tuple = ()
    label: str = ''


@dataclass(frozen=True)
class ImportResult:
    outcome: str
    endpoints: tuple = ()
    rejected: tuple = ()
    ignored: tuple = ()

    @property
    def canonical(self):
        return tuple(entry.endpoint for entry in self.endpoints)

    def summary(self):
        return {
            'outcome': self.outcome,
            'endpoints': [entry.endpoint for entry in self.endpoints],
            'declared': {entry.endpoint: dict(entry.declared) for entry in self.endpoints},
            'labels': [entry.label for entry in self.endpoints],
            'rejected': [list(item) for item in self.rejected],
            'ignored': list(self.ignored),
        }


def _default_normalizer():
    """The single canonicalization point stays in ``proxytool``."""
    from ..checks.engine import normalize_custom
    return normalize_custom


def _normalize_endpoint(value, normalize, label, counters):
    counters['records'] += 1
    if not isinstance(value, str) or not value.strip():
        counters['rejected'] += 1
        return None, ('E_VALIDATION_FIELD', label or '?')
    try:
        canonical = normalize(value)
    except Exception:  # a normalizer must not be able to abort the import
        canonical = None
    if not canonical:
        counters['rejected'] += 1
        return None, ('E_VALIDATION_FIELD', label or '?')
    return canonical, None


def _declared_meta(raw, label, supports_https):
    declared = []
    if label:
        declared.append(('name', label))
    if supports_https:
        declared.append(('supports_https', 'true'))
    for key in ('country', 'provider', 'anonymity'):
        value = raw.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value).strip():
            declared.append((key, str(value).strip()[:64]))
    return tuple(declared)


def _credentials_present(raw):
    # Without quotes a login of digits alone is a number in YAML.
    return any(raw.get(key) is not None and str(raw[key]).strip() for key in ('username', 'password', 'user', 'pass'))


def _address(scheme, server, port):
    return f'{scheme}://[{server}]:{port}' if server.count(':') > 1 and '[' not in server else f'{scheme}://{server}:{port}'


def _finish(outcome, endpoints, rejected, ignored, counters, limits):
    if counters.get('nodes', 0) > limits.max_nodes:
        outcome = 'partial' if endpoints else 'limit_exceeded'
    if not endpoints:
        if outcome == 'ok':
            outcome = 'empty'
    elif outcome == 'ok' and rejected:
        outcome = 'partial'
    return ImportResult(outcome=outcome, endpoints=tuple(endpoints),
                        rejected=tuple(rejected), ignored=tuple(sorted(set(ignored))))


def _decode(document, limits, counters):
    """Decode a document, or return the import result that reports why not.

    A budget breach is its own outcome: it is not the same as a document that
    is malformed, and the caller has to tell them apart.
    """
    try:
        config = parse_document(document, limits=limits, counters=counters)
    except SourceDeskError as exc:
        outcome = 'limit_exceeded' if exc.code == 'E_LIMIT_BODY' else 'invalid'
        return ImportResult(outcome=outcome, rejected=((exc.code, exc.message),), ignored=())
    if not isinstance(config, Mapping):
        return ImportResult(outcome='invalid',
                            rejected=(('E_VALIDATION_SCHEMA', 'Ожидался объект конфигурации.'),), ignored=())
    return config


def import_clash(document, *, normalize=None, limits=None):
    """Read the ``proxies`` list of a Clash / Mihomo configuration.

    Supported: JSON (valid YAML subset) and a bounded block-YAML subset --
    block mappings, block sequences, plain and quoted scalars.  Anchors,
    aliases, tags, block scalars and multi-line flow collections are refused
    with ``E_IMPORT_FORMAT`` rather than approximated.
    """
    limits = ImportLimits.check(limits or ImportLimits())
    normalize = normalize or _default_normalizer()
    counters = {'records': 0, 'rejected': 0, 'nodes': 0}
    parsed = _decode(document, limits, counters)
    if isinstance(parsed, ImportResult):
        return parsed
    config = parsed
    entries = config.get('proxies')
    ignored = []
    for key in sorted(config):
        if key == 'proxies':
            continue
        ignored.append(f'section:{key}')
        if str(key).lower().split('-')[0] in ('script', 'rule', 'proxy', 'listener', 'tun', 'dns',
                                             'sniffer', 'host', 'profile'):
            ignored.append(f'script:{key}')
    if entries is None:
        return ImportResult(outcome='empty', ignored=tuple(ignored))
    if not isinstance(entries, list):
        return ImportResult(outcome='invalid', rejected=(('E_VALIDATION_SCHEMA', 'proxies должен быть списком.'),),
                            ignored=tuple(ignored))
    endpoints, rejected = [], []
    for item in entries[:limits.max_entries]:
        if not isinstance(item, Mapping):
            counters['rejected'] += 1
            rejected.append(('E_VALIDATION_FIELD', repr(item)[:64]))
            continue
        label = str(item.get('name') or '')[:64]
        proxy_type = str(item.get('type') or '').strip().lower()
        if proxy_type not in CLASH_TYPES:
            counters['rejected'] += 1
            rejected.append(('E_IMPORT_FORMAT', label or proxy_type))
            continue
        if _credentials_present(item):
            counters['rejected'] += 1
            rejected.append(('E_SECRET_CREDENTIALS', label or proxy_type))
            continue
        server, port = item.get('server'), item.get('port')
        if not isinstance(server, str) or not isinstance(port, int) or isinstance(port, bool):
            counters['rejected'] += 1
            rejected.append(('E_VALIDATION_FIELD', label or proxy_type))
            continue
        scheme = CLASH_TYPES[proxy_type]
        supports_https = bool(item.get('tls')) and scheme == 'http'
        if supports_https:
            scheme = 'https'
        canonical, reason = _normalize_endpoint(_address(scheme, server, port), normalize, label, counters)
        if reason is not None:
            rejected.append(reason)
            continue
        endpoints.append(ImportedEndpoint(endpoint=canonical,
                                          declared=_declared_meta(item, label, supports_https),
                                          label=label))
    outcome = 'ok'
    if len(entries) > limits.max_entries:
        rejected.append(('E_LIMIT_BODY', f'{limits.max_entries} / {len(entries)}'))
        outcome = 'partial' if endpoints else 'limit_exceeded'
    return _finish(outcome, endpoints, rejected, ignored, counters, limits)


def import_singbox(document, *, normalize=None, limits=None):
    """Read the ``outbounds`` list of a sing-box configuration.

    Only ``http`` and ``socks`` outbounds become endpoints.  ``selector`` and
    ``urltest`` groups are skipped without recursion, ``route.rules`` and every
    other section are ignored, and an outbound type this application cannot
    check is reported as unsupported rather than silently dropped.
    """
    limits = ImportLimits.check(limits or ImportLimits())
    normalize = normalize or _default_normalizer()
    counters = {'records': 0, 'rejected': 0, 'nodes': 0}
    parsed = _decode(document, limits, counters)
    if isinstance(parsed, ImportResult):
        return parsed
    config = parsed
    outbounds = config.get('outbounds')
    ignored = [f'section:{key}' for key in sorted(config) if key not in ('outbounds',)]
    if outbounds is None:
        return ImportResult(outcome='empty', ignored=tuple(ignored))
    if not isinstance(outbounds, list):
        return ImportResult(outcome='invalid',
                            rejected=(('E_VALIDATION_SCHEMA', 'outbounds должен быть списком.'),),
                            ignored=tuple(ignored))
    endpoints, rejected = [], []
    for item in outbounds[:limits.max_entries]:
        if not isinstance(item, Mapping):
            counters['rejected'] += 1
            rejected.append(('E_VALIDATION_FIELD', repr(item)[:64]))
            continue
        label = str(item.get('tag') or '')[:64]
        outbound_type = str(item.get('type') or '').strip().lower()
        if outbound_type in SINGBOX_NOT_A_PROXY:
            ignored.append(f'outbound:{outbound_type}:{label}' if label else f'outbound:{outbound_type}')
            continue
        if outbound_type in ('selector', 'urltest'):
            # A group references other outbounds.  Reading it would be reading
            # routing intent, and recursing would import members twice.
            ignored.append(f'outbound:{outbound_type}:{label}' if label else f'outbound:{outbound_type}')
            continue
        if outbound_type not in SINGBOX_TYPES:
            # An unsupported transport is reported as unsupported even when it
            # carries credentials: "this cannot be imported" is the honest
            # answer, and the value is dropped either way.
            counters['rejected'] += 1
            rejected.append(('E_IMPORT_FORMAT', label or outbound_type))
            continue
        if _credentials_present(item):
            counters['rejected'] += 1
            rejected.append(('E_SECRET_CREDENTIALS', label or outbound_type))
            continue
        server, port = item.get('server'), item.get('server_port')
        if not isinstance(server, str) or not isinstance(port, int) or isinstance(port, bool):
            counters['rejected'] += 1
            rejected.append(('E_VALIDATION_FIELD', label or outbound_type))
            continue
        if outbound_type == 'socks':
            version = SINGBOX_SOCKS_VERSIONS.get(str(item.get('version') or '').strip())
            if version is None:
                # A default here would be a guess; the document has to say.
                counters['rejected'] += 1
                rejected.append(('E_VALIDATION_FIELD', label or 'socks:version'))
                continue
            scheme = version
            supports_https = False
        else:
            tls = item.get('tls')
            supports_https = isinstance(tls, Mapping) and bool(tls.get('enabled'))
            scheme = 'https' if supports_https else 'http'
        canonical, reason = _normalize_endpoint(_address(scheme, server, port), normalize, label, counters)
        if reason is not None:
            rejected.append(reason)
            continue
        endpoints.append(ImportedEndpoint(endpoint=canonical,
                                          declared=_declared_meta(item, label, supports_https),
                                          label=label))
    outcome = 'ok'
    if len(outbounds) > limits.max_entries:
        rejected.append(('E_LIMIT_BODY', f'{limits.max_entries} / {len(outbounds)}'))
        outcome = 'partial' if endpoints else 'limit_exceeded'
    return _finish(outcome, endpoints, rejected, ignored, counters, limits)


_IMPORTERS = {'clash': import_clash, 'singbox': import_singbox}


def import_subscription(document, source_format, *, normalize=None, limits=None):
    """Dispatch on the declared subscription format.  Unknown formats raise."""
    importer = _IMPORTERS.get(source_format)
    if importer is None:
        raise SourceDeskError('E_VALIDATION_FIELD', f'Формат подписки не поддерживается: {source_format!r}.')
    return importer(document, normalize=normalize, limits=limits)


# --------------------------------------------------------------------------
# Bounded YAML subset reader
# --------------------------------------------------------------------------

_NUMBER_RE = re.compile(r"\A[-+]?(\d+(?:\.\d*)?|\.\d+)([eE][-+]?\d+)?\Z")
_UNSUPPORTED_YAML_RE = re.compile(r"^\s*(?:&\S|\*\S|!\S|\||>|\?|:)\s|<<:")


def _check_json_limits(value, limits, counters, start_depth=0):
    stack = [(value, start_depth)]
    while stack:
        item, depth = stack.pop()
        if depth > limits.max_depth:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ слишком глубоко вложен.')
        counters['nodes'] += 1
        if counters['nodes'] > limits.max_nodes:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел узлов.')
        if isinstance(item, str) and len(item) > limits.max_string:
            raise SourceDeskError('E_LIMIT_BODY', 'Слишком длинное значение в документе.')
        if isinstance(item, dict):
            for key, child in item.items():
                if isinstance(key, str) and len(key) > limits.max_string:
                    raise SourceDeskError('E_LIMIT_BODY', 'Слишком длинное значение в документе.')
                stack.append((child, depth + 1))
        elif isinstance(item, list):
            for child in item:
                stack.append((child, depth + 1))


def _scalar(text, limits, counters):
    if len(text) > limits.max_string:
        raise SourceDeskError('E_LIMIT_BODY', 'Слишком длинное значение в документе.')
    counters['nodes'] += 1
    if counters['nodes'] > limits.max_nodes:
        raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел узлов.')
    raw = text.strip()
    if not raw or raw in ('~', 'null', 'Null', 'NULL'):
        return None
    if raw[0] == '"' and raw[-1] == '"' and len(raw) >= 2:
        return raw[1:-1]
    if raw[0] == "'" and raw[-1] == "'" and len(raw) >= 2:
        return raw[1:-1].replace("''", "'")
    if raw in ('true', 'True', 'TRUE'):
        return True
    if raw in ('false', 'False', 'FALSE'):
        return False
    if _NUMBER_RE.match(raw):
        return float(raw) if ('.' in raw or 'e' in raw or 'E' in raw) else int(raw)
    if raw[0] in '[{':
        # formats.py itself emits JSON flow mappings, so one-line flow is
        # part of the supported subset rather than a special case.
        try:
            value = json.loads(raw)
        except RecursionError:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ слишком глубоко вложен.') from None
        except ValueError:
            raise SourceDeskError('E_IMPORT_FORMAT', 'Неподдерживаемая конструкция YAML.') from None
        _check_json_limits(value, limits, counters, 0)
        return value
    return raw


def _strip_comment(line):
    out, quote = [], None
    for index, char in enumerate(line):
        if quote:
            out.append(char)
            if char == quote and line[index - 1:index] != '\\':
                quote = None
            continue
        if char in '"\'':
            quote = char
            out.append(char)
            continue
        if char == '#' and (index == 0 or line[index - 1] in ' \t'):
            break
        out.append(char)
    return ''.join(out).rstrip()


def _tokenize(text, limits):
    lines = []
    for number, raw in enumerate(text.split('\n'), start=1):
        if len(raw) > limits.max_string:
            raise SourceDeskError('E_LIMIT_BODY', f'Слишком длинная строка {number} в документе.')
        if '\t' in raw[:len(raw) - len(raw.lstrip(' \t'))]:
            raise SourceDeskError('E_IMPORT_FORMAT', f'Табуляция в отступах, строка {number}.')
        body = _strip_comment(raw)
        if not body.strip() or body.strip() in ('---', '...'):
            continue
        if _UNSUPPORTED_YAML_RE.match(body):
            raise SourceDeskError('E_IMPORT_FORMAT', f'Неподдерживаемая конструкция YAML, строка {number}.')
        indent = len(body) - len(body.lstrip(' '))
        lines.append((indent, body.strip(), number))
        if len(lines) > limits.max_nodes:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел узлов.')
    return lines


def _parse_block(lines, index, indent, limits, counters, depth):
    if depth > limits.max_depth:
        raise SourceDeskError('E_LIMIT_BODY', 'Документ слишком глубоко вложен.')
    if index >= len(lines):
        return None, index
    if lines[index][1].startswith('- '):
        return _parse_sequence(lines, index, indent, limits, counters, depth)
    return _parse_mapping(lines, index, indent, limits, counters, depth)


def _parse_sequence(lines, index, indent, limits, counters, depth):
    items = []
    while index < len(lines):
        line_indent, content, number = lines[index]
        if line_indent < indent or not (content == '-' or content.startswith('- ')):
            break
        if line_indent > indent:
            raise SourceDeskError('E_IMPORT_FORMAT', f'Неверный отступ, строка {number}.')
        rest = content[1:].strip()
        index += 1
        if not rest:
            value, index = _parse_block(lines, index, line_indent + 1, limits, counters, depth + 1)
            items.append(value)
            continue
        if ':' in rest and not rest.startswith(('"', "'", '[', '{')):
            # "- key: value" opens a mapping whose first key sits on this line.
            synthetic = [(line_indent + 2, rest, number)]
            while index < len(lines) and lines[index][0] > line_indent:
                synthetic.append(lines[index])
                index += 1
            value, _ = _parse_mapping(synthetic, 0, line_indent + 2, limits, counters, depth + 1)
            items.append(value)
            continue
        items.append(_scalar(rest, limits, counters))
        if len(items) > limits.max_nodes:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел узлов.')
    return items, index


def _parse_mapping(lines, index, indent, limits, counters, depth):
    result = {}
    while index < len(lines):
        line_indent, content, number = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise SourceDeskError('E_IMPORT_FORMAT', f'Неверный отступ, строка {number}.')
        if content.startswith('- '):
            break
        key, separator, rest = _split_key(content, number)
        index += 1
        rest = rest.strip()
        if rest:
            result[key] = _scalar(rest, limits, counters)
            continue
        if index < len(lines) and lines[index][0] > line_indent:
            value, index = _parse_block(lines, index, lines[index][0], limits, counters, depth + 1)
        elif index < len(lines) and lines[index][0] == line_indent and lines[index][1].startswith('- '):
            value, index = _parse_sequence(lines, index, line_indent, limits, counters, depth + 1)
        else:
            value = None
        result[key] = value
        if len(result) > limits.max_nodes:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел узлов.')
    return result, index


def _split_key(content, number):
    quote = None
    for index, char in enumerate(content):
        if quote:
            if char == quote:
                quote = None
            continue
        if char in '"\'':
            quote = char
            continue
        if char == ':' and (index + 1 == len(content) or content[index + 1] in ' \t'):
            key = content[:index].strip()
            if len(key) >= 2 and key[0] == key[-1] and key[0] in '"\'':
                key = key[1:-1]
            if not key:
                raise SourceDeskError('E_IMPORT_FORMAT', f'Пустой ключ, строка {number}.')
            return key, ':', content[index + 1:]
    raise SourceDeskError('E_IMPORT_FORMAT', f'Ожидался "ключ: значение", строка {number}.')


def parse_document(document, *, limits=None, counters=None):
    """Decode a subscription document: JSON first, then the YAML subset."""
    limits = ImportLimits.check(limits or ImportLimits())
    counters = counters if counters is not None else {}
    counters.setdefault('nodes', 0)
    if isinstance(document, (bytes, bytearray)):
        if len(document) > limits.max_bytes:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел размера.')
        try:
            text = bytes(document).decode('utf-8')
        except UnicodeDecodeError:
            raise SourceDeskError('E_IMPORT_FORMAT', 'Документ не в UTF-8.') from None
    elif isinstance(document, str):
        text = document
        if len(text.encode('utf-8', 'replace')) > limits.max_bytes:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ превышает предел размера.')
    elif isinstance(document, Mapping):
        return dict(document)
    else:
        raise SourceDeskError('E_VALIDATION_SCHEMA', 'Ожидались байты, строка или объект конфигурации.')
    stripped = text.lstrip()
    if stripped[:1] in ('{', '['):
        try:
            value = json.loads(text)
        except RecursionError:
            raise SourceDeskError('E_LIMIT_BODY', 'Документ слишком глубоко вложен.') from None
        except ValueError:
            pass
        else:
            _check_json_limits(value, limits, counters, 0)
            return value
    lines = _tokenize(text, limits)
    if not lines:
        return {}
    value, _ = _parse_block(lines, 0, lines[0][0], limits, counters, 0)
    return value
