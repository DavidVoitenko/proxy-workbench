"""Restricted, dependency-free block-YAML parser for declarative workspace plans.

Supports a safe, explicitly bounded subset of YAML 1.2 using the Python standard
library only:
- Block mappings (root must be a mapping) and block sequences (``- item`` / ``- key: val``)
- Empty flow collections ``[]`` and ``{}``
- Quoted strings (``"..."`` JSON-compatible escapes, ``'...'`` with ``''`` escaping)
- Plain unquoted words (explicitly excluding implicit dates, sexagesimal, and coercion traps)
- Strict integers, strict finite floats, ``true``, ``false``, ``null``
- ``#`` comments (returned separately so callers can screen them)

Refuses anchors, aliases, merge keys (``<<``), tags (``!`` / ``!!``), directives
(``%``), multi-document markers (``---`` / ``...``), block scalars (``|`` / ``>``),
flow collections with items, BOM, control characters, tabs, bidi/zero-width
characters, invalid indentation/nesting, silent coercion, and excessive size/depth.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
from typing import Any, Callable

MAX_BYTES = 256 * 1024
MAX_DEPTH = 16

_UNQUOTED_KEY_RE = re.compile(r'^[A-Za-z_$][A-Za-z0-9_.-]*$')
_INT_RE = re.compile(r'^(?:0|-?[1-9][0-9]*)$')
_FLOAT_RE = re.compile(r'^-?(?:0|[1-9][0-9]*)\.[0-9]+$')
_DATE_LIKE_RE = re.compile(
    r'^\d{4}-\d{1,2}-\d{1,2}(?:[Tt\s].*)?$|^\d{4}/\d{1,2}/\d{1,2}$'
)
_SEXAGESIMAL_RE = re.compile(r'^[+-]?\d+(?::\d{1,2})+$')
_NUMERIC_TRAP_RE = re.compile(
    r'^(?:[+-]?0[0-9]+|[+-]?0[xXoObB][0-9A-Fa-f_]+'
    r'|[+-]?\d[\d_]*_\d[\d_]*(?:\.[\d_]+)?'
    r'|\+\d+(?:\.\d+)?|-0(?:\.0+)?'
    r'|[+-]?\d+(?:\.\d+)?[eE][+-]?\d+'
    r'|[+-]?\.\d+|[+-]?\d+\.)$'
)
_AMBIGUOUS_WORDS = frozenset({
    'yes', 'no', 'on', 'off', 'y', 'n',
    'nan', '.nan', 'inf', '+inf', '-inf', '.inf', '+.inf', '-.inf',
    'infinity', '+infinity', '-infinity', '~',
})
_FORBIDDEN_LEADING = frozenset('&*!|%>@`~{}[],:?"\'')
_FORBIDDEN_PLAIN_CHARS = frozenset('{}[]&*!|%>@`~"\'\\?')
_BIDI_OR_ZW_RE = re.compile(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069]')


class WorkspaceYamlError(ValueError):
    """Machine-readable parse failure; never echoes raw input values or lines."""

    def __init__(
        self,
        code: str,
        *,
        line: int | None = None,
        column: int | None = None,
        reason: str | None = None,
    ):
        self.code = code
        self.line = line
        self.column = column
        self.reason = reason
        details: dict[str, Any] = {}
        if line is not None:
            details['line'] = line
        if column is not None:
            details['column'] = column
        if reason is not None:
            details['reason'] = reason
        self.details = details
        super().__init__(code)


@dataclass(frozen=True)
class _Line:
    lineno: int
    indent: int
    text: str


def _is_control_char(ch: str) -> bool:
    code = ord(ch)
    return code < 0x20 or code == 0x7F or 0x80 <= code <= 0x9F or ch in ('\u2028', '\u2029')


def _decode_and_screen_raw(raw: bytes | str, *, max_bytes: int) -> str:
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise WorkspaceYamlError('file_too_large')
        if raw.startswith(b'\xef\xbb\xbf'):
            raise WorkspaceYamlError('invalid_encoding')
        try:
            text = raw.decode('utf-8')
        except UnicodeError:
            raise WorkspaceYamlError('invalid_encoding') from None
    elif isinstance(raw, str):
        if len(raw.encode('utf-8')) > max_bytes:
            raise WorkspaceYamlError('file_too_large')
        text = raw
    else:
        raise WorkspaceYamlError('invalid_yaml', reason='invalid_type')

    if '\ufeff' in text:
        raise WorkspaceYamlError('invalid_encoding')

    text = text.replace('\r\n', '\n')
    lineno = 1
    for ch in text:
        if ch == '\n':
            lineno += 1
            continue
        if _is_control_char(ch):
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='control_char')
        if _BIDI_OR_ZW_RE.match(ch):
            raise WorkspaceYamlError('forbidden_content', line=lineno)
    return text


def _strip_comment(body: str, lineno: int) -> tuple[str, str | None]:
    in_quote: str | None = None
    i = 0
    length = len(body)
    while i < length:
        ch = body[i]
        if in_quote == '"':
            if ch == '\\':
                if i + 1 >= length:
                    raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unterminated_quote')
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
            continue
        if in_quote == "'":
            if ch == "'":
                if i + 1 < length and body[i + 1] == "'":
                    i += 2
                    continue
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            i += 1
            continue
        if ch == '#' and (i == 0 or body[i - 1] == ' '):
            return body[:i].rstrip(' '), body[i + 1:]
        i += 1
    if in_quote is not None:
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unterminated_quote')
    return body.rstrip(' '), None


def _tokenize_lines(text: str) -> tuple[list[_Line], list[str]]:
    lines: list[_Line] = []
    comments: list[str] = []
    for lineno, raw_line in enumerate(text.split('\n'), 1):
        stripped = raw_line.lstrip(' ')
        indent = len(raw_line) - len(stripped)
        content, comment = _strip_comment(stripped, lineno)
        if comment is not None:
            comments.append(comment)
        if content == '---' or content.startswith('--- ') or content == '...' or content.startswith('... '):
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='multi_document')
        if content.startswith('%'):
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unsupported_yaml_feature')
        if not content:
            continue
        lines.append(_Line(lineno=lineno, indent=indent, text=content))
    if not lines:
        raise WorkspaceYamlError('invalid_yaml', line=1, reason='empty_document')
    return lines, comments


def _scan_quoted_end(text: str, lineno: int) -> int:
    quote = text[0]
    i = 1
    length = len(text)
    if quote == '"':
        while i < length:
            ch = text[i]
            if ch == '\\':
                if i + 1 >= length:
                    raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unterminated_quote')
                i += 2
                continue
            if ch == '"':
                return i
            i += 1
    else:
        while i < length:
            ch = text[i]
            if ch == "'":
                if i + 1 < length and text[i + 1] == "'":
                    i += 2
                    continue
                return i
            i += 1
    raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unterminated_quote')


def _parse_double_quoted(token: str, lineno: int) -> str:
    try:
        value = json.loads(token)
    except json.JSONDecodeError:
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_string') from None
    if not isinstance(value, str):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_string')
    if any(_is_control_char(ch) or 0xD800 <= ord(ch) <= 0xDFFF or ch == '\ufeff' for ch in value):
        raise WorkspaceYamlError('forbidden_content', line=lineno)
    if _BIDI_OR_ZW_RE.search(value):
        raise WorkspaceYamlError('forbidden_content', line=lineno)
    return value


def _parse_single_quoted(token: str, lineno: int) -> str:
    inner = token[1:-1].replace("''", "'")
    if any(_is_control_char(ch) for ch in inner):
        raise WorkspaceYamlError('forbidden_content', line=lineno)
    if _BIDI_OR_ZW_RE.search(inner):
        raise WorkspaceYamlError('forbidden_content', line=lineno)
    return inner


def _split_mapping_entry(text: str, lineno: int) -> tuple[str, str] | None:
    if text.startswith(('"', "'")):
        end = _scan_quoted_end(text, lineno)
        rest = text[end + 1:]
        if not rest:
            return None
        if rest == ':' or rest.startswith(': '):
            token = text[:end + 1]
            key = _parse_double_quoted(token, lineno) if token[0] == '"' else _parse_single_quoted(token, lineno)
            if not key:
                raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_key')
            return key, rest[1:].lstrip(' ')
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_syntax')

    if text == '?' or text.startswith('? '):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unsupported_yaml_feature')

    colon_idx = -1
    for idx, ch in enumerate(text):
        if ch == ':' and (idx + 1 == len(text) or text[idx + 1] == ' '):
            colon_idx = idx
            break
    if colon_idx < 0:
        return None

    raw_key = text[:colon_idx]
    if raw_key == '<<':
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unsupported_yaml_feature')
    if not raw_key or raw_key != raw_key.strip(' '):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_key')
    if raw_key[0] in ('&', '*', '!', '?', '|', '>', '%', '@', '`', '~', '{', '}', '[', ']', ','):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unsupported_yaml_feature')

    lower_key = raw_key.lower()
    if (
        lower_key in _AMBIGUOUS_WORDS
        or lower_key in ('true', 'false', 'null')
        or _INT_RE.fullmatch(raw_key)
        or _FLOAT_RE.fullmatch(raw_key)
        or _DATE_LIKE_RE.fullmatch(raw_key)
    ):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_key')

    if not _UNQUOTED_KEY_RE.fullmatch(raw_key):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_key')
    return raw_key, text[colon_idx + 1:].lstrip(' ')


def _parse_scalar(text: str, lineno: int) -> Any:
    if text == '[]':
        return []
    if text == '{}':
        return {}
    if text.startswith('"'):
        end = _scan_quoted_end(text, lineno)
        if end != len(text) - 1:
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_syntax')
        return _parse_double_quoted(text, lineno)
    if text.startswith("'"):
        end = _scan_quoted_end(text, lineno)
        if end != len(text) - 1:
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_syntax')
        return _parse_single_quoted(text, lineno)

    if text[0] in _FORBIDDEN_LEADING:
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unsupported_yaml_feature')

    if text == 'true':
        return True
    if text == 'false':
        return False
    if text == 'null':
        return None

    lower = text.lower()
    if lower in ('true', 'false', 'null') or lower in _AMBIGUOUS_WORDS:
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='silent_coercion')

    if _DATE_LIKE_RE.fullmatch(text):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='implicit_date')
    if _SEXAGESIMAL_RE.fullmatch(text):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='silent_coercion')
    if _INT_RE.fullmatch(text):
        try:
            return int(text)
        except ValueError:
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_syntax') from None
    if _FLOAT_RE.fullmatch(text):
        val = float(text)
        if not math.isfinite(val):
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='silent_coercion')
        return val
    if _NUMERIC_TRAP_RE.fullmatch(text):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='silent_coercion')

    if text.startswith('-'):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='invalid_syntax')

    if (
        any(ch in _FORBIDDEN_PLAIN_CHARS for ch in text)
        or ': ' in text
        or text.endswith(':')
        or '$(' in text
        or '${' in text
    ):
        raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='unsupported_yaml_feature')
    return text


def _is_seq_line(text: str) -> bool:
    return text == '-' or text.startswith('- ')


class _BlockParser:
    def __init__(
        self,
        lines: list[_Line],
        *,
        hook: Callable[[list[tuple[str, Any]]], Any],
        max_depth: int,
    ):
        self.lines = lines
        self.pos = 0
        self.hook = hook
        self.max_depth = max_depth

    def parse_root(self) -> Any:
        first = self.lines[0]
        if first.indent != 0:
            raise WorkspaceYamlError('invalid_yaml', line=first.lineno, reason='invalid_indentation')
        if _is_seq_line(first.text) or _split_mapping_entry(first.text, first.lineno) is None:
            raise WorkspaceYamlError('invalid_yaml', line=first.lineno, reason='invalid_document')
        doc = self._parse_mapping(expected_indent=0, depth=0)
        if self.pos != len(self.lines):
            raise WorkspaceYamlError(
                'invalid_yaml', line=self.lines[self.pos].lineno, reason='invalid_indentation'
            )
        return doc

    def _parse_mapping(
        self,
        expected_indent: int,
        depth: int,
        first_pair: tuple[str, Any] | None = None,
        first_lineno: int | None = None,
    ) -> Any:
        if depth > self.max_depth:
            lineno = first_lineno or (self.lines[self.pos].lineno if self.pos < len(self.lines) else self.lines[-1].lineno)
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='max_depth_exceeded')
        pairs: list[tuple[str, Any]] = []
        if first_pair is not None:
            pairs.append(first_pair)
        while self.pos < len(self.lines):
            line = self.lines[self.pos]
            if line.indent < expected_indent:
                break
            if line.indent > expected_indent:
                raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='invalid_indentation')
            if _is_seq_line(line.text):
                raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='invalid_nesting')
            entry = _split_mapping_entry(line.text, line.lineno)
            if entry is None:
                raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='invalid_syntax')
            key, raw_val = entry
            self.pos += 1
            val = self._parse_value(raw_val, parent_indent=expected_indent, line=line, depth=depth + 1)
            pairs.append((key, val))
        return self.hook(pairs)

    def _parse_value(self, raw_val: str, *, parent_indent: int, line: _Line, depth: int) -> Any:
        if depth > self.max_depth:
            raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='max_depth_exceeded')
        if raw_val != '':
            val = _parse_scalar(raw_val, line.lineno)
            if self.pos < len(self.lines) and self.lines[self.pos].indent > parent_indent:
                raise WorkspaceYamlError(
                    'invalid_yaml', line=self.lines[self.pos].lineno, reason='invalid_indentation'
                )
            return val

        if self.pos >= len(self.lines):
            raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='missing_value')
        nxt = self.lines[self.pos]
        if nxt.indent < parent_indent:
            raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='missing_value')
        if nxt.indent == parent_indent:
            if not _is_seq_line(nxt.text):
                raise WorkspaceYamlError('invalid_yaml', line=nxt.lineno, reason='missing_value')
            return self._parse_sequence(expected_indent=nxt.indent, depth=depth)
        if _is_seq_line(nxt.text):
            return self._parse_sequence(expected_indent=nxt.indent, depth=depth)
        if _split_mapping_entry(nxt.text, nxt.lineno) is not None:
            return self._parse_mapping(expected_indent=nxt.indent, depth=depth)
        raise WorkspaceYamlError('invalid_yaml', line=nxt.lineno, reason='invalid_nesting')

    def _parse_sequence(self, expected_indent: int, depth: int) -> list[Any]:
        if depth > self.max_depth:
            lineno = self.lines[self.pos].lineno if self.pos < len(self.lines) else self.lines[-1].lineno
            raise WorkspaceYamlError('invalid_yaml', line=lineno, reason='max_depth_exceeded')
        items: list[Any] = []
        while self.pos < len(self.lines):
            line = self.lines[self.pos]
            if line.indent < expected_indent:
                break
            if line.indent > expected_indent:
                raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='invalid_indentation')
            if not _is_seq_line(line.text):
                break
            self.pos += 1
            if depth + 1 > self.max_depth:
                raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='max_depth_exceeded')
            after_dash = line.text[1:]
            if after_dash == '':
                if self.pos >= len(self.lines) or self.lines[self.pos].indent <= expected_indent:
                    raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='missing_value')
                nxt = self.lines[self.pos]
                if _is_seq_line(nxt.text):
                    items.append(self._parse_sequence(expected_indent=nxt.indent, depth=depth + 1))
                elif _split_mapping_entry(nxt.text, nxt.lineno) is not None:
                    items.append(self._parse_mapping(expected_indent=nxt.indent, depth=depth + 1))
                else:
                    raise WorkspaceYamlError('invalid_yaml', line=nxt.lineno, reason='invalid_nesting')
                continue

            stripped = after_dash.lstrip(' ')
            item_col = expected_indent + 1 + (len(after_dash) - len(stripped))
            if _is_seq_line(stripped):
                raise WorkspaceYamlError('invalid_yaml', line=line.lineno, reason='unsupported_yaml_feature')
            entry = _split_mapping_entry(stripped, line.lineno)
            if entry is not None:
                key, raw_val = entry
                first_val = self._parse_value(raw_val, parent_indent=item_col, line=line, depth=depth + 2)
                items.append(
                    self._parse_mapping(
                        expected_indent=item_col,
                        depth=depth + 1,
                        first_pair=(key, first_val),
                        first_lineno=line.lineno,
                    )
                )
            else:
                scalar = _parse_scalar(stripped, line.lineno)
                if self.pos < len(self.lines) and self.lines[self.pos].indent > expected_indent:
                    raise WorkspaceYamlError(
                        'invalid_yaml', line=self.lines[self.pos].lineno, reason='invalid_indentation'
                    )
                items.append(scalar)
        return items


def loads_yaml_with_comments(
    raw: bytes | str,
    *,
    object_pairs_hook: Callable[[list[tuple[str, Any]]], Any] = dict,
    max_bytes: int = MAX_BYTES,
    max_depth: int = MAX_DEPTH,
) -> tuple[Any, list[str]]:
    """Parse restricted block YAML into Python objects and extracted comments."""
    text = _decode_and_screen_raw(raw, max_bytes=max_bytes)
    lines, comments = _tokenize_lines(text)
    doc = _BlockParser(lines, hook=object_pairs_hook, max_depth=max_depth).parse_root()
    return doc, comments


def loads_yaml(
    raw: bytes | str,
    *,
    object_pairs_hook: Callable[[list[tuple[str, Any]]], Any] = dict,
    max_bytes: int = MAX_BYTES,
    max_depth: int = MAX_DEPTH,
) -> Any:
    """Parse restricted block YAML into Python objects."""
    doc, _ = loads_yaml_with_comments(
        raw,
        object_pairs_hook=object_pairs_hook,
        max_bytes=max_bytes,
        max_depth=max_depth,
    )
    return doc


#: Persian parts the letters of a word with this sign. The reader above refuses it, because it can hide something in a
#: file of a stranger.
_PART, _PART_NAME = '\u200c', '&zwnj;'


def loads_own_texts(raw: bytes, **options: Any) -> Any:
    """The same reader for the texts of this project, in which a Persian word may hold its sign."""
    def back(item: Any) -> Any:
        if isinstance(item, dict):
            return {key: back(value) for key, value in item.items()}
        if isinstance(item, list):
            return [back(value) for value in item]
        return item.replace(_PART_NAME, _PART) if isinstance(item, str) else item
    return back(loads_yaml(raw.replace(_PART.encode(), _PART_NAME.encode()), **options))
