"""Corporate PAC review, route selection and an opt-in single-service status check."""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, field
import hashlib
import hmac
import ipaddress
import os
from pathlib import Path
import re
import stat
import json
from urllib.parse import urlsplit

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.held import patiently


MAX_PAC_BYTES = 64 * 1024
MAX_LINES = 2000
MAX_TOKENS = 4096
MAX_AST_NODES = 1024
MAX_NESTING_DEPTH = 16
MAX_STATEMENTS = 512
MAX_DECLARATIONS = 64
MAX_STRING_LEN = 512
MAX_PATTERN_LEN = 256
MAX_PATTERN_WILDCARDS = 16
MAX_URL_LEN = 2048
MAX_BATCH_URLS = 256
MAX_APPROVED_PROXIES = 64
MAX_EVAL_STEPS = 1024

_DNS_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_PORT_RE = re.compile(r'[1-9][0-9]{0,4}')
_SHA256_RE = re.compile(r'[a-fA-F0-9]{64}')
_IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

_KEYWORDS = frozenset({'function', 'if', 'else', 'return', 'var', 'const', 'true', 'false'})
_RESERVED_WORDS = _KEYWORDS | frozenset({
    'break', 'case', 'catch', 'class', 'continue', 'debugger', 'default', 'delete',
    'do', 'enum', 'export', 'extends', 'finally', 'for', 'import', 'in', 'instanceof',
    'let', 'new', 'null', 'super', 'switch', 'this', 'throw', 'try', 'typeof',
    'undefined', 'void', 'while', 'with', 'yield', 'await', 'async',
    'arguments', 'Infinity', 'NaN', '__proto__',
})
_BUILTIN_ARITIES = {
    'isPlainHostName': 1,
    'dnsDomainIs': 2,
    'shExpMatch': 2,
    'localHostOrDomainIs': 2,
}
_PROTECTED_NAMES = frozenset(_BUILTIN_ARITIES) | {'FindProxyForURL', 'eval'}
_BIDI_OR_LINE_SEPARATORS = frozenset({
    '\u200e', '\u200f',
    '\u202a', '\u202b', '\u202c', '\u202d', '\u202e',
    '\u2066', '\u2067', '\u2068', '\u2069',
    '\u2028', '\u2029',
})


class CorporatePACError(ValueError):
    """Stable error code that never exposes paths, URLs, credentials, or PAC source."""

    def __init__(self, code: str, *, rule_line: int | None = None, pac_sha256: str | None = None):
        self.code = code
        self.rule_line = rule_line
        self.pac_sha256 = pac_sha256
        super().__init__(code)


@dataclass(frozen=True)
class PACPolicy:
    """Explicit administrator-approved PAC application contract."""

    path: str | Path
    confirm_sha256: str
    approved_proxies: tuple[str, ...] = ()
    allow_direct: bool = False


@dataclass(frozen=True)
class RouteSelection:
    """Result of reviewing or selecting a single corporate PAC route."""

    ok: bool
    decision: str
    code: str
    applied: bool
    pac_sha256: str | None = None
    rule_line: int | None = None
    condition_lines: tuple[int, ...] = ()
    upstream_scheme: str | None = None
    upstream_sha256: str | None = None
    proxy_approved: bool | None = None
    _upstream: str | None = field(default=None, repr=False)

    @property
    def verified_upstream(self) -> str | None:
        if self.ok and self.applied and self.decision == 'proxy' and self.proxy_approved is True:
            return self._upstream
        return None

    def to_report(self, *, reveal_proxy: bool = False) -> dict:
        report: dict[str, object] = {
            'ok': self.ok,
            'decision': self.decision,
            'code': self.code,
            'applied': self.applied,
            'target_redacted': True,
            'fallback_disabled': True,
        }
        if self.pac_sha256 is not None:
            report['pac_sha256'] = self.pac_sha256
        if self.rule_line is not None:
            report['rule_line'] = self.rule_line
        if self.condition_lines:
            report['condition_lines'] = list(self.condition_lines)
        if self.decision == 'proxy':
            can_reveal = reveal_proxy is True and self.verified_upstream is not None
            report['upstream_scheme'] = self.upstream_scheme
            report['upstream_sha256'] = self.upstream_sha256
            report['proxy_approved'] = bool(self.proxy_approved)
            report['proxy_redacted'] = not can_reveal
            if can_reveal:
                report['proxy'] = self._upstream
        return report


def _is_valid_dns_host(host: str, *, allow_leading_dot: bool = False) -> bool:
    if not host or not host.isascii() or len(host) > 253:
        return False
    target = host[1:] if (allow_leading_dot and host.startswith('.')) else host
    if not target or target.startswith('.') or target.endswith('.'):
        return False
    labels = target.lower().split('.')
    return all(_DNS_LABEL.fullmatch(label) for label in labels)


def _canonical_host_and_port(netloc: str, *, require_port: bool, error_code: str) -> tuple[str, str, int | None]:
    if not netloc or '@' in netloc or '%' in netloc or not netloc.isascii():
        raise CorporatePACError(error_code)
    port_text: str | None = None
    if netloc.startswith('['):
        end = netloc.find(']')
        if end <= 1:
            raise CorporatePACError(error_code)
        host_raw = netloc[1:end]
        rest = netloc[end + 1:]
        if rest:
            if not rest.startswith(':'):
                raise CorporatePACError(error_code)
            port_text = rest[1:]
        try:
            addr = ipaddress.IPv6Address(host_raw)
        except ValueError:
            raise CorporatePACError(error_code) from None
        host = str(addr)
        canonical_host = f'[{host}]'
    else:
        if '[' in netloc or ']' in netloc or netloc.count(':') > 1:
            raise CorporatePACError(error_code)
        if ':' in netloc:
            host_raw, port_text = netloc.split(':', 1)
        else:
            host_raw = netloc
        if not host_raw or not host_raw.isascii():
            raise CorporatePACError(error_code)
        try:
            addr = ipaddress.IPv4Address(host_raw)
        except ValueError:
            # Some URL stacks reinterpret a numeric last label as a legacy
            # IPv4 literal. Never classify such a spelling as a plain hostname.
            last = host_raw.rsplit('.', 1)[-1]
            if not _is_valid_dns_host(host_raw) or re.fullmatch(r'[0-9]+|0[xX][a-fA-F0-9]*', last):
                raise CorporatePACError(error_code)
            host = host_raw.lower()
        else:
            if str(addr) != host_raw:
                raise CorporatePACError(error_code)
            host = str(addr)
        canonical_host = host

    if port_text is None:
        if require_port:
            raise CorporatePACError(error_code)
        return host, canonical_host, None

    if not _PORT_RE.fullmatch(port_text):
        raise CorporatePACError(error_code)
    port = int(port_text)
    if not 1 <= port <= 65535:
        raise CorporatePACError(error_code)
    return host, f'{canonical_host}:{port}', port


