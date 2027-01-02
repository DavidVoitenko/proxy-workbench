"""Discover official API, RSS/Atom/JSON feed and sitemap endpoints before scraping.

Also provides thin opt-in helpers around ``proxy_workbench.sites.web_bot_auth``
so automated requests can be signed for the target origin when the operator
chooses to identify the bot.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urljoin, urlsplit

import httpx

from proxy_workbench.base import branding, http_outcomes
from proxy_workbench.base.i18n import tr
from proxy_workbench.sites import web_bot_auth, web_bot_keys
from .http import SourceFetchError
from .polite import MAX_ROBOTS_BYTES, PolitePolicy, parse_robots_txt

MAX_HTML_BYTES = 512 * 1024
MAX_PROBE_BYTES = 64 * 1024
MAX_HINTS = 50
MAX_PROBE_REQUESTS = 8
MAX_HEADER_BYTES = 8192

WELL_KNOWN_PROBES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ('sitemap', '/sitemap.xml', ('application/xml', 'text/xml', 'application/rss+xml')),
    ('api', '/openapi.json', ('application/json', 'application/openapi+json', 'application/vnd.oai.openapi+json')),
    ('api', '/.well-known/openapi.json', ('application/json', 'application/openapi+json', 'application/vnd.oai.openapi+json')),
    ('feed', '/feed.xml', ('application/rss+xml', 'application/atom+xml', 'application/xml', 'text/xml')),
    ('feed', '/rss.xml', ('application/rss+xml', 'application/atom+xml', 'application/xml', 'text/xml')),
)

_CTRL_RE = re.compile(r'[\x00-\x1f\x7f]+')
_LINK_ENTRY_RE = re.compile(r'<([^<>]{1,2048})>((?:\s*;\s*[A-Za-z0-9!#$%&\'*+.^_`|~-]+\s*=\s*(?:"[^"\\]{0,512}"|[^\s;,]{0,256}))*)')
_LINK_PARAM_RE = re.compile(r';\s*([A-Za-z0-9!#$%&\'*+.^_`|~-]+)\s*=\s*(?:"([^"\\]{0,512})"|([^\s;,]{0,256}))')
_SITEMAP_RE = re.compile(r'(?im)^\s*sitemap\s*:\s*(\S+)')

_FEED_TYPES = frozenset((
    'application/rss+xml',
    'application/atom+xml',
    'application/feed+json',
    'application/json+feed',
    'text/rss+xml',
))
_API_TYPES = frozenset((
    'application/openapi+json',
    'application/vnd.oai.openapi+json',
    'application/vnd.api+json',
    'application/swagger+json',
    'application/ld+json',
    'application/json',
))
_API_RELS = frozenset((
    'service-desc',
    'describedby',
    'api',
    'https://api.w.org/',
    'alternate-api',
))
_SITEMAP_RELS = frozenset(('sitemap',))
_SITEMAP_TYPES = frozenset(('application/xml', 'text/xml'))


@dataclass(frozen=True)
class SiteHint:
    """One discovered alternative endpoint for polite data access."""

    kind: str  # 'api' | 'feed' | 'sitemap'
    url: str
    media_type: str = ''
    title: str = ''
    via: str = ''

    def to_dict(self) -> dict[str, str]:
        return {
            'kind': self.kind,
            'url': self.url,
            'media_type': self.media_type,
            'title': self.title,
            'via': self.via,
        }


@dataclass(frozen=True)
class SiteReport:
    """Summary of polite discovery for a single page URL."""

    url: str
    origin: str
    robots_allowed: bool
    crawl_delay_s: float
    apis: tuple[SiteHint, ...]
    feeds: tuple[SiteHint, ...]
    sitemaps: tuple[SiteHint, ...]
    signed: bool
    bot_agent: str
    requests_made: int
    stopped_reason: str
    recommendation: str

    def to_dict(self) -> dict[str, object]:
        return {
            'url': self.url,
            'origin': self.origin,
            'robots_allowed': self.robots_allowed,
            'crawl_delay_s': self.crawl_delay_s,
            'apis': [item.to_dict() for item in self.apis],
            'feeds': [item.to_dict() for item in self.feeds],
            'sitemaps': [item.to_dict() for item in self.sitemaps],
            'signed': self.signed,
            'bot_agent': self.bot_agent,
            'requests_made': self.requests_made,
            'stopped_reason': self.stopped_reason,
            'recommendation': self.recommendation,
        }

    def format_text(self) -> str:
        lines = [
            f'URL: {self.url}',
            tr(f'robots.txt: {"разрешено" if self.robots_allowed else "запрещено"}',
               f'robots.txt: {"allowed" if self.robots_allowed else "disallowed"}'),
        ]
        if self.crawl_delay_s > 0:
            lines.append(tr(f'Crawl-delay: {self.crawl_delay_s:g} с', f'Crawl-delay: {self.crawl_delay_s:g} s'))
        lines.append(tr(
            f'Подпись робота: {"включена" if self.signed else "выключена"}',
            f'Bot signature: {"enabled" if self.signed else "disabled"}',
        ))
        if self.bot_agent:
            lines.append(f'Agent: {self.bot_agent}')
        if self.stopped_reason:
            lines.append(tr(f'Остановлено: {self.stopped_reason}', f'Stopped: {self.stopped_reason}'))
        for label, group in (('API', self.apis), ('RSS/Feed', self.feeds), ('Sitemap', self.sitemaps)):
            if group:
                lines.append(f'{label}:')
                for item in group:
                    suffix = f' ({item.media_type})' if item.media_type else ''
                    lines.append(f'  - {item.url}{suffix} [{item.via}]')
        lines.append(tr(f'Совет: {self.recommendation}', f'Recommendation: {self.recommendation}'))
        return '\n'.join(lines)


def _clean_text(value: object, *, limit: int = 256) -> str:
    if not value:
        return ''
    return _CTRL_RE.sub(' ', str(value)).strip()[:limit]


def _normalize_url(raw: str, base_url: str | None = None) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > 2048 or _CTRL_RE.search(text):
        return None
    lower = text.lower()
    if lower.startswith(('javascript:', 'data:', 'file:', 'vbscript:', 'mailto:')):
        return None
    resolved = urljoin(base_url, text) if base_url else text
    if not resolved or len(resolved) > 2048 or _CTRL_RE.search(resolved):
        return None
    try:
        parts = urlsplit(resolved)
        _ = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ('http', 'https') or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    return resolved


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = (parts.hostname or '').lower()
    if scheme not in ('http', 'https') or not host:
        raise ValueError('invalid_url')
    port = parts.port
    default_port = 443 if scheme == 'https' else 80
    netloc = f'[{host}]' if ':' in host else host
    if port and port != default_port:
        netloc = f'{netloc}:{port}'
    return f'{scheme}://{netloc}'


def _classify_link(rels: set[str], media_type: str, href: str) -> str | None:
    mt = media_type.split(';', 1)[0].strip().lower()
    if mt in _FEED_TYPES:
        return 'feed'
    if rels & _SITEMAP_RELS:
        return 'sitemap'
    if rels & _API_RELS:
        if mt in _FEED_TYPES:
            return 'feed'
        if mt in _API_TYPES or not mt or mt == 'text/html':
            return 'api'
    if mt in _API_TYPES:
        if 'alternate' in rels or 'openapi' in href.lower() or 'api' in href.lower():
            return 'api'
    if mt in _SITEMAP_TYPES and 'sitemap' in href.lower():
        return 'sitemap'
    if 'alternate' in rels and any(token in href.lower() for token in ('/feed', '/rss', '.rss', '.atom')):
        return 'feed'
    return None


def _dedupe_hints(hints: list[SiteHint]) -> list[SiteHint]:
    out: list[SiteHint] = []
    seen: set[tuple[str, str]] = set()
    for hint in hints:
        if len(out) >= MAX_HINTS:
            break
        key = (hint.kind, hint.url)
        if key in seen:
            continue
        seen.add(key)
        out.append(hint)
    return out


def parse_robots_sitemaps(text: str, origin: str) -> list[SiteHint]:
    """Extract bounded ``Sitemap:`` entries from a ``robots.txt`` document."""
    if not isinstance(text, str):
        return []
    if len(text.encode('utf-8', errors='replace')) > MAX_ROBOTS_BYTES:
        text = text[:MAX_ROBOTS_BYTES]
    base = origin.rstrip('/') + '/'
    found: list[SiteHint] = []
    for raw_line in text.removeprefix('\ufeff').splitlines():
        line = raw_line.partition('#')[0]
        match = _SITEMAP_RE.match(line)
        if not match:
            continue
        url = _normalize_url(match.group(1), base)
        if not url:
            continue
        found.append(SiteHint(kind='sitemap', url=url, via='robots.txt'))
        if len(found) >= MAX_HINTS:
            break
    return _dedupe_hints(found)


def discover_from_headers(headers, base_url: str) -> list[SiteHint]:
    """Extract API, feed and sitemap hints from HTTP ``Link`` headers."""
    if headers is None:
        return []
    if hasattr(headers, 'get_list'):
        raw_values = headers.get_list('link')
    elif hasattr(headers, 'items'):
        raw_values = [v for k, v in headers.items() if str(k).lower() == 'link']
    else:
        return []
    found: list[SiteHint] = []
    for value in raw_values:
        if not isinstance(value, str):
            continue
        text = value[:MAX_HEADER_BYTES]
        for match in _LINK_ENTRY_RE.finditer(text):
            href = _normalize_url(match.group(1), base_url)
            if not href:
                continue
            params_text = match.group(2) or ''
            rels: set[str] = set()
            media_type = ''
            title = ''
            for p_match in _LINK_PARAM_RE.finditer(params_text):
                p_name = p_match.group(1).lower()
                p_val = p_match.group(2) if p_match.group(2) is not None else (p_match.group(3) or '')
                if p_name == 'rel':
                    rels.update(token.lower() for token in p_val.split() if token)
                elif p_name == 'type':
                    media_type = _clean_text(p_val, limit=128).split(';', 1)[0].lower()
                elif p_name == 'title':
                    title = _clean_text(p_val, limit=128)
            kind = _classify_link(rels, media_type, href)
            if kind:
                found.append(SiteHint(kind=kind, url=href, media_type=media_type, title=title, via='http-link'))
                if len(found) >= MAX_HINTS:
                    return _dedupe_hints(found)
    return _dedupe_hints(found)


class _HintHTMLParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.done = False
        self.hints: list[SiteHint] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.done or len(self.hints) >= MAX_HINTS:
            return
        if tag == 'base':
            href = dict(attrs).get('href')
            if href:
                resolved = _normalize_url(href, self.base_url)
                if resolved:
                    self.base_url = resolved
            return
        if tag != 'link':
            return
        fields = {k.lower(): (v or '') for k, v in attrs if k}
        href = _normalize_url(fields.get('href', ''), self.base_url)
        if not href:
            return
        rels = {token.lower() for token in fields.get('rel', '').split() if token}
        media_type = _clean_text(fields.get('type', ''), limit=128).split(';', 1)[0].lower()
        title = _clean_text(fields.get('title', ''), limit=128)
        kind = _classify_link(rels, media_type, href)
        if kind:
            self.hints.append(SiteHint(kind=kind, url=href, media_type=media_type, title=title, via='html-link'))

    def handle_endtag(self, tag: str) -> None:
        if tag == 'head':
            self.done = True


def discover_from_html(html: str, base_url: str) -> list[SiteHint]:
    """Extract API, feed and sitemap ``<link>`` hints from HTML head markup."""
    if not isinstance(html, str) or not html:
        return []
    sample = html[:MAX_HTML_BYTES]
    parser = _HintHTMLParser(base_url)
    try:
        parser.feed(sample)
        parser.close()
    except (ValueError, AssertionError, RecursionError):
        pass
    return _dedupe_hints(parser.hints)


def build_bot_signer(
    *,
    key_path: str | Path,
    agent: str,
    origin: str,
    clock=time.time,
) -> web_bot_auth.Signer:
    """Load an Ed25519 key and build an origin-pinned Web Bot Auth signer."""
    private = web_bot_keys.load(key_path)
    return web_bot_auth.Signer(private, agent=agent, origin=origin, clock=clock)


def sign_request_headers(signer: web_bot_auth.Signer, method: str, url: str) -> dict[str, str]:
    """Return Web Bot Auth headers for ``url`` or raise :class:`web_bot_auth.AuthError`."""
    if not isinstance(signer, web_bot_auth.Signer):
        raise web_bot_auth.AuthError('invalid_signer')
    return signer.headers(method, url)


def maybe_sign_headers(signer: object, method: str, url: str) -> dict[str, str]:
    """Return Web Bot Auth headers only when ``url`` matches ``signer``'s HTTPS origin."""
    if signer is None:
        return {}
    if not isinstance(signer, web_bot_auth.Signer):
        raise web_bot_auth.AuthError('invalid_signer')
    if not isinstance(url, str) or not url.startswith('https://'):
        return {}
    try:
        parts = urlsplit(url)
        if 'https://' + parts.netloc != signer._origin:
            return {}
    except ValueError:
        return {}
    return signer.headers(method, url)


