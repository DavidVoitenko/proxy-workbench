"""Detect networks that accept TCP connections even to unreachable addresses."""

import asyncio
import ipaddress

from proxy_workbench.base.i18n import tr
from .geography.geoip import proxy_host


# One address in each documentation network of RFC 5737, where nobody can answer. The ports are those of ordinary
# proxies: a VPN program that takes the whole computer answers on every port, a Wi-Fi page or an antivirus on these.
CANARY_PROXIES = ('http://192.0.2.1:80', 'http://198.51.100.1:8080', 'http://203.0.113.1:3128')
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
        f'Эта сеть отвечает даже за несуществующие адреса: открылось {opened} из {tested} пробных TCP-подключений. '
        'Быстрая предпроверка выключена на этот запуск, каждый адрес проверяется полностью, это дольше. '
        'Что может помочь: войти на странице этой сети Wi-Fi, выключить VPN или антивирус, который встаёт между '
        'программой и сетью, или сменить сеть. С --prefilter 0 предпроверки и этой пробы нет.',
        f'This network answers even for addresses that do not exist: {opened} of {tested} test TCP connections opened. '
        'The quick check beforehand is off for this run, every address is checked in full, and that takes longer. '
        'What may help: sign in on the page of the Wi-Fi network, switch off a VPN or an antivirus that stands between '
        'the program and the network, or use another network. With --prefilter 0 there is no quick check and no such test.')
