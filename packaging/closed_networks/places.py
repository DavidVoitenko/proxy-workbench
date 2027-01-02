"""The names and addresses of the laboratory. The addresses are real ones where a rule of a filter depends on them.

Nothing here is ever asked: the network namespaces of the laboratory have no way out. Real addresses only make the
programs behave as they would: they refuse private ones, and the filters judge by the network an address is in.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[2]
UNBLOCK = ROOT / 'proxy_workbench/unblock'

PERSON, PERSON_ROUTER = '84.200.1.2', '84.200.1.1'
RESOLVER = '84.200.69.80'                   # The DNS server of the network itself.
EXIT, EXIT_ROUTER = '45.77.10.1', '45.77.10.2'      # The address that sites see behind a server of the laboratory.
SILENT, REFUSING = '193.233.250.', '193.233.251.'   # Dead servers: the first say nothing, the second refuse.

#: Networks of the servers. The classes are what a filter knows about an address.
CLASSES = {
    'hosting': '5.9.10.',       # Hetzner
    'cdn': '104.21.5.',         # Cloudflare
    'rare': '193.233.200.',     # A small network that is on no list
    'approved': '51.250.113.',  # A cloud inside the approved ranges (`dense` in whitelist_data.json)
}

#: Large hosting networks and CDN ranges. Which ones freeze: net4people/bbs #490.
HOSTING = ('5.9.0.0/16', '88.198.0.0/16', '159.69.0.0/16', '167.71.0.0/16', '164.90.0.0/16', '51.38.0.0/16', '104.16.0.0/12',
           '172.64.0.0/13', '188.114.96.0/20', '162.158.0.0/15')
CDN = ('104.16.0.0/12', '172.64.0.0/13', '188.114.96.0/20', '162.158.0.0/15')

SITES = {
    'www.wikipedia.org': '185.15.59.224', '*.wikipedia.org': '185.15.59.224', '*.wikimedia.org': '185.15.59.240',
    'youtube.com': '142.250.74.46', '*.youtube.com': '142.250.74.46', '*.googlevideo.com': '142.250.74.110',
    '*.ytimg.com': '142.250.74.54', 'telegram.org': '149.154.167.99', '*.telegram.org': '149.154.167.99',
    't.me': '149.154.167.99', 'www.bbc.com': '151.101.0.81', 'bbc.com': '151.101.0.81', '*.bbci.co.uk': '151.101.0.81',
    'www.gstatic.com': '142.250.74.35', 'gstatic.com': '142.250.74.35', 'www.google.com': '142.250.74.36',
    'google.com': '142.250.74.36', '*.googleapis.com': '142.250.74.42', 'www.cloudflare.com': '104.16.124.96',
    'cloudflare.com': '104.16.132.229', 'example.com': '104.20.23.154', 'www.iana.org': '104.18.24.232',
    'www.debian.org': '130.89.148.77', 'sourceforge.net': '104.18.12.149', 'www.microsoft.com': '23.192.228.84',
    'www.apple.com': '23.220.206.78', 'www.lovelive-anime.jp': '54.192.150.20', 'addons.mozilla.org': '151.101.1.91',
    'chatgpt.com': '104.18.32.47', 'claude.ai': '160.79.104.10', 'gemini.google.com': '142.250.74.78',
    'discord.com': '162.159.128.233', 'www.instagram.com': '157.240.205.174', 'www.facebook.com': '157.240.205.35',
    'x.com': '104.244.42.1', 'api64.ipify.org': '104.26.12.205', 'api.ipify.org': '104.26.12.206',
    'cp.cloudflare.com': '104.16.132.230', 'connectivitycheck.gstatic.com': '142.250.74.67',
    # Sites that networks with an approved list let through.
    'ya.ru': '5.255.255.242', 'yandex.ru': '5.255.255.77', 'vk.com': '87.240.132.72', 'max.ru': '155.212.204.12',
    'aparat.com': '185.147.178.13', 'bale.ai': '2.189.68.80', 'digikala.com': '185.188.104.10',
    'hcaptcha.com': '104.19.229.21',
}
DNS = {'one.one.one.one': ('1.1.1.1', '1.0.0.1'), 'cloudflare-dns.com': ('104.16.248.249', '104.16.249.249'),
       'dns.google': ('8.8.8.8', '8.8.4.4'), 'dns.quad9.net': ('9.9.9.9', '149.112.112.112'),
       'dns.adguard-dns.com': ('94.140.14.14', '94.140.15.15')}
DNS_NETS = ('1.1.1.1/32', '1.0.0.1/32', '8.8.8.8/32', '8.8.4.4/32', '9.9.9.9/32', '149.112.112.112/32', '104.16.248.0/23',
            '94.140.14.0/23')

#: The hosts that hold the lists of servers, the lists of proxies and the component.
LIST_HOSTS = {
    'raw.githubusercontent.com': ('185.199.108.133', '185.199.109.133', '185.199.110.133', '185.199.111.133'),
    'github.com': ('140.82.121.4',), 'api.github.com': ('140.82.121.6',), 'codeload.github.com': ('140.82.121.9',),
    'release-assets.githubusercontent.com': ('185.199.108.133', '185.199.110.133'),
    'objects.githubusercontent.com': ('185.199.109.133', '185.199.111.133'), '*.github.io': ('185.199.108.153',),
    'raw.githack.com': ('172.67.75.10',), 'cdn.jsdelivr.net': ('104.16.175.226', '104.16.174.226'),
    'fastly.jsdelivr.net': ('151.101.1.229',), 'gcore.jsdelivr.net': ('92.223.84.84',),
    'testingcf.jsdelivr.net': ('104.16.176.10',), 'cdn.statically.io': ('104.18.40.20',),
    'proxyworkbench.com': ('172.67.75.20',), 'gitlab.com': ('172.65.251.78',),
    'codeberg.org': ('217.197.84.140',), 'downloads.sourceforge.net': ('104.18.12.149',),
    'lab.dl.sourceforge.net': ('192.42.116.50',),
}


#: The number of the network an address of the laboratory belongs to, as our own list says it in the title of a server.
NUMBERS = {CLASSES['hosting']: 24940, CLASSES['cdn']: 13335, CLASSES['rare']: 199524, CLASSES['approved']: 200350,
           SILENT: 212815, REFUSING: 212816, '88.198.10.': 24941, '159.69.10.': 24942}


def catalog():
    return json.loads((UNBLOCK / 'public_sources.json').read_text('utf-8'))['sources']


def copies(url):
    """The addresses under which the applications also ask for a file of GitHub or of a delivery network."""
    common, raw = 'https://cdn.jsdelivr.net/', 'https://raw.githubusercontent.com/'
    if url.startswith(common):
        return [f'https://{host}.jsdelivr.net/{url.removeprefix(common)}' for host in ('fastly', 'gcore', 'testingcf')]
    return [f'https://cdn.statically.io/gh/{url.removeprefix(raw)}'] if url.startswith(raw) else []


def titled(options):
    """The title that our own list would give this server."""
    number = NUMBERS.get(options['server'].rpartition('.')[0] + '.')
    return '\U0001F1E9\U0001F1EA Germany 90 ms \u00b7 24 h \u00b7 12 Mbps' + (f' \u00b7 AS{number}' if number else '')


def proxy_feeds():
    """url -> 'http' or 'socks5' for the lists of free proxies."""
    rows = json.loads((ROOT / 'proxy_workbench/source-catalog.json').read_text('utf-8'))['sources']
    return {url: 'socks5' if 'socks5' in (row.get('protocols') or ()) else 'http'
            for row in rows for url in (*row.get('data_urls', ()), *row.get('fallback_urls', ()))}


def names(extra=()):
    """name or *.name -> addresses, for the DNS of the open side."""
    found = {name: [address] for name, address in SITES.items()}
    found.update({name: list(addresses) for name, addresses in (*DNS.items(), *LIST_HOSTS.items())})
    for number, url in enumerate(proxy_feeds()):
        found.setdefault(urlsplit(url).hostname, [f'23.32.{number // 250}.{number % 250 + 1}'])
    found.update(dict(extra))
    return found
