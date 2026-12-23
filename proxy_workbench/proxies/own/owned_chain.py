"""Finite HTTPS page set for opt-in regional checks of the operator's sites."""
from __future__ import annotations

import re
from typing import NamedTuple
from urllib.parse import urlsplit

from proxy_workbench.base.storage.backup_guard import contains_credential
from proxy_workbench.base.browser_origin import public_ipv4


START = 'h1.p1'
PAGE_ID = re.compile(r'h[1-6]\.p(?:[1-9]|1[0-9]|2[01])')


class OwnedChain(NamedTuple):
    pages: tuple[str, ...]
    pins: tuple[tuple[str, str], ...]
    echo: str

    def page_id(self, page):
        hosts = list(dict.fromkeys(urlsplit(url).hostname for url in self.pages))
        return f'h{hosts.index(urlsplit(page).hostname) + 1}.p{self.pages.index(page) + 1}'

    def confirmations(self):
        return tuple(f'{host}={ip}' for host, ip in self.pins)


def _host(url):
    from proxy_workbench.sites.browser_check import normalize_domain, parse_target_url

    if type(url) is not str or len(url) > 2048 or not url.isascii() or contains_credential(url):
        raise ValueError('invalid page')
    parts = urlsplit(url)
    host = normalize_domain(parts.hostname)
    normalized, origin = parse_target_url(url, host)
    # Avoid discrepancies between the URL parser, Chromium and the report.
    # Keep query strings only in the reviewed plan and exact match in memory.
    if (normalized != url or origin != ('https', host, 443) or parts.netloc != host
            or not re.fullmatch(r'/[A-Za-z0-9._~/-]*', parts.path)
            or '//' in parts.path or any(p in ('.', '..') for p in parts.path.split('/'))
            or not re.fullmatch(r'[A-Za-z0-9._~=&+-]*', parts.query)):
        raise ValueError('invalid page')
    return host


def parse_chain(value, start, echo):
    if type(value) is not dict or set(value) != {'targets', 'pins'}:
        raise ValueError('invalid chain')
    targets, pins = value['targets'], value['pins']
    if type(targets) is not list or not 1 <= len(targets) <= 20 or type(pins) is not dict:
        raise ValueError('invalid chain')
    pages = (start, *targets)
    hosts = {_host(url) for url in pages}
    if (len(set(pages)) != len(pages) or not 2 <= len(hosts) <= 6
            or set(pins) != hosts | {_host(echo)}):
        raise ValueError('invalid chain')
    return OwnedChain(pages, tuple(sorted((host, public_ipv4(ip)) for host, ip in pins.items())), echo)


def confirmed(chain, start, echo, confirmations):
    """Revalidate even a programmatically constructed plan before any traffic."""
    if (type(chain) is not OwnedChain or type(confirmations) not in (tuple, list)
            or any(type(c) is not str for c in confirmations)):
        return False
    try:
        parsed = parse_chain(dict(targets=list(chain.pages[1:]), pins=dict(chain.pins)), start, echo)
        return parsed == chain and tuple(sorted(confirmations)) == parsed.confirmations()
    except (ValueError, TypeError):
        return False
