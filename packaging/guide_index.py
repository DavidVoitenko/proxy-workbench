"""Build compact per-language guide search indexes for the website and Telegram bot.

Reads docs/start/*.md and packaging/guide_words.json and writes:
  docs/assets/guides/<lang>.json  (<= 40,000 bytes UTF-8 each)

Also exposes build_bot_index() for packaging/telegram-bot/build.py.
"""
from __future__ import annotations

import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'docs' / 'start'
SITE_DATA = ROOT / 'docs' / '_data' / 'site'
WORDS_FILE = ROOT / 'packaging' / 'guide_words.json'
OUT_DIR = ROOT / 'docs' / 'assets' / 'guides'

EXCLUDED_SLUGS = {'no-key'}
MAX_SITE_BYTES = 40000
SOFT_SITE_BYTES = 39500

HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*#*\s*$')
EXPLICIT_ID_RE = re.compile(r'<a\s+id="([^"]+)"\s*>\s*</a>')
LINK_RE = re.compile(r'\[([^\]]+)\]\([^)]*\)')
TAG_RE = re.compile(r'<[^>]+>')
BOLD_RE = re.compile(r'(\*\*|__)(.*?)\1')
ITAL_RE = re.compile(r'(\*|_)(.*?)\1')
TOKEN_RE = re.compile(r'[\p{L}\p{M}\p{N}]+' if False else r'\w+', re.UNICODE)


def _languages() -> list[str]:
    return sorted(p.stem for p in SITE_DATA.glob('*.yml'))


def _english_slugs() -> list[str]:
    slugs = []
    for path in sorted(START.glob('*.md')):
        if '.' in path.stem:
            continue
        if path.stem in EXCLUDED_SLUGS:
            continue
        slugs.append(path.stem)
    return slugs


def _clean_plain(text: str) -> str:
    text = LINK_RE.sub(r'\1', text)
    text = TAG_RE.sub('', text)
    text = html.unescape(text)
    text = text.replace('`', '')
    text = BOLD_RE.sub(r'\2', text)
    text = ITAL_RE.sub(r'\2', text)
    return re.sub(r'\s+', ' ', text).strip()


def gfm_id(heading: str) -> str:
    """Match Kramdown GFM auto_ids for GitHub Pages."""
    s = _clean_plain(heading).lower()
    out: list[str] = []
    for ch in s:
        if ch == ' ':
            out.append('-')
        elif ch in ('-', '_'):
            out.append(ch)
        else:
            cat = unicodedata.category(ch)
            if cat[0] in ('L', 'M', 'N') or cat == 'Pc':
                out.append(ch)
    return ''.join(out)


def _first_sentence(text: str) -> str:
    s = _clean_plain(text)
    if not s:
        return ''
    # Cut after sentence-ending punctuation followed by whitespace (avoiding version numbers like 4.7).
    m = re.search(r'([.!?。！？۔])(?:\s|$)', s)
    if m and m.end() >= 18:
        cand = s[:m.end()].strip()
        # Avoid cutting right after abbreviations like "e.g." / "i.e."
        if not re.search(r'\b(?:e\.g|i\.e|vs|etc|т\.е|т\.д|т\.п)\.$', cand, re.I):
            return cand
    return s


