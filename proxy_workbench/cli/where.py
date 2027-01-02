"""Offline inventory of every permanent address built into Proxy Workbench code and data."""
from __future__ import annotations

import ast
import ipaddress
import json
from pathlib import Path
import re
import sys

from proxy_workbench.base.i18n import tr
from proxy_workbench.network.corporate.pac import _read_local_bytes

PACKAGE = Path(__file__).resolve().parents[1]

_URL_NAME = re.compile(r'(?:https?|wss?|socks[45][ah]?|tcp|udp)://(?:[^/\s@\x22\x27]+@)?'
                       r'(\[[0-9a-f:]+\]|(?:[a-z0-9-]+\.)+[a-z0-9-]+)', re.I)
_SETTING = re.compile(r'(?:^|_)(?:hosts?|address|domains?|zones?|servers?)$', re.I)
_BARE = re.compile(r'(?:[a-zA-Z0-9-]+\.)+[a-zA-Z0-9-]+(?::[0-9]+)?')
_TLDS = frozenset('ae by com de eu id io ir me mk net org ru su tv uk us uz ws'.split())
_CALLS = frozenset({'HTTPSConnection', 'HTTPConnection', 'getaddrinfo', 'gethostbyname',
                    'open_connection', 'create_connection', 'connect', 'connect_ex'})
_SKIP_FILES = frozenset({'sources.json', 'source-catalog.json', 'service_sets.json',
                         'dns-regions.json', 'public_sources.json', 'whitelist_data.json'})
_FILE_SUFFIXES = ('.json', '.sqlite3')

_GROUPS = {
    'updates': ('Обновления и загрузки программы', 'App updates and downloads'),
    'open_internet': ('Открытый интернет и обход блокировок', 'Open internet and circumvention'),
    'line_check': ('Проверка скорости, адреса и утечек', 'Speed, address and leak checks'),
    'encrypted_dns': ('Зашифрованный DNS', 'Encrypted DNS'),
    'public_servers': ('Публичные списки серверов', 'Public server lists'),
    'proxy_lists': ('Списки бесплатных прокси', 'Free proxy lists'),
    'service_checks': ('Проверка сайтов и сервисов', 'Site and service checks'),
    'tor_warp': ('Tor и Cloudflare WARP', 'Tor and Cloudflare WARP'),
    'geoip': ('Базы стран и сетей', 'Country and network databases'),
    'blocklists': ('Списки рекламы и фильтры', 'Ad and filter lists'),
    'providers': ('Платные провайдеры прокси (только по настройке)', 'Paid proxy providers (opt-in)'),
    'integrations': ('Необязательные интеграции и облака', 'Optional integrations and clouds'),
    'diagnostics': ('Диагностика и проверка прокси', 'Diagnostics and proxy checks'),
}

_WHEN = {
    'background': ('автоматически (можно выключить)', 'automatic (can be turned off)'),
    'on_demand': ('только по кнопке, команде или настройке', 'only by button, command or setting'),
}

_REASONS = {
    'block_page': ('признак страницы блокировки (не открывается)', 'block-page fingerprint (not contacted)'),
    'blocked_internal': ('запрещённый служебный адрес (не открывается)', 'blocked internal address (not contacted)'),
    'link_only': ('ссылка для открытия человеком в браузере', 'browser link opened only by click'),
    'reference': ('справка или ссылка на условия (не открывается)', 'documentation or terms reference (not contacted)'),
    'placeholder': ('пример или вымышленный адрес (не открывается)', 'example or placeholder (not contacted)'),
    'identifier': ('служебный идентификатор формата (не открывается)', 'format identifier (not contacted)'),
    'client_metadata': ('адрес из настроек внешнего клиента или примера', 'external client or example reference'),
}

