"""Polite fetching rules for source collection and discovery.

Enforces per-host request spacing, concurrency limits, ``Retry-After``
cooldowns and ``robots.txt`` (including ``Crawl-delay``). Never attempts to
bypass ``403``, ``429``, CAPTCHA or anti-bot gates.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
import contextlib
from dataclasses import dataclass
import math
import re
import time
from urllib.parse import urlsplit

import httpx

from . import desk_feeds
from .http import SourceFetchError

MAX_ROBOTS_BYTES = 128 * 1024
MAX_HOSTS = 4096
MAX_ROBOTS_ORIGINS = 1024
MAX_CRAWL_DELAY_S = 60.0
MAX_RETRY_AFTER_S = 86400.0
DEFAULT_USER_AGENT = 'proxy-workbench'

_PATTERN_RE = re.compile(r'/[A-Za-z0-9._~:/?@!$&\'()*+,;=%-]*')


@dataclass(frozen=True)
class RobotsRules:
    """Parsed robots.txt rules selected for one user-agent."""

    rules: tuple[tuple[str, bool], ...] = ()
    crawl_delay_s: float = 0.0
    fetched_at: float = 0.0

    def allowed(self, path: str) -> bool:
        """Return whether ``path`` may be fetched. Longest match wins; Allow wins ties."""
        if not path or not path.startswith('/'):
            path = '/' + (path or '')
        matches = [(pattern, allow) for pattern, allow in self.rules if pattern and _match_pattern(path, pattern)]
        if not matches:
            return True
        longest = max(len(pattern) for pattern, _ in matches)
        winners = [allow for pattern, allow in matches if len(pattern) == longest]
        return any(winners)


def _match_pattern(path: str, pattern: str) -> bool:
    """Non-backtracking wildcard (* and $) matcher for robots.txt patterns."""
    exact = pattern.endswith('$')
    body = pattern[:-1] if exact else pattern
    if '*' not in body:
        return path == body if exact else path.startswith(body)
    first, *pieces = body.split('*')
    if not path.startswith(first):
        return False
    start, end = len(first), len(path)
    if exact:
        last = pieces.pop()
        end -= len(last)
        if end < start or not path.endswith(last):
            return False
    for piece in pieces:
        index = path.find(piece, start, end)
        if index < 0:
            return False
        start = index + len(piece)
    return True


def _parse_crawl_delay(value: str) -> float:
    try:
        delay = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(delay) or delay < 0:
        return 0.0
    return min(delay, MAX_CRAWL_DELAY_S)


def parse_robots_txt(text: str, user_agent: str = DEFAULT_USER_AGENT, *, fetched_at: float = 0.0) -> RobotsRules:
    """Parse a bounded robots.txt document and select rules for ``user_agent``."""
    if not isinstance(text, str):
        raise ValueError('robots_txt must be text')
    if len(text.encode('utf-8', errors='replace')) > MAX_ROBOTS_BYTES:
        raise ValueError('robots_txt exceeds size limit')
    agent = (user_agent or DEFAULT_USER_AGENT).split('/', 1)[0].strip().lower()
    groups: dict[str, dict] = {}
    current_agent = None
    saw_directive = False

    def ensure_group(name: str) -> dict:
        return groups.setdefault(name, {'rules': [], 'crawl_delay': 0.0})

    cleaned = text.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    for raw_line in cleaned.split('\n'):
        line = raw_line.partition('#')[0].strip(' \t')
        if not line:
            continue
        name, sep, value = line.partition(':')
        if not sep:
            continue
        field = name.strip(' \t').lower()
        val = value.strip(' \t')
        if field == 'user-agent':
            token = val.lower()
            if not token:
                continue
            if saw_directive:
                current_agent = None
                saw_directive = False
            # One group applies once, even with thousands of User-agent lines.
            if token == '*' or agent.startswith(token):
                if current_agent in (None, '*') or token != '*' and len(token) > len(current_agent):
                    current_agent = token
                    ensure_group(token)
        elif field in ('allow', 'disallow') and current_agent:
            saw_directive = True
            if field == 'disallow' and not val:
                continue
            val = re.sub(r'\*{2,}', '*', val)
            if not _PATTERN_RE.fullmatch(val):
                continue
            allow = field == 'allow'
            groups[current_agent]['rules'].append((val, allow))
        elif field == 'crawl-delay' and current_agent:
            saw_directive = True
            delay = _parse_crawl_delay(val)
            group = groups[current_agent]
            group['crawl_delay'] = max(group['crawl_delay'], delay)

    chosen = None
    # Prefer an exact agent token match, then longest prefix match, then "*".
    if agent in groups:
        chosen = groups[agent]
    else:
        prefix_matches = [
            (name, group) for name, group in groups.items()
            if name != '*' and agent.startswith(name)
        ]
        if prefix_matches:
            _, chosen = max(prefix_matches, key=lambda item: len(item[0]))
        else:
            chosen = groups.get('*')
    if chosen is None:
        return RobotsRules(fetched_at=fetched_at)
    return RobotsRules(
        rules=tuple(chosen['rules']),
        crawl_delay_s=chosen['crawl_delay'],
        fetched_at=fetched_at,
    )


def _origin_and_path(url: str) -> tuple[str, str, str]:
    parsed = urlsplit(str(url or ''))
    scheme = parsed.scheme.lower()
    if scheme not in ('http', 'https') or not parsed.hostname:
        raise SourceFetchError('SOURCE_URL_INVALID')
    host = parsed.hostname.lower().removesuffix('.')
    port = parsed.port
    default_port = 443 if scheme == 'https' else 80
    netloc = f'[{host}]' if ':' in host else host
    if port and port != default_port:
        netloc = f'{netloc}:{port}'
    origin = f'{scheme}://{netloc}'
    try:
        path = httpx.URL(url).raw_path.decode('ascii')
    except (httpx.InvalidURL, ValueError):
        raise SourceFetchError('SOURCE_URL_INVALID') from None
    return origin, host, path


class _HostState:
    __slots__ = ('last_at', 'retry_until', 'semaphore', 'inflight', 'start_lock')

    def __init__(self, max_concurrent: int):
        self.last_at: float | None = None
        self.retry_until = 0.0
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.start_lock = asyncio.Lock()
        self.inflight = 0


class PolitePolicy:
    """Bounded per-host pacing, Retry-After cooldown and robots.txt enforcement."""

    def __init__(
        self,
        *,
        min_interval_s: float = 1.0,
        max_concurrent_per_host: int = 1,
        respect_robots: bool = True,
        respect_retry_after: bool = True,
        robots_ttl_s: float = 3600.0,
        user_agent: str = DEFAULT_USER_AGENT,
        clock=time.monotonic,
        wall=time.time,
        sleep=asyncio.sleep,
    ):
        if min_interval_s < 0 or not math.isfinite(min_interval_s):
            raise ValueError('min_interval_s must be >= 0')
        if type(max_concurrent_per_host) is not int or max_concurrent_per_host < 1:
            raise ValueError('max_concurrent_per_host must be an integer >= 1')
        if robots_ttl_s < 0 or not math.isfinite(robots_ttl_s):
            raise ValueError('robots_ttl_s must be >= 0')
        self.min_interval_s = float(min_interval_s)
        self.max_concurrent_per_host = max_concurrent_per_host
        self.respect_robots = bool(respect_robots)
        self.respect_retry_after = bool(respect_retry_after)
        self.robots_ttl_s = float(robots_ttl_s)
        self.user_agent = user_agent or DEFAULT_USER_AGENT
        self._clock = clock
        self._wall = wall
        self._sleep = sleep
        self._hosts: OrderedDict[str, _HostState] = OrderedDict()
        self._robots: OrderedDict[str, RobotsRules] = OrderedDict()
        self._robots_locks: dict[str, asyncio.Lock] = {}

    def _host_state(self, host: str) -> _HostState:
        state = self._hosts.get(host)
        if state is None:
            state = _HostState(self.max_concurrent_per_host)
            self._hosts[host] = state
            scanned = 0
            while len(self._hosts) > MAX_HOSTS and scanned < len(self._hosts):
                oldest_key, oldest_state = next(iter(self._hosts.items()))
                scanned += 1
                if oldest_state.inflight > 0:
                    self._hosts.move_to_end(oldest_key)
                    continue
                self._hosts.popitem(last=False)
        else:
            self._hosts.move_to_end(host)
        return state

    def observe_response(self, url: str, status: int, headers) -> float | None:
        """Record server-requested Retry-After backoff for this host (never bypasses blocks)."""
        if not self.respect_retry_after or headers is None:
            return None
        if status not in (429, 503):
            return None
        now_wall = self._wall()
        until_wall = desk_feeds.retry_after_from_response(headers, now=now_wall)
        if until_wall is None or until_wall <= now_wall:
            return None
        wait_s = min(MAX_RETRY_AFTER_S, until_wall - now_wall)
        _, host, _ = _origin_and_path(url)
        state = self._host_state(host)
        state.retry_until = max(state.retry_until, self._clock() + wait_s)
        return state.retry_until

    def retry_wait_remaining(self, url: str) -> float:
        """Seconds remaining in a host's Retry-After cooldown (0 if ready)."""
        _, host, _ = _origin_and_path(url)
        state = self._hosts.get(host)
        if state is None:
            return 0.0
        return max(0.0, state.retry_until - self._clock())

    def _check_cooldown(self, host: str) -> None:
        state = self._hosts.get(host)
        if state is not None and state.retry_until > self._clock():
            raise SourceFetchError('SOURCE_RATE_LIMITED', retryable=True)

    async def _get_robots(self, origin: str, host: str, fetch_robots) -> RobotsRules:
        now = self._clock()
        cached = self._robots.get(origin)
        if cached is not None and now - cached.fetched_at < self.robots_ttl_s:
            self._robots.move_to_end(origin)
            return cached
        lock = self._robots_locks.setdefault(origin, asyncio.Lock())
        try:
            async with lock:
                now = self._clock()
                cached = self._robots.get(origin)
                if cached is not None and now - cached.fetched_at < self.robots_ttl_s:
                    self._robots.move_to_end(origin)
                    return cached
                self._check_cooldown(host)
                robots_url = f'{origin}/robots.txt'
                try:
                    status, headers, body = await fetch_robots(robots_url)
                except SourceFetchError:
                    raise
                except Exception:
                    raise SourceFetchError('SOURCE_ROBOTS_UNAVAILABLE', retryable=True) from None
                self.observe_response(robots_url, status, headers)
                if status in (404, 410):
                    rules = RobotsRules(fetched_at=now)
                elif status in (401, 403):
                    rules = RobotsRules(rules=(('/', False),), fetched_at=now)
                elif status == 429:
                    raise SourceFetchError('SOURCE_RATE_LIMITED', retryable=True)
                elif 200 <= status < 300:
                    if isinstance(body, (bytes, bytearray)):
                        if len(body) > MAX_ROBOTS_BYTES:
                            raise SourceFetchError('SOURCE_ROBOTS_UNAVAILABLE', retryable=False)
                        text = bytes(body).decode('utf-8', errors='replace')
                    else:
                        text = str(body or '')
                    try:
                        rules = parse_robots_txt(text, self.user_agent, fetched_at=now)
                    except ValueError:
                        raise SourceFetchError('SOURCE_ROBOTS_UNAVAILABLE', retryable=False) from None
                else:
                    raise SourceFetchError('SOURCE_ROBOTS_UNAVAILABLE', retryable=True)
                self._robots[origin] = rules
                self._robots.move_to_end(origin)
                while len(self._robots) > MAX_ROBOTS_ORIGINS:
                    self._robots.popitem(last=False)
                return rules
        finally:
            if not lock.locked() and self._robots_locks.get(origin) is lock:
                self._robots_locks.pop(origin, None)

    @contextlib.asynccontextmanager
    async def request(self, url: str, *, fetch_robots=None, crawl_delay: float = 0.0):
        """Enforce cooldown, robots.txt, concurrency cap and spacing for one request.

        ``crawl_delay`` is the pause of a robots.txt the caller has read itself.
        """
        origin, host, path = _origin_and_path(url)
        self._check_cooldown(host)
        if self.respect_robots and fetch_robots is not None:
            rules = await self._get_robots(origin, host, fetch_robots)
            if not rules.allowed(path):
                raise SourceFetchError('SOURCE_ROBOTS_DISALLOWED', retryable=False)
            crawl_delay = max(crawl_delay, rules.crawl_delay_s)
        state = self._host_state(host)
        state.inflight += 1
        try:
            async with state.semaphore:
                async with state.start_lock:
                    self._check_cooldown(host)
                    interval = max(self.min_interval_s, crawl_delay)
                    if interval > 0 and state.last_at is not None:
                        wait_s = interval - (self._clock() - state.last_at)
                        if wait_s > 0:
                            await self._sleep(wait_s)
                            self._check_cooldown(host)
                    state.last_at = self._clock()
                yield
        finally:
            state.inflight -= 1
