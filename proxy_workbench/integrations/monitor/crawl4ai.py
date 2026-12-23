"""Sequential HTTPS checks with network-isolated Markdown conversion."""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
import hmac
from html.parser import HTMLParser
import os
import re
import subprocess
import sys
import time

import httpx

from proxy_workbench.sites import browser_check
from proxy_workbench.base import http_outcomes
from proxy_workbench.proxies.own import owned_chain, reference as personal_reference
from .pages import MonitorError, _Route, watch


_IMAGES = {
    'crawl4ai': 'localhost/workbench-crawl4ai:0.9.0',
    'firecrawl': 'localhost/workbench-firecrawl:1af9901a5d61',
}
_LIMIT = 262144


class _Owner(HTMLParser):
    """Require a single static owner tag directly inside an explicit head."""

    def __init__(self):
        super().__init__()
        self.state = 'start'
        self.marker = None

    def handle_starttag(self, tag, attrs):
        if tag == 'html' and self.state == 'start':
            self.state = 'html'
        elif tag == 'head' and self.state in ('start', 'html'):
            self.state = 'head'
        elif tag == 'meta':
            if self.state not in ('head', 'done'):
                raise ValueError
            if ('name', 'proxy-workbench-owner') in attrs:
                fields = dict(attrs)
                if self.state != 'head' or self.marker is not None or len(fields) != len(attrs):
                    raise ValueError
                self.marker = fields.get('content') or ''
        elif self.state == 'head' and tag in ('title', 'script', 'style'):
            self.state = tag
        elif self.state != 'done' and tag not in ('base', 'link'):
            raise ValueError

    def handle_data(self, data):
        if self.state in ('start', 'html', 'head') and data.strip():
            raise ValueError

    def handle_endtag(self, tag):
        if tag == self.state and tag in ('title', 'script', 'style'):
            self.state = 'head'
        elif tag == 'head' and self.state == 'head':
            self.state = 'done'


def _verify(body, marker):
    try:
        parser = _Owner()
        parser.feed(body.decode('utf-8-sig'))
        parser.close()
        if parser.state != 'done' or not hmac.compare_digest((parser.marker or '').encode(), marker.encode()):
            raise ValueError
    except (ValueError, AssertionError, RecursionError):
        raise MonitorError('ownership_unverified') from None
    if http_outcomes.verification_form(body, 'text/html'):
        raise MonitorError('service_refused')


async def _page(url, proxy):
    async with asyncio.timeout(10), httpx.AsyncClient(
            proxy=proxy, trust_env=False, follow_redirects=False, timeout=8) as client:
        async with client.stream('GET', url, headers={'Accept-Encoding': 'identity'}) as response:
            if response.status_code != 200:
                raise MonitorError('rate_limited' if response.status_code == 429 else 'service_refused')
            headers = response.headers
            if (not re.fullmatch(r'text/html(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?',
                                 headers.get('content-type', '').lower())
                    or headers.get('content-encoding', 'identity').lower() != 'identity'
                    or 'content-range' in headers):
                raise MonitorError('invalid_page')
            body = bytearray()
            async for chunk in response.aiter_raw():
                if len(body) + len(chunk) > _LIMIT:
                    raise MonitorError('page_too_large')
                body.extend(chunk)
            if not personal_reference._complete(response, len(body)):
                raise MonitorError('invalid_page')
            return bytes(body)


def _fingerprint(body, engine):
    # No remote engine, host mounts, network, proxy credentials or retained logs.
    command = ['/usr/bin/podman', '--remote=false', 'run', '--rm', '-i', '--pull=never',
               '--network=none', '--http-proxy=false', '--log-driver=none', '--read-only',
               '--cap-drop=all', '--security-opt=no-new-privileges', '--timeout=45', _IMAGES[engine]]
    env = {k: os.environ[k] for k in ('HOME', 'USER', 'XDG_RUNTIME_DIR')
           if k in os.environ}
    env['PATH'] = '/usr/bin:/bin'
    try:
        run = subprocess.run(command, input=body, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env=env, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError):
        raise MonitorError(f'{engine}_unavailable') from None
    if not re.fullmatch(rb'[a-f0-9]{64}\n', run.stdout):
        raise MonitorError('invalid_worker_result')
    return run.stdout[:-1].decode('ascii')


