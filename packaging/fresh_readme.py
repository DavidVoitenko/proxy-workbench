"""Build the branch README, per-country files, protocol proxy lists and SVG badges for `servers`.

    python packaging/fresh_readme.py --new-dir DIR [--prev-dir DIR] --out-dir DIR

Every parsing, grouping, SVG badge and README rendering decision lives in pure functions
with no network calls. The workflow "Fresh public servers" runs this after collecting
`fresh.txt` and `proxies.txt`, then publishes the resulting folder as a single commit on the
orphan branch `servers`.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
import datetime
import html
import importlib.util
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_sibling(name: str, filename: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_servers = _load_sibling('fresh_servers', 'fresh_servers.py')
fresh_proxies = _load_sibling('fresh_proxies', 'fresh_proxies.py')
fresh_history = _load_sibling('fresh_history', 'fresh_history.py')
fresh_life = _load_sibling('fresh_life', 'fresh_life.py')
fresh_opens = _load_sibling('fresh_opens', 'fresh_opens.py')
fresh_proxy_countries = _load_sibling('fresh_proxy_countries', 'fresh_proxy_countries.py')
fresh_proxy_lists = _load_sibling('fresh_proxy_lists', 'fresh_proxy_lists.py')
fresh_quality = _load_sibling('fresh_quality', 'fresh_quality.py')

fresh_iphone = _load_sibling('fresh_iphone', 'fresh_iphone.py')

DEFAULT_REPO = 'DavidVoitenko/proxy-workbench'
DEFAULT_BRANCH = 'servers'
LIVE_PAGE_URL = 'https://proxyworkbench.com/servers.html'
_FLAG_RE = re.compile(r'[\U0001F1E6-\U0001F1FF]{2}')
_DELAY_RE = re.compile(r'(?<!\d)([0-9]{1,9})\s*ms\s*$')
_LIFE_RE = re.compile(r'^([0-9]{1,9})\s*h$')
_SPEED_RE = re.compile(r'^([0-9]{1,9}(?:\.[0-9]{1,9})?)\s*(Mbps|kbps)$')
_COUNTRY_FILE_RE = re.compile(r'^([A-Z]{2})\.txt$')
_BADGE_FONT = "Verdana,Geneva,DejaVu Sans,sans-serif"


def _decode_vmess_title(line: str) -> str:
    payload = line[len('vmess://'):].strip()
    if not payload:
        return ''
    padded = payload + ('=' * ((4 - len(payload) % 4) % 4))
    raw = None
    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            raw = decoder(padded.encode('ascii'))
            break
        except (ValueError, UnicodeEncodeError):
            continue
    if raw is None:
        return ''
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return ''
    if not isinstance(data, dict):
        return ''
    ps = data.get('ps')
    return ps if isinstance(ps, str) else ''


def _title_from_link(line: str) -> str:
    stripped = line.strip()
    if not stripped or '://' not in stripped:
        return ''
    if stripped.lower().startswith('vmess://'):
        return _decode_vmess_title(stripped)
    if '#' not in stripped:
        return ''
    _, fragment = stripped.rsplit('#', 1)
    return unquote(fragment)


def parse_server_marks(line: str) -> tuple[str | None, int | None, int, int]:
    """Extract (ISO alpha-2 country code, delay_ms, life_hours, kbps) from one share link line."""
    if not isinstance(line, str) or len(line) > fresh_iphone.iphone_profiles.MAX_INPUT_LINE_BYTES:
        return None, None, 0, 0
    title = _title_from_link(line)
    if not title:
        return None, None, 0, 0
    parts = [part.strip() for part in title.split(' · ')]
    head = parts[0]
    code = None
    flag_match = _FLAG_RE.search(head)
    if flag_match is not None:
        pair = flag_match.group(0)
        candidate = ''.join(chr(ord(ch) - 0x1F1E6 + ord('A')) for ch in pair)
        code = fresh_servers.valid_country(candidate)
    delay = None
    delay_match = _DELAY_RE.search(head)
    if delay_match is not None:
        parsed_delay = int(delay_match.group(1))
        if parsed_delay > 0:
            delay = parsed_delay
    life_hours = 0
    kbps = 0
    for part in parts[1:]:
        life_match = _LIFE_RE.fullmatch(part)
        if life_match is not None:
            life_hours = int(life_match.group(1))
            continue
        speed_match = _SPEED_RE.fullmatch(part)
        if speed_match is not None:
            value = float(speed_match.group(1))
            unit = speed_match.group(2)
            kbps = int(round(value * 1000)) if unit == 'Mbps' else int(round(value))
    return code, delay, life_hours, kbps


def parse_server_entry(line: str) -> tuple[str | None, int | None]:
    """Extract (ISO alpha-2 country code, delay_ms) from one share link line."""
    code, delay, _, _ = parse_server_marks(line)
    return code, delay


def split_servers_by_country(fresh_text: str) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Group share links by validated country code, each country in the order of the list.

    The collector has put them in that order, and it knows more than a title says: how steady a server was in the last
    day, which machine is behind it and whose it is.
    """
    by_country: dict[str, list[str]] = defaultdict(list)
    best_ms: dict[str, int] = {}
    if not isinstance(fresh_text, str):
        return {}, {}
    for raw in fresh_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        code, delay = parse_server_entry(line)
        if code is None:
            continue
        by_country[code].append(line)
        if delay is not None and (code not in best_ms or delay < best_ms[code]):
            best_ms[code] = delay
    return {code: by_country[code] for code in sorted(by_country)}, {code: best_ms[code] for code in sorted(best_ms)}


