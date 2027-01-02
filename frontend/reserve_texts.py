"""Keep the English texts inside the HTML equal to the dictionary.

They are seen for a moment before the scripts run, by readers of the source and by tools that read the page
without scripts. The dictionary `app/en.mjs` is the only place where a text is written.
"""
from __future__ import annotations

import argparse
import html
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parent
_LINE = re.compile(r'''^    '([\w.~-]+)':\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'),?$''', re.M)
_ESCAPE = re.compile(r'\\(?:u([0-9a-fA-F]{4})|(.))')
_TAG = re.compile(r'<[a-zA-Z][^<>]*\sdata-i18n[^<>]*>')
_NAME = re.compile(r'\sdata-i18n(?:-([a-z-]+))?="([^"]+)"')
_SIGNS = {'n': '\n', 't': '\t', 'r': '\r'}


def words(source):
    """The texts of `en.mjs` by key."""
    def plain(text):
        return _ESCAPE.sub(lambda found: chr(int(found[1], 16)) if found[1] else _SIGNS.get(found[2], found[2]), text)
    return {found[1]: plain(found[2] if found[2] is not None else found[3]) for found in _LINE.finditer(source)}


def corrected(page, texts):
    """The same page with the texts of the dictionary. A text with a gap for a number or a name stays as it is."""
    parts, at = [], 0
    for tag in _TAG.finditer(page):
        opening = tag[0]
        body = None
        for name, key in _NAME.findall(opening):
            text = texts.get(key)
            if text is None or '{' in text or name == 'html':
                continue
            if name:
                opening = re.sub(rf'(\s{re.escape(name)}=")[^"]*(")',
                                 lambda found: found[1] + html.escape(text).replace('&#x27;', "'") + found[2], opening, count=1)
            else:
                body = html.escape(text, quote=False)
        parts += [page[at:tag.start()], opening]
        at = tag.end()
        if body is not None:
            end = page.index('<', at)       # Only an element that holds nothing but its text. An empty one stays empty.
            before = html.unescape(page[at:end]).strip()
            if before and before != html.unescape(body) and page.startswith('</' + re.match(r'<(\w+)', opening)[1], end):
                parts.append(body)
                at = end
    return ''.join(parts) + page[at:]


def stale(root=ROOT):
    """The source files whose texts differ, with their corrected content."""
    texts, found = words((root / 'app' / 'en.mjs').read_text(encoding='utf-8')), {}
    for path in sorted((root / 'index').glob('*.html')):
        page = path.read_text(encoding='utf-8')
        if (right := corrected(page, texts)) != page:
            found[path] = right
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('--write', action='store_true', help='correct the files; run frontend/build.py --write afterwards')
    args = parser.parse_args()
    found = stale()
    for path, page in found.items():
        if args.write:
            path.write_text(page, encoding='utf-8')
        print('Corrected' if args.write else 'Differs', path.name)
    return int(bool(found) and not args.write)


if __name__ == '__main__':
    sys.exit(main())
