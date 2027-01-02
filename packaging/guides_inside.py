#!/usr/bin/env python3
"""Pack the essential guides into proxy_workbench/guides/<lang>.xz for offline reading.

    python packaging/guides_inside.py --write    regenerate all 24 language packs
    python packaging/guides_inside.py --check    fail if any pack is missing, extra, or stale

No HTML passes through: Markdown is converted into a small JSON tree of blocks and
inline runs. Anything unknown fails with file and line instead of dropping text.
"""
from __future__ import annotations

import argparse
import html
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
import tempfile
import unicodedata
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
OUT_DIR = ROOT / 'proxy_workbench' / 'guides'
SITE_URL = 'https://proxyworkbench.com'
GITHUB_BLOB_URL = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main'

NAMES = (
    'it-does-not-work',
    'connect',
    'connected-but-nothing-opens',
    'fix-internet',
    'hotel-wifi',
    'messages',
    'turn-off-vpn',
    'remove-the-app',
    'is-it-safe',
    'choose',
    'check-connection',
    'site-does-not-open',
    'phone-android',
    'phone-iphone',
    'iphone',
    'android-tv',
    'tv-console-router',
    'tv-brands',
    'family',
    'help-relatives',
    'home-exit',
    'before-a-trip',
    'without-internet',
    'own-server',
    'buy-own-vpn',
    'i-have-a-key',
    'ai-services',
    'whole-computer',
    'allowed-sites-only',
    'wireguard-linux-window',
    'free-vpn-windows',
    'free-vpn-mac',
    'free-vpn-linux',
    'android-permissions',
    'playstation',
    'nintendo-switch',
    'xbox',
    'extension',
    'find-free-proxies',
    'check-my-list',
    'program/everyday-help',
    'program/when-something-breaks',
)
NAMES_SET = frozenset(NAMES)

LANGS = (
    'en', 'ru', 'uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh', 'ja',
    'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my',
)
LANGS_SET = frozenset(LANGS)
LANG_SUFFIX_RE = re.compile(
    r'\.(zh-CN|ru|uk|de|es|fr|pt|it|pl|tr|ja|fa|ar|hi|id|vi|ko|ur|bn|uz|kk|az|my)$'
)

XZ_FILTER_PRESET = 9 | lzma.PRESET_EXTREME
XZ_CHECK = lzma.CHECK_CRC64

# Compiled regexes for block parsing.
FENCE_RE = re.compile(r'^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})(?P<info>.*)$')
HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*$')
UL_ITEM_RE = re.compile(r'^(?P<indent> *)(?P<marker>[-*+])\s+(?P<rest>.*)$')
OL_ITEM_RE = re.compile(r'^(?P<indent> *)(?P<marker>\d+)\.\s+(?P<rest>.*)$')
TABLE_SEP_RE = re.compile(r'^\|?\s*:?-{1,}:?\s*(?:\|\s*:?-{1,}:?\s*)+\|?$')
COMMENT_ONLY_RE = re.compile(r'^<!--.*?-->$')
ANCHOR_ONLY_RE = re.compile(r'^<a id="([^"\'<>\s\x00-\x1f\x7f]+)"></a>$')
DETAILS_OPEN_RE = re.compile(r'^<details(?:\s+markdown="1")?>$')
DETAILS_CLOSE_RE = re.compile(r'^</details>$')
SUMMARY_LINE_RE = re.compile(r'^<summary>(.*)</summary>$')
IMG_HTML_ONLY_RE = re.compile(r'^(?:<p>(?:\s*<img\s+[^>]*>)+\s*</p>|(?:<img\s+[^>]*>\s*)+)$', re.IGNORECASE)
IMG_MD_ONLY_RE = re.compile(r'^!\[[^\]]*\]\([^)]+\)$')
CAUTION_DIV_RE = re.compile(r'^<div class="caution(?: [^"]*)?" role="note"><p>(.*)</p></div>$')
ACTION_P_RE = re.compile(r'^<p class="actions"><a class="button" href="([^"]+)">([^<]+)</a></p>$')
IPHONE_OPEN_WRAP_RE = re.compile(
    r'^(?:<div class="iphone-(?:stage|ways)"(?: [^"]+="[^"]*"| [^=]+="[^"]*")* markdown="1">'
    r'|<section class="iphone-(?:way|auto)" id="([A-Za-z0-9._-]+)"(?: [^>]*)? markdown="1">)$'
)
IPHONE_CLOSE_WRAP_RE = re.compile(r'^</(?:div|section)>$')
IPHONE_PICKER_OPEN_RE = re.compile(r'^<section class="iphone-picker\b[^>]*markdown="0">$')
IPHONE_FALLBACK_OPEN_RE = re.compile(r'^<div class="iphone-fallback"[^>]*>$')
IPHONE_DECORATION_RE = re.compile(
    r'^(?:<span class="site-hidden iphone-live"[^>]*></span>'
    r'|<i class="iphone-cable-in"[^>]*></i>'
    r'|<p class="iphone-way-badge">.*</p>)$'
)
BQ_RE = re.compile(r'^>\s?(.*)$')