# Exact permanent contacted hosts found in Python code (outside the six dynamic JSON loaders).
# Format: name -> (group, when, ru, en)
_EXPLAIN = {
    # Updates and downloads
    'api.github.com': ('updates', 'background',
                       'проверка новых версий на GitHub; выключается в настройках или PROXY_WORKBENCH_UPDATES=off',
                       'checks for new releases on GitHub; disable in settings or PROXY_WORKBENCH_UPDATES=off'),
    'github.com': ('updates', 'background',
                   'резервная проверка версий, скачивание выпусков и ядра VPN',
                   'fallback release check, installer downloads and VPN core'),
    'release-assets.githubusercontent.com': ('updates', 'background',
                                             'файлы выпусков GitHub при обновлении или скачивании ядра',
                                             'GitHub release asset downloads during update or core install'),
    'objects.githubusercontent.com': ('updates', 'background',
                                      'файлы выпусков GitHub при обновлении или скачивании ядра',
                                      'GitHub release object downloads during update or core install'),
    'downloads.sourceforge.net': ('updates', 'on_demand',
                                  'резервная копия компонента ядра, если GitHub недоступен',
                                  'fallback mirror for the VPN core when GitHub is unreachable'),
    'storage.googleapis.com': ('updates', 'on_demand',
                               'зеркало архива ядра, если вы явно задали --mirror',
                               'core archive mirror only when explicitly passed via --mirror'),
    's3.amazonaws.com': ('updates', 'on_demand',
                         'зеркало архива ядра, если вы явно задали --mirror',
                         'core archive mirror only when explicitly passed via --mirror'),
    'cdn.jsdelivr.net': ('public_servers', 'on_demand',
                         'зеркало списков серверов, прокси и утверждённых файлов',
                         'mirror for server lists, proxy lists and approved assets'),
    'raw.githubusercontent.com': ('public_servers', 'on_demand',
                                'списки серверов, прокси и фильтров с GitHub',
                                'server, proxy and filter lists from GitHub'),
    'raw.githack.com': ('public_servers', 'on_demand',
                        'зеркало списков серверов с GitHub',
                        'mirror of GitHub server lists'),
    'cdn.statically.io': ('public_servers', 'on_demand',
                          'резервное зеркало публичных списков серверов',
                          'fallback mirror of public server lists'),
    'fastly.jsdelivr.net': ('public_servers', 'on_demand',
                            'резервное зеркало публичных списков серверов',
                            'fallback mirror of public server lists'),
    'gcore.jsdelivr.net': ('public_servers', 'on_demand',
                           'резервное зеркало публичных списков серверов',
                           'fallback mirror of public server lists'),
    'testingcf.jsdelivr.net': ('public_servers', 'on_demand',
                               'резервное зеркало публичных списков серверов',
                               'fallback mirror of public server lists'),
    'gitlab.com': ('public_servers', 'on_demand',
                   'публичные списки серверов и прокси на GitLab',
                   'public server and proxy lists on GitLab'),
    'codeberg.org': ('public_servers', 'on_demand',
                     'публичные списки серверов и прокси на Codeberg',
                     'public server and proxy lists on Codeberg'),
    # GeoIP
    'download.db-ip.com': ('geoip', 'on_demand',
                           'скачивание локальных баз стран и сетей DB-IP',
                           'downloads local DB-IP country and ASN databases'),
    # Blocklists
    'adguardteam.github.io': ('blocklists', 'on_demand',
                              'список рекламы и трекеров AdGuard после включения защиты',
                              'AdGuard ad and tracker list after enabling blocking'),
    # Line check and exit IP
    'cachefly.cachefly.net': ('line_check', 'on_demand',
                              'резервный источник данных для проверки воспроизведения видео',
                              'fallback download for the video playback check'),
    'speed.cloudflare.com': ('line_check', 'on_demand',
                             'замер скорости, резервный запрос адреса выхода',
                             'speed test and fallback exit address check'),
    '1.1.1.1': ('line_check', 'on_demand',
                'адрес выхода, страна, проверка связи и зашифрованный DNS Cloudflare',
                'exit IP, country, reachability check and Cloudflare encrypted DNS'),
    '1.0.0.1': ('encrypted_dns', 'on_demand',
                'резервный адрес зашифрованного DNS Cloudflare и проверка связи',
                'Cloudflare backup encrypted DNS and reachability check'),
    '2606:4700:4700::1111': ('line_check', 'on_demand',
                             'IPv6-проверка адреса выхода и зашифрованный DNS Cloudflare',
                             'IPv6 exit address check and Cloudflare encrypted DNS'),
    '2606:4700:4700::1001': ('encrypted_dns', 'on_demand',
                             'резервный IPv6-адрес зашифрованного DNS Cloudflare',
                             'Cloudflare backup IPv6 encrypted DNS'),
    '8.8.8.8': ('encrypted_dns', 'on_demand',
                'зашифрованный DNS Google и проверка связи',
                'Google encrypted DNS and reachability check'),
    '8.8.4.4': ('encrypted_dns', 'on_demand',
                'резервный адрес зашифрованного DNS Google и проверка связи',
                'Google backup encrypted DNS and reachability check'),
    '2001:4860:4860::8888': ('encrypted_dns', 'on_demand',
                             'IPv6 зашифрованный DNS Google и проверка связи',
                             'Google IPv6 encrypted DNS and reachability check'),
    '2001:4860:4860::8844': ('encrypted_dns', 'on_demand',
                             'резервный IPv6 зашифрованный DNS Google',
                             'Google backup IPv6 encrypted DNS'),
    '9.9.9.9': ('encrypted_dns', 'on_demand',
                'зашифрованный DNS Quad9 и проверка сети',
                'Quad9 encrypted DNS and network probe'),
    '149.112.112.112': ('encrypted_dns', 'on_demand',
                        'резервный адрес зашифрованного DNS Quad9',
                        'Quad9 backup encrypted DNS'),
    '2620:fe::fe': ('encrypted_dns', 'on_demand',
                    'IPv6 зашифрованный DNS Quad9 для профиля iPhone',
                    'Quad9 IPv6 encrypted DNS for iPhone profile'),
    '2620:fe::9': ('encrypted_dns', 'on_demand',
                   'резервный IPv6 зашифрованный DNS Quad9 для профиля iPhone',
                   'Quad9 backup IPv6 encrypted DNS for iPhone profile'),
    '94.140.14.14': ('encrypted_dns', 'on_demand',
                     'зашифрованный DNS AdGuard для профиля iPhone',
                     'AdGuard encrypted DNS for iPhone profile'),
    '94.140.15.15': ('encrypted_dns', 'on_demand',
                     'резервный зашифрованный DNS AdGuard для профиля iPhone',
                     'AdGuard backup encrypted DNS for iPhone profile'),
    '94.140.14.140': ('encrypted_dns', 'on_demand',
                      'зашифрованный DNS AdGuard без фильтрации',
                      'AdGuard unfiltered encrypted DNS'),
    '94.140.14.141': ('encrypted_dns', 'on_demand',
                      'резервный DNS AdGuard без фильтрации',
                      'AdGuard unfiltered backup encrypted DNS'),
    '2a10:50c0::1:ff': ('encrypted_dns', 'on_demand',
                        'IPv6 DNS AdGuard без фильтрации',
                        'AdGuard unfiltered IPv6 DNS'),
    '2a10:50c0::ad1:ff': ('encrypted_dns', 'on_demand',
                          'IPv6 DNS AdGuard для профиля iPhone',
                          'AdGuard IPv6 DNS for iPhone profile'),
    '2a10:50c0::ad2:ff': ('encrypted_dns', 'on_demand',
                          'резервный IPv6 DNS AdGuard для профиля iPhone',
                          'AdGuard backup IPv6 DNS for iPhone profile'),
    '185.222.222.222': ('encrypted_dns', 'on_demand',
                        'зашифрованный DNS DNS.SB',
                        'DNS.SB encrypted DNS'),
    '45.11.45.11': ('encrypted_dns', 'on_demand',
                    'резервный зашифрованный DNS DNS.SB',
                    'DNS.SB backup encrypted DNS'),
    '77.88.8.8': ('encrypted_dns', 'on_demand',
                  'DNS-резолвер для туннеля DNS',
                  'DNS resolver option for DNS tunnel'),
    'common.dot.dns.yandex.net': ('encrypted_dns', 'on_demand',
                                  'DoT-резолвер для туннеля DNS',
                                  'DoT resolver option for DNS tunnel'),
    'dns.google': ('encrypted_dns', 'on_demand',
                   'резервный DoH-запрос и имя SNI для 8.8.8.8',
                   'fallback DoH query and SNI name for 8.8.8.8'),
    'dns.quad9.net': ('encrypted_dns', 'on_demand',
                      'DoH-сервер Quad9',
                      'Quad9 DoH server'),
    'dns.adguard-dns.com': ('encrypted_dns', 'on_demand',
                            'DoH-сервер AdGuard',
                            'AdGuard DoH server'),
    'unfiltered.adguard-dns.com': ('encrypted_dns', 'on_demand',
                                   'DoH-сервер AdGuard без фильтрации',
                                   'AdGuard unfiltered DoH server'),
    'doh.dns.sb': ('encrypted_dns', 'on_demand',
                   'DoH-сервер DNS.SB',
                   'DNS.SB DoH server'),
    'cloudflare-dns.com': ('encrypted_dns', 'on_demand',
                           'DoH-сервер Cloudflare',
                           'Cloudflare DoH server'),
    'dns.nextdns.io': ('encrypted_dns', 'on_demand',
                       'DoH-сервер NextDNS',
                       'NextDNS DoH server'),
    'origin.asn.cymru.com': ('line_check', 'on_demand',
                             'определение сети (ASN) по IPv4 при проверке линии',
                             'IPv4 network owner (ASN) lookup during line check'),
    'origin6.asn.cymru.com': ('line_check', 'on_demand',
                              'определение сети (ASN) по IPv6 при проверке линии',
                              'IPv6 network owner (ASN) lookup during line check'),
    'asn.cymru.com': ('line_check', 'on_demand',
                      'название сети по номеру ASN при проверке линии',
                      'network name lookup by ASN during line check'),
    'bash.ws': ('line_check', 'on_demand',
                'проверка утечек DNS по случайным поддоменам',
                'DNS leak check using random subdomains'),
    'proxycheck.io': ('line_check', 'on_demand',
                      'проверка репутации и типа адреса выхода',
                      'exit IP reputation and type lookup'),
    'dnsbl.dronebl.org': ('line_check', 'on_demand',
                          'проверка адреса в списке DroneBL по DNS',
                          'DNSBL check against DroneBL'),
    'bl.spamcop.net': ('line_check', 'on_demand',
                       'проверка адреса в списке SpamCop по DNS',
                       'DNSBL check against SpamCop'),
    'bl.blocklist.de': ('line_check', 'on_demand',
                        'проверка адреса в списке blocklist.de по DNS',
                        'DNSBL check against blocklist.de'),
    'zen.spamhaus.org': ('line_check', 'on_demand',
                         'проверка адреса в списке Spamhaus ZEN по DNS',
                         'DNSBL check against Spamhaus ZEN'),
    'dnsel.torproject.org': ('line_check', 'on_demand',
                             'проверка, является ли адрес узлом выхода Tor',
                             'checks whether an IP is a Tor exit node'),
    'api64.ipify.org': ('line_check', 'on_demand',
                        'проверка внешнего адреса (при явном запуске проверки)',
                        'external IP check when explicitly requested'),
    'ipify.org': ('line_check', 'on_demand',
                  'проверка внешнего адреса при явном выборе',
                  'external IP check when explicitly selected'),
    'checkip.amazonaws.com': ('line_check', 'on_demand',
                              'проверка внешнего адреса при явном выборе',
                              'external IP check when explicitly selected'),
    'ifconfig.me': ('line_check', 'on_demand',
                    'проверка внешнего адреса при явном выборе',
                    'external IP check when explicitly selected'),
    # Open internet checks and probes
    'example.com': ('diagnostics', 'on_demand',
                    'цель проверки прокси по умолчанию и диагностика связи',
                    'default proxy check target and connectivity probe'),
    'www.gstatic.com': ('open_internet', 'on_demand',
                        'короткая проверка работы подключения и задержки',
                        'lightweight connectivity and latency check'),
    'connectivitycheck.gstatic.com': ('open_internet', 'on_demand',
                                      'просит ли Wi-Fi войти, если первый адрес для этой проверки закрыт',
                                      'whether the Wi-Fi asks for a sign-in, when the first address for this check is closed'),
    'github.io': ('open_internet', 'on_demand',
                  'случайное имя спрашивается у DNS: уходят ли запросы имён мимо VPN',
                  'a random name is asked at the DNS: do questions for names go past the VPN'),
    'www.google.com': ('diagnostics', 'on_demand',
                       'только команда doctor --check-internet (generate_204)',
                       'only doctor --check-internet (generate_204)'),
    'www.cloudflare.com': ('open_internet', 'on_demand',
                           'страна выхода и проверка работы подключения',
                           'exit country lookup and connection check'),
    'www.wikipedia.org': ('open_internet', 'on_demand',
                          'проверка сертификатов, времени и доступности через подключение',
                          'certificate, clock and reachability check'),
    'www.mozilla.org': ('open_internet', 'on_demand',
                        'проверка сертификатов и доступности через подключение',
                        'certificate and reachability check'),
    'store.steampowered.com': ('open_internet', 'on_demand',
                               'проверка сертификатов прокси',
                               'proxy TLS certificate check'),
    'www.microsoft.com': ('open_internet', 'on_demand',
                          'случайная проверка подмены при активной защите',
                          'random interception check while protection is on'),
    'www.apple.com': ('open_internet', 'on_demand',
                      'случайная проверка подмены при активной защите',
                      'random interception check while protection is on'),
    'www.debian.org': ('open_internet', 'on_demand',
                       'проверка доступности сети и подмены при защите',
                       'network reachability and interception check'),
    'www.python.org': ('open_internet', 'on_demand',
                       'случайная проверка подмены при активной защите',
                       'random interception check while protection is on'),
    'letsencrypt.org': ('open_internet', 'on_demand',
                        'случайная проверка подмены при активной защите',
                        'random interception check while protection is on'),
    'archive.org': ('open_internet', 'on_demand',
                    'случайная проверка подмены при активной защите',
                    'random interception check while protection is on'),
    'www.eff.org': ('open_internet', 'on_demand',
                    'случайная проверка подмены при активной защите',
                    'random interception check while protection is on'),
    'www.gnu.org': ('open_internet', 'on_demand',
                    'случайная проверка подмены при активной защите',
                    'random interception check while protection is on'),
    'www.iana.org': ('open_internet', 'on_demand',
                     'резервная проверка доступности сети',
                     'fallback network reachability check'),
    'www.openstreetmap.org': ('open_internet', 'on_demand',
                              'резервная проверка доступности сети',
                              'fallback network reachability check'),
    'www.bing.com': ('open_internet', 'on_demand',
                     'кандидат сайта маскировки для своего сервера',
                     'cover site candidate for own server setup'),
    'www.yahoo.com': ('open_internet', 'on_demand',
                      'кандидат сайта маскировки для своего сервера',
                      'cover site candidate for own server setup'),
    'www.samsung.com': ('open_internet', 'on_demand',
                        'кандидат сайта маскировки для своего сервера',
                        'cover site candidate for own server setup'),
    'www.sony.com': ('open_internet', 'on_demand',
                     'кандидат сайта маскировки для своего сервера',
                     'cover site candidate for own server setup'),
    'www.lg.com': ('open_internet', 'on_demand',
                   'кандидат сайта маскировки для своего сервера',
                   'cover site candidate for own server setup'),
    'ubuntu.com': ('open_internet', 'on_demand',
                   'кандидат сайта маскировки для своего сервера',
                   'cover site candidate for own server setup'),
    'www.msftconnecttest.com': ('open_internet', 'on_demand',
                                'проверка сети для локальных правил маршрутизации',
                                'connectivity probe name for routing rules'),
    'www.msftncsi.com': ('open_internet', 'on_demand',
                         'проверка сети для локальных правил маршрутизации',
                         'connectivity probe name for routing rules'),
    'dns.msftncsi.com': ('open_internet', 'on_demand',
                         'проверка DNS для локальных правил маршрутизации',
                         'DNS probe name for routing rules'),
    'stun.cloudflare.com': ('open_internet', 'on_demand',
                            'проверка UDP и звонков через подключение (STUN)',
                            'UDP and call check through the connection (STUN)'),
    'stun.l.google.com': ('open_internet', 'on_demand',
                          'проверка UDP и потерь пакетов через подключение (STUN)',
                          'UDP and packet loss check through the connection (STUN)'),
    'stun.nextcloud.com': ('open_internet', 'on_demand',
                           'STUN для проверки UDP и Hysteria 2',
                           'STUN for UDP checks and Hysteria 2'),
    'realm.hy2.io': ('open_internet', 'on_demand',
                     'общая точка встречи Hysteria для дома без открытого порта',
                     'public Hysteria meeting point for a home without an open port'),
    'stun.sip.us': ('open_internet', 'on_demand',
                    'запасной STUN для Hysteria 2',
                    'fallback STUN server for Hysteria 2'),
    'global.stun.twilio.com': ('open_internet', 'on_demand',
                               'запасной STUN для Hysteria 2',
                               'fallback STUN server for Hysteria 2'),
    'web.telegram.org': ('open_internet', 'on_demand',
                         'режим обхода Telegram без сервера',
                         'Telegram bypass without a server'),
    '140.82.121.4': ('open_internet', 'on_demand',
                     'прямой адрес GitHub для проверки доступности сети',
                     'GitHub IP address for network reachability check'),
    '185.15.59.224': ('open_internet', 'on_demand',
                      'прямой адрес Wikimedia для проверки доступности сети',
                      'Wikimedia IP address for network reachability check'),
    '149.154.160.0/20': ('open_internet', 'on_demand',
                         'серверы Telegram при включении обхода Telegram',
                         'Telegram servers when Telegram bypass is enabled'),
    '91.105.192.0/23': ('open_internet', 'on_demand',
                        'серверы Telegram при включении обхода Telegram',
                        'Telegram servers when Telegram bypass is enabled'),
    'habr.com': ('open_internet', 'on_demand',
                 'проверка, открываются ли только разрешённые сайты в сети',
                 'probe used to detect allowlist-only networks'),
    'ozon.ru': ('open_internet', 'on_demand',
                'проверка, открываются ли только разрешённые сайты в сети',
                'probe used to detect allowlist-only networks'),
    'rutube.ru': ('open_internet', 'on_demand',
                  'проверка, открываются ли только разрешённые сайты в сети',
                  'probe used to detect allowlist-only networks'),
    'gosuslugi.ru': ('open_internet', 'on_demand',
                     'проверка, открываются ли только разрешённые сайты в сети',
                     'probe used to detect allowlist-only networks'),
    'ya.ru': ('open_internet', 'on_demand',
              'проверка, открываются ли только разрешённые сайты в сети',
              'probe used to detect allowlist-only networks'),
    'vk.com': ('open_internet', 'on_demand',
               'проверка, открываются ли только разрешённые сайты в сети',
               'probe used to detect allowlist-only networks'),
    'max.ru': ('open_internet', 'on_demand',
               'проверка, открываются ли только разрешённые сайты в сети',
               'probe used to detect allowlist-only networks'),
    'yandex.ru': ('open_internet', 'on_demand',
                  'проверка, открываются ли только разрешённые сайты в сети',
                  'probe used to detect allowlist-only networks'),
    'aparat.com': ('open_internet', 'on_demand',
                   'проверка, открываются ли только разрешённые сайты в сети',
                   'probe used to detect allowlist-only networks'),
    'bale.ai': ('open_internet', 'on_demand',
                'проверка, открываются ли только разрешённые сайты в сети',
                'probe used to detect allowlist-only networks'),
    'digikala.com': ('open_internet', 'on_demand',
                     'проверка, открываются ли только разрешённые сайты в сети',
                     'probe used to detect allowlist-only networks'),
    'kbzbank.com': ('open_internet', 'on_demand',
                    'проверка, открываются ли только разрешённые сайты в сети',
                    'probe used to detect allowlist-only networks'),
    'ayabank.com': ('open_internet', 'on_demand',
                    'проверка, открываются ли только разрешённые сайты в сети',
                    'probe used to detect allowlist-only networks'),
    'www.kbzpay.com': ('open_internet', 'on_demand',
                       'проверка, открываются ли только разрешённые сайты в сети',
                       'probe used to detect allowlist-only networks'),
    # Tor and WARP
    'dist.torproject.org': ('tor_warp', 'on_demand',
                            'скачивание Tor после вашего согласия',
                            'Tor download after your consent'),
    'archive.torproject.org': ('tor_warp', 'on_demand',
                               'архив Tor, если основной адрес недоступен',
                               'Tor archive fallback'),
    'tor.eff.org': ('tor_warp', 'on_demand',
                    'зеркало Tor (EFF)',
                    'Tor mirror (EFF)'),
    'mirrors.mit.edu': ('tor_warp', 'on_demand',
                        'зеркало Tor (MIT)',
                        'Tor mirror (MIT)'),
    'bridges.torproject.org': ('tor_warp', 'on_demand',
                               'запрос мостов Tor для вашей сети',
                               'requests Tor bridges for your network'),
    'www.cdn77.com': ('tor_warp', 'on_demand',
                      'домен-посредник для запроса мостов Tor',
                      'front domain for requesting Tor bridges'),
    'cdn.zk.mk': ('tor_warp', 'on_demand',
                  'запасной домен-посредник для запроса мостов Tor',
                  'fallback front domain for requesting Tor bridges'),
    '1723079976.rsc.cdn77.org': ('tor_warp', 'on_demand',
                                 'получатель запроса мостов Tor через CDN77',
                                 'target behind CDN77 when requesting Tor bridges'),
    'snowflake-broker.torproject.net': ('tor_warp', 'on_demand',
                                        'брокер Snowflake при помощи пользователям Tor',
                                        'Snowflake broker when helping Tor users'),
    'snowflake.torproject.net': ('tor_warp', 'on_demand',
                                 'прокси Snowflake при помощи пользователям Tor',
                                 'Snowflake proxy endpoint when helping Tor users'),
    'onionoo.torproject.org': ('tor_warp', 'on_demand',
                               'справочные данные о сети Tor (по явному запросу)',
                               'Tor network directory data when explicitly queried'),
    'api.cloudflareclient.com': ('tor_warp', 'on_demand',
                                 'регистрация Cloudflare WARP после принятия условий',
                                 'Cloudflare WARP registration after accepting terms'),
    'engage.cloudflareclient.com': ('tor_warp', 'on_demand',
                                    'подключение к серверам Cloudflare WARP',
                                    'connection to Cloudflare WARP servers'),
    '162.159.192.0/24': ('tor_warp', 'on_demand',
                         'адреса серверов Cloudflare WARP',
                         'Cloudflare WARP server addresses'),
    '162.159.193.0/24': ('tor_warp', 'on_demand',
                         'адреса серверов Cloudflare WARP',
                         'Cloudflare WARP server addresses'),
    # Providers (opt-in with user credentials)
    'api.decodo.com': ('providers', 'on_demand',
                       'чтение списка прокси Decodo по вашему ключу',
                       'reads your Decodo proxy list using your API key'),
    'gate.decodo.com': ('providers', 'on_demand',
                        'шлюз прокси Decodo при подключении',
                        'Decodo proxy gateway when connecting'),
    'resi-api.iproyal.com': ('providers', 'on_demand',
                             'чтение списка прокси IPRoyal по вашему ключу',
                             'reads your IPRoyal proxy list using your API key'),
    'api.oxylabs.io': ('providers', 'on_demand',
                       'чтение списка прокси Oxylabs по вашему ключу',
                       'reads your Oxylabs proxy list using your API key'),
    'api.proxy-cheap.com': ('providers', 'on_demand',
                            'чтение списка прокси Proxy-Cheap по вашему ключу',
                            'reads your Proxy-Cheap proxy list using your API key'),
    'proxy-seller.com': ('providers', 'on_demand',
                         'чтение списка прокси Proxy-Seller по вашему ключу',
                         'reads your Proxy-Seller proxy list using your API key'),
    'proxy.webshare.io': ('providers', 'on_demand',
                          'чтение списка и разрешённых адресов Webshare по вашему ключу',
                          'reads your Webshare list and IP authorizations using your key'),
    # Integrations and clouds (opt-in)
    'api.telegram.org': ('integrations', 'on_demand',
                         'уведомления вашему боту Telegram, если вы его настроили',
                         'sends alerts to your own Telegram bot if configured'),
    'api.digitalocean.com': ('integrations', 'on_demand',
                             'настройка своего сервера в DigitalOcean по вашему токену',
                             'own server setup on DigitalOcean using your token'),
    'api.hetzner.cloud': ('integrations', 'on_demand',
                          'настройка своего сервера в Hetzner по вашему токену',
                          'own server setup on Hetzner using your token'),
    'api.scaleway.com': ('integrations', 'on_demand',
                         'настройка своего сервера в Scaleway по вашему токену',
                         'own server setup on Scaleway using your token'),
    'api.vultr.com': ('integrations', 'on_demand',
                      'настройка своего сервера в Vultr по вашему токену',
                      'own server setup on Vultr using your token'),
    'api.fastly.com': ('integrations', 'on_demand',
                       'настройка своего CDN-входа через Fastly по вашему токену',
                       'own CDN front setup on Fastly using your token'),
    'api.gcore.com': ('integrations', 'on_demand',
                      'настройка своего CDN-входа через Gcore по вашему токену',
                      'own CDN front setup on Gcore using your token'),
    'auth.docker.io': ('integrations', 'on_demand',
                       'только команда oci-cache pull для выбранного реестра',
                       'only oci-cache pull for the selected registry'),
    'registry-1.docker.io': ('integrations', 'on_demand',
                             'только команда oci-cache pull для выбранного реестра',
                             'only oci-cache pull for the selected registry'),
    'production.cloudfront.docker.com': ('integrations', 'on_demand',
                                         'слои образов при команде oci-cache pull',
                                         'image layers during oci-cache pull'),
    'ghcr.io': ('integrations', 'on_demand',
                'только команда oci-cache pull для выбранного реестра',
                'only oci-cache pull for the selected registry'),
    'dolphin-anty-api.com': ('integrations', 'on_demand',
                             'выгрузка прокси в Dolphin{anty} по вашему запросу',
                             'pushes proxies to Dolphin{anty} when requested'),
    'app.octobrowser.net': ('integrations', 'on_demand',
                            'выгрузка прокси в Octo Browser по вашему запросу',
                            'pushes proxies to Octo Browser when requested'),
    'app.octobrowser-mirror1.com': ('integrations', 'on_demand',
                                    'зеркало Octo Browser при выгрузке прокси',
                                    'Octo Browser mirror when pushing proxies'),
    'app.octobrowser-mirror1.net': ('integrations', 'on_demand',
                                    'зеркало Octo Browser при выгрузке прокси',
                                    'Octo Browser mirror when pushing proxies'),
    'app.octobrowser-mirror1.org': ('integrations', 'on_demand',
                                    'зеркало Octo Browser при выгрузке прокси',
                                    'Octo Browser mirror when pushing proxies'),
    'azenv.net': ('diagnostics', 'on_demand',
                  'проверка анонимности прокси, если вы включили судью',
                  'anonymity judge check when explicitly enabled'),
    'proxyjudge.us': ('diagnostics', 'on_demand',
                      'запасной судья проверки анонимности прокси',
                      'alternate anonymity judge when explicitly enabled'),
    'httpbin.org': ('diagnostics', 'on_demand',
                    'совместимость с ProxyBroker и примеры проверки',
                    'ProxyBroker compatibility and check examples'),
    'www.docip.net': ('diagnostics', 'on_demand',
                      'справочный судья для совместимости с ProxyBroker',
                      'ProxyBroker judge directory entry'),
    'hideip.me': ('diagnostics', 'on_demand',
                  'справочный судья для совместимости с ProxyBroker',
                  'ProxyBroker judge directory entry'),
    'www.proxy-list.download': ('proxy_lists', 'on_demand',
                                'совместимость с каталогом ProxyBroker',
                                'ProxyBroker directory source'),
    'www.proxylistplus.com': ('proxy_lists', 'on_demand',
                              'совместимость с каталогом ProxyBroker',
                              'ProxyBroker directory source'),
    'www.freeproxylists.net': ('proxy_lists', 'on_demand',
                               'ссылка в списке источников',
                               'reference entry in source directory'),
    'proxy.010438.xyz': ('public_servers', 'on_demand',
                         'дополнительный источник публичных списков, если включён',
                         'optional public list endpoint when enabled'),
    'proxy.scdn.io': ('public_servers', 'on_demand',
                      'дополнительный источник публичных списков, если включён',
                      'optional public list endpoint when enabled'),
    'openproxylist.xyz': ('proxy_lists', 'on_demand',
                          'источник списков прокси при сборе',
                          'proxy list source during collection'),
    'spys.me': ('proxy_lists', 'on_demand',
                'источник списков прокси при сборе',
                'proxy list source during collection'),
    'databay.com': ('proxy_lists', 'on_demand',
                    'источник списков прокси при сборе',
                    'proxy list source during collection'),
    'rootjazz.com': ('proxy_lists', 'on_demand',
                     'источник списков прокси при сборе',
                     'proxy list source during collection'),
    'www.goodips.com': ('proxy_lists', 'on_demand',
                        'справочный источник ProxyBroker',
                        'ProxyBroker directory source'),
    'proxysniper.com': ('proxy_lists', 'on_demand',
                        'справочный источник ProxyBroker',
                        'ProxyBroker directory source'),
    'proxio.io': ('proxy_lists', 'on_demand',
                  'справочный источник ProxyBroker',
                  'ProxyBroker directory source'),
    'proxmint.com': ('proxy_lists', 'on_demand',
                     'справочный источник ProxyBroker',
                     'ProxyBroker directory source'),
    'hide.mn': ('proxy_lists', 'on_demand',
                'справочный источник ProxyBroker',
                'ProxyBroker directory source'),
    'nordvpn.com': ('service_checks', 'on_demand',
                    'проверка адреса только если выбрана в списке',
                    'only if selected by the user'),
    'www.bamsoftware.com': ('tor_warp', 'on_demand',
                            'устаревшая или справочная ссылка на пакеты для туннеля',
                            'reference URL in tunnel helper'),
    'overpass-api.de': ('integrations', 'on_demand',
                        'запрос заведений района из OpenStreetMap по команде places (ODbL-1.0)',
                        'queries OpenStreetMap places for the places command (ODbL-1.0)'),
    'web.whatsapp.com': ('open_internet', 'on_demand',
                         'проверка звонков WhatsApp через подключение',
                         'WhatsApp call signaling check through the connection'),
    'g.whatsapp.net': ('open_internet', 'on_demand',
                       'проверка звонков WhatsApp через подключение',
                       'WhatsApp call signaling check through the connection'),
    'zoom.us': ('open_internet', 'on_demand',
                'проверка звонков Zoom через подключение',
                'Zoom call signaling check through the connection'),
    'us02web.zoom.us': ('open_internet', 'on_demand',
                        'проверка звонков Zoom через подключение',
                        'Zoom call signaling check through the connection'),
    'capcut.com': ('service_checks', 'on_demand',
                   'проверка шаблонов CapCut через подключение',
                   'CapCut templates check through the connection'),
    'www.capcut.com': ('service_checks', 'on_demand',
                       'проверка шаблонов CapCut через подключение',
                       'CapCut templates check through the connection'),
    'youtube.com': ('service_checks', 'on_demand',
                    'проверка доступности YouTube через подключение',
                    'YouTube reachability check through the connection'),
    'm.youtube.com': ('service_checks', 'on_demand',
                      'проверка доступности YouTube через подключение',
                      'YouTube reachability check through the connection'),
    'netflix.com': ('service_checks', 'on_demand',
                    'проверка каталога Netflix через подключение',
                    'Netflix catalog reachability check through the connection'),
    'www.netflix.com': ('service_checks', 'on_demand',
                        'проверка каталога Netflix через подключение',
                        'Netflix catalog reachability check through the connection'),
    'disneyplus.com': ('service_checks', 'on_demand',
                       'проверка доступности Disney+ через подключение',
                       'Disney+ reachability check through the connection'),
    'www.disneyplus.com': ('service_checks', 'on_demand',
                           'проверка доступности Disney+ через подключение',
                           'Disney+ reachability check through the connection'),
    'primevideo.com': ('service_checks', 'on_demand',
                       'проверка доступности Prime Video через подключение',
                       'Prime Video reachability check through the connection'),
    'www.primevideo.com': ('service_checks', 'on_demand',
                           'проверка доступности Prime Video через подключение',
                           'Prime Video reachability check through the connection'),
    'twitch.tv': ('service_checks', 'on_demand',
                  'проверка доступности Twitch через подключение',
                  'Twitch reachability check through the connection'),
    'www.twitch.tv': ('service_checks', 'on_demand',
                      'проверка доступности Twitch через подключение',
                      'Twitch reachability check through the connection'),
    'vimeo.com': ('service_checks', 'on_demand',
                  'проверка доступности Vimeo через подключение',
                  'Vimeo reachability check through the connection'),
    'www.vimeo.com': ('service_checks', 'on_demand',
                      'проверка доступности Vimeo через подключение',
                      'Vimeo reachability check through the connection'),
}

