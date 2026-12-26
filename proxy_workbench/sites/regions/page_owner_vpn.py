"""Site-owner check: whether VPN/proxy visitors see the site, a one-time check, or an endless loop."""
from __future__ import annotations

import asyncio
import csv
from html.parser import HTMLParser
from http.cookies import SimpleCookie
from io import StringIO
import re
import time
from urllib.parse import urljoin, urlsplit

import httpx
from socksio.exceptions import SOCKSError

from proxy_workbench.proxies.checks import probe_transport
from proxy_workbench.proxies.export.service import _csv_safe
from proxy_workbench.proxies.own import check_ipv6
from proxy_workbench.proxies.sources import http as sources
from proxy_workbench.proxies.sources.polite import DEFAULT_USER_AGENT
from . import page_countries as pages, page_data, page_views


MAX_PROBES = 2
VERDICTS = ('ok', 'partial', 'loop', 'blocked', 'robots', 'inconclusive')
ROW_VERDICTS = ('open', 'challenge_once', 'challenge_loop', 'blocked', 'rate_limited',
                'login', 'robots', 'unreachable')
OWNER_FIELDS = ('country', 'verdict', 'opened', 'reason', 'status', 'probes',
                'challenge_vendor', 'loop_detected', 'title', 'ms', 'checked_at', 'attempts')

_VPN_BLOCK_RE = re.compile(
    r'\b(?:vpn (?:or proxy )?(?:detected|blocked|not allowed|is not allowed)|'
    r'proxy (?:or vpn )?(?:detected|blocked|not allowed)|'
    r'(?:disable|turn off|disconnect) (?:your )?(?:vpn|proxy)|'
    r'you have been blocked|sorry, you have been blocked|'
    r'access denied|error 1020|error 1006|error 1007|error 1008|'
    r'ip address (?:has been |is )?blocked|blocked your ip|'
    r'vpn обнаружен|отключите vpn|доступ запрещ[её]н|ваш адрес заблокирован)\b',
    re.I,
)
_REFRESH_URL_RE = re.compile(r'^\s*\d+(?:\.\d+)?\s*;\s*url\s*=\s*([\'"]?)(.*?)\1\s*$', re.I)


class _MetaRefreshParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.target = ''

    def handle_starttag(self, tag, attrs):
        if self.target or tag != 'meta':
            return
        a = {str(k).lower(): str(v or '') for k, v in attrs}
        if a.get('http-equiv', '').lower() == 'refresh':
            match = _REFRESH_URL_RE.match(a.get('content', ''))
            if match and match[2].strip():
                self.target = match[2].strip()


def extract_meta_refresh(html, base_url):
    """Extract a safe same-origin meta-refresh target URL, or '' if absent/unsafe."""
    if not html or 'refresh' not in html.lower():
        return ''
    parser = _MetaRefreshParser()
    parser.feed(html[:65536])
    parser.close()
    if not parser.target:
        return ''
    try:
        candidate = pages.address(urljoin(base_url, parser.target))
    except ValueError:
        return ''
    base = urlsplit(base_url)
    next_p = urlsplit(candidate)
    if base.scheme == 'https' and next_p.scheme != 'https':
        return ''
    if (base.scheme, base.hostname, base.port) != (next_p.scheme, next_p.hostname, next_p.port):
        return ''
    return candidate


def detect_vpn_block(status, headers, html_text, title):
    """Return True when the response looks like a hard VPN/proxy/WAF block rather than a solvable check."""
    if status == 451:
        return True
    combined = f'{title}\n{html_text}'
    if status in (403, 406, 451) and _VPN_BLOCK_RE.search(combined):
        return True
    if _VPN_BLOCK_RE.search(combined) and len(html_text.strip()) < page_data._ROOM:
        return True
    return False