def _content_type_matches(header_value: str, expected: tuple[str, ...]) -> bool:
    mt = (header_value or '').split(';', 1)[0].strip().lower()
    if mt in ('text/html', 'application/xhtml+xml'):
        return False
    return mt in expected


async def _read_limited(response: httpx.Response, limit: int) -> bytes:
    body = bytearray()
    async for chunk in response.aiter_bytes():
        remaining = limit - len(body)
        if remaining <= 0:
            break
        body.extend(chunk[:remaining])
    return bytes(body)


def _recommendation(*, robots_allowed: bool, stopped_reason: str, apis, feeds, sitemaps, redirected_to='') -> str:
    if not robots_allowed or stopped_reason == 'robots_disallowed':
        return tr('Сбор запрещён в robots.txt. Остановитесь или свяжитесь с владельцем сайта.',
                  'Fetching is disallowed by robots.txt. Stop or contact the site owner.')
    if stopped_reason == 'rate_limited':
        return tr('Сайт попросил снизить темп (429). Подождите Retry-After и не повторяйте сразу.',
                  'The site asked to slow down (429). Wait for Retry-After before trying again.')
    if stopped_reason == 'access_refused':
        return tr('Сайт отклонил доступ (401/403). Не обходите отказ; используйте API или договоритесь с владельцем.',
                  'The site refused access (401/403). Do not bypass the refusal; use an official API or contact the owner.')
    if stopped_reason == 'verification_required':
        return tr('Сайт показал проверку человека. Остановитесь и не обходите её.',
                  'The site returned a human verification check. Stop and do not bypass it.')
    if stopped_reason == 'redirected':
        return tr(f'Страница отправляет на другой адрес{": " + redirected_to if redirected_to else ""}. Проверьте его отдельной командой.',
                  f'The page sends on to another address{": " + redirected_to if redirected_to else ""}. Check that address with a command of its own.')
    choices = []
    if apis:
        choices.append('API')
    if feeds:
        choices.append('RSS/Feed')
    if sitemaps:
        choices.append('Sitemap')
    if choices:
        joined = ', '.join(choices)
        return tr(f'Найдены официальные каналы: {joined}. Лучше брать данные оттуда вместо обхода HTML.',
                  f'Found structured channels: {joined}. Prefer them over scraping HTML pages.')
    return tr('API, RSS и карта сайта не найдены. Если нужен сбор, соблюдайте robots.txt и паузы.',
              'No API, RSS feed or sitemap found. If you still fetch pages, obey robots.txt and request spacing.')