def _parse_target_url(url: object) -> tuple[str, str]:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LEN:
        raise CorporatePACError('invalid_url')
    if any(ord(ch) <= 32 or ord(ch) >= 127 for ch in url) or '\\' in url or '://' not in url:
        raise CorporatePACError('invalid_url')
    try:
        parts = urlsplit(url)
    except ValueError:
        raise CorporatePACError('invalid_url') from None
    scheme = parts.scheme.lower()
    if scheme not in ('http', 'https'):
        raise CorporatePACError('unsupported_url_scheme')
    if parts.username is not None or parts.password is not None or '@' in parts.netloc:
        raise CorporatePACError('url_credentials_forbidden')
    host, canonical_netloc, _ = _canonical_host_and_port(
        parts.netloc,
        require_port=False,
        error_code='invalid_url',
    )
    path = parts.path or '/'
    if re.search(r'%(?![a-fA-F0-9]{2})', path + parts.query) or any(
        re.fullmatch(r'(?i)(?:[.]|%2e){1,2}', segment) for segment in path.split('/')
    ):
        raise CorporatePACError('invalid_url')
    query = f'?{parts.query}' if '?' in url.partition('#')[0] else ''
    return f'{scheme}://{canonical_netloc}{path}{query}', host


def _parse_proxy_uri(value: object) -> tuple[str, str, str, int]:
    if not isinstance(value, str) or not value or len(value) > MAX_STRING_LEN:
        raise CorporatePACError('invalid_approved_proxy')
    if any(ord(ch) <= 32 or ord(ch) >= 127 for ch in value) or '\\' in value or '://' not in value:
        raise CorporatePACError('invalid_approved_proxy')
    try:
        parts = urlsplit(value)
    except ValueError:
        raise CorporatePACError('invalid_approved_proxy') from None
    scheme = parts.scheme.lower()
    if scheme not in ('http', 'https'):
        raise CorporatePACError('invalid_approved_proxy')
    if parts.username is not None or parts.password is not None or '@' in parts.netloc:
        raise CorporatePACError('proxy_credentials_forbidden')
    if parts.path not in ('', '/') or '?' in value or '#' in value:
        raise CorporatePACError('invalid_approved_proxy')
    host, canonical_netloc, port = _canonical_host_and_port(
        parts.netloc,
        require_port=True,
        error_code='invalid_approved_proxy',
    )
    assert port is not None
    return f'{scheme}://{canonical_netloc}', scheme, host, port


def _normalize_approved_proxies(approved_proxies: object) -> frozenset[str] | None:
    if approved_proxies is None:
        return None
    if isinstance(approved_proxies, (str, bytes)) or not isinstance(approved_proxies, Sequence):
        raise CorporatePACError('invalid_approved_proxy')
    if len(approved_proxies) > MAX_APPROVED_PROXIES:
        raise CorporatePACError('too_many_approved_proxies')
    return frozenset(_parse_proxy_uri(item)[0] for item in approved_proxies)


def _read_local_bytes(path: object, kind: str, *, limit: int = MAX_PAC_BYTES) -> bytes:
    if not isinstance(path, (str, Path)):
        raise CorporatePACError(f'local_{kind}_required')
    text = str(path)
    if not text or text.startswith(('//', '\\\\')) or not Path(path).is_absolute():
        raise CorporatePACError(f'local_{kind}_required')
    try:
        resolved = corporate_bundle.local_path(path)
    except (TypeError, ValueError):
        raise CorporatePACError(f'local_{kind}_required') from None
    except OSError:
        raise CorporatePACError(f'{kind}_unavailable') from None

    try:
        def _once():
            before = resolved.lstat()
            if not stat.S_ISREG(before.st_mode):
                raise CorporatePACError(f'local_{kind}_required')
            if before.st_size == 0:
                raise CorporatePACError(f'{kind}_empty')
            if before.st_size > limit:
                raise CorporatePACError(f'{kind}_too_large')
            flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
            with os.fdopen(os.open(resolved, flags), 'rb') as stream:
                opened = os.fstat(stream.fileno())
                if not os.path.samestat(before, opened):
                    raise CorporatePACError(f'{kind}_changed')
                raw = stream.read(limit + 1)
                after = os.fstat(stream.fileno())
                if (len(raw) != before.st_size or after.st_size != before.st_size
                        or before.st_mtime_ns != after.st_mtime_ns or opened.st_ctime_ns != after.st_ctime_ns
                        or not os.path.samestat(before, resolved.lstat())):
                    raise CorporatePACError(f'{kind}_changed')
                return raw
        raw = patiently(_once)
    except CorporatePACError:
        raise
    except (OSError, ValueError):
        raise CorporatePACError(f'{kind}_unavailable') from None

    return raw


def _decode_pac(raw: bytes, pac_sha256: str) -> str:
    try:
        decoded = raw.decode('utf-8', 'strict')
    except UnicodeDecodeError:
        raise CorporatePACError('pac_invalid_encoding', pac_sha256=pac_sha256) from None

    if decoded.startswith('\ufeff'):
        decoded = decoded[1:]
    if '\x00' in decoded or any(ch in _BIDI_OR_LINE_SEPARATORS for ch in decoded):
        raise CorporatePACError('invalid_pac_syntax', pac_sha256=pac_sha256)
    return decoded.replace('\r\n', '\n').replace('\r', '\n')


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    line: int
    had_newline_before: bool


def _tokenize(source: str, pac_sha256: str) -> list[_Token]:
    lines = source.split('\n')
    if len(lines) > MAX_LINES:
        raise CorporatePACError('pac_too_many_lines', pac_sha256=pac_sha256)

    tokens: list[_Token] = []
    n = len(source)
    pos = 0
    line = 1
    had_newline = False

    def fail(code: str, err_line: int | None = None) -> CorporatePACError:
        return CorporatePACError(code, rule_line=err_line or line, pac_sha256=pac_sha256)

    while pos < n:
        ch = source[pos]
        if ch == '\n':
            line += 1
            had_newline = True
            pos += 1
            continue
        if ch in (' ', '\t'):
            pos += 1
            continue
        if ord(ch) < 32 or ord(ch) == 127:
            raise fail('invalid_pac_syntax')

        if ch == '/':
            if pos + 1 < n and source[pos + 1] == '/':
                pos += 2
                while pos < n and source[pos] != '\n':
                    if ord(source[pos]) < 32 or ord(source[pos]) == 127:
                        raise fail('invalid_pac_syntax')
                    pos += 1
                continue
            if pos + 1 < n and source[pos + 1] == '*':
                start_line = line
                pos += 2
                closed = False
                while pos + 1 < n:
                    cur = source[pos]
                    if cur == '*' and source[pos + 1] == '/':
                        pos += 2
                        closed = True
                        break
                    if cur == '\n':
                        line += 1
                        had_newline = True
                    elif ord(cur) < 32 or ord(cur) == 127:
                        raise fail('invalid_pac_syntax', start_line)
                    pos += 1
                if not closed:
                    raise fail('invalid_pac_syntax', start_line)
                continue
            raise fail('unsupported_pac_syntax')

        if ch in ('"', "'"):
            quote = ch
            pos += 1
            chars: list[str] = []
            closed = False
            while pos < n:
                cur = source[pos]
                if cur == quote:
                    pos += 1
                    closed = True
                    break
                if cur == '\n' or ord(cur) < 32 or ord(cur) == 127:
                    raise fail('invalid_pac_syntax')
                if cur == '\\':
                    pos += 1
                    if pos >= n:
                        raise fail('invalid_pac_syntax')
                    esc = source[pos]
                    if esc in ('\\', '"', "'", '/'):
                        chars.append(esc)
                    else:
                        raise fail('unsupported_pac_syntax')
                else:
                    chars.append(cur)
                if len(chars) > MAX_STRING_LEN:
                    raise fail('pac_string_too_long')
                pos += 1
            if not closed:
                raise fail('invalid_pac_syntax')
            tokens.append(_Token('STRING', ''.join(chars), line, had_newline))
            had_newline = False
        elif source.startswith(('===', '!=='), pos):
            op = source[pos:pos + 3]
            tokens.append(_Token('OP', op, line, had_newline))
            had_newline = False
            pos += 3
        elif source.startswith(('==', '!=', '&&', '||'), pos):
            op = source[pos:pos + 2]
            tokens.append(_Token('OP', op, line, had_newline))
            had_newline = False
            pos += 2
        elif ch in ('(', ')', '{', '}', ';', ',', '=', '!'):
            kind = 'OP' if ch == '!' else ch
            tokens.append(_Token(kind, ch, line, had_newline))
            had_newline = False
            pos += 1
        elif ch.isascii() and (ch.isalpha() or ch == '_'):
            end = pos + 1
            while end < n and source[end].isascii() and (source[end].isalnum() or source[end] == '_'):
                end += 1
            word = source[pos:end]
            if not _IDENT_RE.fullmatch(word):
                raise fail('invalid_pac_syntax')
            if word in _KEYWORDS:
                tokens.append(_Token(word.upper(), word, line, had_newline))
            elif word in _RESERVED_WORDS:
                raise fail('unsupported_pac_syntax')
            else:
                tokens.append(_Token('IDENT', word, line, had_newline))
            had_newline = False
            pos = end
        else:
            raise fail('unsupported_pac_syntax')

        if len(tokens) > MAX_TOKENS:
            raise fail('pac_too_many_tokens')

    tokens.append(_Token('EOF', '', line, had_newline))
    return tokens


