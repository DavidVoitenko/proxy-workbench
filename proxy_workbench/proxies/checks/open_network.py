"""Detect networks that accept TCP connections even to unreachable addresses."""

import asyncio
import ipaddress

from proxy_workbench.base.i18n import tr
from .geography.geoip import proxy_host


# One address in each RFC 5737 documentation network, on the discard port.
CANARY_PROXIES = ('http://192.0.2.1:9', 'http://198.51.100.1:9', 'http://203.0.113.1:9')
CANARY_MIN_CANDIDATES = 20
CANARY_OPEN_THRESHOLD = 2
CANARY_TIMEOUT_S = 1.5


def has_public_candidates(proxies) -> bool:
    """Skip loopback-only scans without doing DNS lookups."""
    for proxy in proxies:
        host = proxy_host(proxy).lower().rstrip('.')
        if not host or host == 'localhost' or host.endswith('.localhost'):
            continue
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return True  # A hostname can point outside this machine.
        if isinstance(address, ipaddress.IPv6Address):
            address = address.ipv4_mapped or address
        if not address.is_loopback and not address.is_unspecified:
            return True
    return False


async def check_open_network(reach_fn, *, canaries=CANARY_PROXIES, timeout=CANARY_TIMEOUT_S,
                             threshold=CANARY_OPEN_THRESHOLD) -> dict:
    answers = await asyncio.gather(*(reach_fn(proxy, timeout) for proxy in canaries),
                                   return_exceptions=True)
    opened = sum(answer is True for answer in answers)
    detected = opened >= threshold
    return {
        'detected': detected,
        'opened': opened,
        'tested': len(answers),
        'prefilter_disabled': detected,
        'advice_codes': ('portal', 'interception', 'prefilter_off', 'another_network') if detected else (),
    }


def warning_text(info) -> str:
    opened, tested = info['opened'], info['tested']
    return tr(
        f'На заведомо недоступных адресах установлено {opened} из {tested} TCP-соединений. '
        'Быстрый TCP-фильтр отключён на этот запуск. Проверьте страницу входа в Wi-Fi, '
        'отключите перехват TCP в антивирусе или прокси, повторите запуск с --prefilter 0 '
        'или меньшим числом потоков (--workers) либо смените сеть.',
        f'{opened} of {tested} unreachable addresses accepted TCP connections. '
        'The quick TCP filter was turned off for this run. Check the Wi-Fi sign-in page, '
        'disable TCP interception by your antivirus or proxy, retry with --prefilter 0 '
        'or fewer workers (--workers), or switch networks.')