def split_proxies_by_kind(proxies_text: str) -> dict[str, list[str]]:
    """Split proxy lines into {'http': [...], 'socks5': [...]}."""
    result: dict[str, list[str]] = {'http': [], 'socks5': []}
    if not isinstance(proxies_text, str):
        return result
    for raw in proxies_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith('http://'):
            result['http'].append(line)
        elif lower.startswith('socks5://'):
            result['socks5'].append(line)
    return result


def _estimate_text_width(text: str) -> int:
    total = 0.0
    for ch in text:
        code = ord(ch)
        if ch in 'ilIj.,:;| ':
            total += 4.2
        elif ch in 'mwMW':
            total += 9.5
        elif 0x0400 <= code <= 0x04FF:
            total += 7.1
        elif ch.isupper():
            total += 7.6
        elif ch.isdigit():
            total += 6.9
        else:
            total += 6.4
    return max(16, int(round(total)) + 12)


def render_badge_svg(label: str, value: str, *, color: str = '#0f9d6b') -> str:
    """Generate a compact, self-contained 20px-high SVG badge."""
    safe_label = html.escape(label, quote=True)
    safe_value = html.escape(value, quote=True)
    safe_color = html.escape(color, quote=True)
    aria = html.escape(f'{label}: {value}', quote=True)
    left_w = _estimate_text_width(label)
    right_w = _estimate_text_width(value)
    total_w = left_w + right_w
    left_cx = left_w / 2
    right_cx = left_w + right_w / 2
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="20" '
        f'viewBox="0 0 {total_w} 20" role="img" aria-label="{aria}">\n'
        f'  <title>{aria}</title>\n'
        f'  <rect width="{total_w}" height="20" rx="3" fill="#334155"/>\n'
        f'  <path fill="{safe_color}" d="M{left_w} 0h{right_w - 3}a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H{left_w}z"/>\n'
        f'  <g fill="#fff" text-anchor="middle" font-family="{_BADGE_FONT}" font-size="11">\n'
        f'    <text x="{left_cx:.1f}" y="14">{safe_label}</text>\n'
        f'    <text x="{right_cx:.1f}" y="14" font-weight="600">{safe_value}</text>\n'
        f'  </g>\n'
        f'</svg>\n'
    )


def _parse_timestamp(value: str | None) -> datetime.datetime | None:
    try:
        return fresh_history.parse_utc(value)
    except OverflowError:
        return None


def _format_utc(value: str | None) -> str | None:
    dt = _parse_timestamp(value)
    if dt is None:
        return None
    return dt.strftime('%Y-%m-%d %H:%M UTC')


def _format_short_utc(value: str | None, fallback: str) -> str:
    dt = _parse_timestamp(value)
    if dt is None:
        return fallback
    return dt.strftime('%H:%M UTC')


def _summary_counts(
    fresh_summary: dict | None,
    proxies_summary: dict | None,
) -> tuple[int, int, int, dict[str, int]]:
    server_count = 0
    countries: dict[str, int] = {}
    if isinstance(fresh_summary, dict):
        raw_pub = fresh_summary.get('published')
        if type(raw_pub) is int and raw_pub >= 0:
            server_count = raw_pub
        raw_countries = fresh_summary.get('countries')
        if isinstance(raw_countries, dict):
            for key, val in raw_countries.items():
                code = fresh_servers.valid_country(key)
                if code is not None and type(val) is int and val > 0:
                    countries[code] = val
        if not server_count and countries:
            server_count = sum(countries.values())
    proxy_count = 0
    if isinstance(proxies_summary, dict):
        raw_pub = proxies_summary.get('published')
        if type(raw_pub) is int and raw_pub >= 0:
            proxy_count = raw_pub
        elif isinstance(proxies_summary.get('countries'), dict):
            proxy_count = sum(v for v in proxies_summary['countries'].values() if type(v) is int and v > 0)
    return server_count, len(countries), proxy_count, countries