# Allowed URL schemes for links.
ALLOWED_SCHEMES = frozenset({'https', 'http', 'hiddify', 'sing-box'})
UNSAFE_URL_RE = re.compile(r'[\x00-\x1f\x7f\s"\'<>\\]')
TAG_LIKE_RE = re.compile(r'</?[A-Za-z!][A-Za-z0-9-]*(?:\s[^<>]*?)?/?>')


class ParseError(ValueError):
    """Raised when a guide contains unknown syntax, HTML, or an unsafe link."""


def site_code(lang: str) -> str:
    return 'zh-CN' if lang == 'zh' else lang


def lang_from_site(code: str) -> str:
    return 'zh' if code == 'zh-CN' else code


def source_path(name: str, lang: str, docs: Path = DOCS) -> Path:
    if '/' in name:
        folder, base = name.split('/', 1)
    else:
        folder, base = 'start', name
    filename = f'{base}.md' if lang == 'en' else f'{base}.{site_code(lang)}.md'
    return docs / folder / filename


def load_excluded_prefixes(docs: Path = DOCS) -> tuple[str, ...]:
    cfg = docs / '_config.yml'
    if not cfg.is_file():
        return ()
    excluded: list[str] = []
    in_exclude = False
    for raw in cfg.read_text(encoding='utf-8').splitlines():
        if re.match(r'^exclude\s*:\s*$', raw):
            in_exclude = True
            continue
        if in_exclude:
            if not raw.strip() or raw.lstrip().startswith('#'):
                continue
            m = re.match(r'^\s+-\s+(.+?)\s*$', raw)
            if m:
                val = m.group(1).strip().strip('"\'')
                if val:
                    excluded.append(val)
            elif not raw.startswith((' ', '\t')):
                break
    return tuple(excluded)


def load_flattened_scopes(docs: Path = DOCS) -> frozenset[str]:
    """Return doc folders whose Jekyll permalink flattens to /:basename:output_ext."""
    cfg = docs / '_config.yml'
    if not cfg.is_file():
        return frozenset()
    scopes: set[str] = set()
    current_path: str | None = None
    in_defaults = False
    for raw in cfg.read_text(encoding='utf-8').splitlines():
        if re.match(r'^defaults\s*:\s*$', raw):
            in_defaults = True
            continue
        if in_defaults:
            if not raw.strip() or raw.lstrip().startswith('#'):
                continue
            if not raw.startswith((' ', '\t')):
                break
            if re.match(r'^\s*-\s+scope\s*:', raw):
                current_path = None
                continue
            pm = re.match(r'^\s+path\s*:\s*["\']?([^"\']*)["\']?\s*$', raw)
            if pm:
                current_path = pm.group(1).strip().strip('/')
                continue
            lm = re.match(r'^\s+permalink\s*:\s*["\']?([^"\']+)["\']?\s*$', raw)
            if lm and lm.group(1).strip() == '/:basename:output_ext' and current_path:
                scopes.add(current_path)
    return frozenset(scopes)


def github_slug(heading: str) -> str:
    """Match tests/project/test_doc_links.py::_github_slug exactly."""
    heading = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', heading)
    heading = re.sub(r'`([^`]+)`', r'\1', heading)
    heading = re.sub(r'<[^>]+>', '', heading)
    heading = heading.strip().lower()
    heading = ''.join(
        c for c in heading
        if c in '-_' or c.isalnum() or c.isspace() or unicodedata.category(c)[0] == 'M'
    )
    return re.sub(r'\s', '-', heading)


def unescape_text(text: str) -> str:
    """Unescape supported Markdown backslash escapes and HTML entities."""
    text = re.sub(r'\\([\\`*_{}\[\]()#+\-.!>~|])', r'\1', text)
    return html.unescape(text)


def is_safe_external_url(url: str) -> bool:
    if not url or UNSAFE_URL_RE.search(url):
        return False
    if url.startswith('#'):
        return True
    m = re.match(r'^([A-Za-z][A-Za-z0-9+.-]*):', url)
    if not m:
        return False
    scheme = m.group(1).lower()
    if scheme not in ALLOWED_SCHEMES:
        return False
    return url.startswith(f'{scheme}://')


