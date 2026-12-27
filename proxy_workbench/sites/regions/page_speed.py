"""Median site response time per country, adjusted by subtracting proxy latency to a control site."""
from __future__ import annotations

import asyncio
import csv
from io import StringIO
import time
from urllib.parse import urlsplit

import httpx
from socksio.exceptions import SOCKSError

from proxy_workbench.proxies.checks import probe_transport
from proxy_workbench.proxies.export.service import _csv_safe
from proxy_workbench.proxies.own import check_ipv6
from proxy_workbench.proxies.sources import http as sources
from proxy_workbench.proxies.sources.polite import DEFAULT_USER_AGENT
from . import page_countries as pages, page_views


DEFAULT_SAMPLES = 3
MAX_SAMPLES = 5
CONTROL_URL = pages.WHERE  # https://1.1.1.1/cdn-cgi/trace (already documented)
SPEED_FIELDS = ('country', 'opened', 'reason', 'status', 'site_ms', 'total_ms', 'proxy_ms',
                'samples', 'control_samples', 'note', 'checked_at', 'attempts')


def median_ms(values):
    """Exact median rounded to whole milliseconds, or None when empty."""
    cleaned = sorted(float(v) for v in values if v is not None and v >= 0)
    if not cleaned:
        return None
    mid = len(cleaned) // 2
    if len(cleaned) % 2:
        return round(cleaned[mid])
    return round((cleaned[mid - 1] + cleaned[mid]) / 2)


def adjust_ms(total_ms, proxy_ms):
    """Subtract control-site proxy lag from total response time without blaming the proxy."""
    if total_ms is None:
        return None, 'no_answer'
    if proxy_ms is None:
        return int(round(total_ms)), 'no_control'
    diff = round(total_ms - proxy_ms)
    if diff <= 0:
        return 0, 'proxy_dominated'
    return int(diff), 'ok'


def _validate_samples(samples):
    if type(samples) is not int or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError('samples')
    return samples


async def _ttfb_once(proxy, url, pin, *, timeout=6, is_control=False, robots_gate=None):
    """Measure time until response headers arrive (ms). Returns (ms, status, reason)."""
    target = httpx.URL(url)
    hostname = target.raw_host.decode('ascii')
    async with pages._client(proxy, url, timeout) as client:
        transport = client._transport_for_url(target)
        pool = transport._pool
        outer = urlsplit(proxy).hostname if proxy.startswith('https://') else None
        written = f'[{pin}]' if pin and ':' in pin and proxy.startswith(('http://', 'https://')) else (pin or hostname)
        if target.scheme == 'https' and pin:
            pool._network_backend = check_ipv6._Backend(pool._network_backend, written, hostname, outer, False)
        if pin and written != pin:
            pages._write_host(pool, written)
        request_url = target.copy_with(host=pin) if pin else target
        headers = {'Host': target.netloc.decode('ascii'), 'Accept-Encoding': 'identity',
                   'Accept': 'text/plain, text/html' if is_control else 'text/html, application/xhtml+xml, text/plain',
                   'User-Agent': DEFAULT_USER_AGENT}
        started = time.perf_counter()
        async with client.stream('GET', request_url, headers=headers) as reply:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            code = reply.status_code
            if robots_gate is not None and not is_control:
                robots_gate.observe(url, code, dict(reply.headers))
            if code in sources.SOURCE_REDIRECT_STATUSES:
                return elapsed_ms, code, 'redirect'
            if code == 401:
                return elapsed_ms, code, 'login'
            if code == 407 or 'x-squid-error' in reply.headers or 'proxy-authenticate' in reply.headers:
                return elapsed_ms, code, 'proxy'
            if reply.headers.get('cf-mitigated') == 'challenge':
                return elapsed_ms, code, 'captcha'
            if code == 429:
                return elapsed_ms, code, 'rate_limited'
            if 200 <= code < 300:
                return elapsed_ms, code, 'open'
            return elapsed_ms, code, 'http'


async def measure_proxy_control(proxy, *, samples=DEFAULT_SAMPLES, timeout=6, control_url=CONTROL_URL):
    """Measure median TTFB from the given proxy to the control site."""
    samples = _validate_samples(samples)
    timings = []
    for _ in range(samples):
        try:
            async with asyncio.timeout(timeout):
                ms, code, _ = await _ttfb_once(proxy, control_url, None, timeout=timeout, is_control=True)
                if code == 200:
                    timings.append(ms)
        except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError, SOCKSError):
            continue
    return median_ms(timings), len(timings)


