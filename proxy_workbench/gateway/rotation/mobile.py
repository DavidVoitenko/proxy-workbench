"""Ask a mobile proxy for a new address through its provider's own link.

The link is a password: whoever has it can change the address. It never appears
in errors, `repr`, logs or `public()`. A reply is only a hint, because providers
answer in many shapes and some report success for the same address. The proof is
the external IP read before and after the call by the function passed as `check`.
"""
from __future__ import annotations

import asyncio
from base64 import b64encode
import contextvars
from dataclasses import dataclass
import inspect
import ipaddress
import json
import logging
import math
import re
import threading
import time
from urllib.parse import unquote, urlsplit

import httpx

from proxy_workbench.base import tls
from ..relay import retry_after
from proxy_workbench.unblock.nodes.model import UnblockError

METHODS = ('GET', 'POST', 'PUT', 'PATCH')
MAX_URL = 4096
MAX_REPLY = 64 * 1024
#: Changing an address restarts the mobile session. That takes up to a minute.
CALL_TIMEOUT = 90.0
CHANGE_TIMEOUT = 90.0
POLL_SECONDS = 3.0
CHECK_TIMEOUT = 20.0
MAX_INTERVAL = 86400
#: For a provider that asks to wait without saying how long, when the owner set no pause either.
UNKNOWN_PAUSE = 60
#: Some providers refuse a request without a browser name.
HEADERS = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json, text/plain, */*'}

_BAD = re.compile(
    r'\b(?:err(?:or)?|fail(?:ed|ure)?|den(?:y|ied)|invalid|forbidden|unauthori[sz]ed|expired|not found|'
    r'too (?:many|early|soon|often|fast)|busy|wait|try again|already|limit(?:ed)?|unable|cannot|can\'t)\b'
    r'|ошибк|не удал|нельзя|подожд|запрещ|недейств|истек|истёк|рано|слишком|лимит', re.I)
_WAIT = re.compile(r'\b(?:wait|again|cooldown|too (?:many|early|soon|often|fast))\b|подожд|через|рано|слишком част',
                   re.I)
_TIME = re.compile(r'(\d{1,5})(?:[.,]\d+)?\s*(s|sec\w*|с|сек\w*|m|min\w*|м|мин\w*|h|hrs?|hours?|ч|час\w*)\b', re.I)
_UNITS = {'m': 60, 'м': 60, 'h': 3600, 'ч': 3600}
_WAIT_FIELD = re.compile(r'retry_?after|wait|cooldown|(?:time|sec(?:onds)?)_?(?:left|remaining)|next_?(?:rotation|change)',
                         re.I)
_FAILURES = ('error', 'failed', 'fail')
_FLAGS = ('ok', 'success', 'changed', 'rotated')
_GOOD_FIELDS = ('', 'status', 'result', *_FLAGS)
#: A stated success. Friendly words next to it, such as "please wait", are not a refusal.
_DONE = re.compile(r'(?:ok|true|done|success(?:ful(?:ly)?)?)', re.I)
_DONE_TEXT = re.compile(r'(?:ok|success(?:ful(?:ly)?)?)\b(?!\s*[:=])', re.I)
_IP_FIELD = re.compile(r'(?:new|current|external|public)?_?ip(?:_?address|v4)?', re.I)


@dataclass(frozen=True)
class Reply:
    """What a provider's answer claims. `state` is accepted, wait or refused."""

    state: str
    wait: int = 0
    ip: str | None = None


@dataclass(frozen=True)
class Result:
    """The outcome of one request for a new address.

    `state`: changed, unchanged, unverified (one of the two addresses is unknown),
    wait (the provider's pause has not ended), busy, refused or unreachable.
    """

    state: str
    old: str | None = None
    new: str | None = None
    retry_after: int = 0

    @property
    def changed(self):
        return self.state == 'changed'

    def as_dict(self):
        return dict(state=self.state, changed=self.changed, old=self.old, new=self.new,
                    retry_after=self.retry_after)


def address(value):
    """One spelling of an IP, or None."""
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    return str(getattr(ip, 'ipv4_mapped', None) or ip)


def _seconds(text):
    """The pause in a message such as "wait 2 min". Its other numbers are codes or identifiers."""
    hint = _WAIT.search(text)
    after = text[hint.start():] if hint else ''
    if found := _TIME.search(after) or _TIME.search(text):
        return min(int(found[1]) * _UNITS.get(found[2][0].lower(), 1), MAX_INTERVAL)
    found = re.search(r'\d{1,5}', after)
    return min(int(found[0]), MAX_INTERVAL) if found else 0


def _pause_left(value):
    """Seconds from a numeric field, which may also hold the moment of the next allowed change."""
    if value >= 1e9:
        value = value / (1000 if value >= 1e11 else 1) - time.time()
    return min(max(0, math.ceil(value)), MAX_INTERVAL)


def _pairs(value, name='', depth=0):
    """Scalars of a JSON answer with their field names, not deeper than three levels."""
    if type(value) is dict and depth < 3:
        for key, item in list(value.items())[:64]:
            yield from _pairs(item, str(key), depth + 1)
    elif type(value) is list and depth < 3:
        for item in value[:16]:
            yield from _pairs(item, name, depth + 1)
    elif not isinstance(value, (dict, list)):
        yield name, value


def read_reply(status, headers, body):
    """Read a provider's answer without knowing the provider."""
    text = body.decode('utf-8', 'replace').strip()
    try:
        fields = list(_pairs(json.loads(text)))
    except (ValueError, RecursionError):
        # An HTML page says nothing. Its words must not count as an error.
        fields = [('', '' if text[:1] == '<' else text[:2000])]
    wait, ip, bad, early = retry_after(headers.get('retry-after')), None, status >= 400, status == 429
    done = any(value is True if type(value) is bool else isinstance(value, str) and
               (_DONE.fullmatch(value.strip()) if name else _DONE_TEXT.match(value))
               for name, value in fields if name.lower() in _GOOD_FIELDS)
    for name, value in fields:
        lowered = name.lower()
        if _WAIT_FIELD.search(lowered) and isinstance(value, str) and re.fullmatch(r'\d{1,13}(?:\.\d+)?', value):
            value = float(value)
        if type(value) in (int, float) and math.isfinite(value) and _WAIT_FIELD.search(lowered):
            wait = wait or _pause_left(value)
        elif type(value) is bool or type(value) is int and lowered in _FAILURES + _FLAGS:
            bad |= lowered in (_FAILURES if value else _GOOD_FIELDS)
        elif type(value) is int and lowered in ('code', 'status', 'status_code', 'statuscode'):
            bad |= value >= 400
            early |= value == 429
        elif isinstance(value, str) and value.strip():
            if address(value) and (not name or _IP_FIELD.fullmatch(lowered)):
                ip = address(value)
                continue
            failed = lowered in ('error', 'errors') or not done and bool(_BAD.search(value))
            bad |= failed
            if failed and _WAIT.search(value):
                early, wait = True, wait or _seconds(value)
    if early or bad and wait:
        return Reply('wait', wait, ip)
    return Reply('refused' if bad else 'accepted', 0, ip)


_private_call = contextvars.ContextVar('rotation_private_call', default=False)


class _LinkFilter(logging.Filter):
    """At DEBUG level the transport logs reply headers, and a redirect often repeats the whole link."""

    def filter(self, record):
        return not _private_call.get()


for _name in ('httpcore.connection', 'httpcore.http11'):
    logging.getLogger(_name).addFilter(_LinkFilter())


class MobileRotator:
    """One mobile exit and the link that changes its address.

    `check` returns the current external IP seen through this very exit. It may be
    a plain function or a coroutine function, and it may fail while the modem
    reconnects. `min_interval` is the pause the provider requires, counted from
    the end of the previous call.
    """

    def __init__(self, url, method='GET', min_interval=60, check=None, *, allow_http=False, headers=None,
                 change_timeout=CHANGE_TIMEOUT, poll=POLL_SECONDS, clock=time.monotonic):
        try:
            parts = urlsplit(url)
            valid = (len(url) <= MAX_URL and url.isprintable() and not re.search(r'\s', url)
                     and parts.scheme in ('http', 'https') and parts.hostname and parts.port != 0
                     and not parts.fragment)
        except (TypeError, AttributeError, ValueError):
            valid = False
        if not valid:
            raise UnblockError('rotation_link')
        if parts.scheme == 'http' and allow_http is not True:
            raise UnblockError('rotation_link_http')
        if method not in METHODS:
            raise UnblockError('rotation_method')
        if type(min_interval) not in (int, float) or not 0 <= min_interval <= MAX_INTERVAL:
            raise UnblockError('rotation_interval')
        if check is not None and not callable(check):
            raise UnblockError('rotation_check')
        self._url, self._headers = url, dict(HEADERS, **(headers or {}))
        if parts.username is not None:
            login = f'{unquote(parts.username)}:{unquote(parts.password or "")}'
            self._headers['Authorization'] = 'Basic ' + b64encode(login.encode()).decode('ascii')
        self.method, self.min_interval, self.check = method, min_interval, check
        self._change_timeout, self._poll, self._clock = change_timeout, poll, clock
        # A button, a schedule and the gateway can ask from different threads.
        self._lock = threading.Lock()
        self._next = None
        self.last = None

    def __repr__(self):
        return f'<MobileRotator {self.method} link=hidden>'

    @property
    def wait(self):
        """Seconds until the provider accepts the next request."""
        return 0 if self._next is None else max(0, math.ceil(self._next - self._clock()))

    def public(self):
        """Safe for the interface and reports."""
        return dict(method=self.method, min_interval=self.min_interval, wait=self.wait,
                    verified=self.check is not None, last=self.last.as_dict() if self.last else None)

    async def rotate(self):
        """Request a new address and wait until it is really different. Never raises for a bad reply."""
        if not self._lock.acquire(blocking=False):
            return Result('busy', retry_after=self.wait)
        try:
            if self.wait:
                return Result('wait', retry_after=self.wait)
            old = await self._address()
            try:
                reply = await self._call()
            finally:
                # Failed and cancelled calls may have reached the provider too.
                self._pause(self.min_interval)
            if reply is None:
                self.last = Result('unreachable', old)
            elif reply.state != 'accepted':
                self._pause(reply.wait or self.min_interval or UNKNOWN_PAUSE)
                self.last = Result(reply.state, old, old, self.wait)
            else:
                self.last = await self._confirm(old, reply.ip)
                self._pause(self.min_interval)
            return self.last
        finally:
            self._lock.release()

    async def every(self, seconds, report=None):
        """Change the address on a schedule until cancelled. A failed change does not end it."""
        if type(seconds) not in (int, float) or not max(1, self.min_interval) <= seconds <= MAX_INTERVAL:
            raise UnblockError('rotation_interval')
        while True:
            await asyncio.sleep(max(seconds, self.wait))
            result = await self.rotate()
            if report is not None:
                report(result)

    def _pause(self, seconds):
        self._next = self._clock() + seconds

    async def _call(self):
        """One request. A redirect is an answer, not a new address to send the secret to."""
        # httpx.AsyncClient writes the whole address to its log at INFO level. The
        # transport below it does not, and it ignores proxies from the environment.
        transport = httpx.AsyncHTTPTransport(verify=tls.default_context())
        quiet = _private_call.set(True)
        try:
            async with asyncio.timeout(CALL_TIMEOUT), transport:
                request = httpx.Request(self.method, self._url, headers=self._headers, extensions={
                    'timeout': dict(connect=20.0, read=CALL_TIMEOUT, write=20.0, pool=20.0)})
                response = await transport.handle_async_request(request)
                body = b''
                try:
                    async for part in response.aiter_bytes():
                        body += part
                        if len(body) >= MAX_REPLY:
                            break
                finally:
                    await response.aclose()
                return read_reply(response.status_code, response.headers, body[:MAX_REPLY])
        except (OSError, httpx.HTTPError, httpx.InvalidURL, httpx.StreamError, ValueError):
            return None  # The error text can contain the address, so it is dropped here.
        finally:
            _private_call.reset(quiet)

    async def _address(self):
        if self.check is None:
            return None
        try:
            async with asyncio.timeout(CHECK_TIMEOUT):
                if inspect.iscoroutinefunction(self.check):
                    return address(await self.check())
                value = await asyncio.to_thread(self.check)
                return address(await value if inspect.isawaitable(value) else value)
        except Exception:
            return None  # The modem is offline while it reconnects.

    async def _confirm(self, old, claimed):
        """Read the external IP until it differs from the old one, or until time runs out."""
        if self.check is None:
            return Result('unverified', old, claimed)
        deadline = self._clock() + self._change_timeout
        while True:
            new = await self._address()
            if new is not None and old is None:
                return Result('unverified', None, new)
            if new is not None and new != old:
                return Result('changed', old, new)
            if self._clock() >= deadline:
                return Result('unchanged' if new is not None else 'unverified', old, new)
            await asyncio.sleep(self._poll)
