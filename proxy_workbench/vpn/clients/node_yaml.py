"""Restricted Clash lists. Reuse workspace YAML scanning, never load a core profile."""
from __future__ import annotations

import re

from proxy_workbench.workspace import yaml
from proxy_workbench.base.route_policy import unique_fields


def _field(text, line):
    entry = yaml._split_mapping_entry(text, line)
    if not entry:
        raise ValueError
    key, raw = entry
    if not raw or len(raw) > 1024:
        raise ValueError
    if key == 'alpn' and re.fullmatch(r"""\[ *(?:h3|"h3"|'h3') *\]""", raw):
        return key, ['h3']
    # A bare password or label beginning with a number or punctuation can
    # have different implicit types in YAML readers. Require quotes instead.
    if key in ('name', 'password') and not raw.startswith(("'", '"')):
        if not raw[0].isalpha() or not re.fullmatch(r'[\w ./+=-]+', raw):
            raise ValueError
    return key, yaml._parse_scalar(raw, line)


def _inline(text, line):
    """One flat flow mapping. A comma in a quoted value is literal."""
    if not text.endswith('}'):
        raise ValueError
    start = pos = 1
    while pos < len(text) - 1:
        if text[pos] in ('"', "'"):
            pos += yaml._scan_quoted_end(text[pos:], line) + 1
        else:
            if text[pos] == ',':
                yield _field(text[start:pos].strip(' '), line)
                start = pos + 1
            pos += 1
    yield _field(text[start:-1].strip(' '), line)


def loads(text, *, max_bytes, max_nodes):
    """One block sequence of flat rows. No recursion, expansion or type guessing."""
    screened = yaml._decode_and_screen_raw(text, max_bytes=max_bytes)
    lines, _ = yaml._tokenize_lines(screened)
    if len(lines) < 2 or lines[0].indent or lines[0].text != 'proxies:':
        raise ValueError
    rows = []
    indent = lines[1].indent
    pos = 1
    while pos < len(lines):
        line = lines[pos]
        if len(rows) >= max_nodes or line.indent != indent or not line.text.startswith('- '):
            raise ValueError
        pos += 1
        first = line.text[1:].lstrip(' ')
        if first.startswith('{'):
            rows.append(unique_fields(_inline(first, line.lineno)))
            continue
        column = indent + len(line.text) - len(first)
        pairs = []
        text = first
        while True:
            if text == 'alpn:' and pos < len(lines) and lines[pos].indent >= column and re.fullmatch(
                    r"""- +(?:h3|"h3"|'h3')""", lines[pos].text):
                pairs.append(('alpn', ['h3']))
                pos += 1
            else:
                pairs.append(_field(text, line.lineno))
            if pos == len(lines) or lines[pos].indent != column:
                break
            line = lines[pos]
            text = line.text
            pos += 1
        rows.append(unique_fields(pairs))
    return {'proxies': rows}