async def measure_country_speed(country, proxies, url, pin, *, samples=DEFAULT_SAMPLES,
                                robots_gate=None, control_url=CONTROL_URL):
    """Measure median site response time through one working proxy per country minus its control lag."""
    samples = _validate_samples(samples)
    best = dict(reason='missing', status=None, opened=False)
    site_timings = []
    working_proxy = None
    attempts = 0
    for proxy in proxies[:3]:
        attempts += 1
        try:
            async with asyncio.timeout(pages.TIMEOUT):
                witness = await probe_transport.check_cert_forgery_status(proxy, {'timeout': 2})
                if witness == 'forged':
                    result = dict(reason='certificate', status=None, opened=False)
                elif witness != 'checked':
                    result = dict(reason='failed', status=None, opened=False)
                else:
                    if robots_gate is not None:
                        allowed, gate_reason = await robots_gate.check(proxy, url, pin)
                        if not allowed:
                            result = dict(reason=gate_reason,
                                          status=429 if gate_reason == 'rate_limited' else None,
                                          opened=False)
                            best = result
                            if gate_reason in ('robots', 'rate_limited'):
                                break
                            continue
                    ms, code, reason = await _ttfb_once(proxy, url, pin, timeout=pages.TIMEOUT, robots_gate=robots_gate)
                    result = dict(reason=reason, status=code, opened=reason == 'open')
                    if reason == 'open':
                        site_timings.append(ms)
                        working_proxy = proxy
        except (TimeoutError, httpx.TimeoutException):
            result = dict(reason='timeout', status=None, opened=False)
        except httpx.ProxyError as exc:
            result = dict(reason='proxy' if str(exc).startswith('407') else 'failed', status=None, opened=False)
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError, SOCKSError) as exc:
            result = dict(reason='certificate' if probe_transport._is_forged_cert_error(exc) else 'failed',
                          status=None, opened=False)
        if best['reason'] in ('missing', 'failed', 'timeout', 'robots_unavailable') or result['reason'] == 'open':
            best = result
        if result['reason'] in ('open', 'captcha', 'login', 'redirect', 'robots', 'rate_limited') or result.get('status') == 429:
            best = result
            break

    if working_proxy is not None and len(site_timings) < samples:
        for _ in range(samples - len(site_timings)):
            try:
                async with asyncio.timeout(pages.TIMEOUT):
                    if robots_gate is not None and robots_gate.in_cooldown(url):
                        break
                    ms, code, reason = await _ttfb_once(working_proxy, url, pin, timeout=pages.TIMEOUT,
                                                        robots_gate=robots_gate)
                    if reason == 'open':
                        site_timings.append(ms)
                    elif reason in ('rate_limited', 'captcha', 'login', 'redirect') or code in (429, 503):
                        break
            except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError, SOCKSError):
                break

    control_ms, control_count = (None, 0)
    if working_proxy is not None:
        control_ms, control_count = await measure_proxy_control(working_proxy, samples=samples,
                                                                control_url=control_url)

    total = median_ms(site_timings)
    site, note = adjust_ms(total, control_ms)
    return dict(
        country=country,
        opened=best['reason'] == 'open',
        reason=best['reason'],
        status=best.get('status'),
        site_ms=site,
        total_ms=total,
        proxy_ms=control_ms,
        samples=len(site_timings),
        control_samples=control_count,
        note=note,
        checked_at=int(time.time()),
        attempts=attempts,
    )


async def measure_countries(url, countries, pool, *, samples=DEFAULT_SAMPLES, respect_robots=True,
                            control_url=CONTROL_URL):
    """Measure median adjusted response time across countries."""
    samples = _validate_samples(samples)
    url = pages.address(url)
    gate = page_views.RobotsGate() if respect_robots else None
    if not any(pool.get(c) for c in countries):
        rows = [await measure_country_speed(c, [], url, None, samples=samples, robots_gate=gate,
                                            control_url=control_url) for c in countries]
        return dict(url=url, control_url=control_url, rows=rows, csv=speed_csv(rows))
    async with asyncio.timeout(10):
        pin = await pages._pin(url)
    if ':' in pin:
        pool = {c: [p for p in ways if not p.startswith('socks4://')] for c, ways in pool.items()}
    rows = list(await asyncio.gather(*(
        measure_country_speed(c, pool.get(c, []), url, pin, samples=samples, robots_gate=gate,
                              control_url=control_url)
        for c in countries
    )))
    return dict(url=url, control_url=control_url, rows=rows, csv=speed_csv(rows))


def speed_csv(rows):
    stream = StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(SPEED_FIELDS)
    for row in rows:
        writer.writerow([_csv_safe(row.get(key, '')) for key in SPEED_FIELDS])
    return stream.getvalue()