async def inspect_site(
    url: str,
    *,
    policy: PolitePolicy | None = None,
    signer: web_bot_auth.Signer | None = None,
    proxy: str | None = None,
    probe_well_known: bool = True,
    timeout_s: float = 10.0,
    max_requests: int = MAX_PROBE_REQUESTS,
    client: httpx.AsyncClient | None = None,
) -> SiteReport:
    """Inspect a site politely for API, RSS/feed and sitemap endpoints."""
    normalized = _normalize_url(url)
    if not normalized:
        raise ValueError('invalid_url')
    origin = _origin_of(normalized)
    if signer is not None:
        if not isinstance(signer, web_bot_auth.Signer):
            raise web_bot_auth.AuthError('invalid_signer')
        if signer._origin != origin:
            raise web_bot_auth.AuthError('origin_mismatch')
    if isinstance(max_requests, bool) or not isinstance(max_requests, int) or max_requests < 1:
        raise ValueError('invalid_max_requests')

    active_policy = policy if policy is not None else PolitePolicy(
        min_interval_s=0.5,
        max_concurrent_per_host=1,
        respect_robots=True,
    )
    bot_agent = signer._agent if signer is not None else ''
    base_headers = {
        'User-Agent': f'{branding.PRODUCT_ID}/{branding.PRODUCT_VERSION}',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.5',
    }
    hints: list[SiteHint] = []
    requests_made = 0
    robots_allowed = True
    crawl_delay_s = 0.0
    stopped_reason = redirected_to = ''
    robots_rules = None

    owns_client = client is None
    http_client = client if client is not None else httpx.AsyncClient(
        proxy=proxy or None,
        trust_env=(not proxy),
        follow_redirects=False,
        timeout=httpx.Timeout(timeout_s),
    )

    try:
        # Step A: fetch and parse robots.txt first (including Sitemap directives).
        if requests_made < max_requests:
            robots_url = f'{origin}/robots.txt'
            try:
                async with active_policy.request(robots_url):
                    requests_made += 1
                    async with http_client.stream('GET', robots_url, headers=base_headers) as resp:
                        active_policy.observe_response(robots_url, resp.status_code, resp.headers)
                        if resp.status_code == 429:
                            stopped_reason = 'rate_limited'
                        elif resp.status_code in (401, 403):
                            robots_allowed = False
                            stopped_reason = 'robots_disallowed'
                        elif 200 <= resp.status_code < 300:
                            raw = await _read_limited(resp, MAX_ROBOTS_BYTES)
                            text = raw.decode('utf-8', errors='replace')
                            try:
                                robots_rules = parse_robots_txt(text, active_policy.user_agent)
                                crawl_delay_s = robots_rules.crawl_delay_s
                                target_path = urlsplit(normalized).path or '/'
                                if urlsplit(normalized).query:
                                    target_path = f'{target_path}?{urlsplit(normalized).query}'
                                robots_allowed = robots_rules.allowed(target_path)
                            except ValueError:
                                robots_rules = None
                            hints.extend(parse_robots_sitemaps(text, origin))
            except SourceFetchError as exc:
                if exc.code == 'SOURCE_RATE_LIMITED':
                    stopped_reason = 'rate_limited'
            except httpx.InvalidURL:
                pass        # A redirect to something that is no web address, as good as no robots.txt.
            except (httpx.HTTPError, OSError):
                stopped_reason = 'network_error'

        # Step B: obey robots.txt disallow before fetching target page.
        if not robots_allowed and not stopped_reason:
            stopped_reason = 'robots_disallowed'

        # Step C: fetch the target page (signed if signer was provided).
        if not stopped_reason and requests_made < max_requests:
            req_headers = dict(base_headers)
            if signer is not None:
                req_headers.update(sign_request_headers(signer, 'GET', normalized))
            try:
                async with active_policy.request(normalized, crawl_delay=crawl_delay_s):
                    requests_made += 1
                    async with http_client.stream('GET', normalized, headers=req_headers) as resp:
                        active_policy.observe_response(normalized, resp.status_code, resp.headers)
                        if resp.status_code == 429:
                            stopped_reason = 'rate_limited'
                        elif resp.status_code in (401, 403):
                            stopped_reason = 'access_refused'
                        elif 300 <= resp.status_code < 400 and resp.status_code != 304:
                            stopped_reason = 'redirected'
                            redirected_to = _normalize_url(resp.headers.get('location', ''), normalized) or ''
                        elif 200 <= resp.status_code < 300:
                            hints.extend(discover_from_headers(resp.headers, normalized))
                            raw = await _read_limited(resp, MAX_HTML_BYTES)
                            ctype = resp.headers.get('content-type', '')
                            if http_outcomes.verification_form(raw, ctype):
                                stopped_reason = 'verification_required'
                            elif 'html' in ctype.lower() or not ctype:
                                hints.extend(discover_from_html(raw.decode('utf-8', errors='replace'), normalized))
            except SourceFetchError as exc:
                if exc.code == 'SOURCE_RATE_LIMITED':
                    stopped_reason = 'rate_limited'
            except httpx.InvalidURL:
                stopped_reason = 'redirected'
            except (httpx.HTTPError, OSError):
                stopped_reason = 'network_error'

        # Step D: probe well-known endpoints only for missing hint categories.
        if probe_well_known and not stopped_reason:
            for kind, probe_path, expected_types in WELL_KNOWN_PROBES:
                if requests_made >= max_requests or stopped_reason:
                    break
                if any(h.kind == kind for h in hints):
                    continue
                if robots_rules is not None and not robots_rules.allowed(probe_path):
                    continue
                probe_url = f'{origin}{probe_path}'
                req_headers = dict(base_headers)
                if signer is not None:
                    req_headers.update(sign_request_headers(signer, 'GET', probe_url))
                try:
                    async with active_policy.request(probe_url, crawl_delay=crawl_delay_s):
                        requests_made += 1
                        async with http_client.stream('GET', probe_url, headers=req_headers) as resp:
                            active_policy.observe_response(probe_url, resp.status_code, resp.headers)
                            if resp.status_code == 429:
                                stopped_reason = 'rate_limited'
                                break
                            if resp.status_code in (401, 403):
                                break       # A refusal ends the guessing. What the page offered stays.
                            if resp.status_code == 200:
                                ctype = resp.headers.get('content-type', '')
                                if _content_type_matches(ctype, expected_types):
                                    # Consume a bounded slice to confirm non-empty body and close cleanly.
                                    sample = await _read_limited(resp, MAX_PROBE_BYTES)
                                    if sample.strip():
                                        mt = ctype.split(';', 1)[0].strip().lower()
                                        hints.append(SiteHint(kind=kind, url=probe_url, media_type=mt, via='well-known'))
                except SourceFetchError as exc:
                    if exc.code == 'SOURCE_RATE_LIMITED':
                        stopped_reason = 'rate_limited'
                        break
                except (httpx.HTTPError, httpx.InvalidURL, OSError):
                    continue
    finally:
        if owns_client:
            await http_client.aclose()

    deduped = _dedupe_hints(hints)
    apis = tuple(h for h in deduped if h.kind == 'api')
    feeds = tuple(h for h in deduped if h.kind == 'feed')
    sitemaps = tuple(h for h in deduped if h.kind == 'sitemap')
    return SiteReport(
        url=normalized,
        origin=origin,
        robots_allowed=robots_allowed,
        crawl_delay_s=crawl_delay_s,
        apis=apis,
        feeds=feeds,
        sitemaps=sitemaps,
        signed=signer is not None,
        bot_agent=bot_agent,
        requests_made=requests_made,
        stopped_reason=stopped_reason,
        recommendation=_recommendation(
            robots_allowed=robots_allowed,
            stopped_reason=stopped_reason,
            apis=apis,
            feeds=feeds,
            sitemaps=sitemaps,
            redirected_to=redirected_to,
        ),
    )


