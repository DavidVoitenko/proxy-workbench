"""Side-by-side page, ads and search comparison with human-check detection and robots.txt respect."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from contextlib import suppress
import csv
from html.parser import HTMLParser
from io import StringIO
import re
import time
from urllib.parse import quote_plus, urljoin, urlsplit

import httpx
from socksio.exceptions import SOCKSError

from proxy_workbench.proxies.checks import probe_transport
from proxy_workbench.proxies.export.service import _csv_safe
from proxy_workbench.proxies.own import check_ipv6
from proxy_workbench.proxies.sources import desk_feeds, http as sources
from proxy_workbench.proxies.sources.polite import DEFAULT_USER_AGENT, MAX_ROBOTS_BYTES, RobotsRules, parse_robots_txt
from . import page_countries as pages, page_data


MAX_ROBOTS_ORIGINS = 256
ROBOTS_TTL_S = 3600.0
MAX_CRAWL_DELAY_WAIT_S = 3.0
MAX_AD_SAMPLES = 5
MAX_AD_COUNT = 50
MAX_SEARCH_RESULTS = 5
MAX_SEARCH_ADS = 5
MAX_QUERY_LEN = 160
MAX_SNIPPET_LEN = 160

SEARCH_TEMPLATES = {
    'duckduckgo': 'https://duckduckgo.com/html/?q={q}',
    'bing': 'https://www.bing.com/search?q={q}',
    'google': 'https://www.google.com/search?q={q}',
}
SEARCH_ENGINES = tuple(SEARCH_TEMPLATES)

VIEW_FIELDS = (
    'country', 'opened', 'reason', 'status', 'ms', 'human_check', 'challenge_kind', 'challenge_vendor',
    'title', 'language', 'price', 'price_note', 'snippet', 'ad_count', 'ad_samples',
    'site_ms', 'proxy_ms', 'total_ms', 'speed_samples', 'speed_note',
    'search_opened', 'search_reason', 'search_status', 'search_human_check', 'search_challenge_vendor',
    'search_target_rank', 'search_ad_count', 'checked_at', 'attempts',
)

_WIDGET_MARKERS = (
    ('cf-turnstile', 'Cloudflare'),
    ('cf-chl', 'Cloudflare'),
    ('g-recaptcha', 'reCAPTCHA'),
    ('h-captcha', 'hCaptcha'),
    ('arkose', 'Arkose'),
    ('datadome', 'DataDome'),
    ('px-captcha', 'PerimeterX'),
    ('ddos-guard', 'DDoS-Guard'),
    ('challenge-form', ''),
    ('captcha', ''),
)
_AD_ATTR_TOKENS = re.compile(
    r'(?:^|[\s_-])(?:ads?|ad-?slot|ad-?banner|ad-?unit|ad-?box|ad-?wrap|ad-?container|ad-?label|'
    r'advert(?:is(?:ing|ement))?|sponsor(?:ed)?|promo-?banner|adsbygoogle|paid-?result|commercial)(?:$|[\s_-])',
    re.I,
)
_AD_ARIA = re.compile(r'\b(?:advert(?:isement)?|sponsored|promoted|реклама|рекламн\w*)\b', re.I)
_AD_SCRIPT_TOKEN = re.compile(
    r'adsbygoogle|googlesyndication|doubleclick|adservice|amazon-adsystem|criteo|taboola|outbrain|'
    r'adsystem|adnxs|yandex\.ru/ads|an\.yandex',
    re.I,
)
_SKIP_TAGS = {'style', 'script', 'template', 'noscript', 'svg', 'math'}
_VOID_TAGS = set('area base br col embed hr img input link meta param source track wbr'.split())


def _clean_text(value, limit):
    text = ' '.join(str(value or '').split())
    text = ''.join(ch for ch in text if ch.isprintable())
    return text[:limit].strip()


def _origin_and_path(url):
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or '').lower().rstrip('.')
    if scheme not in ('http', 'https') or not host:
        raise ValueError('address')
    default_port = 443 if scheme == 'https' else 80
    netloc = f'[{host}]' if ':' in host else host
    if parsed.port and parsed.port != default_port:
        netloc = f'{netloc}:{parsed.port}'
    path = parsed.path or '/'
    if parsed.query:
        path = f'{path}?{parsed.query}'
    return f'{scheme}://{netloc}', path


def _host_matches(candidate, target):
    if not candidate or not target:
        return False
    left = candidate.lower().rstrip('.')
    right = target.lower().rstrip('.')
    return left == right or left.endswith('.' + right)


def _header_value(headers, name):
    if not headers:
        return ''
    needle = name.lower()
    for key, value in headers.items():
        if str(key).lower() == needle:
            return str(value or '')
    return ''


def _read_encoding(reply):
    encoding = reply.charset_encoding or 'utf-8'
    if encoding.lower() not in ('utf-8', 'iso-8859-1', 'windows-1252', 'windows-1251', 'shift_jis'):
        return 'utf-8'
    return encoding


class RobotsGate:
    """Bounded per-origin robots.txt cache and Retry-After cooldown fetched through the proxy."""

    def __init__(self, *, ttl_s=ROBOTS_TTL_S, user_agent=DEFAULT_USER_AGENT,
                 max_origins=MAX_ROBOTS_ORIGINS, max_crawl_delay_s=MAX_CRAWL_DELAY_WAIT_S,
                 clock=time.monotonic, wall=time.time, sleep=asyncio.sleep):
        self.ttl_s = float(ttl_s)
        self.user_agent = user_agent
        self.max_origins = int(max_origins)
        self.max_crawl_delay_s = float(max_crawl_delay_s)
        self._clock = clock
        self._wall = wall
        self._sleep = sleep
        self._rules = OrderedDict()
        self._cooldowns = OrderedDict()
        self._last_at = OrderedDict()
        self._locks = {}

    def _bound(self, mapping, key, value):
        mapping[key] = value
        mapping.move_to_end(key)
        while len(mapping) > self.max_origins:
            mapping.popitem(last=False)

    def observe(self, url, status, headers):
        if status not in (429, 503) or not headers:
            return None
        origin, _ = _origin_and_path(url)
        now_wall = self._wall()
        until_wall = desk_feeds.retry_after_from_response(headers, now=now_wall)
        if until_wall is None or until_wall <= now_wall:
            return None
        wait_s = min(300.0, until_wall - now_wall)
        until = self._clock() + wait_s
        self._bound(self._cooldowns, origin, max(self._cooldowns.get(origin, 0.0), until))
        return wait_s

    def in_cooldown(self, url):
        origin, _ = _origin_and_path(url)
        return self._cooldowns.get(origin, 0.0) > self._clock()

    async def _fetch_robots_text(self, proxy, robots_url, pin):
        target = httpx.URL(robots_url)
        hostname = target.raw_host.decode('ascii')
        async with asyncio.timeout(5), pages._client(proxy, robots_url, 5) as client:
            transport = client._transport_for_url(target)
            pool = transport._pool
            outer = urlsplit(proxy).hostname if proxy.startswith('https://') else None
            written = f'[{pin}]' if ':' in pin and proxy.startswith(('http://', 'https://')) else pin
            if target.scheme == 'https':
                pool._network_backend = check_ipv6._Backend(pool._network_backend, written, hostname, outer, False)
            if written != pin:
                pages._write_host(pool, written)
            headers = {'Host': target.netloc.decode('ascii'), 'Accept-Encoding': 'identity',
                       'Accept': 'text/plain, */*', 'User-Agent': self.user_agent}
            async with client.stream('GET', target.copy_with(host=pin), headers=headers) as reply:
                code = reply.status_code
                body = b''
                if 200 <= code < 300:
                    body = await sources._read_bounded_body(reply, {'used': 0}, MAX_ROBOTS_BYTES)
                return code, dict(reply.headers), body

    async def check(self, proxy, url, pin, *, wait_crawl_delay=True):
        """Return (allowed, reason). Reason is 'ok', 'robots', 'rate_limited', or 'robots_unavailable'."""
        origin, path = _origin_and_path(url)
        if self.in_cooldown(url):
            return False, 'rate_limited'
        lock = self._locks.setdefault(origin, asyncio.Lock())
        try:
            async with lock:
                now = self._clock()
                rules = self._rules.get(origin)
                if rules is None or now - rules.fetched_at >= self.ttl_s:
                    robots_url = f'{origin}/robots.txt'
                    try:
                        code, headers, body = await self._fetch_robots_text(proxy, robots_url, pin)
                    except sources.SourceFetchError as exc:
                        if exc.code == 'SOURCE_TOO_LARGE':
                            return False, 'robots_unavailable'
                        return False, 'robots_unavailable'
                    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError,
                            AssertionError, SOCKSError):
                        return False, 'robots_unavailable'
                    self.observe(robots_url, code, headers)
                    if code in (404, 410):
                        rules = RobotsRules(fetched_at=now)
                    elif code in (401, 403):
                        rules = RobotsRules(rules=(('/', False),), fetched_at=now)
                    elif code == 429:
                        return False, 'rate_limited'
                    elif 200 <= code < 300:
                        try:
                            text = body.decode('utf-8', errors='replace')
                            rules = parse_robots_txt(text, self.user_agent, fetched_at=now)
                        except ValueError:
                            return False, 'robots_unavailable'
                    else:
                        return False, 'robots_unavailable'
                    self._bound(self._rules, origin, rules)
        finally:
            if not lock.locked() and self._locks.get(origin) is lock:
                self._locks.pop(origin, None)

        if not rules.allowed(path):
            return False, 'robots'
        if wait_crawl_delay and rules.crawl_delay_s > 0:
            last = self._last_at.get(origin)
            wait_s = min(rules.crawl_delay_s, self.max_crawl_delay_s)
            if last is not None:
                remaining = wait_s - (self._clock() - last)
                if remaining > 0:
                    await self._sleep(remaining)
            self._bound(self._last_at, origin, self._clock())
        return True, 'ok'


class _AdsAndSnippetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = ''
        self.skip_depth = 0
        self.in_title = False
        self.in_head = False
        self.main_chunks = []
        self.ad_stack = []
        self.ad_count = 0
        self.ad_samples = []
        self.ad_current = []
        self.widget_vendor = ''
        self.has_widget = False
        self.script_ad_hits = 0

    def _note_widget(self, text):
        low = text.lower()
        for marker, vendor in _WIDGET_MARKERS:
            if marker in low:
                self.has_widget = True
                if vendor and not self.widget_vendor:
                    self.widget_vendor = vendor
                return

    def _is_ad_element(self, tag, attrs):
        if tag in ('html', 'body', 'head', 'main'):
            return False
        mark = f"{attrs.get('id', '')} {attrs.get('class', '')}"
        if _AD_ATTR_TOKENS.search(mark):
            return True
        if any(key.startswith('data-ad') for key in attrs):
            return True
        if _AD_ARIA.search(attrs.get('aria-label', '')):
            return True
        rel = attrs.get('rel', '').lower().split()
        if tag == 'a' and 'sponsored' in rel:
            return True
        return False

    def handle_starttag(self, tag, attrs):
        a = {str(k).lower(): str(v or '') for k, v in attrs}
        if self.skip:
            if tag == self.skip:
                self.skip_depth += 1
            return
        if tag == 'head':
            self.in_head = True
        elif tag == 'title':
            self.in_title = True
        if tag in ('script', 'iframe'):
            src = a.get('src', '')
            if src and _AD_SCRIPT_TOKEN.search(src):
                self.script_ad_hits = min(MAX_AD_COUNT, self.script_ad_hits + 1)
            if src and any(marker in src.lower() for marker, _ in _WIDGET_MARKERS if marker != 'captcha'):
                self._note_widget(src)
        if tag in _SKIP_TAGS:
            self.skip = tag
            self.skip_depth = 1
            return
        mark = f"{a.get('id', '')} {a.get('class', '')} {a.get('name', '')}"
        self._note_widget(mark)
        is_ad = self._is_ad_element(tag, a)
        in_ad = bool(self.ad_stack and self.ad_stack[-1][1])
        if is_ad and not in_ad:
            self.ad_count = min(MAX_AD_COUNT, self.ad_count + 1)
            self.ad_current = []
        if tag not in _VOID_TAGS:
            self.ad_stack.append((tag, is_ad or in_ad))

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip_depth -= 1
                if self.skip_depth <= 0:
                    self.skip = ''
            return
        if tag == 'head':
            self.in_head = False
        elif tag == 'title':
            self.in_title = False
        for idx in range(len(self.ad_stack) - 1, -1, -1):
            if self.ad_stack[idx][0] == tag:
                was_outer_ad = idx == 0 and self.ad_stack[idx][1] or (
                    idx > 0 and self.ad_stack[idx][1] and not self.ad_stack[idx - 1][1]
                )
                del self.ad_stack[idx:]
                if was_outer_ad:
                    sample = _clean_text(' '.join(self.ad_current), 80)
                    if sample and sample not in self.ad_samples and len(self.ad_samples) < MAX_AD_SAMPLES:
                        self.ad_samples.append(sample)
                    self.ad_current = []
                break

    def handle_data(self, data):
        if self.skip or self.in_head or self.in_title:
            return
        chunk = ' '.join(data.split())
        if not chunk:
            return
        if self.ad_stack and self.ad_stack[-1][1]:
            if len(self.ad_current) < 20:
                self.ad_current.append(chunk)
        elif len(self.main_chunks) < 40:
            self.main_chunks.append(chunk)

    def finish(self):
        self.close()
        if self.ad_current:
            sample = _clean_text(' '.join(self.ad_current), 80)
            if sample and sample not in self.ad_samples and len(self.ad_samples) < MAX_AD_SAMPLES:
                self.ad_samples.append(sample)


def _vendor_from_signals(headers, title, text, widget_vendor=''):
    if widget_vendor:
        return widget_vendor
    server = _header_value(headers, 'server').lower()
    if _header_value(headers, 'cf-mitigated').lower() == 'challenge' or 'cloudflare' in server:
        if 'ddos-guard' not in server:
            return 'Cloudflare'
    if 'ddos-guard' in server or 'ddos-guard' in title.lower():
        return 'DDoS-Guard'
    if _header_value(headers, 'x-amzn-waf-action').lower() == 'captcha':
        return 'AWS WAF'
    if _header_value(headers, 'x-datadome') or 'datadome' in (title + ' ' + text).lower():
        return 'DataDome'
    low = (title + ' ' + text).lower()
    if 'recaptcha' in low:
        return 'reCAPTCHA'
    if 'hcaptcha' in low:
        return 'hCaptcha'
    if 'turnstile' in low:
        return 'Cloudflare'
    if 'perimeterx' in low or 'px-captcha' in low:
        return 'PerimeterX'
    return ''


def detect_challenge(status, headers, html_info):
    """Detect whether the response demands a human-verification check."""
    headers = headers or {}
    reason = html_info.get('reason', '')
    title = html_info.get('title', '')
    text = html_info.get('text', '')
    has_widget = bool(html_info.get('has_widget'))
    widget_vendor = html_info.get('widget_vendor', '')
    listed = bool(html_info.get('listed'))
    vendor = _vendor_from_signals(headers, title, text, widget_vendor)

    if _header_value(headers, 'cf-mitigated').lower() == 'challenge':
        return dict(required=True, kind='header', vendor=vendor or 'Cloudflare')
    if _header_value(headers, 'x-amzn-waf-action').lower() == 'captcha':
        return dict(required=True, kind='header', vendor=vendor or 'AWS WAF')
    if _header_value(headers, 'x-datadome') and status in (403, 429, 503):
        return dict(required=True, kind='header', vendor='DataDome')
    if reason == 'captcha':
        kind = 'widget' if has_widget and not page_data._ROBOT_TITLE.match(title) else 'interstitial'
        return dict(required=True, kind=kind, vendor=vendor)
    if status == 429:
        return dict(required=True, kind='rate_limit', vendor=vendor)
    if not listed and has_widget and status in (403, 503):
        return dict(required=True, kind='widget', vendor=vendor)
    return dict(required=False, kind='none', vendor='')


def extract_ads_and_snippet(html, *, status=200, headers=None, language='', path=''):
    """Extend page_data.extract with visible snippet, ad markers and challenge metadata."""
    base = page_data.extract(html, status, language, path)
    parser = _AdsAndSnippetParser()
    parser.feed(html)
    parser.finish()
    snippet = _clean_text(' '.join(parser.main_chunks), MAX_SNIPPET_LEN)
    ad_count = min(MAX_AD_COUNT, parser.ad_count + parser.script_ad_hits)
    challenge = detect_challenge(status, headers, dict(
        reason=base.get('reason', ''),
        title=base.get('title', ''),
        text=snippet,
        has_widget=parser.has_widget,
        widget_vendor=parser.widget_vendor,
        listed=bool(base.get('price') and not base.get('price_note')),
    ))
    reason = base['reason']
    if challenge['required'] and reason not in ('captcha', 'proxy', 'login'):
        if status != 429:
            reason = 'captcha'
    if reason != 'open':
        snippet = ''
    return dict(
        base,
        reason=reason,
        opened=reason == 'open',
        snippet=snippet,
        ad_count=ad_count if reason == 'open' else 0,
        ad_samples=parser.ad_samples if reason == 'open' else [],
        human_check=challenge['required'],
        challenge_kind=challenge['kind'],
        challenge_vendor=challenge['vendor'],
    )


class _SearchParser(HTMLParser):
    """Generic safe parser for static HTML search pages (DuckDuckGo HTML, Bing, Google)."""

    def __init__(self):
        super().__init__()
        self.skip = ''
        self.skip_depth = 0
        self.results = []
        self.ads = []
        self.in_ad = False
        self.ad_depth = 0
        self.in_link = False
        self.link_href = ''
        self.link_text = []
        self.in_heading = False
        self.in_result_title = False
        self.seen_links = set()

    def _is_ad_block(self, attrs):
        mark = f"{attrs.get('id', '')} {attrs.get('class', '')}"
        if re.search(r'(?:^|[\s_-])(?:result--ad|b_ad|ad_cclk|ads-fr|commercial-unit|sponsored)(?:$|[\s_-])', mark, re.I):
            return True
        if _AD_ARIA.search(attrs.get('aria-label', '')):
            return True
        return attrs.get('data-text-ad') is not None

    def _is_result_title_link(self, attrs):
        cls = attrs.get('class', '')
        return (self.in_heading or 'result__a' in cls or 'result-link' in cls)

    def _extract_host(self, href):
        if not href:
            return ''
        parts = urlsplit(href)
        if parts.scheme in ('http', 'https') and parts.hostname:
            return parts.hostname.lower()
        # Handle redirect links containing ?uddg= or ?u=
        if parts.query:
            for item in parts.query.split('&'):
                key, _, val = item.partition('=')
                if key in ('uddg', 'q', 'url') and val:
                    from urllib.parse import unquote
                    nested = urlsplit(unquote(val))
                    if nested.scheme in ('http', 'https') and nested.hostname:
                        return nested.hostname.lower()
        return ''

    def handle_starttag(self, tag, attrs):
        a = {str(k).lower(): str(v or '') for k, v in attrs}
        if self.skip:
            if tag == self.skip:
                self.skip_depth += 1
            return
        if tag in _SKIP_TAGS:
            self.skip = tag
            self.skip_depth = 1
            return
        if self.in_ad:
            if tag not in _VOID_TAGS:
                self.ad_depth += 1
        elif self._is_ad_block(a) and tag not in _VOID_TAGS:
            self.in_ad = True
            self.ad_depth = 1
        if tag in ('h1', 'h2', 'h3', 'h4'):
            self.in_heading = True
        if tag == 'a' and a.get('href'):
            self.in_link = True
            self.link_href = a['href']
            self.link_text = []
            self.in_result_title = self._is_result_title_link(a)

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip_depth -= 1
                if self.skip_depth <= 0:
                    self.skip = ''
            return
        if tag == 'a' and self.in_link:
            title = _clean_text(' '.join(self.link_text), 120)
            host = self._extract_host(self.link_href)
            if title and host and (host, title) not in self.seen_links:
                self.seen_links.add((host, title))
                entry = dict(title=title, host=host)
                if self.in_ad:
                    if len(self.ads) < MAX_SEARCH_ADS:
                        self.ads.append(entry)
                elif self.in_result_title and len(self.results) < MAX_SEARCH_RESULTS:
                    self.results.append(entry)
            self.in_link = False
            self.link_href = ''
            self.link_text = []
            self.in_result_title = False
        if tag in ('h1', 'h2', 'h3', 'h4'):
            self.in_heading = False
        if self.in_ad and tag not in _VOID_TAGS:
            self.ad_depth -= 1
            if self.ad_depth <= 0:
                self.in_ad = False

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_link:
            self.link_text.append(data)


def extract_search(html, *, status=200, headers=None, target_host=''):
    """Parse static search results HTML without executing scripts or leaking markup."""
    base = page_data.extract(html, status, '', '/search')
    parser = _SearchParser()
    parser.feed(html)
    parser.close()
    challenge = detect_challenge(status, headers, dict(
        reason=base.get('reason', ''),
        title=base.get('title', ''),
        text=' '.join(item['title'] for item in parser.results[:3]),
        has_widget=False,
        widget_vendor='',
        listed=bool(parser.results),
    ))
    reason = base['reason']
    if challenge['required'] and reason not in ('captcha', 'proxy', 'login') and status != 429:
        reason = 'captcha'
    results = parser.results if reason == 'open' else []
    ads = parser.ads if reason == 'open' else []
    rank = None
    if target_host and results:
        for index, item in enumerate(results, 1):
            if _host_matches(item['host'], target_host):
                rank = index
                break
    return dict(
        opened=reason == 'open',
        reason=reason,
        status=status,
        human_check=challenge['required'],
        challenge_kind=challenge['kind'],
        challenge_vendor=challenge['vendor'],
        results=results,
        ads=ads,
        target_rank=rank,
    )


def search_target(query='', engine='duckduckgo', custom_url=''):
    """Build and validate a public search URL from a query + engine or a custom template URL."""
    if custom_url:
        if not isinstance(custom_url, str) or len(custom_url) > 2048:
            raise ValueError('search_url')
        template = custom_url.strip()
        if '{q}' in template:
            if not isinstance(query, str) or not 1 <= len(query.strip()) <= MAX_QUERY_LEN:
                raise ValueError('search_query')
            cleaned = _clean_text(query, MAX_QUERY_LEN)
            return pages.address(template.replace('{q}', quote_plus(cleaned)))
        return pages.address(template)
    if not query:
        return ''
    if not isinstance(query, str):
        raise ValueError('search_query')
    cleaned = _clean_text(query, MAX_QUERY_LEN)
    if not cleaned:
        return ''
    if engine not in SEARCH_TEMPLATES:
        raise ValueError('search_engine')
    return pages.address(SEARCH_TEMPLATES[engine].format(q=quote_plus(cleaned)))


async def _fetch_raw(proxy, url, pin, *, timeout=pages.TIMEOUT, robots_gate=None):
    """Fetch one public URL through proxy with IP pinning, safe redirects and optional robots gate."""
    current_url = url
    current_pin = pin
    for hop in range(4):
        if robots_gate is not None:
            allowed, gate_reason = await robots_gate.check(proxy, current_url, current_pin)
            if not allowed:
                return dict(reason=gate_reason, status=429 if gate_reason == 'rate_limited' else None,
                            headers={}, html='', path=urlsplit(current_url).path, url=current_url)
        target = httpx.URL(current_url)
        hostname = target.raw_host.decode('ascii')
        async with pages._client(proxy, current_url, timeout) as client:
            transport = client._transport_for_url(target)
            pool = transport._pool
            outer = urlsplit(proxy).hostname if proxy.startswith('https://') else None
            written = f'[{current_pin}]' if ':' in current_pin and proxy.startswith(('http://', 'https://')) else current_pin
            if target.scheme == 'https':
                pool._network_backend = check_ipv6._Backend(pool._network_backend, written, hostname, outer, False)
            if written != current_pin:
                pages._write_host(pool, written)
            headers = {'Host': target.netloc.decode('ascii'), 'Accept-Encoding': 'identity',
                       'Accept': 'text/html, application/xhtml+xml, text/plain', 'User-Agent': DEFAULT_USER_AGENT}
            async with client.stream('GET', target.copy_with(host=current_pin), headers=headers) as reply:
                code = reply.status_code
                reply_headers = dict(reply.headers)
                if robots_gate is not None:
                    robots_gate.observe(current_url, code, reply_headers)
                if code in sources.SOURCE_REDIRECT_STATUSES:
                    if hop == 3 or not reply.headers.get('location'):
                        return dict(reason='redirect', status=code, headers=reply_headers, html='',
                                    path=target.path, url=current_url)
                    try:
                        next_url = pages.address(urljoin(current_url, reply.headers['location']))
                        if target.scheme == 'https' and urlsplit(next_url).scheme != 'https':
                            raise ValueError
                        current_pin = await pages._pin(next_url)
                        current_url = next_url
                    except ValueError:
                        return dict(reason='redirect', status=code, headers=reply_headers, html='',
                                    path=target.path, url=current_url)
                    continue
                media = reply.headers.get('content-type', '').split(';')[0].strip().lower()
                if code == 401:
                    return dict(reason='login', status=code, headers=reply_headers, html='',
                                path=target.path, url=current_url)
                if code == 407 or 'x-squid-error' in reply.headers or 'proxy-authenticate' in reply.headers:
                    return dict(reason='proxy', status=code, headers=reply_headers, html='',
                                path=target.path, url=current_url)
                if media not in ('', 'text/html', 'application/xhtml+xml', 'text/plain'):
                    return dict(reason='http' if code >= 400 else 'empty', status=code, headers=reply_headers,
                                html='', path=target.path, url=current_url)
                raw = await sources._read_bounded_body(reply, {'used': 0}, pages.MAX_BYTES)
                return dict(reason=None, status=code, headers=reply_headers,
                            html=raw.decode(_read_encoding(reply), 'replace'),
                            path=target.path, url=current_url)


async def _fetch_country_target(country, proxies, url, pin, *, extractor, robots_gate=None):
    started = time.monotonic()
    best = dict(reason='missing', status=None, opened=False, human_check=False,
                challenge_kind='none', challenge_vendor='')
    attempts = 0
    for proxy in proxies[:3]:
        attempts += 1
        try:
            async with asyncio.timeout(pages.TIMEOUT):
                witness = await probe_transport.check_cert_forgery_status(proxy, {'timeout': 2})
                if witness == 'forged':
                    result = dict(reason='certificate', status=None)
                elif witness != 'checked':
                    result = dict(reason='failed', status=None)
                else:
                    fetched = await _fetch_raw(proxy, url, pin, robots_gate=robots_gate)
                    if fetched['reason'] is not None:
                        headers = fetched['headers']
                        status = fetched['status']
                        challenge = detect_challenge(status, headers, dict(reason=fetched['reason']))
                        result = dict(
                            reason=fetched['reason'],
                            status=status,
                            opened=False,
                            human_check=challenge['required'],
                            challenge_kind=challenge['kind'],
                            challenge_vendor=challenge['vendor'],
                        )
                    else:
                        result = extractor(fetched['html'], fetched['status'], fetched['headers'], fetched['path'])
        except (TimeoutError, httpx.TimeoutException):
            result = dict(reason='timeout', status=None)
        except sources.SourceFetchError as exc:
            result = dict(reason='large' if exc.code == 'SOURCE_TOO_LARGE' else 'failed', status=None)
        except httpx.ProxyError as exc:
            result = dict(reason='proxy' if str(exc).startswith('407') else 'failed', status=None)
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError, SOCKSError) as exc:
            result = dict(reason='certificate' if probe_transport._is_forged_cert_error(exc) else 'failed', status=None)
        if best['reason'] in ('missing', 'failed', 'timeout', 'robots_unavailable') or result.get('reason') == 'open':
            best = result
        if result.get('reason') in ('open', 'captcha', 'login', 'large', 'redirect', 'robots', 'rate_limited') or result.get('status') == 429:
            best = result
            break
    elapsed = round((time.monotonic() - started) * 1000)
    return dict(best, ms=elapsed, attempts=attempts, checked_at=int(time.time()), country=country)


def _summarize(rows, has_search):
    opened = sum(1 for r in rows if r.get('opened'))
    human = [r['country'] for r in rows if r.get('human_check')]
    search_human = [r['country'] for r in rows if has_search and (r.get('search') or {}).get('human_check')]
    ads_countries = [r['country'] for r in rows if r.get('opened') and r.get('ad_count', 0) > 0]
    ad_sets = {tuple(sorted(r.get('ad_samples', ()))) for r in rows if r.get('opened')}
    ad_counts = {r.get('ad_count', 0) for r in rows if r.get('opened')}
    ads_differ = len(ad_sets) > 1 or len(ad_counts) > 1
    robots_blocked = [r['country'] for r in rows if r.get('reason') == 'robots'
                      or (has_search and (r.get('search') or {}).get('reason') == 'robots')]
    return dict(
        countries_total=len(rows),
        opened_count=opened,
        human_check_countries=human,
        search_human_check_countries=search_human,
        ads_countries=ads_countries,
        ads_differ=ads_differ if opened >= 2 else False,
        robots_blocked=robots_blocked,
    )


async def compare_views(url, countries, pool, *, search_query='', search_engine='duckduckgo', search_url='',
                        respect_robots=True, measure_speed=False, speed_samples=3):
    """Compare page, ad markers, human-check walls, optional search results and median speed per country."""
    url = pages.address(url)
    target_host = (urlsplit(url).hostname or '').lower()
    s_url = search_target(search_query, search_engine, search_url)
    gate = RobotsGate() if respect_robots else None

    any_proxy = any(pool.get(c) for c in countries)
    pin = None
    search_pin = None
    if any_proxy:
        async with asyncio.timeout(10):
            pin = await pages._pin(url)
            if s_url:
                with suppress(ValueError, sources.SourceFetchError):
                    search_pin = await pages._pin(s_url)
        if ':' in pin:
            pool = {c: [p for p in ways if not p.startswith('socks4://')] for c, ways in pool.items()}

    def page_extract(html, status, headers, path):
        return extract_ads_and_snippet(html, status=status, headers=headers,
                                       language=headers.get('content-language', ''), path=path)

    def srch_extract(html, status, headers, path):
        return extract_search(html, status=status, headers=headers, target_host=target_host)

    async def one(country):
        proxies = pool.get(country, [])
        if pin is None:
            row = dict(country=country, opened=False, reason='missing', status=None, attempts=0, ms=0,
                       title='', language='', price='', price_note='', snippet='', ad_count=0, ad_samples=[],
                       human_check=False, challenge_kind='none', challenge_vendor='', checked_at=int(time.time()))
        else:
            fetched = await _fetch_country_target(country, proxies, url, pin, extractor=page_extract, robots_gate=gate)
            row = dict(country=country, opened=False, reason='missing', status=None, attempts=0, ms=0,
                       title='', language='', price='', price_note='', snippet='', ad_count=0, ad_samples=[],
                       human_check=False, challenge_kind='none', challenge_vendor='', checked_at=int(time.time()))
            row.update(fetched)
        if s_url:
            if not proxies or search_pin is None:
                row['search'] = dict(opened=False, reason='missing' if not proxies else 'lookup', status=None,
                                     human_check=False, challenge_kind='none', challenge_vendor='',
                                     results=[], ads=[], target_rank=None)
            else:
                s_res = await _fetch_country_target(country, proxies, s_url, search_pin,
                                                    extractor=srch_extract, robots_gate=gate)
                row['search'] = dict(
                    opened=bool(s_res.get('opened')),
                    reason=s_res.get('reason', 'failed'),
                    status=s_res.get('status'),
                    human_check=bool(s_res.get('human_check')),
                    challenge_kind=s_res.get('challenge_kind', 'none'),
                    challenge_vendor=s_res.get('challenge_vendor', ''),
                    results=s_res.get('results', []),
                    ads=s_res.get('ads', []),
                    target_rank=s_res.get('target_rank'),
                )
        if measure_speed and pin is not None:
            from . import page_speed
            sp = await page_speed.measure_country_speed(country, proxies, url, pin,
                                                        samples=speed_samples, robots_gate=gate)
            row.update(
                site_ms=sp['site_ms'],
                proxy_ms=sp['proxy_ms'],
                total_ms=sp['total_ms'],
                speed_samples=sp['samples'],
                speed_note=sp['note'],
            )
        return row

    rows = list(await asyncio.gather(*(one(c) for c in countries)))
    return dict(
        url=url,
        search_url=s_url,
        rows=rows,
        summary=_summarize(rows, bool(s_url)),
        csv=views_csv(rows),
    )


def views_csv(rows):
    stream = StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(VIEW_FIELDS)
    for row in rows:
        search = row.get('search') or {}
        flat = dict(
            country=row.get('country', ''),
            opened=row.get('opened', False),
            reason=row.get('reason', ''),
            status=row.get('status', ''),
            ms=row.get('ms', ''),
            human_check=row.get('human_check', False),
            challenge_kind=row.get('challenge_kind', ''),
            challenge_vendor=row.get('challenge_vendor', ''),
            title=row.get('title', ''),
            language=row.get('language', ''),
            price=row.get('price', ''),
            price_note=row.get('price_note', ''),
            snippet=row.get('snippet', ''),
            ad_count=row.get('ad_count', 0),
            ad_samples=' | '.join(row.get('ad_samples', ())),
            site_ms=row.get('site_ms', ''),
            proxy_ms=row.get('proxy_ms', ''),
            total_ms=row.get('total_ms', ''),
            speed_samples=row.get('speed_samples', ''),
            speed_note=row.get('speed_note', ''),
            search_opened=search.get('opened', ''),
            search_reason=search.get('reason', ''),
            search_status=search.get('status', ''),
            search_human_check=search.get('human_check', ''),
            search_challenge_vendor=search.get('challenge_vendor', ''),
            search_target_rank=search.get('target_rank', ''),
            search_ad_count=len(search.get('ads', ())) if search else '',
            checked_at=row.get('checked_at', ''),
            attempts=row.get('attempts', 0),
        )
        writer.writerow([_csv_safe(flat[key]) for key in VIEW_FIELDS])
    return stream.getvalue()