_NOT_CONTACTED = {
    'use-application-dns.net': 'blocked_internal',
    'www.vpngate.net': 'reference',
    # Block-page fingerprints from diagnose_net.py
    **{name: 'block_page' for name in (
        'warning.rt.ru', 'block.rt.ru', 'block.ip.center.rt.ru', 'blocked.mts.ru', 'unblock.mts.ru',
        'blackhole.beeline.ru', 'm.megafonpro.ru', 'forbidden.yota.ru', 't2blocked.com', 'blocked.tinkoff.ru',
        'lawfilter.ertelecom.ru', 'fz139.ttk.ru', 'blocked.mgts.ru', 'block.mgts.ru', 'blocked.netbynet.ru',
        'blocked.akado.ru', 'site-blocked.ru', 'erblock.crimea.com', 'reestr.mitc.uz', 'internetpositif.uzone.id',
        'internet-positif.org', 'mercusuar.uzone.id', 'lamanlabuh.aduankonten.id', 'blockpage.xl.co.id',
        'lighthouse.du.ae', 'eais.rkn.gov.ru', 'subblock.mts.ru', 'internet.mts.by', 'www.a1.by',
        'www.ufanet.ru', 'internetbaik.telkomsel.com', 'trustpositif.kominfo.go.id', 'proxy.etisalat.ae',
        'peyvandha.ir', 'internet.ir',
    )},
    # SSRF / cloud metadata denylist in workload_proxy.py
    **{name: 'blocked_internal' for name in (
        '147.75.207.207', '168.63.129.16', 'host.docker.internal', 'instance-data.ec2.internal',
        'kubernetes.default', 'kubernetes.default.svc', 'kubernetes.default.svc.cluster.local',
        'metadata.azure.com', 'metadata.azure.internal', 'metadata.goog', 'metadata.google.internal',
        'metadata.hetzner.cloud', 'metadata.oraclecloud.com', 'metadata.packet.net',
        'metadata.platformequinix.com', 'metadata.tencentyun.com',
    )},
    # Click-only browser links
    **{name: 'link_only' for name in (
        'explorer.ooni.org', 't.me', 'wa.me', 'signal.tube', 'apps.apple.com', 'play.google.com', 'itunes.apple.com',
        'sing-box.sagernet.org', 'hiddify.com', 'www.happ.su', 'docs.v2raytun.com', 'www.wireguard.com',
        'openwrt.org', 'git.zx2c4.com', 'developer.android.com', 'db-ip.com', 'proxyworkbench.com',
        'app.hiddify.com',
    )},
    # Documentation, licenses, terms, references
    **{name: 'reference' for name in (
        'www.gnu.org', 'iptoasn.com', 'ooni.org', 'adguard-dns.io', 'dns.sb', 'quad9.net',
        'developers.cloudflare.com', 'developers.google.com', 'www.joindns4.eu', 'www.anthropic.com',
        'help.openai.com', 'legal.mistral.ai', 'support.google.com', 'support.microsoft.com',
        'learn.microsoft.com', 'partner.steamgames.com', 'apidocs.webshare.io', 'brightdata.com',
        'docs.brightdata.com', 'check.torproject.org', 'core.telegram.org', 'decodo.com',
        'helpcenter.soax.com', 'iproyal.com', 'metrics.torproject.org', 'oxylabs.io', 'premproxy.com',
        'proxy-daily.com', 'proxy-free.com', 'proxy11.com', 'px6.net', 'soax.com', 'socks5proxies.com',
        'spys.one', 'wiki.metacubex.one', 'www.proxyrack.com', 'www.webshare.io', '3proxy.org',
        'tinyproxy.github.io', 'www.squid-cache.org', 'v2rayn.2dust.link', 'www.v2fly.org',
        'xtls.github.io', 'changedetection.io', 'docs.dolphin-anty.com', 'docs.dolphin-anty-cdn.com',
        'docs.incogniton.com', 'docs.octobrowser.net', 'docs.undetectable.io', 'gologin.com',
        'guide.morelogin.com', 'help.adspower.com', 'help.kameleo.io', 'localapi-doc-en.adspower.com',
        'multilogin.com', 'support.morelogin.com', 'wikipedia.org', 'dom.ru', 'blocklist.de',
        'opendatacommons.org',
    )},
    # Fictional placeholders and offline test labels
    **{name: 'placeholder' for name in (
        'example.org', 'agent.example.test', 'service.example.test', 'turn.example.org', 'vpn.example.org',
        'fixture.invalid', 'owner.invalid', 'replay.invalid', 'synth.invalid', 'trace.invalid',
        'workbench.invalid', 'img.shields.io',
    )},
    # Format / XML namespace identifiers
    **{name: 'identifier' for name in (
        'slsa.dev', 'schemas.xmlsoap.org', 'api.w.org',
    )},
    # Sinkhole / block-page address fragments never contacted by the program
    'd0::11': 'block_page',
    # Service/app names that also appear in client rules
    'protective.joindns4.eu': 'client_metadata',
    'unfiltered.joindns4.eu': 'client_metadata',
    'dns10.quad9.net': 'client_metadata',
}