def validate_pages(urls, owner, marker):
    try:
        hosts = {owned_chain._host(page) for page in urls}
        if len(hosts) != 1 or len(set(urls)) != len(urls) or any('?' in page for page in urls) or marker is None:
            raise ValueError
        host = hosts.pop()
        browser_check.validate_ownership(host, owner, marker)
    except (ValueError, TypeError):
        raise MonitorError('owned_page_required') from None
    return host


def checked_html(route, page, marker, *, delay):
    if delay:
        time.sleep(1)
    route.ready()
    if route.meter:
        route.meter.begin()
    try:
        body = asyncio.run(_page(page, route.url))
    except MonitorError:
        raise
    except (OSError, httpx.HTTPError, httpx.InvalidURL, ValueError):
        raise MonitorError('fetch_failed') from None
    _verify(body, marker)
    if route.meter:
        route.meter.finish()
    route.verify()
    return body


def monitor(url, *, port=None, confirmed, owner, marker, baseline=None, engine='crawl4ai', state_dir=None,
            desktop=None, also_pages=(), compose_worker=None, compose_server=False):
    if (engine not in _IMAGES or (state_dir is not None and baseline is not None)
            or not isinstance(also_pages, (tuple, list)) or len(also_pages) > 4
            or (also_pages and state_dir is None)):
        raise MonitorError('invalid_arguments')
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise MonitorError('linux_non_root_required')
    if baseline is not None and (not isinstance(baseline, str) or not re.fullmatch('[a-f0-9]{64}', baseline)):
        raise MonitorError('invalid_baseline')
    urls = (url, *also_pages)
    host = validate_pages(urls, owner, marker)
    route = _Route(port, confirmed, desktop, owner)

    converter = nullcontext()
    if compose_server:
        if desktop is None or compose_worker is not None:
            raise MonitorError('invalid_arguments')
        from . import servers as change_monitor_servers
        converter = change_monitor_servers.worker(engine)
    elif compose_worker is not None:
        from . import compose as change_monitor_compose
        converter = change_monitor_compose.worker(engine, _IMAGES[engine], compose_worker)
    def measure():
        # Keep one stack across all approved pages. Do not advance the
        # baseline if shutting it down failed or the grant changed meanwhile.
        measured = {}
        with converter as convert:
            for page in urls:
                body = checked_html(route, page, marker, delay=page != url)
                measured[page] = convert(body) if convert else _fingerprint(body, engine)
                route.verify()
        if compose_server:
            route.verify()
        return measured

    if state_dir is not None:
        # Bind every row to the full set so a truncated file cannot become a
        # smaller watch. Keep existing one-page records byte-compatible.
        runtime = change_monitor_servers.binding(engine) if compose_server else _IMAGES[engine]
        settings = [host, marker, engine, runtime, route.binding]
        if compose_worker is not None:
            settings.append(['compose', compose_worker])
        if also_pages:
            settings.append(sorted(urls))
        configs = {page: [page, *settings] for page in urls}
        digests, previous = watch(state_dir, configs, measure)
    else:
        digests = measure()
        previous = None if baseline is None else {url: baseline}

    results = [dict(markdown_sha256=digest,
                    changed=None if previous is None else not hmac.compare_digest(previous[page], digest))
               for page, digest in digests.items()]
    if not also_pages:
        return dict(ok=True, identity_verified=desktop is not None, **results[0], **route.report())
    changed = None if previous is None else any(item['changed'] for item in results)
    return dict(ok=True, identity_verified=desktop is not None, pages=results, changed=changed, **route.report())