def strip_front_matter(text: str) -> tuple[str | None, list[str], int]:
    """Return (front_matter_title, body_lines, first_body_line_number)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return None, lines, 1
    title: str | None = None
    i = 1
    while i < len(lines):
        if lines[i].strip() == '---':
            return title, lines[i + 1:], i + 2
        m = re.match(r'^title\s*:\s*(.+?)\s*$', lines[i])
        if m:
            raw = m.group(1).strip()
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
                raw = raw[1:-1]
                if m.group(1).strip().startswith('"'):
                    raw = raw.replace('\\"', '"').replace('\\\\', '\\')
            title = raw
        i += 1
    raise ParseError('unterminated YAML front matter')


def _append_text(out: list[dict], value: str) -> None:
    if not value:
        return
    if out and out[-1]['t'] == 'text':
        out[-1]['v'] += value
    else:
        out.append({'t': 'text', 'v': value})


def _inline_plain_text(nodes: list[dict]) -> str:
    parts: list[str] = []
    for node in nodes:
        t = node['t']
        if t in ('text', 'code'):
            parts.append(node['v'])
        elif t in ('b', 'link'):
            parts.append(_inline_plain_text(node['in']))
        elif t == 'br':
            parts.append(' ')
    return ''.join(parts).strip()


def _guide_info_from_doc_rel(rel: PurePosixPath) -> tuple[str, str | None] | None:
    """If docs/<rel> is a packed guide, return (guide_name, explicit_lang_or_none)."""
    parts = rel.parts
    if len(parts) < 2 or not parts[-1].endswith('.md'):
        return None
    folder = parts[0]
    stem = parts[-1][:-3]
    explicit_lang: str | None = None
    m = LANG_SUFFIX_RE.search(stem)
    if m:
        explicit_lang = lang_from_site(m.group(1))
        base = stem[:m.start()]
    else:
        base = stem
    if folder == 'start' and len(parts) == 2:
        name = base
    elif folder == 'program' and len(parts) == 2:
        name = f'program/{base}'
    else:
        return None
    if name in NAMES_SET:
        return name, explicit_lang
    return None


def _resolve_link(
    raw_url: str,
    *,
    current_name: str,
    current_lang: str,
    excluded: tuple[str, ...],
    flattened: frozenset[str] = frozenset(),
    path: str,
    line_no: int,
    strict: bool,
) -> dict | None:
    """Return link target dict (without 't'/'in'), or None if rejected in non-strict mode."""
    url = html.unescape(raw_url.strip())
    if not url:
        if strict:
            raise ParseError(f'{path}:{line_no}: empty link target')
        return None
    if UNSAFE_URL_RE.search(url):
        if strict:
            raise ParseError(f'{path}:{line_no}: unsafe characters in link URL: {url!r}')
        return None
    if url.startswith('#'):
        return {'href': url}
    scheme_m = re.match(r'^([A-Za-z][A-Za-z0-9+.-]*):', url)
    if scheme_m:
        scheme = scheme_m.group(1).lower()
        if scheme not in ALLOWED_SCHEMES or not url.startswith(f'{scheme}://'):
            if strict:
                raise ParseError(f'{path}:{line_no}: disallowed link scheme in {url!r}')
            return None
        return {'href': url, 'ext': True}
    if url.startswith('//') or url.startswith('/'):
        if strict:
            raise ParseError(f'{path}:{line_no}: unsupported relative/protocol-relative URL: {url!r}')
        return None

    # Relative path inside docs/
    path_part, sep, anchor_part = url.partition('#')
    folder = current_name.split('/', 1)[0] if '/' in current_name else 'start'
    joined_posix = posixpath.normpath(f'{folder}/{path_part}')

    if joined_posix.startswith('..'):
        rel_repo = posixpath.normpath(f'docs/{folder}/{path_part}')
        if rel_repo.startswith('..'):
            if strict:
                raise ParseError(f'{path}:{line_no}: link escapes repository: {url!r}')
            return None
        return {'href': f'{GITHUB_BLOB_URL}/{rel_repo}' + (f'#{anchor_part}' if sep else ''), 'ext': True}

    rel = PurePosixPath(joined_posix)
    packed = _guide_info_from_doc_rel(rel)
    if packed is not None:
        target_name, explicit_lang = packed
        info: dict = {'guide': target_name}
        if sep and anchor_part:
            info['anchor'] = unquote(anchor_part)
        if explicit_lang is not None and explicit_lang != current_lang:
            info['lang'] = explicit_lang
        elif explicit_lang is None and current_lang != 'en':
            info['lang'] = 'en'
        return info

    # Unpacked doc inside docs/: point to website (or GitHub if excluded in _config.yml).
    hidden = any(
        joined_posix == item.rstrip('/') or joined_posix.startswith(item.rstrip('/') + '/')
        for item in excluded
    )
    if hidden:
        return {
            'href': f'{GITHUB_BLOB_URL}/docs/{joined_posix}' + (f'#{anchor_part}' if sep else ''),
            'ext': True,
        }
    if len(rel.parts) >= 2 and rel.parts[0] in flattened:
        base_name = rel.name
        html_path = base_name[:-3] + '.html' if base_name.endswith('.md') else base_name
    elif joined_posix.endswith('.md'):
        html_path = joined_posix[:-3] + '.html'
    else:
        html_path = joined_posix
    return {'href': f'{SITE_URL}/{html_path}' + (f'#{anchor_part}' if sep else ''), 'ext': True}


class _Parser:
    def __init__(
        self,
        *,
        path: str,
        name: str,
        lang: str,
        excluded: tuple[str, ...],
        flattened: frozenset[str] = frozenset(),
        strict: bool,
    ) -> None:
        self.path = path
        self.name = name
        self.lang = lang
        self.excluded = excluded
        self.flattened = flattened
        self.strict = strict
        self.has_pictures = False
        self._pending_picture = False
        self.used_slugs: set[str] = set()
        self.slug_counts: dict[str, int] = {}

    def _error(self, line_no: int, message: str) -> ParseError:
        return ParseError(f'{self.path}:{line_no}: {message}')

    def _picture_block(self) -> dict | None:
        if self.has_pictures:
            return None
        self.has_pictures = True
        self._pending_picture = False
        return {'t': 'pictures'}

    def _flush_pending_picture(self, blocks: list[dict]) -> None:
        if self._pending_picture:
            pic = self._picture_block()
            if pic is not None:
                blocks.append(pic)

    def _unique_slug(self, heading_text: str) -> str:
        slug = github_slug(heading_text)
        if not slug:
            return ''
        if slug not in self.used_slugs:
            candidate = slug
        else:
            n = self.slug_counts.get(slug, 1)
            while f'{slug}-{n}' in self.used_slugs:
                n += 1
            candidate = f'{slug}-{n}'
            self.slug_counts[slug] = n + 1
        self.used_slugs.add(candidate)
        return candidate

    def parse_inline(self, text: str, line_no: int, *, stop_bold_html: str | None = None) -> list[dict]:
        """Parse inline Markdown and the exact safe subset of inline HTML."""
        nodes: list[dict] = []
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            # HTML comment inline
            if text.startswith('<!--', i):
                end = text.find('-->', i + 4)
                if end == -1:
                    if self.strict:
                        raise self._error(line_no, 'unclosed HTML comment')
                    _append_text(nodes, text[i:])
                    break
                i = end + 3
                continue

            # Backslash escape
            if ch == '\\' and i + 1 < n and text[i + 1] in '\\`*_{}[]()#+-.' '!>~|':
                _append_text(nodes, text[i + 1])
                i += 2
                continue

            # Inline code span
            if ch == '`':
                end = i
                while end < n and text[end] == '`':
                    end += 1
                ticks = end - i
                delim = '`' * ticks
                close = text.find(delim, end)
                if close == -1:
                    if self.strict:
                        raise self._error(line_no, 'unclosed inline code span')
                    _append_text(nodes, text[i:end])
                    i = end
                    continue
                code_val = text[end:close]
                if len(code_val) >= 2 and code_val.startswith(' ') and code_val.endswith(' ') and code_val.strip():
                    code_val = code_val[1:-1]
                nodes.append({'t': 'code', 'v': code_val})
                i = close + ticks
                continue

            # Inline image ![alt](src)
            if ch == '!' and i + 1 < n and text[i + 1] == '[':
                close_br = text.find(']', i + 2)
                if close_br != -1 and close_br + 1 < n and text[close_br + 1] == '(':
                    close_par = self._find_link_end(text, close_br + 2)
                    if close_par != -1:
                        if not self.has_pictures:
                            self._pending_picture = True
                        i = close_par + 1
                        continue

            # Link [label](url)
            if ch == '[':
                label_end = self._find_bracket_end(text, i + 1)
                if label_end != -1 and label_end + 1 < n and text[label_end + 1] == '(':
                    url_end = self._find_link_end(text, label_end + 2)
                    if url_end != -1:
                        label_raw = text[i + 1:label_end]
                        url_raw = text[label_end + 2:url_end]
                        label_nodes = self.parse_inline(label_raw, line_no)
                        target = _resolve_link(
                            url_raw,
                            current_name=self.name,
                            current_lang=self.lang,
                            excluded=self.excluded,
                            flattened=self.flattened,
                            path=self.path,
                            line_no=line_no,
                            strict=self.strict,
                        )
                        if target is None:
                            # Rejected URL in non-strict mode: keep text only.
                            _append_text(nodes, _inline_plain_text(label_nodes))
                        else:
                            nodes.append({'t': 'link', 'in': label_nodes, **target})
                        i = url_end + 1
                        continue

            # Bold **...**
            if text.startswith('**', i):
                close = self._find_bold_end(text, i + 2)
                if close != -1:
                    inner = self.parse_inline(text[i + 2:close], line_no)
                    nodes.append({'t': 'b', 'in': inner})
                    i = close + 2
                    continue

            # Inline HTML subset: <br>, <a id="..."></a>, <b>...</b>, <strong>...</strong>, <code>...</code>
            if ch == '<':
                br_m = re.match(r'^<br\s*/?>', text[i:], re.IGNORECASE)
                if br_m:
                    nodes.append({'t': 'br'})
                    i += br_m.end()
                    continue
                anc_m = re.match(r'^<a id="([^"\'<>\s\x00-\x1f\x7f]+)"></a>', text[i:])
                if anc_m:
                    nodes.append({'t': 'anchor', 'id': anc_m.group(1)})
                    i += anc_m.end()
                    continue
                bold_m = re.match(r'^<(b|strong)>', text[i:])
                if bold_m:
                    tag = bold_m.group(1)
                    close_tag = f'</{tag}>'
                    close = text.find(close_tag, i + bold_m.end())
                    if close == -1:
                        if self.strict:
                            raise self._error(line_no, f'unclosed <{tag}>')
                        _append_text(nodes, text[i:i + bold_m.end()])
                        i += bold_m.end()
                        continue
                    inner = self.parse_inline(text[i + bold_m.end():close], line_no)
                    nodes.append({'t': 'b', 'in': inner})
                    i = close + len(close_tag)
                    continue
                code_m = re.match(r'^<code>(.*?)</code>', text[i:], re.DOTALL)
                if code_m:
                    nodes.append({'t': 'code', 'v': html.unescape(code_m.group(1))})
                    i += code_m.end()
                    continue
                tag_m = TAG_LIKE_RE.match(text[i:])
                if tag_m:
                    if self.strict:
                        raise self._error(line_no, f'unknown HTML tag in inline text: {tag_m.group(0)!r}')
                    _append_text(nodes, tag_m.group(0))
                    i += tag_m.end()
                    continue
                _append_text(nodes, '<')
                i += 1
                continue

            # HTML entity
            if ch == '&':
                ent_m = re.match(r'^&([A-Za-z]+|#\d+|#x[0-9A-Fa-f]+);', text[i:])
                if ent_m:
                    _append_text(nodes, html.unescape(ent_m.group(0)))
                    i += ent_m.end()
                    continue

            _append_text(nodes, ch)
            i += 1

        return nodes

    @staticmethod
    def _find_bracket_end(text: str, start: int) -> int:
        depth = 1
        i = start
        n = len(text)
        while i < n:
            c = text[i]
            if c == '\\' and i + 1 < n:
                i += 2
                continue
            if c == '`':
                j = i
                while j < n and text[j] == '`':
                    j += 1
                close = text.find(text[i:j], j)
                if close != -1:
                    i = close + (j - i)
                    continue
            if c == '[':
                depth += 1
            elif c == ']':
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return -1

    @staticmethod
    def _find_link_end(text: str, start: int) -> int:
        depth = 1
        i = start
        n = len(text)
        while i < n:
            c = text[i]
            if c == '\\' and i + 1 < n:
                i += 2
                continue
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return -1

    @staticmethod
    def _find_bold_end(text: str, start: int) -> int:
        i = start
        n = len(text)
        while i < n - 1:
            c = text[i]
            if c == '\\' and i + 1 < n:
                i += 2
                continue
            if c == '`':
                j = i
                while j < n and text[j] == '`':
                    j += 1
                close = text.find(text[i:j], j)
                if close != -1:
                    i = close + (j - i)
                    continue
            if text.startswith('**', i):
                return i
            i += 1
        return -1

    def parse_blocks(self, lines: list[str], start_line: int, *, in_details: bool = False) -> tuple[list[dict], int]:
        blocks: list[dict] = []
        i = 0
        total = len(lines)
        while i < total:
            raw = lines[i]
            stripped = raw.strip()
            line_no = start_line + i

            if not stripped:
                i += 1
                continue

            if in_details and DETAILS_CLOSE_RE.fullmatch(stripped):
                return blocks, i + 1

            # HTML comments
            if COMMENT_ONLY_RE.fullmatch(stripped):
                i += 1
                continue
            if stripped.startswith('<!--') and '-->' not in stripped:
                while i < total and '-->' not in lines[i]:
                    i += 1
                if i >= total:
                    if self.strict:
                        raise self._error(line_no, 'unclosed HTML comment')
                    break
                i += 1
                continue

            # iphone.md known non-content blocks (picker & fallback buttons)
            if IPHONE_PICKER_OPEN_RE.fullmatch(stripped):
                depth = 1
                i += 1
                while i < total and depth > 0:
                    s = lines[i].strip()
                    if re.match(r'^<section\b', s):
                        depth += 1
                    elif s == '</section>':
                        depth -= 1
                    i += 1
                if depth != 0:
                    raise self._error(line_no, 'unclosed iphone-picker section')
                continue

            if IPHONE_FALLBACK_OPEN_RE.fullmatch(stripped):
                depth = 1
                i += 1
                while i < total and depth > 0:
                    s = lines[i].strip()
                    if re.match(r'^<div\b', s):
                        depth += 1
                    elif s == '</div>':
                        depth -= 1
                    i += 1
                if depth != 0:
                    raise self._error(line_no, 'unclosed iphone-fallback div')
                continue

            if IPHONE_DECORATION_RE.fullmatch(stripped):
                i += 1
                continue

            wrap_m = IPHONE_OPEN_WRAP_RE.fullmatch(stripped)
            if wrap_m:
                if wrap_m.group(1):
                    blocks.append({'t': 'anchor', 'id': wrap_m.group(1)})
                i += 1
                continue

            if IPHONE_CLOSE_WRAP_RE.fullmatch(stripped):
                i += 1
                continue

            # Standalone anchor
            anc_m = ANCHOR_ONLY_RE.fullmatch(stripped)
            if anc_m:
                blocks.append({'t': 'anchor', 'id': anc_m.group(1)})
                i += 1
                continue

            # Standalone image (HTML or Markdown)
            if IMG_HTML_ONLY_RE.fullmatch(stripped) or IMG_MD_ONLY_RE.fullmatch(stripped):
                pic = self._picture_block()
                if pic is not None:
                    blocks.append(pic)
                i += 1
                continue

            # Caution note div
            caution_m = CAUTION_DIV_RE.fullmatch(stripped)
            if caution_m:
                inner = self.parse_inline(caution_m.group(1), line_no)
                blocks.append({'t': 'note', 'blocks': [{'t': 'p', 'in': inner}]})
                i += 1
                continue

            # Button action paragraph
            action_m = ACTION_P_RE.fullmatch(stripped)
            if action_m:
                label_text = html.unescape(action_m.group(2))
                target = _resolve_link(
                    action_m.group(1),
                    current_name=self.name,
                    current_lang=self.lang,
                    excluded=self.excluded,
                    flattened=self.flattened,
                    path=self.path,
                    line_no=line_no,
                    strict=self.strict,
                )
                if target is None:
                    inner = [{'t': 'text', 'v': label_text}]
                else:
                    inner = [{'t': 'link', 'in': [{'t': 'text', 'v': label_text}], **target}]
                blocks.append({'t': 'p', 'in': inner})
                i += 1
                continue

            # <details>
            if DETAILS_OPEN_RE.fullmatch(stripped):
                i += 1
                while i < total and not lines[i].strip():
                    i += 1
                if i >= total:
                    raise self._error(line_no, 'unclosed <details> without <summary>')
                sum_m = SUMMARY_LINE_RE.fullmatch(lines[i].strip())
                if not sum_m:
                    raise self._error(start_line + i, f'expected <summary> inside <details>, got {lines[i].strip()!r}')
                summary = self.parse_inline(sum_m.group(1), start_line + i)
                inner_blocks, consumed = self.parse_blocks(lines[i + 1:], start_line + i + 1, in_details=True)
                blocks.append({'t': 'details', 'summary': summary, 'blocks': inner_blocks})
                i = i + 1 + consumed
                continue

            if DETAILS_CLOSE_RE.fullmatch(stripped):
                raise self._error(line_no, 'unexpected </details>')

            # Fenced code block
            fence_m = FENCE_RE.match(raw)
            if fence_m:
                fence_char = fence_m.group('fence')[0]
                fence_len = len(fence_m.group('fence'))
                info = fence_m.group('info').strip().split()[0] if fence_m.group('info').strip() else ''
                indent_len = len(fence_m.group('indent'))
                code_lines: list[str] = []
                i += 1
                closed = False
                while i < total:
                    cur = lines[i]
                    close_m = FENCE_RE.match(cur)
                    if (
                        close_m
                        and close_m.group('fence')[0] == fence_char
                        and len(close_m.group('fence')) >= fence_len
                        and not close_m.group('info').strip()
                    ):
                        closed = True
                        i += 1
                        break
                    code_lines.append(cur[indent_len:] if len(cur) >= indent_len and not cur[:indent_len].strip() else cur)
                    i += 1
                if not closed:
                    raise self._error(line_no, 'unclosed fenced code block')
                blocks.append({'t': 'code', 'lang': info, 'text': '\n'.join(code_lines)})
                continue

            # ATX Heading
            h_m = HEADING_RE.match(stripped)
            if h_m:
                level = len(h_m.group(1))
                text_raw = h_m.group(2).strip()
                inlines = self.parse_inline(text_raw, line_no)
                slug = self._unique_slug(text_raw)
                node: dict = {'t': 'h', 'l': level, 'in': inlines}
                if slug:
                    node['id'] = slug
                blocks.append(node)
                i += 1
                continue

            # Blockquote -> note
            if BQ_RE.match(stripped):
                bq_lines: list[str] = []
                bq_start = line_no
                while i < total:
                    bm = BQ_RE.match(lines[i].strip())
                    if not bm:
                        break
                    bq_lines.append(bm.group(1))
                    i += 1
                inner_blocks, _ = self.parse_blocks(bq_lines, bq_start)
                blocks.append({'t': 'note', 'blocks': inner_blocks})
                continue

            # Table
            if '|' in stripped and i + 1 < total and TABLE_SEP_RE.fullmatch(lines[i + 1].strip()):
                head_cells = self._split_table_row(stripped)
                sep_cells = self._split_table_row(lines[i + 1].strip())
                if len(head_cells) != len(sep_cells) or len(head_cells) < 2:
                    raise self._error(line_no, 'malformed table header/separator')
                head = [self.parse_inline(cell, line_no) for cell in head_cells]
                rows: list[list[list[dict]]] = []
                i += 2
                while i < total and lines[i].strip() and '|' in lines[i]:
                    row_line_no = start_line + i
                    cells = self._split_table_row(lines[i].strip())
                    if len(cells) != len(head_cells):
                        raise self._error(row_line_no, f'table row has {len(cells)} cells, expected {len(head_cells)}')
                    rows.append([self.parse_inline(cell, row_line_no) for cell in cells])
                    i += 1
                blocks.append({'t': 'table', 'head': head, 'rows': rows})
                continue

            # List (ordered or unordered)
            ul_m = UL_ITEM_RE.match(raw)
            ol_m = OL_ITEM_RE.match(raw)
            if ul_m or ol_m:
                ordered = ol_m is not None
                base_indent = len((ol_m or ul_m).group('indent'))
                list_node, consumed = self._parse_list(lines[i:], start_line + i, ordered, base_indent)
                blocks.append(list_node)
                i += consumed
                continue

            # Reject unknown block-level HTML tag in strict mode (allow safe inline starters into paragraph).
            if stripped.startswith('<') and TAG_LIKE_RE.match(stripped) and not re.match(
                r'^<(?:br\b|a id="|b>|strong>|code>)', stripped, re.IGNORECASE
            ):
                if self.strict:
                    raise self._error(line_no, f'unknown HTML block: {stripped[:80]!r}')

            # Paragraph: consume contiguous plain lines until blank or block starter.
            para_lines: list[str] = []
            para_start = line_no
            while i < total:
                cur = lines[i]
                cs = cur.strip()
                if not cs:
                    break
                if para_lines and self._is_block_start(lines, i, in_details=in_details):
                    break
                para_lines.append(cs)
                i += 1
            joined = ' '.join(para_lines)
            if self.strict and re.match(r'^<(?!br\b|a id="|b>|strong>|code>)', joined, re.IGNORECASE):
                raise self._error(para_start, f'unknown HTML in paragraph: {joined[:80]!r}')
            inlines = self.parse_inline(joined, para_start)
            blocks.append({'t': 'p', 'in': inlines})
            self._flush_pending_picture(blocks)

        if in_details:
            raise self._error(start_line, 'unclosed <details>')
        self._flush_pending_picture(blocks)
        return blocks, total

    def _is_block_start(self, lines: list[str], idx: int, *, in_details: bool) -> bool:
        raw = lines[idx]
        s = raw.strip()
        if in_details and DETAILS_CLOSE_RE.fullmatch(s):
            return True
        if (
            HEADING_RE.match(s)
            or FENCE_RE.match(raw)
            or BQ_RE.match(s)
            or UL_ITEM_RE.match(raw)
            or OL_ITEM_RE.match(raw)
            or DETAILS_OPEN_RE.fullmatch(s)
            or DETAILS_CLOSE_RE.fullmatch(s)
            or ANCHOR_ONLY_RE.fullmatch(s)
            or COMMENT_ONLY_RE.fullmatch(s)
            or IMG_HTML_ONLY_RE.fullmatch(s)
            or IMG_MD_ONLY_RE.fullmatch(s)
            or CAUTION_DIV_RE.fullmatch(s)
            or ACTION_P_RE.fullmatch(s)
            or IPHONE_OPEN_WRAP_RE.fullmatch(s)
            or IPHONE_CLOSE_WRAP_RE.fullmatch(s)
            or IPHONE_PICKER_OPEN_RE.fullmatch(s)
            or IPHONE_FALLBACK_OPEN_RE.fullmatch(s)
            or IPHONE_DECORATION_RE.fullmatch(s)
        ):
            return True
        if '|' in s and idx + 1 < len(lines) and TABLE_SEP_RE.fullmatch(lines[idx + 1].strip()):
            return True
        return False

    def _parse_list(self, lines: list[str], start_line: int, ordered: bool, base_indent: int) -> tuple[dict, int]:
        matcher = OL_ITEM_RE if ordered else UL_ITEM_RE
        other_matcher = UL_ITEM_RE if ordered else OL_ITEM_RE
        items: list[dict] = []
        first_num: int | None = None
        i = 0
        total = len(lines)

        while i < total:
            raw = lines[i]
            m = matcher.match(raw)
            if not m or len(m.group('indent')) != base_indent:
                break
            if ordered and first_num is None:
                first_num = int(m.group('marker'))
            item_line_no = start_line + i
            first_text = m.group('rest').strip()
            item_inline = self.parse_inline(first_text, item_line_no)
            content_indent = base_indent + len(m.group('marker')) + (2 if ordered else 1)
            i += 1
            cont_lines: list[str] = []
            cont_start = start_line + i

            while i < total:
                cur = lines[i]
                cs = cur.strip()
                if not cs:
                    # Blank line belongs to this item only if the next non-blank line is indented.
                    look = i + 1
                    while look < total and not lines[look].strip():
                        look += 1
                    if look < total:
                        lead = len(lines[look]) - len(lines[look].lstrip(' '))
                        if lead > base_indent:
                            cont_lines.append('')
                            i += 1
                            continue
                    break
                lead = len(cur) - len(cur.lstrip(' '))
                cur_m = matcher.match(cur)
                if cur_m and len(cur_m.group('indent')) == base_indent:
                    break
                oth_m = other_matcher.match(cur)
                if oth_m and len(oth_m.group('indent')) == base_indent:
                    break
                if lead <= base_indent:
                    break
                # Strip item continuation indentation (up to content_indent).
                strip_n = min(lead, content_indent)
                cont_lines.append(cur[strip_n:])
                i += 1

            # Trim trailing empty lines.
            while cont_lines and not cont_lines[-1].strip():
                cont_lines.pop()

            sub_blocks: list[dict] = []
            if cont_lines:
                # If the continuation starts with a fenced code block, nested list, HTML block,
                # or follows a blank line, parse it as child blocks.
                first_non_empty = next((ln for ln in cont_lines if ln.strip()), '')
                if (
                    cont_lines[0].strip() == ''
                    or FENCE_RE.match(first_non_empty)
                    or UL_ITEM_RE.match(first_non_empty)
                    or OL_ITEM_RE.match(first_non_empty)
                    or ACTION_P_RE.fullmatch(first_non_empty.strip())
                    or IMG_HTML_ONLY_RE.fullmatch(first_non_empty.strip())
                    or IMG_MD_ONLY_RE.fullmatch(first_non_empty.strip())
                    or CAUTION_DIV_RE.fullmatch(first_non_empty.strip())
                    or DETAILS_OPEN_RE.fullmatch(first_non_empty.strip())
                ):
                    sub_blocks, _ = self.parse_blocks(cont_lines, cont_start)
                else:
                    # Plain continuation line(s) fold into the item's main text.
                    head_lines: list[str] = []
                    rest_idx = 0
                    while rest_idx < len(cont_lines):
                        if not cont_lines[rest_idx].strip() or self._is_block_start(cont_lines, rest_idx, in_details=False):
                            break
                        head_lines.append(cont_lines[rest_idx].strip())
                        rest_idx += 1
                    if head_lines:
                        item_inline = self.parse_inline(first_text + ' ' + ' '.join(head_lines), item_line_no)
                    if rest_idx < len(cont_lines):
                        sub_blocks, _ = self.parse_blocks(cont_lines[rest_idx:], cont_start + rest_idx)

            item: dict = {'in': item_inline}
            if sub_blocks:
                item['blocks'] = sub_blocks
            items.append(item)

        node: dict = {'t': 'list', 'ordered': ordered, 'items': items}
        if ordered and first_num is not None and first_num > 1:
            node['start'] = first_num
        return node, i

    @staticmethod
    def _split_table_row(line: str) -> list[str]:
        s = line.strip()
        if s.startswith('|'):
            s = s[1:]
        if s.endswith('|') and not s.endswith('\\|'):
            s = s[:-1]
        cells: list[str] = []
        buf: list[str] = []
        in_code = False
        i = 0
        n = len(s)
        while i < n:
            c = s[i]
            if c == '\\' and i + 1 < n and s[i + 1] == '|':
                buf.append('|')
                i += 2
                continue
            if c == '`':
                in_code = not in_code
            if c == '|' and not in_code:
                cells.append(''.join(buf).strip())
                buf = []
            else:
                buf.append(c)
            i += 1
        cells.append(''.join(buf).strip())
        return cells


def parse_markdown(
    text: str,
    *,
    path: str = '<memory>',
    name: str = '',
    lang: str = 'en',
    excluded: tuple[str, ...] = (),
    flattened: frozenset[str] = frozenset(),
    strict: bool = True,
) -> dict:
    """Convert one guide Markdown document into {'title': str, 'blocks': list}."""
    fm_title, body_lines, first_line = strip_front_matter(text)
    parser = _Parser(path=path, name=name, lang=lang, excluded=excluded, flattened=flattened, strict=strict)
    blocks, _ = parser.parse_blocks(body_lines, first_line)
    title = fm_title
    if not title:
        for blk in blocks:
            if blk['t'] == 'h' and blk['l'] == 1:
                title = _inline_plain_text(blk['in'])
                break
    if not title:
        if strict:
            raise ParseError(f'{path}:1: missing title and H1 heading')
        title = name or 'Guide'
    return {'title': title, 'blocks': blocks}


def encode_pack(data: dict[str, dict]) -> bytes:
    """Deterministically serialize and lzma-compress one language pack."""
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return lzma.compress(raw, format=lzma.FORMAT_XZ, preset=XZ_FILTER_PRESET, check=XZ_CHECK)


def build_packs(docs: Path = DOCS) -> dict[str, bytes]:
    excluded = load_excluded_prefixes(docs)
    flattened = load_flattened_scopes(docs)
    packs: dict[str, bytes] = {}
    for lang in LANGS:
        data: dict[str, dict] = {}
        for name in NAMES:
            path = source_path(name, lang, docs)
            if not path.is_file():
                if lang == 'en':
                    raise ParseError(f'missing required English guide: {path}')
                continue
            text = path.read_text(encoding='utf-8')
            data[name] = parse_markdown(
                text,
                path=path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path),
                name=name,
                lang=lang,
                excluded=excluded,
                flattened=flattened,
                strict=True,
            )
        if not data:
            raise ParseError(f'empty guide pack for language {lang}')
        packs[lang] = encode_pack(data)
    return packs


def _atomic_write(target: Path, content: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(content)
        tmp.chmod(0o644)
        os.replace(tmp, target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def run(write: bool, *, docs: Path = DOCS, out_dir: Path = OUT_DIR) -> tuple[int, list[str]]:
    packs = build_packs(docs)
    expected_names = {f'{lang}.xz' for lang in packs}
    issues: list[str] = []
    if out_dir.is_dir():
        for existing in sorted(out_dir.iterdir()):
            if existing.name not in expected_names:
                issues.append(f'extra {existing.name}')
                if write and existing.is_file():
                    existing.unlink()
    for lang, blob in packs.items():
        target = out_dir / f'{lang}.xz'
        if not target.is_file() or target.read_bytes() != blob:
            issues.append(f'stale {lang}.xz' if target.is_file() else f'missing {lang}.xz')
            if write:
                _atomic_write(target, blob)
    if write:
        return 0, issues
    return (1 if issues else 0), issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--write', action='store_true', help='write all proxy_workbench/guides/<lang>.xz packs')
    mode.add_argument('--check', action='store_true', help='verify packs match the Markdown sources')
    args = parser.parse_args(argv)
    code, issues = run(write=args.write)
    if args.write:
        total = sum((OUT_DIR / f'{lang}.xz').stat().st_size for lang in LANGS)
        print(f'Guides written: {len(LANGS)} packs ({len(issues)} updated), total {total:,} bytes')
        return 0
    if code:
        print('Out of date: ' + ', '.join(issues), file=sys.stderr)
        print('Run: python packaging/guides_inside.py --write', file=sys.stderr)
        return 1
    print(f'Guides current: {len(LANGS)} packs')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ParseError, OSError) as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2) from None