@dataclass(frozen=True)
class _StrLiteral:
    value: str
    line: int


@dataclass(frozen=True)
class _Ident:
    name: str
    line: int


@dataclass(frozen=True)
class _BoolLiteral:
    value: bool
    line: int


@dataclass(frozen=True)
class _CallExpr:
    name: str
    args: tuple[_StrLiteral | _Ident, ...]
    line: int


@dataclass(frozen=True)
class _EqExpr:
    op: str
    left: _StrLiteral | _Ident
    right: _StrLiteral | _Ident
    line: int


@dataclass(frozen=True)
class _NotExpr:
    operand: object
    line: int


@dataclass(frozen=True)
class _LogicalExpr:
    op: str
    left: object
    right: object
    line: int


@dataclass(frozen=True)
class _ConstDecl:
    name: str
    value: str
    line: int


@dataclass(frozen=True)
class _ReturnStmt:
    value: _StrLiteral | _Ident
    line: int


@dataclass(frozen=True)
class _IfStmt:
    condition: object
    then_branch: tuple[object, ...]
    else_branch: tuple[object, ...] | None
    line: int


@dataclass(frozen=True)
class _Program:
    consts: dict[str, str]
    params: tuple[str, ...]
    body: tuple[object, ...]


class _Parser:
    def __init__(self, tokens: list[_Token], pac_sha256: str):
        self.tokens = tokens
        self.pac_sha256 = pac_sha256
        self.pos = 0
        self.nodes = 0
        self.statements = 0
        self.declarations = 0

    def _cur(self) -> _Token:
        return self.tokens[self.pos]

    def _peek(self, offset: int = 1) -> _Token:
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def _error(self, code: str, tok: _Token | None = None) -> CorporatePACError:
        target = tok or self._cur()
        return CorporatePACError(code, rule_line=target.line, pac_sha256=self.pac_sha256)

    def _bump_node(self, tok: _Token) -> None:
        self.nodes += 1
        if self.nodes > MAX_AST_NODES:
            raise self._error('pac_too_complex', tok)

    def _expect(self, kind: str, code: str = 'invalid_pac_syntax') -> _Token:
        tok = self._cur()
        if tok.kind != kind:
            raise self._error(code, tok)
        self.pos += 1
        return tok

    def _check_depth(self, depth: int, tok: _Token) -> None:
        if depth > MAX_NESTING_DEPTH:
            raise self._error('pac_nesting_too_deep', tok)

    def parse(self) -> _Program:
        consts: dict[str, str] = {}
        while self._cur().kind in ('VAR', 'CONST'):
            decl = self._parse_const_decl()
            if decl.name in consts or decl.name in _PROTECTED_NAMES:
                raise CorporatePACError('duplicate_identifier', rule_line=decl.line, pac_sha256=self.pac_sha256)
            consts[decl.name] = decl.value

        func_tok = self._cur()
        if func_tok.kind != 'FUNCTION':
            raise self._error('missing_find_proxy_for_url', func_tok)
        self.pos += 1
        name_tok = self._expect('IDENT', 'missing_find_proxy_for_url')
        if name_tok.value != 'FindProxyForURL':
            raise self._error('unsupported_pac_syntax', name_tok)
        self._expect('(')

        params: list[str] = []
        if self._cur().kind != ')':
            while True:
                p_tok = self._expect('IDENT')
                if p_tok.value in params or p_tok.value in consts or p_tok.value in _PROTECTED_NAMES:
                    raise self._error('duplicate_identifier', p_tok)
                params.append(p_tok.value)
                if len(params) > 2:
                    raise self._error('unsupported_pac_syntax', p_tok)
                if self._cur().kind == ',':
                    self.pos += 1
                    continue
                break
        self._expect(')')
        self._expect('{')

        while self._cur().kind in ('VAR', 'CONST'):
            decl = self._parse_const_decl()
            if decl.name in consts or decl.name in params or decl.name in _PROTECTED_NAMES:
                raise CorporatePACError('duplicate_identifier', rule_line=decl.line, pac_sha256=self.pac_sha256)
            consts[decl.name] = decl.value

        body: list[object] = []
        while self._cur().kind != '}':
            if self._cur().kind == 'EOF':
                raise self._error('invalid_pac_syntax')
            body.append(self._parse_stmt(depth=1))
        self._expect('}')

        if self._cur().kind != 'EOF':
            raise self._error('unsupported_pac_syntax')

        return _Program(consts=consts, params=tuple(params), body=tuple(body))

    def _parse_const_decl(self) -> _ConstDecl:
        kw = self._cur()
        self.pos += 1
        self.declarations += 1
        if self.declarations > MAX_DECLARATIONS:
            raise self._error('pac_too_complex', kw)
        name_tok = self._expect('IDENT')
        self._expect('=')
        val_tok = self._expect('STRING', 'unsupported_pac_syntax')
        self._expect(';')
        self._bump_node(kw)
        return _ConstDecl(name=name_tok.value, value=val_tok.value, line=kw.line)

    def _parse_stmt(self, depth: int) -> object:
        self._check_depth(depth, self._cur())
        tok = self._cur()
        self.statements += 1
        if self.statements > MAX_STATEMENTS:
            raise self._error('pac_too_complex', tok)
        if tok.kind == 'IF':
            return self._parse_if(depth)
        if tok.kind == 'RETURN':
            return self._parse_return()
        if tok.kind in ('VAR', 'CONST'):
            raise self._error('unsupported_pac_syntax', tok)
        raise self._error('unsupported_pac_syntax', tok)

    def _parse_block_or_single(self, depth: int, *, allow_if: bool) -> tuple[object, ...]:
        self._check_depth(depth, self._cur())
        if self._cur().kind == '{':
            self.pos += 1
            items: list[object] = []
            while self._cur().kind != '}':
                if self._cur().kind == 'EOF':
                    raise self._error('invalid_pac_syntax')
                items.append(self._parse_stmt(depth + 1))
            self._expect('}')
            return tuple(items)
        if self._cur().kind == 'RETURN':
            return (self._parse_stmt(depth),)
        if allow_if and self._cur().kind == 'IF':
            return (self._parse_stmt(depth),)
        raise self._error('unsupported_pac_syntax')

    def _parse_if(self, depth: int) -> _IfStmt:
        if_tok = self._expect('IF')
        self._bump_node(if_tok)
        self._expect('(')
        cond = self._parse_or(depth + 1)
        self._expect(')')
        # Unbraced nested `if` in the `then` branch is forbidden to eliminate dangling-else ambiguity.
        then_branch = self._parse_block_or_single(depth + 1, allow_if=False)
        else_branch: tuple[object, ...] | None = None
        if self._cur().kind == 'ELSE':
            self.pos += 1
            else_branch = self._parse_block_or_single(depth + 1, allow_if=True)
        return _IfStmt(condition=cond, then_branch=then_branch, else_branch=else_branch, line=if_tok.line)

    def _parse_return(self) -> _ReturnStmt:
        ret_tok = self._expect('RETURN')
        self._bump_node(ret_tok)
        val_tok = self._cur()
        if val_tok.had_newline_before:
            raise self._error('ambiguous_return', val_tok)
        if val_tok.kind == 'STRING':
            self.pos += 1
            expr: _StrLiteral | _Ident = _StrLiteral(val_tok.value, val_tok.line)
        elif val_tok.kind == 'IDENT':
            self.pos += 1
            expr = _Ident(val_tok.value, val_tok.line)
        else:
            raise self._error('untrusted_return_expression', val_tok)
        self._bump_node(val_tok)
        if self._cur().kind == ';':
            self.pos += 1
        elif self._cur().kind != '}':
            raise self._error('invalid_pac_syntax')
        return _ReturnStmt(value=expr, line=ret_tok.line)

    def _parse_or(self, depth: int) -> object:
        self._check_depth(depth, self._cur())
        left = self._parse_and(depth + 1)
        while self._cur().kind == 'OP' and self._cur().value == '||':
            op_tok = self._cur()
            self.pos += 1
            self._bump_node(op_tok)
            right = self._parse_and(depth + 1)
            left = _LogicalExpr('||', left, right, op_tok.line)
        return left

    def _parse_and(self, depth: int) -> object:
        self._check_depth(depth, self._cur())
        left = self._parse_not(depth + 1)
        while self._cur().kind == 'OP' and self._cur().value == '&&':
            op_tok = self._cur()
            self.pos += 1
            self._bump_node(op_tok)
            right = self._parse_not(depth + 1)
            left = _LogicalExpr('&&', left, right, op_tok.line)
        return left

    def _parse_not(self, depth: int) -> object:
        self._check_depth(depth, self._cur())
        if self._cur().kind == 'OP' and self._cur().value == '!':
            op_tok = self._cur()
            self.pos += 1
            self._bump_node(op_tok)
            # In JS unary ! binds tighter than equality. Our dialect has no
            # boolean-to-string coercions. Only !(a === b) negates equality.
            grouped = self._cur().kind == '('
            operand = self._parse_not(depth + 1)
            if isinstance(operand, _EqExpr) and not grouped:
                raise self._error('unsupported_pac_syntax', op_tok)
            return _NotExpr(operand, op_tok.line)
        return self._parse_primary(depth + 1)

    def _parse_str_atom(self) -> _StrLiteral | _Ident:
        tok = self._cur()
        self._bump_node(tok)
        if tok.kind == 'STRING':
            self.pos += 1
            return _StrLiteral(tok.value, tok.line)
        if tok.kind == 'IDENT':
            self.pos += 1
            if self._cur().kind == '(':
                raise self._error('unsupported_pac_syntax', self._cur())
            return _Ident(tok.value, tok.line)
        raise self._error('unsupported_pac_syntax', tok)

    def _parse_primary(self, depth: int) -> object:
        self._check_depth(depth, self._cur())
        tok = self._cur()
        if tok.kind == '(':
            self.pos += 1
            expr = self._parse_or(depth + 1)
            self._expect(')')
            return expr
        if tok.kind in ('TRUE', 'FALSE'):
            self.pos += 1
            self._bump_node(tok)
            return _BoolLiteral(tok.kind == 'TRUE', tok.line)
        if tok.kind == 'IDENT' and self._peek().kind == '(':
            name = tok.value
            self.pos += 2
            self._bump_node(tok)
            args: list[_StrLiteral | _Ident] = []
            if self._cur().kind != ')':
                while True:
                    args.append(self._parse_str_atom())
                    if self._cur().kind == ',':
                        self.pos += 1
                        continue
                    break
            self._expect(')')
            return _CallExpr(name=name, args=tuple(args), line=tok.line)
        if tok.kind in ('STRING', 'IDENT'):
            left = self._parse_str_atom()
            op_tok = self._cur()
            if op_tok.kind == 'OP' and op_tok.value in ('==', '!=', '===', '!=='):
                self.pos += 1
                self._bump_node(op_tok)
                right = self._parse_str_atom()
                if self._cur().kind == 'OP' and self._cur().value in ('==', '!=', '===', '!=='):
                    raise self._error('unsupported_pac_syntax', self._cur())
                return _EqExpr(op=op_tok.value, left=left, right=right, line=op_tok.line)
            raise self._error('unsupported_pac_syntax', tok)
        raise self._error('unsupported_pac_syntax', tok)