def _url_hosts(value):
    text = value if type(value) is str else json.dumps(value, ensure_ascii=False)
    for name in _URL_NAME.findall(text.replace(r'\/', '/')):
        host = name.lower().strip('[]').rstrip('.')
        if host.endswith(_FILE_SUFFIXES):
            continue
        try:
            if not ipaddress.ip_address(host).is_global:
                continue
        except ValueError:
            if '.' not in host or re.fullmatch(r'\d+(?:\.\d+)+', host):
                continue
        yield host


def _alone(text):
    for word in text.split():
        name = re.sub(r':[0-9]+$', '', word) if word.count(':') == 1 else word
        if name.lower().endswith(_FILE_SUFFIXES):
            continue
        try:
            address = ipaddress.ip_address(name)
            if address.is_global and not address.is_multicast and not name.endswith('::'):
                yield name
        except ValueError:
            name = name.partition('/')[0].lower()
            if _BARE.fullmatch(name) and name.rpartition('.')[2] in _TLDS:
                yield name


def _python_literals(text):
    tree = ast.parse(text)
    docs = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            yield node.value
        candidates = []
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [target.id for target in targets if isinstance(target, ast.Name)]
            if any(name != 'SOURCE_METADATA_HOSTS' and _SETTING.search(name) for name in names):
                candidates.append(node.value)
        elif isinstance(node, ast.Call):
            if getattr(node.func, 'attr', getattr(node.func, 'id', '')) in _CALLS:
                candidates.extend(node.args[:1])
            candidates.extend(k.value for k in node.keywords if k.arg and _SETTING.search(k.arg))
        elif isinstance(node, ast.Dict):
            candidates.extend(value for key, value in zip(node.keys, node.values)
                              if isinstance(key, ast.Constant) and _SETTING.search(str(key.value)))
        for value in candidates:
            for literal in ast.walk(value):
                if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                    for line in literal.value.splitlines():
                        if _BARE.fullmatch(line):
                            yield 'https://' + line