def _collect_cookies(headers):
    jar = {}
    for key, value in (headers or {}).items():
        if str(key).lower() != 'set-cookie' or not value:
            continue
        cookie = SimpleCookie()
        try:
            cookie.load(str(value))
        except Exception:
            continue
        for name, morsel in cookie.items():
            if len(jar) < 16 and name and len(name) <= 64 and len(morsel.value) <= 512:
                jar[name] = morsel.value
    return '; '.join(f'{k}={v}' for k, v in jar.items())


async def _single_probe(proxy, url, pin, *, cookie_header='', direct=False, timeout=pages.TIMEOUT, robots_gate=None):
    """Perform one safe HTTP GET (up to 3 redirects). Never solves or bypasses challenges."""
    current_url = url
    current_pin = pin
    seen_urls = {url}
    redirect_loop = False
    for hop in range(4):
        if robots_gate is not None:
            if proxy is not None:
                allowed, gate_reason = await robots_gate.check(proxy, current_url, current_pin)
                if not allowed:
                    return dict(reason=gate_reason, status=429 if gate_reason == 'rate_limited' else None,
                                headers={}, html='', path=urlsplit(current_url).path, url=current_url,
                                redirect_loop=False)
        target = httpx.URL(current_url)
        hostname = target.raw_host.decode('ascii')
        client = (
            httpx.AsyncClient(trust_env=False, timeout=timeout, follow_redirects=False)
            if direct else pages._client(proxy, current_url, timeout)
        )
        async with client:
            transport = client._transport_for_url(target)
            pool = transport._pool
            outer = urlsplit(proxy).hostname if proxy and proxy.startswith('https://') else None
            written = f'[{current_pin}]' if ':' in current_pin and proxy and proxy.startswith(('http://', 'https://')) else current_pin
            if target.scheme == 'https':
                pool._network_backend = check_ipv6._Backend(pool._network_backend, written, hostname, outer, False)
            if written != current_pin:
                pages._write_host(pool, written)
            headers = {'Host': target.netloc.decode('ascii'), 'Accept-Encoding': 'identity',
                       'Accept': 'text/html, application/xhtml+xml, text/plain', 'User-Agent': DEFAULT_USER_AGENT}
            if cookie_header:
                headers['Cookie'] = cookie_header
            async with client.stream('GET', target.copy_with(host=current_pin), headers=headers) as reply:
                code = reply.status_code
                reply_headers = dict(reply.headers)
                if robots_gate is not None:
                    robots_gate.observe(current_url, code, reply_headers)
                if code in sources.SOURCE_REDIRECT_STATUSES:
                    location = reply.headers.get('location')
                    if not location:
                        return dict(reason='redirect', status=code, headers=reply_headers, html='',
                                    path=target.path, url=current_url, redirect_loop=False)
                    try:
                        next_url = pages.address(urljoin(current_url, location))
                        if target.scheme == 'https' and urlsplit(next_url).scheme != 'https':
                            raise ValueError
                    except ValueError:
                        return dict(reason='redirect', status=code, headers=reply_headers, html='',
                                    path=target.path, url=current_url, redirect_loop=False)
                    if next_url in seen_urls:
                        redirect_loop = True
                        return dict(reason='captcha', status=code, headers=reply_headers, html='',
                                    path=target.path, url=next_url, redirect_loop=True)
                    if hop == 3:
                        return dict(reason='redirect', status=code, headers=reply_headers, html='',
                                    path=target.path, url=current_url, redirect_loop=False)
                    seen_urls.add(next_url)
                    try:
                        current_pin = await pages._pin(next_url)
                    except ValueError:
                        return dict(reason='redirect', status=code, headers=reply_headers, html='',
                                    path=target.path, url=current_url, redirect_loop=False)
                    current_url = next_url
                    continue
                media = reply.headers.get('content-type', '').split(';')[0].strip().lower()
                if code == 401:
                    return dict(reason='login', status=code, headers=reply_headers, html='',
                                path=target.path, url=current_url, redirect_loop=False)
                if code == 407 or 'x-squid-error' in reply.headers or 'proxy-authenticate' in reply.headers:
                    return dict(reason='proxy', status=code, headers=reply_headers, html='',
                                path=target.path, url=current_url, redirect_loop=False)
                if media not in ('', 'text/html', 'application/xhtml+xml', 'text/plain'):
                    return dict(reason='http' if code >= 400 else 'empty', status=code, headers=reply_headers,
                                html='', path=target.path, url=current_url, redirect_loop=False)
                raw = await sources._read_bounded_body(reply, {'used': 0}, pages.MAX_BYTES)
                return dict(reason=None, status=code, headers=reply_headers,
                            html=raw.decode(page_views._read_encoding(reply), 'replace'),
                            path=target.path, url=current_url, redirect_loop=redirect_loop)