def _validate_program(program: _Program, pac_sha256: str, *, only_proxy: str | None = None,
                      host_only: bool = False, allow_direct: bool = False) -> None:
    consts = program.consts
    params = frozenset(program.params)

    def resolve_const(node: _StrLiteral | _Ident) -> str | None:
        if isinstance(node, _StrLiteral):
            return node.value
        return consts.get(node.name)

    def check_str_atom(node: _StrLiteral | _Ident) -> None:
        # CONNECT exposes no path. Reject even an unreachable test of the URL,
        # regardless of the name used for the first parameter.
        if host_only and isinstance(node, _Ident) and program.params and node.name == program.params[0]:
            raise CorporatePACError('pac_url_condition_forbidden', rule_line=node.line, pac_sha256=pac_sha256)
        if isinstance(node, _Ident) and node.name not in consts and node.name not in params:
            raise CorporatePACError('unknown_identifier', rule_line=node.line, pac_sha256=pac_sha256)

    def check_expr(expr: object) -> None:
        if isinstance(expr, _BoolLiteral):
            return
        if isinstance(expr, _NotExpr):
            check_expr(expr.operand)
            return
        if isinstance(expr, _LogicalExpr):
            check_expr(expr.left)
            check_expr(expr.right)
            return
        if isinstance(expr, _EqExpr):
            check_str_atom(expr.left)
            check_str_atom(expr.right)
            return
        if isinstance(expr, _CallExpr):
            arity = _BUILTIN_ARITIES.get(expr.name)
            if arity is None:
                raise CorporatePACError('unsupported_function', rule_line=expr.line, pac_sha256=pac_sha256)
            if len(expr.args) != arity:
                raise CorporatePACError('invalid_function_arity', rule_line=expr.line, pac_sha256=pac_sha256)
            for arg in expr.args:
                check_str_atom(arg)
            if expr.name != 'shExpMatch' and (
                len(program.params) != 2 or not isinstance(expr.args[0], _Ident)
                or expr.args[0].name != program.params[1]
            ):
                raise CorporatePACError('unsupported_pac_syntax', rule_line=expr.line, pac_sha256=pac_sha256)
            if expr.name in ('dnsDomainIs', 'localHostOrDomainIs', 'shExpMatch'):
                pattern = resolve_const(expr.args[1])
                if pattern is None:
                    raise CorporatePACError('dynamic_pattern_forbidden', rule_line=expr.line, pac_sha256=pac_sha256)
                if expr.name == 'dnsDomainIs':
                    if not _is_valid_dns_host(pattern, allow_leading_dot=True):
                        raise CorporatePACError('invalid_domain_pattern', rule_line=expr.line, pac_sha256=pac_sha256)
                elif expr.name == 'localHostOrDomainIs':
                    if not _is_valid_dns_host(pattern, allow_leading_dot=False):
                        raise CorporatePACError('invalid_domain_pattern', rule_line=expr.line, pac_sha256=pac_sha256)
                else:
                    if any(ch in pattern for ch in '[]\\'):
                        raise CorporatePACError('unsupported_pac_syntax', rule_line=expr.line, pac_sha256=pac_sha256)
                    if len(pattern) > MAX_PATTERN_LEN or pattern.count('*') > MAX_PATTERN_WILDCARDS:
                        raise CorporatePACError('pattern_too_complex', rule_line=expr.line, pac_sha256=pac_sha256)
            return
        raise CorporatePACError('unsupported_pac_syntax', pac_sha256=pac_sha256)

    def check_stmts(stmts: tuple[object, ...]) -> None:
        for stmt in stmts:
            if isinstance(stmt, _IfStmt):
                check_expr(stmt.condition)
                check_stmts(stmt.then_branch)
                if stmt.else_branch is not None:
                    check_stmts(stmt.else_branch)
            elif isinstance(stmt, _ReturnStmt):
                val = resolve_const(stmt.value)
                if val is None:
                    raise CorporatePACError('untrusted_return_expression', rule_line=stmt.line, pac_sha256=pac_sha256)
                # Unsupported routes invalidate the whole PAC, including dead branches.
                decision, _, upstream = _parse_pac_directive(val, rule_line=stmt.line, pac_sha256=pac_sha256)
                if only_proxy is not None and upstream != only_proxy and not (allow_direct and decision == 'direct'):
                    code = 'direct_not_allowed' if decision == 'direct' else 'proxy_not_approved'
                    raise CorporatePACError(code, rule_line=stmt.line, pac_sha256=pac_sha256)
            else:
                raise CorporatePACError('unsupported_pac_syntax', pac_sha256=pac_sha256)

    check_stmts(program.body)