def render_badges(
    fresh_summary: dict | None,
    proxies_summary: dict | None,
) -> dict[str, str]:
    """Return relative SVG badge paths under `servers/` mapped to SVG XML text."""
    server_count, country_count, _, _ = _summary_counts(fresh_summary, proxies_summary)
    checked_at = None
    if isinstance(fresh_summary, dict):
        checked_at = fresh_summary.get('checked_at')
    if not checked_at and isinstance(proxies_summary, dict):
        checked_at = proxies_summary.get('checked_at')
    time_en = _format_short_utc(checked_at, 'every 3h')
    time_ru = _format_short_utc(checked_at, '3 ч')
    return {
        'servers/badge.svg': render_badge_svg('servers working now', str(server_count)),
        'servers/countries.svg': render_badge_svg('countries', str(country_count)),
        'servers/checked.svg': render_badge_svg('checked every 3 hours', time_en, color='#0b7d57'),
        'servers/badge.ru.svg': render_badge_svg('серверов сейчас', str(server_count)),
        'servers/countries.ru.svg': render_badge_svg('стран', str(country_count)),
        'servers/checked.ru.svg': render_badge_svg('проверка каждые 3 часа', time_ru, color='#0b7d57'),
    }


def _plural(count: int, one: str, many: str) -> str:
    return f'{count} {one if count == 1 else many}'