def _classify_response(fetched):
    if fetched['reason'] is not None:
        reason = fetched['reason']
        status = fetched['status']
        if reason in ('robots', 'robots_unavailable'):
            return dict(verdict='robots' if reason == 'robots' else 'unreachable', reason=reason,
                        status=status, title='', challenge_vendor='',
                        loop_detected=bool(fetched.get('redirect_loop')), opened=False)
        if reason == 'rate_limited' or status == 429:
            return dict(verdict='rate_limited', reason='rate_limited', status=status, title='',
                        challenge_vendor='', loop_detected=False, opened=False)
        if reason == 'login':
            return dict(verdict='login', reason='login', status=status, title='',
                        challenge_vendor='', loop_detected=False, opened=False)
        if reason == 'captcha':
            vendor = page_views._vendor_from_signals(fetched.get('headers'), '', '')
            return dict(verdict='challenge', reason='captcha', status=status, title='',
                        challenge_vendor=vendor, loop_detected=bool(fetched.get('redirect_loop')), opened=False)
        return dict(verdict='unreachable', reason=reason, status=status, title='',
                    challenge_vendor='', loop_detected=False, opened=False)

    info = page_views.extract_ads_and_snippet(
        fetched['html'], status=fetched['status'], headers=fetched['headers'], path=fetched['path'],
    )
    status = fetched['status']
    if status == 429:
        return dict(verdict='rate_limited', reason='rate_limited', status=status, title='',
                    challenge_vendor=info.get('challenge_vendor', ''), loop_detected=False, opened=False)
    if info['reason'] == 'open':
        if detect_vpn_block(status, fetched['headers'], info.get('snippet', ''), info.get('title', '')):
            return dict(verdict='blocked', reason='blocked', status=status, title='',
                        challenge_vendor=info.get('challenge_vendor', ''), loop_detected=False, opened=False)
        return dict(verdict='open', reason='open', status=status, title=info.get('title', ''),
                    challenge_vendor='', loop_detected=False, opened=True)
    if info['reason'] == 'login':
        return dict(verdict='login', reason='login', status=status, title='',
                    challenge_vendor='', loop_detected=False, opened=False)
    if info['reason'] == 'proxy':
        return dict(verdict='unreachable', reason='proxy', status=status, title='',
                    challenge_vendor='', loop_detected=False, opened=False)
    if info['human_check'] or info['reason'] == 'captcha':
        return dict(verdict='challenge', reason='captcha', status=status, title='',
                    challenge_vendor=info.get('challenge_vendor', ''), loop_detected=False, opened=False)
    if detect_vpn_block(status, fetched['headers'], fetched['html'][:2000], info.get('title', '')):
        return dict(verdict='blocked', reason='blocked', status=status, title='',
                    challenge_vendor=info.get('challenge_vendor', ''), loop_detected=False, opened=False)
    if status == 403:
        return dict(verdict='blocked', reason='blocked', status=status, title='',
                    challenge_vendor=info.get('challenge_vendor', ''), loop_detected=False, opened=False)
    return dict(verdict='unreachable', reason=info['reason'], status=status, title='',
                challenge_vendor='', loop_detected=False, opened=False)