def _is_ipv4_literal(host: str) -> bool:
    if ':' in host or not host:
        return False
    try:
        ipaddress.IPv4Address(host)
        return True
    except ValueError:
        return False


def _builtin_is_plain_host_name(host: str) -> bool:
    return bool(host) and '.' not in host and ':' not in host


def _builtin_dns_domain_is(host: str, domain: str) -> bool:
    h = host.lower()
    d = domain.lower()
    if not h or ':' in h or _is_ipv4_literal(h):
        return False
    if d.startswith('.'):
        return len(h) > len(d) and h.endswith(d)
    return h == d or h.endswith('.' + d)


def _builtin_local_host_or_domain_is(host: str, hostdom: str) -> bool:
    h = host.lower()
    hd = hostdom.lower()
    if not h:
        return False
    if h == hd:
        return True
    if ':' in h or _is_ipv4_literal(h):
        return False
    return '.' not in h and hd.startswith(h + '.')


def _builtin_sh_exp_match(text: str, pattern: str) -> bool:
    t_idx = 0
    p_idx = 0
    star_idx = -1
    match_idx = 0
    t_len = len(text)
    p_len = len(pattern)

    while t_idx < t_len:
        if p_idx < p_len and pattern[p_idx] == '*':
            star_idx = p_idx
            match_idx = t_idx
            p_idx += 1
        elif p_idx < p_len and (pattern[p_idx] == '?' or pattern[p_idx] == text[t_idx]):
            t_idx += 1
            p_idx += 1
        elif star_idx != -1:
            p_idx = star_idx + 1
            match_idx += 1
            t_idx = match_idx
        else:
            return False

    while p_idx < p_len and pattern[p_idx] == '*':
        p_idx += 1
    return p_idx == p_len