def _read_country_files(source_dir: Path | None, limit: int) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Read validated per-country files from `source_dir/servers`, capped at `limit` lines each."""
    if source_dir is None:
        return {}, {}
    servers_dir = source_dir / 'servers'
    if source_dir.is_symlink() or servers_dir.is_symlink() or not servers_dir.is_dir():
        return {}, {}
    by_country: dict[str, list[str]] = {}
    best_ms: dict[str, int] = {}
    for path in sorted(servers_dir.iterdir()):
        if not path.is_file():
            continue
        match = _COUNTRY_FILE_RE.fullmatch(path.name)
        if match is None:
            continue
        code = fresh_servers.valid_country(match.group(1))
        if code is None:
            continue
        text = fresh_proxies._read_server_list(path)
        if not text:
            continue
        parsed, parsed_best = split_servers_by_country(text)
        rows = parsed.get(code)
        if rows:
            by_country[code] = rows[:max(0, limit)]
            if code in parsed_best:
                best_ms[code] = parsed_best[code]
    return by_country, best_ms


def _count_machines(summary: dict | None) -> int:
    places = summary.get('machines') if isinstance(summary, dict) else None
    if not isinstance(places, dict):
        return 0
    return sum(n for code, n in places.items() if fresh_servers.valid_country(code) and type(n) is int and n > 0)


def _source_table(summary: dict | None) -> list[str]:
    """The open lists with what each of them gave, the best first. Nothing when the summary does not have it."""
    table = summary.get('sources') if isinstance(summary, dict) else None
    if not isinstance(table, dict):
        return []
    rows = []
    for source in fresh_servers.public_nodes.catalog():
        row = table.get(source.id)
        cells = [row.get(name) for name in ('named', 'asked', 'answered')] if isinstance(row, dict) else []
        if len(cells) != 3 or any(type(cell) is not int or cell < 0 for cell in cells) or cells[2] > cells[0]:
            continue
        rows.append((-cells[2], source.id, source.homepage.removeprefix('https://github.com/'), source.homepage, *cells))
    if not rows:
        return []
    several = Counter(title for _, _, title, *_ in rows)        # one author can have several lists
    return [
        '## Where the servers come from',
        '',
        'The authors of these lists publish them openly. Many servers stand in several lists.',
        '',
        '| List | Servers named | Asked | Answered |',
        '| --- | ---: | ---: | ---: |',
        *(f'| [{title}]({home}){f", {name}" if several[title] > 1 else ""} | {named or "did not arrive"} | {asked} | {answered} |'
          for _, name, title, home, named, asked, answered in sorted(rows)),
        '',
    ]


def render_readme(
    fresh_summary: dict | None,
    proxies_summary: dict | None,
    *,
    best_ms: dict[str, int] | None = None,
    server_files: set[str] | None = None,
    file_counts: dict[str, int] | None = None,
    proxy_kinds: dict[str, int] | None = None,
    survival: dict | None = None,
    has_reliable: bool = False,
    reliable_count: int = 0,
    has_iphone_profiles: bool = False,
    survival_buckets: dict | None = None,
    repo: str = DEFAULT_REPO,
    branch: str = DEFAULT_BRANCH,
) -> str:
    """Render the complete README.md for the `servers` branch."""
    server_count, country_count, proxy_count, countries = _summary_counts(fresh_summary, proxies_summary)
    best_lookup = dict(best_ms or {})
    if not best_lookup and isinstance(fresh_summary, dict) and isinstance(fresh_summary.get('best_ms'), dict):
        best_lookup = {
            k: v for k, v in fresh_summary['best_ms'].items()
            if isinstance(k, str) and type(v) is int and v > 0
        }
    kinds = dict(proxy_kinds or {})
    if not kinds and isinstance(proxies_summary, dict) and isinstance(proxies_summary.get('kinds'), dict):
        kinds = {
            k: int(v) for k, v in proxies_summary['kinds'].items()
            if k in ('http', 'socks5') and type(v) is int and v >= 0
        }
    raw_base = f'https://raw.githubusercontent.com/{repo}/{branch}'
    cdn_base = f'https://cdn.jsdelivr.net/gh/{repo}@{branch}'
    repo_url = f'https://github.com/{repo}'

    srv_time = _format_utc(fresh_summary.get('checked_at') if isinstance(fresh_summary, dict) else None)
    prx_time = _format_utc(proxies_summary.get('checked_at') if isinstance(proxies_summary, dict) else None)
    if srv_time and prx_time and srv_time != prx_time:
        prx_short = _format_short_utc(proxies_summary.get('checked_at'), prx_time)
        time_line = f'Checked at {srv_time} (proxies at {prx_short}). Updated every 3 hours.'
    elif srv_time:
        time_line = f'Checked at {srv_time}. Updated every 3 hours.'
    elif prx_time:
        time_line = f'Proxies checked at {prx_time}. Updated every 3 hours.'
    else:
        time_line = 'Updated every 3 hours.'

    summary_line = (
        f'**{_plural(server_count, "server", "servers")}, '
        f'{_plural(country_count, "country", "countries")}, '
        f'{_plural(proxy_count, "proxy", "proxies")}**'
    )

    clean_survival = fresh_history.sanitize_survival(survival)
    if clean_survival is None and isinstance(fresh_summary, dict):
        clean_survival = fresh_history.sanitize_survival(fresh_summary.get('survival'))
    survival_pct_val = fresh_history.survival_pct(clean_survival)

    lines = [
        f'Made by [Proxy Workbench]({repo_url}), the free VPN with one button '
        f'([live page]({LIVE_PAGE_URL})). A star helps others to find the list.',
        '',
        '# Checked public servers and free proxies',
        '',
        summary_line,
        '',
        time_line,
    ]
    if survival_pct_val is not None:
        age_min = clean_survival.get('age_min') if isinstance(clean_survival, dict) else None
        if type(age_min) is int and (age_min < 90 or age_min > 240):
            hours = max(1, int(round(age_min / 60)))
            age_label = '1 hour' if hours == 1 else f'{hours} hours'
            lines.extend([
                '',
                f'Of the servers checked about {age_label} ago {survival_pct_val} % still work.',
            ])
        else:
            lines.extend([
                '',
                f'Of the servers checked three hours ago {survival_pct_val} % still work.',
            ])
    clean_buckets = fresh_quality.sanitize_survival_buckets(survival_buckets)
    if clean_buckets:
        bucket_labels = (('about_1h', 'about 1 h'), ('about_3h', 'about 3 h'), ('about_6h', 'about 6 h'))
        parts = [f"{label}: {clean_buckets[key]['pct']} %" for key, label in bucket_labels if key in clean_buckets]
        if parts:
            lines.extend([
                '',
                f"Recent rechecks by age: {', '.join(parts)}.",
            ])
    if machines := _count_machines(fresh_summary):
        lines.extend([
            '',
            f'Behind them are {_plural(machines, "different machine", "different machines")}. Some have several doors, '
            'and a list names every machine once before it comes to the second ones.',
        ])
    lines.extend([
        '',
        'Each VPN server opened a page and showed its real exit country without WARP. '
        'Each HTTP and SOCKS5 proxy opened an HTTPS page twice without a login.',
        '',
        '## Copy links',
        '',
        '| List | Raw GitHub | jsDelivr mirror |',
        '| --- | --- | --- |',
    ])

    def _link_row(title: str, rel_path: str) -> str:
        return f'| {title} | `{raw_base}/{rel_path}` | `{cdn_base}/{rel_path}` |'

    lines.append(_link_row('All VPN servers', 'fresh.txt'))
    if has_reliable:
        rel_label = (
            f'Most reliable VPN servers ({reliable_count})'
            if reliable_count > 0 else 'Most reliable VPN servers (first press)'
        )
        lines.append(_link_row(rel_label, 'reliable.txt'))
    if has_iphone_profiles:
        lines.append(_link_row('iPhone auto-switching profile (sing-box, Karing, Hiddify)', 'iphone.json'))
        lines.append(_link_row('iPhone auto-switching profile (Clash, Mihomo)', 'iphone.yaml'))
    lines.append(_link_row('All free proxies', 'proxies.txt'))
    http_count = kinds.get('http', 0)
    socks5_count = kinds.get('socks5', 0)
    if http_count or not kinds:
        http_label = f'HTTP proxies ({http_count})' if kinds else 'HTTP proxies'
        lines.append(_link_row(http_label, 'proxies/http.txt'))
    if socks5_count or not kinds:
        socks5_label = f'SOCKS5 proxies ({socks5_count})' if kinds else 'SOCKS5 proxies'
        lines.append(_link_row(socks5_label, 'proxies/socks5.txt'))
    lines.append(_link_row('Summary JSON (servers and proxies)', 'fresh.json'))
    lines.append(_link_row('Proxy counts JSON', 'proxies.json'))
    lines.append(_link_row('History JSON (last 90 days)', 'history.json'))
    lines.append(_link_row('One country (replace DE)', 'servers/DE.txt'))
    if has_iphone_profiles:
        lines.append(_link_row('One country sing-box profile (replace DE)', 'servers/DE.json'))
        lines.append(_link_row('One country Clash profile (replace DE)', 'servers/DE.yaml'))
    lines.append('')

    lines.append('## Countries')
    lines.append('')
    if countries:
        lines.append('| Country | Servers | Best answer | File |')
        lines.append('| --- | ---: | ---: | --- |')
        ordered = sorted(
            countries.items(),
            key=lambda item: (-item[1], best_lookup.get(item[0], 10**9), item[0]),
        )
        for code, count in ordered:
            label = f'{fresh_servers.flag(code)} {fresh_servers.country_name(code)}'
            shown_count = file_counts.get(code, count) if file_counts is not None else count
            delay = best_lookup.get(code)
            best_text = f'{delay} ms' if delay is not None else '-'
            has_file = server_files is None or code in server_files
            if has_file:
                rel = f'servers/{code}.txt'
                file_cell = f'[{rel}]({rel}) · [raw]({raw_base}/{rel}) · [jsDelivr]({cdn_base}/{rel})'
            else:
                file_cell = '-'
            lines.append(f'| {label} | {shown_count} | {best_text} | {file_cell} |')
    else:
        lines.append('No server counts are available in this snapshot.')
    lines.append('')

    lines.extend(_source_table(fresh_summary))
    lines.extend([
        '## How to use',
        '',
        '- **Proxy Workbench**: reads this list first when you press Connect or Find, then checks servers again from your own network.',
        '- **Hiddify**: add a new profile or subscription and paste the raw or jsDelivr link for `fresh.txt` or a country file such as `servers/DE.txt`. While it is open, it renews the list every 6 hours.',
        '- **v2rayN**: open Subscriptions, add a new item, paste the link, and update the subscription.',
        '- **Clash (Mihomo, FlClash, Clash Verge)**: open Proxy Workbench, let it check the list on your network, and export a Clash file.',
        '- **curl (for proxies)**: test a line from `proxies/http.txt` or `proxies/socks5.txt`:',
        '',
        '```sh',
        'curl -x http://HOST:PORT https://example.com/',
        'curl -x socks5h://HOST:PORT https://example.com/',
        '```',
        '',
        '## Safety note',
        '',
        'Strangers own these servers and proxies. They can see which sites you open and can read traffic without HTTPS. '
        'Do not enter passwords, open email or use your bank through them. '
        'A check from GitHub only shows that a server answered from GitHub at the time above; your own network can behave differently.',
        '',
        'The number at the end of a name, such as AS24940, says whose network the server stands in. '
        'It comes from [DB-IP](https://db-ip.com) under CC BY 4.0.',
        '',
        'Is your server in the list and you do not want that? '
        f'[We take it out](https://github.com/{repo}/blob/main/docs/terms.md#your-server).',
        '',
        f'Open the [live page with a map and search]({LIVE_PAGE_URL}) or return to [Proxy Workbench on GitHub]({repo_url}).',
        '',
    ])
    return '\n'.join(lines)


def _optional_opens(path: Path) -> dict | None:
    if path.is_symlink():
        return None
    try:
        doc = fresh_opens.load_opens(path)
        if doc and len(fresh_opens.format_opens(doc).encode('utf-8')) > fresh_opens.MAX_FILE_BYTES:
            return None
        return doc
    except (OverflowError, UnicodeError):
        return None


def build_branch_files(new_dir: Path, prev_dir: Path | None, out_dir: Path, *, now: str | None = None) -> dict:
    """Merge snapshots into an empty folder, split lists and render badges and the branch README."""
    # An old list left at the destination has not passed the previous-snapshot check.
    if out_dir.is_symlink() or (out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir()))):
        raise ValueError('Expected an empty output directory')
    for folder in (new_dir, prev_dir, out_dir):
        if folder is not None and any(p.is_symlink() for p in (folder, folder / 'servers', folder / 'proxies')):
            raise ValueError('Unsafe snapshot directory')
    merge_info = fresh_proxies.merge_published(new_dir, prev_dir, out_dir)
    summary = json.loads((out_dir / 'fresh.json').read_text(encoding='utf-8'))
    # Only the profiles actually built below belong in this snapshot.
    had_profiles = 'iphone_profiles' in summary
    summary.pop('iphone_profiles', None)
    proxies_summary = summary.get('proxies') if isinstance(summary.get('proxies'), dict) else None

    clean_survival = fresh_history.sanitize_survival(fresh_proxies._read_json_dict(new_dir / 'survival.json'))
    summary_changed = had_profiles
    if clean_survival is not None:
        summary['survival'] = {
            **clean_survival,
            'pct': fresh_history.survival_pct(clean_survival),
        }
        summary_changed = True

    best_ms: dict[str, int] = {}
    server_files: set[str] = set()
    protocols: dict[str, int] = {}
    file_counts: dict[str, int] = {}
    by_country: dict[str, list[str]] = {}
    fresh_path = out_dir / 'fresh.txt'
    if fresh_path.is_file():
        fresh_text = fresh_path.read_text(encoding='utf-8')
        protocols = fresh_history.count_server_protocols(fresh_text)
        if protocols:
            summary['protocols'] = protocols
            summary_changed = True
        by_country, best_ms = split_servers_by_country(fresh_text)
    country_src = new_dir if merge_info['servers_updated'] else prev_dir
    extra_by_country, extra_best = _read_country_files(country_src, fresh_servers.COUNTRY_FILE_LIMIT)
    for code in sorted(set(by_country) | set(extra_by_country)):
        seen: set[str] = set()
        merged_lines: list[str] = []
        for line in (*extra_by_country.get(code, ()), *by_country.get(code, ())):
            if line not in seen:
                seen.add(line)
                merged_lines.append(line)
        if not merged_lines:
            continue
        reparsed, reparsed_best = split_servers_by_country('\n'.join(merged_lines))
        rows = reparsed.get(code, [])[:fresh_servers.COUNTRY_FILE_LIMIT]
        if rows:
            by_country[code] = rows
            if code in reparsed_best:
                best_ms[code] = reparsed_best[code]
            elif code in extra_best:
                best_ms[code] = extra_best[code]
    if by_country:
        servers_dir = out_dir / 'servers'
        servers_dir.mkdir(parents=True, exist_ok=True)
        for code, rows in sorted(by_country.items()):
            if rows:
                fresh_servers._atomic_write(servers_dir / f'{code}.txt', '\n'.join(rows) + '\n')
                server_files.add(code)
                file_counts[code] = len(rows)
        if best_ms:
            summary['best_ms'] = {code: best_ms[code] for code in sorted(best_ms)}
            summary_changed = True

    proxy_kinds: dict[str, int] = {}
    proxies_path = out_dir / 'proxies.txt'
    if proxies_path.is_file():
        split_prx = split_proxies_by_kind(proxies_path.read_text(encoding='utf-8'))
        proxies_dir = out_dir / 'proxies'
        proxies_dir.mkdir(parents=True, exist_ok=True)
        for kind in ('http', 'socks5'):
            rows = split_prx[kind]
            proxy_kinds[kind] = len(rows)
            if rows:
                fresh_servers._atomic_write(proxies_dir / f'{kind}.txt', '\n'.join(rows) + '\n')
        if not merge_info['proxies_updated']:
            # Opt-outs can shorten a retained list. Its lines do not identify exit countries.
            proxies_summary = summary.setdefault('proxies', {})
            published = sum(proxy_kinds.values())
            if not fresh_proxies.same_json(proxies_summary.get('published'), published):
                proxies_summary.pop('countries', None)
            proxies_summary.update(published=published, kinds=proxy_kinds)
            summary_changed = True

    if proxies_summary is not None:
        fresh_servers._atomic_write(
            out_dir / 'proxies.json',
            json.dumps(proxies_summary, ensure_ascii=False, indent=2) + '\n',
        )
    if summary_changed:
        fresh_servers._atomic_write(
            out_dir / 'fresh.json',
            json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
        )

    effective_survival = clean_survival or fresh_history.sanitize_survival(summary.get('survival'))
    life_src = new_dir if merge_info['servers_updated'] else prev_dir
    life_path = (life_src / 'life.json') if life_src is not None else None
    if life_path is not None and not life_path.is_symlink() and life_path.is_file():
        try:
            life_entries = fresh_life.load_life(life_path)
        except RecursionError:
            life_entries = {}
        life_stamp = ''
        try:
            raw_life = json.loads(fresh_proxies._read_nonempty_text(life_path, 2 * fresh_life.MAX_BYTES) or '{}')
            if isinstance(raw_life, dict):
                dt = _parse_timestamp(raw_life.get('updated_at'))
                if dt is not None:
                    life_stamp = fresh_history.format_utc(dt)
        except (OSError, UnicodeError, ValueError, RecursionError):
            life_stamp = ''
        if not life_stamp and isinstance(summary.get('checked_at'), str):
            dt = fresh_history.parse_utc(summary['checked_at'])
            if dt is not None:
                life_stamp = fresh_history.format_utc(dt)
        if life_entries:
            fresh_life.save_life(out_dir / 'life.json', life_entries, life_stamp)

    has_reliable = False
    reliable_count = 0
    reliable_src = new_dir if merge_info['servers_updated'] else prev_dir
    reliable_path = (reliable_src / 'reliable.txt') if reliable_src is not None else None
    if reliable_path is not None and reliable_path.is_file():
        reliable_text = fresh_proxies._read_server_list(reliable_path)
        if reliable_text is not None:
            fresh_servers._atomic_write(out_dir / 'reliable.txt', reliable_text)
            has_reliable = True
            reliable_count = sum(
                1 for line in reliable_text.splitlines()
                if line.strip() and not line.strip().startswith('#')
            )

    stab_src = new_dir if merge_info['servers_updated'] else prev_dir
    stab_path = (stab_src / 'stability.json') if stab_src is not None else None
    if stab_path is not None and stab_path.is_file():
        stab_state = fresh_quality.load_stability(stab_path)
        if stab_state.run_times and stab_state.entries:
            stab_stamp = ''
            try:
                raw_stab = json.loads(fresh_proxies._read_nonempty_text(stab_path, 2 * fresh_quality.STABILITY_MAX_BYTES) or '{}')
                if isinstance(raw_stab, dict):
                    dt = _parse_timestamp(raw_stab.get('updated_at'))
                    if dt is not None:
                        stab_stamp = fresh_history.format_utc(dt)
            except (OSError, UnicodeError, ValueError, RecursionError):
                stab_stamp = ''
            if not stab_stamp and isinstance(summary.get('checked_at'), str):
                dt = fresh_history.parse_utc(summary['checked_at'])
                if dt is not None:
                    stab_stamp = fresh_history.format_utc(dt)
            fresh_quality.save_stability(out_dir / 'stability.json', stab_state, stab_stamp)

    prev_history = []
    if prev_dir is not None:
        history = prev_dir / 'history.json'
        if not history.is_symlink() and history.is_file() and history.stat().st_size <= 2 * fresh_history.MAX_BYTES:
            try:
                prev_history = fresh_history.load_history(history)
            except (RecursionError, OverflowError):
                prev_history = []
    new_row = fresh_history.build_history_row(
        summary,
        proxies_summary,
        protocols=protocols or None,
        proxy_kinds=proxy_kinds or None,
        survival=effective_survival,
    )
    history_doc = fresh_history.merge_history(prev_history, new_row)
    fresh_servers._atomic_write(
        out_dir / 'history.json',
        fresh_history.format_history(history_doc),
    )

    ref_dt = fresh_history.parse_utc(now)
    if ref_dt is None:
        stamps = [
            dt for dt in (
                fresh_history.parse_utc(summary.get('checked_at')),
                fresh_history.parse_utc(proxies_summary.get('checked_at') if proxies_summary else None),
            )
            if dt is not None
        ]
        ref_dt = max(stamps) if stamps else datetime.datetime.now(datetime.timezone.utc)
    opens_doc = _optional_opens(new_dir / 'opens.json')
    if opens_doc is None and prev_dir is not None:
        candidate = _optional_opens(prev_dir / 'opens.json')
        if candidate is not None:
            prev_dt = fresh_history.parse_utc(candidate['checked_at'])
            if (prev_dt is not None
                    and -datetime.timedelta(minutes=5) <= ref_dt - prev_dt < datetime.timedelta(hours=fresh_opens.MAX_AGE_HOURS)):
                opens_doc = candidate
    if opens_doc is not None:
        fresh_servers._atomic_write(out_dir / 'opens.json', fresh_opens.format_opens(opens_doc))

    proxy_country_src = new_dir if merge_info['proxies_updated'] else prev_dir
    proxy_country_count = 0
    if proxy_country_src and proxies_summary:
        text = fresh_proxies._read_proxy_list(proxies_path)
        country_doc = fresh_proxies.country_export(proxy_country_src, text, proxies_summary)
        if country_doc:
            proxy_country_count = fresh_proxy_countries._write_sanitized_doc(country_doc, out_dir)
    has_proxy_lists = fresh_proxy_lists.sync_proxy_lists(new_dir, prev_dir, out_dir, now=ref_dt)

    # The profiles with switches take only the room that is free: the budget pass below must not cut a country list for them.
    available = fresh_quality.BRANCH_MAX_BYTES - fresh_quality.branch_size_bytes(out_dir) - 64 * 1024
    iphone_info = fresh_iphone.build(out_dir, max_total_bytes=max(fresh_iphone.LEGACY_BYTES, available))
    has_iphone_profiles = bool(iphone_info['sing_box'] or iphone_info['clash'])
    if has_iphone_profiles:
        summary['iphone_profiles'] = {key: value for key, value in iphone_info.items() if key != 'total_bytes'}
        summary_changed = True
        fresh_servers._atomic_write(
            out_dir / 'fresh.json',
            json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
        )

    badges = render_badges(summary, proxies_summary)
    for rel_path, svg in badges.items():
        target = out_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        fresh_servers._atomic_write(target, svg)

    survival_buckets = fresh_quality.summarize_survival_buckets(history_doc['rows'])
    readme = render_readme(
        summary,
        proxies_summary,
        best_ms=best_ms,
        server_files=server_files,
        file_counts=file_counts if extra_by_country else None,
        proxy_kinds=proxy_kinds or None,
        survival=effective_survival,
        has_reliable=has_reliable,
        reliable_count=reliable_count,
        has_iphone_profiles=has_iphone_profiles,
        survival_buckets=survival_buckets or None,
    )
    fresh_servers._atomic_write(out_dir / 'README.md', readme)
    before_trim = fresh_quality.branch_size_bytes(out_dir)
    branch_bytes = fresh_quality.enforce_branch_budget(out_dir)
    if has_iphone_profiles and branch_bytes < before_trim:
        # A country list can shrink below the number of exits in its profile.
        room = sum(path.stat().st_size for path in out_dir.rglob('*')
                   if path.name.startswith('iphone.') or
                   fresh_iphone.iphone_profiles._COUNTRY_PROFILE_RE.fullmatch(path.name))
        retained = {code for code in iphone_info['countries']
                    if any((out_dir / 'servers' / f'{code}.{ext}').is_file() for ext in ('json', 'yaml'))}
        iphone_info = fresh_iphone.build(out_dir, max_total_bytes=room, countries=retained)
        summary['iphone_profiles'] = {key: value for key, value in iphone_info.items() if key != 'total_bytes'}
        fresh_servers._atomic_write(out_dir / 'fresh.json', json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
        branch_bytes = fresh_quality.branch_size_bytes(out_dir)
    # Never trim a full list or evict an iPhone profile to fit a short subscription.
    if has_reliable:
        short_lists, _ = split_servers_by_country(reliable_text)
        for code, lines in short_lists.items():
            text = '\n'.join(lines) + '\n'
            size = len(text.encode('utf-8'))
            if branch_bytes + size <= fresh_quality.BRANCH_MAX_BYTES:
                (out_dir / 'servers').mkdir(exist_ok=True)
                fresh_servers._atomic_write(out_dir / 'servers' / f'{code}.reliable.txt', text)
                branch_bytes += size
    # An optional Telegram snapshot must never displace country lists or profiles.
    try:
        if (new_dir / 'telegram.json').is_file():
            telegram = _load_sibling('fresh_telegram', 'fresh_telegram.py')
            telegram.sync(new_dir, out_dir, fresh_history.parse_utc(now) or datetime.datetime.now(datetime.UTC),
                          max_bytes=fresh_quality.BRANCH_MAX_BYTES - branch_bytes)
            branch_bytes = fresh_quality.branch_size_bytes(out_dir)
    except Exception as exc:
        print(f'Telegram snapshot skipped ({type(exc).__name__}).', file=sys.stderr)
    return {
        **merge_info,
        'countries': len(server_files),
        'proxy_kinds': proxy_kinds,
        'badges': len(badges),
        'history_rows': len(history_doc['rows']),
        'has_opens': opens_doc is not None,
        'proxy_countries': proxy_country_count,
        'has_proxy_lists': has_proxy_lists,
        'has_reliable': has_reliable,
        'iphone_profiles': iphone_info,
        'branch_bytes': branch_bytes,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--new-dir', type=Path, required=True, help='directory with newly collected fresh/proxies files')
    parser.add_argument('--prev-dir', type=Path, default=None, help='optional directory with previous servers branch snapshot')
    parser.add_argument('--out-dir', type=Path, required=True, help='empty output directory for the servers branch')
    args = parser.parse_args(argv)

    prev = args.prev_dir if args.prev_dir is not None and args.prev_dir.is_dir() else None
    info = build_branch_files(args.new_dir, prev, args.out_dir)
    print(
        f"servers_updated={info['servers_updated']} proxies_updated={info['proxies_updated']} "
        f"countries={info['countries']} badges={info['badges']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