async def _probe_with_followup(proxy, url, pin, *, direct=False, robots_gate=None):
    """Run probe 1, and if challenged without a hard redirect loop, run at most 1 follow-up probe."""
    first = await _single_probe(proxy, url, pin, direct=direct, robots_gate=robots_gate)
    probes = 1
    result = _classify_response(first)
    if result['verdict'] != 'challenge':
        return dict(result, probes=probes)
    if result['loop_detected']:
        return dict(result, verdict='challenge_loop', loop_detected=True, probes=probes)
    meta_target = extract_meta_refresh(first.get('html', ''), first.get('url', url))
    if meta_target == first.get('url', url):
        return dict(result, verdict='challenge_loop', loop_detected=True, probes=probes)
    next_url = meta_target or url
    next_pin = pin
    if next_url != url:
        try:
            next_pin = await pages._pin(next_url)
        except ValueError:
            return dict(result, verdict='challenge_loop', loop_detected=True, probes=probes)
    cookies = _collect_cookies(first.get('headers'))
    second = await _single_probe(proxy, next_url, next_pin, cookie_header=cookies,
                                 direct=direct, robots_gate=robots_gate)
    probes = 2
    after = _classify_response(second)
    if after['verdict'] == 'open':
        return dict(after, verdict='challenge_once', reason='captcha', opened=True,
                    challenge_vendor=result['challenge_vendor'], loop_detected=False, probes=probes)
    if after['verdict'] == 'challenge':
        return dict(after, verdict='challenge_loop', reason='captcha', opened=False,
                    challenge_vendor=after['challenge_vendor'] or result['challenge_vendor'],
                    loop_detected=True, probes=probes)
    if after['verdict'] == 'blocked':
        return dict(after, probes=probes)
    return dict(result, verdict='challenge_loop', reason='captcha', opened=False,
                loop_detected=True, probes=probes)


async def _owner_country(country, proxies, url, pin, *, robots_gate=None):
    started = time.monotonic()
    best = dict(verdict='unreachable', reason='missing', status=None, opened=False,
                probes=0, challenge_vendor='', loop_detected=False, title='')
    attempts = 0
    for proxy in proxies[:3]:
        attempts += 1
        try:
            async with asyncio.timeout(pages.TIMEOUT * 2):
                witness = await probe_transport.check_cert_forgery_status(proxy, {'timeout': 2})
                if witness == 'forged':
                    result = dict(verdict='unreachable', reason='certificate', status=None, opened=False,
                                  probes=0, challenge_vendor='', loop_detected=False, title='')
                elif witness != 'checked':
                    result = dict(verdict='unreachable', reason='failed', status=None, opened=False,
                                  probes=0, challenge_vendor='', loop_detected=False, title='')
                else:
                    result = await _probe_with_followup(proxy, url, pin, robots_gate=robots_gate)
        except (TimeoutError, httpx.TimeoutException):
            result = dict(verdict='unreachable', reason='timeout', status=None, opened=False,
                          probes=0, challenge_vendor='', loop_detected=False, title='')
        except sources.SourceFetchError as exc:
            result = dict(verdict='unreachable', reason='large' if exc.code == 'SOURCE_TOO_LARGE' else 'failed',
                          status=None, opened=False, probes=0, challenge_vendor='', loop_detected=False, title='')
        except httpx.ProxyError as exc:
            result = dict(verdict='unreachable', reason='proxy' if str(exc).startswith('407') else 'failed',
                          status=None, opened=False, probes=0, challenge_vendor='', loop_detected=False, title='')
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError, SOCKSError) as exc:
            result = dict(verdict='unreachable',
                          reason='certificate' if probe_transport._is_forged_cert_error(exc) else 'failed',
                          status=None, opened=False, probes=0, challenge_vendor='', loop_detected=False, title='')
        if best['verdict'] == 'unreachable' or result['verdict'] in ('open', 'challenge_once'):
            best = result
        if result['verdict'] in ('open', 'challenge_once', 'challenge_loop', 'blocked', 'rate_limited', 'login', 'robots'):
            best = result
            break
    return dict(best, country=country, ms=round((time.monotonic() - started) * 1000),
                attempts=attempts, checked_at=int(time.time()))