def _explain_ip(host):
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    for key, value in _EXPLAIN.items():
        if '/' not in key:
            continue
        try:
            if ip in ipaddress.ip_network(key, strict=False):
                return key, value
        except ValueError:
            continue
    return None


def _add(target, host, source):
    if not 1 <= len(host) <= 253 or not re.fullmatch(r'[A-Za-z0-9._:/-]+', host):
        raise ValueError('invalid packaged address')
    target.setdefault(host, set()).add(source)


def _load_json_sources(package, contacted, links):
    """Extract destinations directly from bundled JSON data files by field role."""
    def read(rel):
        path = package / rel
        if not path.is_file():
            return None, rel
        return json.loads(_read_local_bytes(path, 'inventory', limit=2 * 1024**2)), rel

    # 1. source-catalog.json
    data, rel = read('source-catalog.json')
    if isinstance(data, dict):
        feed_fields = ('endpoints', 'fallback_urls', 'data_urls', 'legacy_specs')
        for src in data.get('sources') or ():
            if not isinstance(src, dict):
                continue
            for field in feed_fields:
                for host in _url_hosts(src.get(field) or ()):
                    _add(contacted, host, ('proxy_lists', 'on_demand',
                                           'списки бесплатных прокси из каталога источников',
                                           'free proxy lists from the source catalog', rel))
            for key, value in src.items():
                if key in feed_fields or not value:
                    continue
                for host in _url_hosts(value):
                    _add(links, host, ('link_only', rel))

    # 2. sources.json
    data, rel = read('sources.json')
    if isinstance(data, list):
        for host in _url_hosts(data):
            _add(contacted, host, ('proxy_lists', 'on_demand',
                                   'списки бесплатных прокси (старый список)',
                                   'free proxy lists (legacy list)', rel))

    # 3. data/service_sets.json
    data, rel = read('data/service_sets.json')
    if isinstance(data, dict):
        for preset in data.get('presets') or ():
            if not isinstance(preset, dict):
                continue
            for probe in preset.get('probes') or ():
                if isinstance(probe, dict):
                    for host in _url_hosts(probe.get('url') or ''):
                        _add(contacted, host, ('service_checks', 'on_demand',
                                               'проверка выбранного сервиса или сайта',
                                               'check of the selected service or site', rel))
            for key, value in preset.items():
                if key == 'probes' or not value:
                    continue
                for host in _url_hosts(value):
                    _add(links, host, ('reference', rel))

    # 4. data/dns-regions.json
    data, rel = read('data/dns-regions.json')
    if isinstance(data, dict):
        for row in data.get('resolvers') or ():
            if not isinstance(row, dict):
                continue
            for host in _url_hosts(row.get('doh') or ''):
                _add(contacted, host, ('encrypted_dns', 'on_demand',
                                       'зашифрованный DNS при выборе или обходе',
                                       'encrypted DNS when selected or bypassing blocks', rel))
            dot = row.get('dot')
            if type(dot) is str and '.' in dot:
                _add(contacted, dot.lower(), ('encrypted_dns', 'on_demand',
                                              'зашифрованный DNS (DoT)',
                                              'encrypted DNS (DoT)', rel))
            for key in ('ipv4', 'ipv6'):
                for ip in row.get(key) or ():
                    if type(ip) is str:
                        _add(contacted, ip, ('encrypted_dns', 'on_demand',
                                             'адрес зашифрованного DNS',
                                             'encrypted DNS address', rel))
            if row.get('source'):
                for host in _url_hosts(row['source']):
                    _add(links, host, ('reference', rel))
        for name in data.get('sensitive') or ():
            if type(name) is str and '.' in name:
                _add(contacted, name.lower(), ('service_checks', 'on_demand',
                                               'проверка доступности сайтов через DNS',
                                               'site reachability check over DNS', rel))

    # 5. unblock/public_sources.json
    data, rel = read('unblock/public_sources.json')
    if isinstance(data, dict):
        for src in data.get('sources') or ():
            if not isinstance(src, dict):
                continue
            for host in _url_hosts([src.get('url'), src.get('mirrors')]):
                _add(contacted, host, ('public_servers', 'on_demand',
                                       'публичные списки серверов после согласия',
                                       'public server lists after consent', rel))
            if src.get('homepage'):
                for host in _url_hosts(src['homepage']):
                    _add(links, host, ('link_only', rel))

    # 6. unblock/whitelist_data.json
    data, rel = read('unblock/whitelist_data.json')
    if isinstance(data, dict):
        for src in data.get('sources') or ():
            if not isinstance(src, dict):
                continue
            if src.get('update'):
                for host in _url_hosts(src['update']):
                    _add(contacted, host, ('public_servers', 'on_demand',
                                           'обновление списков разрешённых сетей',
                                           'updates of allowlisted network ranges', rel))
            if src.get('origin'):
                for host in _url_hosts(src['origin']):
                    _add(links, host, ('reference', rel))