def inspect_site_sync(url: str, **kwargs) -> SiteReport:
    """Synchronous convenience wrapper around :func:`inspect_site`."""
    return asyncio.run(inspect_site(url, **kwargs))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='proxy-workbench polite-check',
        description=tr(
            'Проверяет robots.txt, подсказывает API, RSS и карту сайта и при желании подписывает запросы через Web Bot Auth.',
            'Checks robots.txt, discovers API, RSS and sitemap endpoints, and optionally signs requests with Web Bot Auth.',
        ),
        allow_abbrev=False,
    )
    parser.add_argument('--url', required=True, help=tr('Адрес страницы (http:// или https://)', 'Page URL (http:// or https://)'))
    parser.add_argument('--key', help=tr('Путь к закрытому ключу Ed25519 для подписи Web Bot Auth', 'Path to Ed25519 private key for Web Bot Auth signing'))
    parser.add_argument('--agent', help=tr('URL каталога агента Web Bot Auth', 'Web Bot Auth agent directory URL'))
    parser.add_argument('--proxy', help=tr('Необязательный локальный прокси', 'Optional local proxy URL'))
    parser.add_argument('--no-probe', action='store_true', help=tr('Не проверять стандартные адреса вроде /sitemap.xml и /openapi.json', 'Skip probing well-known paths like /sitemap.xml and /openapi.json'))
    parser.add_argument('--timeout', type=float, default=10.0, help=tr('Таймаут запроса в секундах', 'Request timeout in seconds'))
    parser.add_argument('--json', action='store_true', help=tr('Вывести результат в формате JSON', 'Output result as JSON'))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if bool(args.key) != bool(args.agent):
            raise ValueError('key_and_agent_required')
        url = _normalize_url(args.url)
        if not url:
            raise ValueError('invalid_url')
        signer = None
        if args.key and args.agent:
            origin = _origin_of(url)
            signer = build_bot_signer(key_path=args.key, agent=args.agent, origin=origin)
        report = inspect_site_sync(
            url,
            signer=signer,
            proxy=args.proxy,
            probe_well_known=not args.no_probe,
            timeout_s=args.timeout,
        )
    except (ValueError, web_bot_auth.AuthError, web_bot_keys.KeyErrorWBA, OSError) as exc:
        code = getattr(exc, 'code', None) or str(exc) or 'invalid_arguments'
        print(json.dumps({'ok': False, 'code': code}, ensure_ascii=False), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(report.format_text())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