def _rollup(rows, direct):
    counts = {key: 0 for key in ROW_VERDICTS}
    for row in rows:
        key = row.get('verdict', 'unreachable')
        counts[key] = counts.get(key, 0) + 1
    if counts['challenge_loop'] > 0:
        verdict = 'loop'
    elif counts['blocked'] > 0:
        verdict = 'blocked'
    elif counts['robots'] > 0 and counts['open'] == 0 and counts['challenge_once'] == 0:
        verdict = 'robots'
    elif counts['challenge_once'] > 0 or counts['rate_limited'] > 0:
        verdict = 'partial'
    elif counts['open'] > 0:
        verdict = 'ok'
    else:
        verdict = 'inconclusive'

    advice = []
    if verdict == 'ok':
        advice.append('all_good')
    if counts['challenge_loop'] > 0:
        advice.append('loop_js_cookie')
    if counts['blocked'] > 0:
        advice.append('check_waf_vpn_rule')
    if counts['rate_limited'] > 0:
        advice.append('rate_limit_shared_ip')
    if counts['robots'] > 0:
        advice.append('robots_disallowed')
    if direct and direct.get('opened') and (counts['blocked'] > 0 or counts['challenge_loop'] > 0):
        advice.append('geo_diff')
    elif direct is None and (counts['blocked'] > 0 or counts['challenge_loop'] > 0):
        advice.append('compare_direct_hint')
    return verdict, counts, advice


async def check_owner_vpn(url, countries, pool, *, compare_direct=False, respect_robots=True):
    """Test how a site treats VPN/proxy visitors across countries. Direct request is opt-in only."""
    if type(compare_direct) is not bool:
        raise ValueError('compare_direct')
    url = pages.address(url)
    gate = page_views.RobotsGate() if respect_robots else None
    direct = None
    pin = None
    if any(pool.get(c) for c in countries) or compare_direct:
        async with asyncio.timeout(10):
            pin = await pages._pin(url)
    if pin and ':' in pin:
        pool = {c: [p for p in ways if not p.startswith('socks4://')] for c, ways in pool.items()}

    if compare_direct and pin is not None:
        started = time.monotonic()
        try:
            async with asyncio.timeout(pages.TIMEOUT * 2):
                d_res = await _probe_with_followup(None, url, pin, direct=True, robots_gate=gate)
        except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError):
            d_res = dict(verdict='unreachable', reason='failed', status=None, opened=False,
                         probes=0, challenge_vendor='', loop_detected=False, title='')
        direct = dict(d_res, ms=round((time.monotonic() - started) * 1000))

    if pin is None:
        rows = [dict(country=c, verdict='unreachable', reason='missing', status=None, opened=False,
                     probes=0, challenge_vendor='', loop_detected=False, title='',
                     ms=0, attempts=0, checked_at=int(time.time())) for c in countries]
    else:
        rows = list(await asyncio.gather(*(
            _owner_country(c, pool.get(c, []), url, pin, robots_gate=gate) for c in countries
        )))
    verdict, counts, advice = _rollup(rows, direct)
    return dict(
        url=url,
        verdict=verdict,
        counts=counts,
        advice=advice,
        direct=direct,
        rows=rows,
        csv=owner_csv(rows),
    )


def owner_csv(rows):
    stream = StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(OWNER_FIELDS)
    for row in rows:
        writer.writerow([_csv_safe(row.get(key, '')) for key in OWNER_FIELDS])
    return stream.getvalue()