def _trim_chars(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rstrip()
    space = cut.rfind(' ')
    if space >= limit // 2:
        cut = cut[:space].rstrip(' ,;:-—–·•')
    return cut.rstrip('.…') + '…'


def _norm_tokens(text: str) -> set[str]:
    s = unicodedata.normalize('NFKC', text).lower().replace('ё', 'е').replace('ß', 'ss').replace('ı', 'i')
    s = re.sub(r'[أإآ]', 'ا', s)
    s = re.sub(r'[ةۀ]', 'ه', s)
    s = re.sub(r'[ىیئ]', 'ي', s)
    s = s.replace('ک', 'ك').replace('ؤ', 'و')
    s = re.sub(r'[\u064B-\u065F\u0670\u0640\u200C-\u200F]', '', s)
    s = re.sub(r'([a-z\u00C0-\u024F\u0300-\u036F]+)', lambda m: re.sub(r'[\u0300-\u036F]', '', unicodedata.normalize('NFD', m.group(1))), s)
    return {t for t in TOKEN_RE.findall(s) if len(t) >= 2}


def _parse_fm_value(fm: str, key: str) -> str:
    m = re.search(rf'^{key}:\s*(.+)$', fm, re.M)
    if not m:
        return ''
    raw = m.group(1).strip()
    if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
        try:
            if raw.startswith('"'):
                return str(json.loads(raw))
        except ValueError:
            pass
        return raw[1:-1]
    return raw


def _parse_guide(path: Path) -> tuple[str, str, list[tuple[str, str, bool]]]:
    """Return (title, description, [(heading_text, anchor_id, explicit_or_dup), ...])."""
    raw = path.read_text(encoding='utf-8').replace('\r\n', '\n')
    parts = raw.split('---\n', 2)
    if len(parts) >= 3 and parts[0] == '':
        fm, body = parts[1], parts[2]
    else:
        fm, body = '', raw
    title = _clean_plain(_parse_fm_value(fm, 'title'))
    desc = _first_sentence(_parse_fm_value(fm, 'description'))

    seen_ids: dict[str, int] = {}
    headings: list[tuple[str, str, bool]] = []
    lines = body.split('\n')
    in_fence = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        h_raw = m.group(2)
        h_text = _clean_plain(h_raw)
        if not h_text:
            continue
        auto_base = gfm_id(h_raw)
        count = seen_ids.get(auto_base, -1) + 1
        seen_ids[auto_base] = count
        auto_id = auto_base if count == 0 else f'{auto_base}-{count}'
        if level != 2:
            continue
        # Look up to 3 non-empty lines above for an explicit <a id="...">.
        explicit = ''
        non_empty = 0
        for back in range(idx - 1, max(-1, idx - 6), -1):
            prev = lines[back].strip()
            if not prev:
                continue
            em = EXPLICIT_ID_RE.search(prev)
            if em:
                explicit = em.group(1)
                break
            non_empty += 1
            if non_empty >= 1:
                break
        anchor = explicit or auto_id
        # Store explicit anchor pair only when client's gfmId(h_text) would not match it.
        needs_id = bool(explicit) or (count > 0) or (gfm_id(h_text) != anchor)
        headings.append((h_text, anchor, needs_id))
    return title, desc, headings


def _load_words() -> dict[str, dict[str, str]]:
    return json.loads(WORDS_FILE.read_text(encoding='utf-8'))


def _merge_words(parts: list[str], existing_tokens: set[str]) -> str:
    seen: set[str] = set()
    kept: list[str] = []
    for part in parts:
        for tok in part.split():
            norm_set = _norm_tokens(tok)
            norm = min(norm_set, key=lambda s: (-len(s), s)) if norm_set else tok.lower()
            if not norm or norm in seen or norm in existing_tokens:
                continue
            seen.add(norm)
            kept.append(tok)
    return ' '.join(kept)


def _heading_entry(text: str, anchor: str, needs_id: bool):
    return [text, anchor] if needs_id else text


def _pick_headings(slug: str, headings: list[tuple[str, str, bool]], title_tokens: set[str], cap: int):
    if cap <= 0:
        return []
    forced = []
    rest = []
    for h_text, anchor, needs_id in headings:
        if slug == 'it-does-not-work' and anchor == 'tree':
            forced.append((h_text, anchor, needs_id))
        else:
            novel = len(_norm_tokens(h_text) - title_tokens)
            rest.append((novel, h_text, anchor, needs_id))
    # Keep headings with the most distinctive words not already in the title.
    rest_sorted = sorted(enumerate(rest), key=lambda x: (-x[1][0], x[0]))
    chosen_indices = {i for i, _ in rest_sorted[:max(0, cap - len(forced))]}
    out = []
    for h_text, anchor, needs_id in forced:
        out.append(_heading_entry(h_text, anchor, needs_id))
    for i, (_, h_text, anchor, needs_id) in enumerate(rest):
        if i in chosen_indices:
            out.append(_heading_entry(h_text, anchor, needs_id))
    return out


def _serialize(lang: str, entries: list[list]) -> bytes:
    payload = {'l': lang, 'i': entries}
    return json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def build_site_index(lang: str, slugs: list[str] | None = None, words_map: dict | None = None) -> bytes:
    slugs = slugs if slugs is not None else _english_slugs()
    words_map = words_map if words_map is not None else _load_words()
    common_words = words_map.get('_common', {})
    lang_words = words_map.get(lang, {})

    parsed = []
    h_freq: Counter[str] = Counter()
    for slug in slugs:
        localized = START / (f'{slug}.md' if lang == 'en' else f'{slug}.{lang}.md')
        is_fallback = False
        if localized.is_file():
            path = localized
        else:
            path = START / f'{slug}.md'
            is_fallback = (lang != 'en')
        title, desc, headings = _parse_guide(path)
        for h_text, _, _ in headings:
            h_freq[h_text.lower()] += 1
        parsed.append((slug, is_fallback, title, desc, headings))

    # Drop generic repeated headings (except explicit #tree on it-does-not-work).
    filtered = []
    for slug, is_fallback, title, desc, headings in parsed:
        hs = [
            h for h in headings
            if (slug == 'it-does-not-work' and h[1] == 'tree') or h_freq[h[0].lower()] < 8
        ]
        filtered.append((slug, is_fallback, title, desc, hs))

    def render(h_cap: int, desc_cap: int | None, drop_h_text: bool = False) -> bytes:
        entries = []
        for slug, is_fallback, title, desc, hs in filtered:
            key = f'!{slug}' if is_fallback else slug
            t_tokens = _norm_tokens(title)
            d = _trim_chars(desc, desc_cap) if desc_cap else desc
            picked = [] if drop_h_text else _pick_headings(slug, hs, t_tokens, h_cap)
            h_texts = [p[0] if isinstance(p, list) else p for p in picked]
            existing = t_tokens | _norm_tokens(d)
            for ht in h_texts:
                existing |= _norm_tokens(ht)
            parts = [common_words.get(slug, '')]
            if is_fallback:
                parts.append(words_map.get('en', {}).get(slug, ''))
            else:
                parts.append(lang_words.get(slug, ''))
            syns = _merge_words(parts, existing)
            row: list = [key, title, d]
            if picked or syns:
                row.append(picked)
            if syns:
                row.append(syns)
            entries.append(row)
        return _serialize(lang, entries)

    # First try full headings and descriptions, then gracefully trim to fit <= 40 KB.
    candidates = [
        (99, None, False),
        (5, None, False),
        (4, None, False),
        (3, None, False),
        (2, None, False),
        (1, None, False),
        (1, 140, False),
        (1, 110, False),
        (1, 90, False),
        (1, 72, False),
        (1, 56, False),
        (1, 44, False),
        (0, 72, True),
        (0, 56, True),
        (0, 44, True),
        (0, 36, True),
    ]
    raw = b''
    for h_cap, desc_cap, drop_h in candidates:
        raw = render(h_cap, desc_cap, drop_h)
        if len(raw) <= SOFT_SITE_BYTES:
            break
    if len(raw) > MAX_SITE_BYTES:
        raise ValueError(f'{lang} guide index exceeds {MAX_SITE_BYTES} bytes: {len(raw)}')
    return raw


def _distinctive_tokens(text: str, exclude: set[str], limit: int = 6) -> list[str]:
    out = []
    seen = set(exclude)
    for tok in TOKEN_RE.findall(text):
        low = unicodedata.normalize('NFKC', tok).lower().replace('ё', 'е')
        if len(low) < 4 or low in seen or low.isdigit():
            continue
        seen.add(low)
        out.append(tok.lower())
        if len(out) >= limit:
            break
    return out


def build_bot_index() -> dict:
    """Compact cross-language guide index for packaging/telegram-bot/worker.js."""
    slugs = _english_slugs()
    words_map = _load_words()
    common_words = words_map.get('_common', {})
    common_by_idx: dict[str, str] = {}
    for idx, slug in enumerate(slugs):
        cw = common_words.get(slug, '').strip()
        if cw:
            common_by_idx[str(idx)] = cw

    langs_out: dict[str, list] = {}
    for site_lang in _languages():
        bot_lang = 'zh' if site_lang == 'zh-CN' else site_lang
        lang_words = words_map.get(site_lang, {})
        entries: list = []
        for slug in slugs:
            localized = START / (f'{slug}.md' if site_lang == 'en' else f'{slug}.{site_lang}.md')
            is_fallback = False
            if localized.is_file():
                path = localized
            else:
                path = START / f'{slug}.md'
                is_fallback = (site_lang != 'en')
            title, desc, headings = _parse_guide(path)
            t_tokens = _norm_tokens(title)
            syn_src = words_map.get('en', {}).get(slug, '') if is_fallback else lang_words.get(slug, '')
            syns = _merge_words([syn_src], t_tokens | _norm_tokens(common_words.get(slug, '')))
            # Add a couple distinctive tokens from desc/headings when there are no explicit synonyms
            # (or when explicit synonyms are short) within a tight byte budget.
            extra_tokens: list[str] = []
            if not is_fallback and (not syns or len(syns.encode('utf-8')) < 80):
                src = desc + ' ' + ' '.join(h[0] for h in headings[:2])
                extra_tokens = _distinctive_tokens(src, t_tokens | _norm_tokens(common_words.get(slug, '')) | _norm_tokens(syns), 5 if not syns else 3)
            kw_parts = []
            if syns:
                kw_parts.append(syns)
            if extra_tokens:
                kw_parts.append(' '.join(extra_tokens))
            kw = ' '.join(kw_parts).strip()
            # Keep per-guide keywords compact so worker.js stays well under 1 MB.
            if len(kw.encode('utf-8')) > 120:
                kept = []
                used = 0
                for tok in kw.split():
                    cost = len(tok.encode('utf-8')) + (1 if kept else 0)
                    if used + cost > 120:
                        break
                    kept.append(tok)
                    used += cost
                kw = ' '.join(kept)
            label = f'!{title}' if is_fallback else title
            if kw:
                entries.append([label, kw])
            else:
                entries.append(label)
        langs_out[bot_lang] = entries

    return {'s': slugs, 'c': common_by_idx, 'l': langs_out}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--write', action='store_true', help='write docs/assets/guides/<lang>.json')
    group.add_argument('--check', action='store_true', help='check generated indexes are current and <= 40 KB')
    args = parser.parse_args(argv)

    slugs = _english_slugs()
    words_map = _load_words()
    stale: list[str] = []
    sizes: list[tuple[str, int]] = []
    for lang in _languages():
        raw = build_site_index(lang, slugs, words_map)
        sizes.append((lang, len(raw)))
        path = OUT_DIR / f'{lang}.json'
        if path.is_file() and path.read_bytes() == raw:
            continue
        stale.append(lang)
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    max_lang, max_size = max(sizes, key=lambda x: x[1])
    min_lang, min_size = min(sizes, key=lambda x: x[1])
    prefix = 'Stale' if args.check else 'Written'
    print(f'{prefix}: {", ".join(stale) if stale else "nothing"} (24 files; min {min_lang}={min_size} B, max {max_lang}={max_size} B)')
    return 1 if (args.check and stale) else 0


if __name__ == '__main__':
    sys.exit(main())