def _parse_pac_directive(value: str, *, rule_line: int, pac_sha256: str) -> tuple[str, str | None, str | None]:
    if not value or not value.isascii() or not value.isprintable():
        raise CorporatePACError('invalid_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)
    if ';' in value:
        raise CorporatePACError('multiple_routes_forbidden', rule_line=rule_line, pac_sha256=pac_sha256)
    parts = value.split()
    if not parts:
        raise CorporatePACError('invalid_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)

    keyword = parts[0].upper()
    if keyword == 'DIRECT':
        if len(parts) != 1:
            raise CorporatePACError('invalid_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)
        return 'direct', None, None

    if keyword in ('PROXY', 'HTTPS'):
        if len(parts) != 2:
            raise CorporatePACError('invalid_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)
        hostport = parts[1]
        if '@' in hostport:
            raise CorporatePACError('proxy_credentials_forbidden', rule_line=rule_line, pac_sha256=pac_sha256)
        if '://' in hostport or '/' in hostport or '?' in hostport or '#' in hostport:
            raise CorporatePACError('invalid_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)
        try:
            _, canonical_hostport, _ = _canonical_host_and_port(
                hostport,
                require_port=True,
                error_code='invalid_proxy_directive',
            )
        except CorporatePACError as exc:
            raise CorporatePACError(exc.code, rule_line=rule_line, pac_sha256=pac_sha256) from None
        scheme = 'http' if keyword == 'PROXY' else 'https'
        return 'proxy', scheme, f'{scheme}://{canonical_hostport}'

    if keyword in ('SOCKS', 'SOCKS4', 'SOCKS5', 'HTTP'):
        raise CorporatePACError('unsupported_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)
    raise CorporatePACError('invalid_proxy_directive', rule_line=rule_line, pac_sha256=pac_sha256)


def _evaluate(program: _Program, target_url: str, target_host: str, pac_sha256: str) -> tuple[str, int, tuple[int, ...]]:
    env: dict[str, str] = dict(program.consts)
    if len(program.params) >= 1:
        env[program.params[0]] = target_url
    if len(program.params) >= 2:
        env[program.params[1]] = target_host

    steps = 0
    condition_lines: list[int] = []

    def step(line: int) -> None:
        nonlocal steps
        steps += 1
        if steps > MAX_EVAL_STEPS:
            raise CorporatePACError('pac_eval_limit_exceeded', rule_line=line, pac_sha256=pac_sha256)

    def eval_str(node: _StrLiteral | _Ident) -> str:
        if isinstance(node, _StrLiteral):
            return node.value
        return env[node.name]

    def eval_expr(expr: object) -> bool:
        if isinstance(expr, _BoolLiteral):
            step(expr.line)
            return expr.value
        if isinstance(expr, _NotExpr):
            step(expr.line)
            return not eval_expr(expr.operand)
        if isinstance(expr, _LogicalExpr):
            step(expr.line)
            left = eval_expr(expr.left)
            if expr.op == '&&':
                return left and eval_expr(expr.right)
            return left or eval_expr(expr.right)
        if isinstance(expr, _EqExpr):
            step(expr.line)
            left_val = eval_str(expr.left)
            right_val = eval_str(expr.right)
            if expr.op in ('==', '==='):
                return left_val == right_val
            return left_val != right_val
        if isinstance(expr, _CallExpr):
            step(expr.line)
            args = [eval_str(arg) for arg in expr.args]
            if expr.name == 'isPlainHostName':
                return _builtin_is_plain_host_name(args[0])
            if expr.name == 'dnsDomainIs':
                return _builtin_dns_domain_is(args[0], args[1])
            if expr.name == 'localHostOrDomainIs':
                return _builtin_local_host_or_domain_is(args[0], args[1])
            return _builtin_sh_exp_match(args[0], args[1])
        raise CorporatePACError('unsupported_pac_syntax', pac_sha256=pac_sha256)

    def exec_stmts(stmts: tuple[object, ...]) -> tuple[str, int] | None:
        for stmt in stmts:
            if isinstance(stmt, _IfStmt):
                step(stmt.line)
                condition_lines.append(stmt.line)
                if eval_expr(stmt.condition):
                    res = exec_stmts(stmt.then_branch)
                    if res is not None:
                        return res
                elif stmt.else_branch is not None:
                    res = exec_stmts(stmt.else_branch)
                    if res is not None:
                        return res
            elif isinstance(stmt, _ReturnStmt):
                step(stmt.line)
                return eval_str(stmt.value), stmt.line
        return None

    outcome = exec_stmts(program.body)
    if outcome is None:
        raise CorporatePACError('no_matching_rule', pac_sha256=pac_sha256)
    directive, rule_line = outcome
    return directive, rule_line, tuple(condition_lines)


def _verify_sha256_pin(confirm_sha256: object, actual_sha256: str) -> None:
    if not isinstance(confirm_sha256, str) or not _SHA256_RE.fullmatch(confirm_sha256):
        raise CorporatePACError('pac_pin_required', pac_sha256=actual_sha256)
    if not hmac.compare_digest(actual_sha256, confirm_sha256.lower()):
        raise CorporatePACError('pac_pin_mismatch', pac_sha256=actual_sha256)


def _download(remote: tuple[str, str]) -> bytes:
    from .pac_fetch import DownloadError, download
    try:
        return download(*remote, limit=MAX_PAC_BYTES)
    except DownloadError as exc:
        raise CorporatePACError(str(exc)) from None


def _load_program(path: object, confirm_sha256: object = None, *, require_pin: bool = False,
                  only_proxy: str | None = None, remote: tuple[str, str] | None = None) -> tuple[_Program, str]:
    raw = _read_local_bytes(path, 'pac') if remote is None else _download(remote)
    return _program_bytes(raw, confirm_sha256, require_pin=remote is not None or require_pin, only_proxy=only_proxy)


def _program_bytes(raw: bytes, confirm_sha256: object, *, require_pin: bool,
                   only_proxy: str | None, host_only: bool = False) -> tuple[_Program, str]:
    pac_sha256 = hashlib.sha256(raw).hexdigest()
    if require_pin or confirm_sha256 is not None:
        _verify_sha256_pin(confirm_sha256, pac_sha256)

    source = _decode_pac(raw, pac_sha256)
    tokens = _tokenize(source, pac_sha256)
    program = _Parser(tokens, pac_sha256).parse()
    _validate_program(program, pac_sha256, only_proxy=only_proxy, host_only=host_only)
    return program, pac_sha256


@dataclass(frozen=True)
class _Match:
    decision: str
    scheme: str | None
    upstream: str | None = field(repr=False)
    rule_line: int = field(compare=False)
    condition_lines: tuple[int, ...] = field(compare=False)


def _match(program: _Program, pac_sha256: str, normalized_url: str, target_host: str) -> _Match:
    directive, rule_line, condition_lines = _evaluate(program, normalized_url, target_host, pac_sha256)
    decision, scheme, upstream = _parse_pac_directive(directive, rule_line=rule_line, pac_sha256=pac_sha256)

    return _Match(decision, scheme, upstream, rule_line, condition_lines)


def _refusal(match: _Match, approved: frozenset[str] | None, confirmed: bool, allow_direct: bool) -> str | None:
    if match.decision == 'direct':
        return None if allow_direct else 'direct_not_allowed'
    if confirmed and not approved:
        return 'proxy_approval_required'
    if approved is not None and match.upstream not in approved:
        return 'proxy_not_approved'
    return None


def _evaluate_policy(
    pac_path: object,
    url: object,
    *,
    approved_proxies: object = None,
    confirm_sha256: object = None,
    require_pin: bool = False,
    allow_direct: bool = True,
    remote: tuple[str, str] | None = None,
) -> RouteSelection:
    if type(allow_direct) is not bool:
        raise CorporatePACError('invalid_policy')
    approved_set = _normalize_approved_proxies(approved_proxies)
    normalized_url, target_host = _parse_target_url(url)
    program, pac_sha256 = _load_program(pac_path, confirm_sha256, require_pin=require_pin, remote=remote)
    match = _match(program, pac_sha256, normalized_url, target_host)
    confirmed = confirm_sha256 is not None or require_pin
    refusal = _refusal(match, approved_set, confirmed, allow_direct)
    if refusal:
        raise CorporatePACError(refusal, rule_line=match.rule_line, pac_sha256=pac_sha256)

    upstream = match.upstream
    code = ('approved_' if confirmed else 'preview_') + match.decision
    proxy_approved = upstream in (approved_set or ()) if upstream else None
    if not confirmed and proxy_approved:
        code = 'preview_approved_proxy'
    return RouteSelection(
        ok=True,
        decision=match.decision,
        code=code,
        applied=confirmed,
        pac_sha256=pac_sha256,
        rule_line=match.rule_line,
        condition_lines=match.condition_lines,
        upstream_scheme=match.scheme,
        upstream_sha256=hashlib.sha256(upstream.encode('ascii')).hexdigest() if upstream else None,
        proxy_approved=proxy_approved,
        _upstream=upstream if confirmed else None,
    )


def review(
    pac_path: object,
    url: object,
    *,
    approved_proxies: object = None,
    confirm_sha256: object = None,
    reveal_proxy: bool = False,
    allow_direct: bool = True,
) -> dict:
    """Preview or verify a corporate PAC decision locally with redacted output."""
    selection = _evaluate_policy(
        pac_path,
        url,
        approved_proxies=approved_proxies,
        confirm_sha256=confirm_sha256,
        require_pin=False,
        allow_direct=allow_direct,
    )
    return selection.to_report(reveal_proxy=reveal_proxy)


def select_route(url: object, policy: PACPolicy) -> RouteSelection:
    """Reusable fail-closed route contract requiring SHA-256 PAC pin and approved proxies."""
    if not isinstance(policy, PACPolicy):
        raise CorporatePACError('invalid_policy')
    return _evaluate_policy(
        policy.path,
        url,
        approved_proxies=policy.approved_proxies,
        confirm_sha256=policy.confirm_sha256,
        require_pin=True,
        allow_direct=policy.allow_direct,
    )


def dispatch_route(url: object, policy: PACPolicy, launcher):
    """Select once and call launcher once. Never retries or falls back to DIRECT."""
    if not callable(launcher):
        raise CorporatePACError('invalid_launcher')
    selection = select_route(url, policy)
    return launcher(selection)


def _error_report(exc: CorporatePACError) -> dict:
    report: dict[str, object] = {
        'ok': False,
        'decision': 'refused',
        'code': exc.code,
        'applied': False,
        'target_redacted': True,
        'fallback_disabled': True,
    }
    if exc.pac_sha256 is not None:
        report['pac_sha256'] = exc.pac_sha256
    if exc.rule_line is not None:
        report['rule_line'] = exc.rule_line
    return report


def _read_targets(path: object) -> list[tuple[int, str]]:
    return _target_bytes(_read_local_bytes(path, 'urls'))


def _target_bytes(raw: bytes) -> list[tuple[int, str]]:
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise CorporatePACError('urls_invalid_encoding') from None
    targets = []
    for line, url in enumerate(text.replace('\r\n', '\n').replace('\r', '\n').split('\n'), 1):
        if not url.strip(' \t'):
            continue
        if len(targets) >= MAX_BATCH_URLS:
            raise CorporatePACError('too_many_urls')
        targets.append((line, url))
    if not targets:
        raise CorporatePACError('urls_empty')
    return targets


def _preview_match(snapshot: tuple[_Program, str], url: str) -> tuple[_Match | None, dict]:
    try:
        match = _match(*snapshot, *_parse_target_url(url))
    except CorporatePACError as exc:
        return None, {'route': 'unresolved', 'code': exc.code, 'rule_line': exc.rule_line}
    return match, {'route': match.decision, 'rule_line': match.rule_line}


def _change(before: _Match | None, after: _Match | None) -> str:
    if before == after:
        return 'unchanged'
    if after is None:
        return 'route_lost'
    if after.decision == 'direct':
        return 'new_direct'
    if before and before.decision == 'proxy':
        return 'proxy_changed'
    return 'to_proxy'


def _batch_preview(args, remote=None) -> dict:
    targets = _read_targets(args.urls_file)
    approved = _normalize_approved_proxies(args.approved_proxy)
    previous = None
    if args.previous_pac is not None:
        try:
            previous = _load_program(args.previous_pac)
        except CorporatePACError as exc:
            return {**_error_report(exc), 'source': 'previous_pac'}
    current = _load_program(args.pac, args.confirm_sha256, remote=remote)

    summary = dict(total=len(targets), direct=0, proxy=0, blocked=0, unresolved=0)
    if previous:
        summary.update(changed=0, new_direct=0, previous_unresolved=0)
    rows = []
    for line, url in targets:
        match, detail = _preview_match(current, url)
        summary[detail['route']] += 1
        row = {'input_line': line, 'current': detail, 'status': 'unresolved'}
        if match:
            refusal = _refusal(match, approved, args.confirm_sha256 is not None, not args.disallow_direct)
            row['status'] = 'blocked' if refusal else 'ok'
            if refusal:
                detail['code'] = refusal
                summary['blocked'] += 1

        if previous:
            before, old_detail = _preview_match(previous, url)
            row['previous'] = old_detail
            if before is None:
                summary['previous_unresolved'] += 1
            # A missing return is a known absence of a route. Invalid inputs
            # and evaluation failures cannot establish a change either way.
            if ((match is None and detail['code'] != 'no_matching_rule')
                    or (before is None and old_detail['code'] != 'no_matching_rule')):
                row['change'] = 'unknown'
            else:
                change = _change(before, match)
                row['change'] = change
                summary['changed'] += change != 'unchanged'
                summary['new_direct'] += change == 'new_direct'
        rows.append(row)

    ok = not (summary['blocked'] or summary['unresolved'] or summary.get('previous_unresolved'))
    result = {
        'ok': ok, 'code': 'batch_preview' if ok else 'batch_refused',
        'applied': False, 'target_redacted': True, 'proxy_redacted': True, 'fallback_disabled': True,
        'pac_sha256': current[1],
    }
    if previous:
        result['previous_pac_sha256'] = previous[1]
    return {**result, 'summary': summary, 'rows': rows}


class _PACParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can echo raw values, including credentials, even for flags.
        super().error('invalid arguments for pac-review')


class _SingleValue(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('duplicate option')
        setattr(namespace, self.dest, values)


def _parser() -> argparse.ArgumentParser:
    parser = _PACParser(
        prog='proxy-workbench pac-review',
        description='Review a local PAC offline or fetch one approved HTTPS PAC. Use --check-status for a request or --serve-kerberos for a temporary Kerberos port.',
        allow_abbrev=False,
    )
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument(
        '--pac', action=_SingleValue,
        help='absolute local path to corporate PAC file',
    )
    sources.add_argument(
        '--pac-url', action=_SingleValue, metavar='URL',
        help='employer-approved public HTTPS PAC URL (requires --confirm-pac-url and --confirm-sha256)',
    )
    parser.add_argument(
        '--confirm-pac-url', action=_SingleValue, metavar='URL',
        help='repeat the exact approved PAC URL to allow one anonymous GET',
    )
    targets = parser.add_mutually_exclusive_group(required=True)
    targets.add_argument(
        '--url', action=_SingleValue,
        help='target http:// or https:// URL without credentials',
    )
    targets.add_argument(
        '--urls-file', action=_SingleValue,
        help=f'absolute local UTF-8 file with up to {MAX_BATCH_URLS} owned service URLs, one per line (no target requests)',
    )
    targets.add_argument(
        '--personal-pac', action=_SingleValue, metavar='DATA',
        help='review a pinned local or HTTPS update to DATA/corporate-pac/proxy.pac for personal CONNECT',
    )
    targets.add_argument(
        '--serve-kerberos', action=_SingleValue, metavar='DATA',
        help='open a protected CONNECT port using Windows SSPI or Linux --kerberos-gssapi and local DATA denylist',
    )
    parser.add_argument(
        '--confirm-kerberos-spn', action=_SingleValue, metavar='HTTP/FQDN',
        help='authorize Kerberos only for this exact approved HTTPS proxy service',
    )
    parser.add_argument(
        '--proxy-from-pac', action='store_true',
        help='derive the one HTTPS proxy from the pinned PAC and the first reference service in gateway mode',
    )
    parser.add_argument(
        '--confirm-pac-gateway', action='store_true',
        help='allow all HTTPS names that match the one pinned Kerberos proxy. DIRECT still requires exact consent',
    )
    parser.add_argument(
        '--kerberos-gssapi', action='store_true',
        help='use Linux MIT GSSAPI with a private KRB5CCNAME FILE ticket cache and mandatory mutual authentication',
    )
    parser.add_argument(
        '--require-kerberos-mutual', action='store_true',
        help='require mutual Kerberos authentication on the HTTPS proxy port (always required with --kerberos-gssapi)',
    )
    parser.add_argument(
        '--seconds', action=_SingleValue, type=int,
        help='lifetime of the Kerberos port in seconds (1-900, default 300)',
    )
    parser.add_argument(
        '--expect-pac-sha256', action=_SingleValue, metavar='SHA256',
        help='confirmed SHA-256 of the installed personal PAC before updating',
    )
    parser.add_argument(
        '--expect-proxy', action=_SingleValue, metavar='URI',
        help='approved upstream in the installed personal PAC if different from --approved-proxy',
    )
    parser.add_argument(
        '--keep-previous', action='store_true',
        help='save a private copy of the installed personal PAC before confirmed replacement',
    )
    parser.add_argument(
        '--confirm-owned-host', action='append', metavar='NAME',
        help='exact service name for a PAC update, CONNECT comparison or Kerberos port (repeatable)',
    )
    parser.add_argument(
        '--confirm-direct-host', action='append', metavar='NAME',
        help='require PAC DIRECT for this exact confirmed service only (repeatable)',
    )
    parser.add_argument(
        '--expect-direct-host', action='append', metavar='NAME',
        help='require PAC DIRECT for this exact confirmed service in the installed PAC before updating',
    )
    parser.add_argument(
        '--confirm-update-sha256', action=_SingleValue, metavar='SHA256',
        help='repeat update_sha256 from personal PAC review to replace the file while the gateway is stopped',
    )
    parser.add_argument(
        '--previous-pac', action=_SingleValue,
        help='compare --urls-file decisions against this previous local PAC file',
    )
    parser.add_argument(
        '--confirm-sha256', action=_SingleValue,
        help='independently confirmed 64-hex SHA-256 of the entire PAC file',
    )
    parser.add_argument(
        '--approved-proxy',
        action='append',
        help='administrator-approved http://host:port or https://host:port upstream (repeatable)',
    )
    parser.add_argument(
        '--reveal-proxy',
        action='store_true',
        help='include the verified approved corporate proxy address in JSON output',
    )
    parser.add_argument(
        '--disallow-direct',
        action='store_true',
        help='refuse even an explicit DIRECT rule from the PAC file',
    )
    parser.add_argument(
        '--check-status', action='store_true',
        help='send one HEAD through the pinned, approved proxy (requires --confirm-owned-url)',
    )
    parser.add_argument(
        '--confirm-owned-url', action=_SingleValue, metavar='URL',
        help='repeat your own exact HTTPS URL (lowercase domain, explicit path, no port, query or fragment)',
    )
    return parser


def _public_service_name(host: str) -> bool:
    """Apply the same lexical exclusions to PAC status and group destinations."""
    from proxy_workbench.integrations.workload_proxy import FORBIDDEN_HOSTS

    return ('.' in host and host.rsplit('.', 1)[-1][:1].isalpha() and host not in FORBIDDEN_HOSTS
            and not host.endswith(('.localhost', '.local', '.internal', '.lan', '.home', '.localdomain',
                                   '.private', '.intranet', '.corp', '.arpa', '.onion', '.svc')))


def _live_url(url: str, error: str) -> tuple[str, str]:
    from proxy_workbench.base.storage import backup_guard

    try:
        _, host = _parse_target_url(url)
    except CorporatePACError:
        raise CorporatePACError(error) from None
    parts = urlsplit(url)
    if (url != f'https://{host}{parts.path}' or not _public_service_name(host)
            or not re.fullmatch(r'/[A-Za-z0-9._~/-]*', parts.path) or '//' in parts.path
            or backup_guard.contains_credential(url)):
        raise CorporatePACError(error)
    return host, parts.path


def _remote_source(args) -> tuple[str, str] | None:
    if args.pac_url is None:
        return None
    if not args.confirm_pac_url or args.confirm_pac_url != args.pac_url:
        raise CorporatePACError('pac_url_confirmation_required')
    if not _SHA256_RE.fullmatch(args.confirm_sha256 or ''):
        raise CorporatePACError('pac_pin_required')
    return _live_url(args.pac_url, 'invalid_pac_url')


def _single_review(args, remote) -> dict:
    if args.check_status:
        if not args.confirm_owned_url or args.confirm_owned_url != args.url:
            raise CorporatePACError('owned_url_confirmation_required')
        _live_url(args.url, 'invalid_status_url')
        if remote and not args.approved_proxy:
            raise CorporatePACError('proxy_approval_required')
    selection = _evaluate_policy(
        args.pac, args.url, approved_proxies=args.approved_proxy, confirm_sha256=args.confirm_sha256,
        require_pin=args.check_status, allow_direct=not (args.disallow_direct or args.check_status), remote=remote,
    )

    result = selection.to_report(reveal_proxy=args.reveal_proxy)
    if not args.check_status:
        return result
    from . import pac_status as corporate_pac_status

    upstream = selection.verified_upstream
    if upstream is None:
        raise CorporatePACError('proxy_not_approved')
    result.update(method='HEAD', ok=False, code='status_request_failed')
    status = corporate_pac_status.head(args.url, upstream)
    if status is not None:
        success = 200 <= status < 300
        result.update(http_status=status, ok=success, code='status_ok' if success else 'status_not_2xx')
    return result


def main(argv=None) -> int:
    parser = _parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error('unrecognized arguments')
    if args.confirm_pac_url is not None and args.pac_url is None:
        parser.error('PAC URL confirmation without download')
    if args.confirm_owned_url is not None and not args.check_status:
        parser.error('confirmation without status check')
    if args.previous_pac is not None and args.urls_file is None:
        parser.error('comparison requires a URL file')
    if args.urls_file is not None and (args.check_status or args.reveal_proxy):
        parser.error('batch previews are redacted and cannot check status')
    update_opts = (args.expect_direct_host, args.expect_pac_sha256, args.confirm_update_sha256, args.expect_proxy)
    if args.personal_pac is None and (args.keep_previous or any(value is not None for value in update_opts)):
        parser.error('personal PAC update options without a profile')
    serving = args.serve_kerberos is not None
    if not serving and (args.confirm_kerberos_spn is not None or args.seconds is not None
                        or args.require_kerberos_mutual or args.kerberos_gssapi):
        parser.error('Kerberos options require a port')
    if serving and (not args.confirm_kerberos_spn or args.seconds is not None and not 1 <= args.seconds <= 900):
        parser.error('Kerberos port requires explicit consent and a limited duration')
    if args.proxy_from_pac and (not args.confirm_pac_gateway or args.approved_proxy):
        parser.error('PAC proxy selection requires gateway consent and no separate proxy address')
    if args.confirm_pac_gateway and (not args.confirm_owned_host or args.personal_pac is not None
                                     or not serving and args.url is None and args.urls_file is None):
        parser.error('gateway consent requires pinned CONNECT preview or Kerberos and a reference service')
    if serving or args.personal_pac is not None or args.confirm_owned_host or args.confirm_direct_host:
        hosts = args.confirm_owned_host or ()
        if (len(args.approved_proxy or ()) != (0 if args.proxy_from_pac else 1)
                or not 1 <= len(hosts) <= 64 or len(set(hosts)) != len(hosts)
                or args.check_status or args.reveal_proxy or args.disallow_direct and args.confirm_direct_host):
            parser.error('personal PAC requires one proxy and distinct owned service names')
        if args.personal_pac is not None:
            if args.expect_pac_sha256 is None:
                parser.error('personal PAC update requires the old pin')
        elif args.pac is None or args.confirm_sha256 is None or args.previous_pac is not None:
            parser.error('CONNECT comparison requires one pinned local file')
    try:
        if args.proxy_from_pac:
            from .pac_gateway import reference_proxy
            args.approved_proxy = [reference_proxy(args)]
        if serving:
            from .pac_kerberos import serve
            return serve(args)
        remote = _remote_source(args)
        if args.personal_pac is not None:
            from .pac_update import update
            result = update(args, remote)
        elif args.confirm_owned_host:
            from .pac_gateway import compare_urls
            result = compare_urls(args)
        elif args.urls_file is not None:
            result = _batch_preview(args, remote)
        else:
            result = _single_review(args, remote)
    except CorporatePACError as exc:
        result = _error_report(exc)
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    # Use the same error class as the gateway and the update helper.
    from .pac import main as cli
    raise SystemExit(cli())