def inventory(package: Path = PACKAGE):
    """Build the full offline destination inventory from code and bundled data."""
    package = Path(package).absolute()
    discovered = {}
    json_contacted = {}
    json_links = {}

    _load_json_sources(package, json_contacted, json_links)

    if getattr(sys, 'frozen', False):
        # PyInstaller keeps the executable modules in its compiled archive.
        for host in (*_EXPLAIN, *_NOT_CONTACTED):
            _add(discovered, host, 'PyInstaller')

    remaining = 64 * 1024**2
    for number, path in enumerate(package.rglob('*')):
        if number >= 16384:
            raise ValueError('too many package files')
        if '__pycache__' in path.parts or path.suffix not in ('.py', '.json'):
            continue
        if path.name in _SKIP_FILES:
            continue
        rel = path.relative_to(package).as_posix()
        raw = _read_local_bytes(path, 'inventory', limit=min(remaining, 2 * 1024**2))
        remaining -= len(raw)
        text = raw.decode('utf-8')
        if path.suffix == '.py':
            chunks = list(_python_literals(text))
            joined = '\n'.join(chunks)
            # Strip non-contacted XML namespace and license publisher strings.
            joined = re.sub(r'http://www\.w3\.org/2000/svg', '', joined)
            joined = joined.replace('Free Software Foundation, Inc. <https://fsf.org/>', '')
            for host in _url_hosts(joined):
                _add(discovered, host, rel)
            if (path.is_relative_to(package / 'unblock') and path.name != 'blocked_sites.py'
                    or rel == 'network/line_check.py'):
                for chunk in chunks:
                    for host in _alone(chunk):
                        _add(discovered, host, rel)
        else:
            document = json.loads(text)
            if isinstance(document, dict):
                for zone in (document.get('reputation') or {}).get('dnsbl_zones') or ():
                    if type(zone) is str and '.' in zone:
                        _add(discovered, zone.lower(), rel)
            for host in _url_hosts(json.dumps(document, ensure_ascii=False)):
                _add(discovered, host, rel)

    entries = {}
    not_contacted = {}
    unexplained = set()

    # Merge hosts found in the six bundled JSON files.
    for host, infos in json_contacted.items():
        group, when, ru, en, _ = sorted(infos)[0]
        sources = sorted({info[4] for info in infos})
        entries[host] = dict(host=host, group=group, group_title=tr(*_GROUPS[group]),
                             when=when, when_text=tr(*_WHEN[when]), purpose=tr(ru, en), sources=sources)

    for host, infos in json_links.items():
        if host in entries:
            continue
        reason = sorted(info[0] for info in infos)[0]
        not_contacted[host] = dict(host=host, reason=reason, reason_text=tr(*_REASONS[reason]),
                                   sources=sorted({info[1] for info in infos}))

    # Classify every host found in Python/other JSON code.
    for host, sources in discovered.items():
        src_list = sorted(sources)
        if host in entries:
            entries[host]['sources'] = sorted(set(entries[host]['sources']) | sources)
            if host not in _EXPLAIN or _EXPLAIN[host][1] != 'background':
                continue
            src_list = entries[host]['sources']
        if host in _EXPLAIN:
            if host in not_contacted:
                src_list = sorted(set(not_contacted.pop(host)['sources']) | set(src_list))
            group, when, ru, en = _EXPLAIN[host]
            entries[host] = dict(host=host, group=group, group_title=tr(*_GROUPS[group]),
                                 when=when, when_text=tr(*_WHEN[when]), purpose=tr(ru, en), sources=src_list)
            continue
        matched = _explain_ip(host)
        if matched is not None:
            cidr, (group, when, ru, en) = matched
            if cidr in entries:
                entries[cidr]['sources'] = sorted(set(entries[cidr]['sources']) | sources)
            else:
                entries[cidr] = dict(host=cidr, group=group, group_title=tr(*_GROUPS[group]),
                                     when=when, when_text=tr(*_WHEN[when]), purpose=tr(ru, en), sources=src_list)
            continue
        if host in _NOT_CONTACTED:
            reason = _NOT_CONTACTED[host]
            if host in not_contacted:
                not_contacted[host]['sources'] = sorted(set(not_contacted[host]['sources']) | sources)
            else:
                not_contacted[host] = dict(host=host, reason=reason, reason_text=tr(*_REASONS[reason]), sources=src_list)
            continue
        if host in not_contacted:
            not_contacted[host]['sources'] = sorted(set(not_contacted[host]['sources']) | sources)
            continue
        unexplained.add(host)

    return dict(
        entries=sorted(entries.values(), key=lambda row: (row['group'], row['host'])),
        not_contacted=sorted(not_contacted.values(), key=lambda row: row['host']),
        unexplained=sorted(unexplained),
    )


def format_report(data):
    lines = [tr('Адреса, с которыми Proxy Workbench может связываться:',
                'Addresses Proxy Workbench may contact:')]
    current = None
    for row in data['entries']:
        if row['group'] != current:
            current = row['group']
            lines.append('')
            lines.append(f"[{row['group_title']}]")
        lines.append(f"  {row['host']}  ({row['when_text']}): {row['purpose']}")
    lines.append('')
    lines.append(tr(f"Всего постоянных адресов: {len(data['entries'])}. "
                    f"Ссылок и невызываемых имён в коде: {len(data['not_contacted'])}.",
                    f"Total permanent addresses: {len(data['entries'])}. "
                    f"Links and non-contacted names in code: {len(data['not_contacted'])}."))
    if data['unexplained']:
        lines.append(tr('Не описаны в списке: ', 'Not described in list: ') + ', '.join(data['unexplained']))
    return '\n'.join(lines)


def run(args):
    from proxy_workbench.cli.management import emit
    from proxy_workbench.proxies.checks.engine import WorkbenchError

    if args.items:
        raise WorkbenchError(tr('Команда where не принимает аргументы.', 'The where command takes no arguments.'),
                             'E_VALIDATION_FIELD')
    try:
        data = inventory()
    except (OSError, ValueError, SyntaxError, TypeError, AttributeError, RecursionError, OverflowError):
        raise WorkbenchError(tr('Не удалось проверить файлы программы.', 'Could not check the program files.'),
                             'E_VALIDATION_FIELD') from None
    return emit(args, data, format_report(data))
