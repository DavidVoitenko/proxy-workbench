"""Argument grammar and region preset validation for the main CLI."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys


EPILOG_EN = """examples:
  run --want 20 --country DE,NL --protocol socks5   20 working German/Dutch SOCKS5 proxies, fast
  run --url https://example.org/health              check against your own service
  run --check-as-collected --want 5 --confirm-passed   confirm five matches while collecting
  run --want 50 --watch 30                          find 50 and re-check them every 30 minutes
  get --protocol socks5 --country DE --top 5        print 5 working German SOCKS5 proxies
  test --input my-list.txt --url https://example.org/   check your own proxies
  run --service chatgpt --service claude            proxies through which these AI services let you in
  serve                                             API on http://127.0.0.1:8765
  gateway --protocol socks5 --country DE            rotating proxy on 127.0.0.1:8899 (HTTP and SOCKS5)

Additional commands (use COMMAND --help)
  doctor, explain-check, source-assessment       installation and saved evidence
  web-bot-auth                                  sign and verify requests for your HTTPS service
  diagnose vpn-error 809                         explain a Windows VPN error offline
  diagnose antivirus                             detect installed antivirus and safe steps offline
  diagnose vpn-check [show] --yes                check the system route, sites may see your address
  where                                          list addresses the program can contact and why
  tools list|on|off|status|run                   proxy settings for developer tools
  group-metrics, dev-clients                     group usage and developer tools
  node-port                                     check personal TLS nodes and open a port for one HTTPS service
  wireguard-port                                run a private WireGuard port without changing system routes
  provider-replacement                         review replacement candidates without changing a provider account
  wireguard-profile, trusted-networks            review profiles, temporary connections and networks
  allowlist-from-usage                           review group rules or run a trusted CI command
  quick-find                                    find matches or use --cached-only to skip new checks
  stage-inputs                                  preview or resume staging private TXT lists for the local API
  signed-find                                   approve a signed private search with the local API
  watch-jobs                                    follow existing checks and saved TXT positions
  service-evidence, vpn-platform-evidence        diagnose saved service and platform checks
  integrity, network-lab                         check saved responses and reproduce local faults
  integrity-pair                                compare your site's saved text and JavaScript samples
  ipv6-pair                                     check your HTTPS site over IPv4 and IPv6 together
  provider-invoice                              compare saved provider traffic with local usage
  asset-catalog                                 sign, verify or fetch data files without activating them
  appimage                                      copy, upgrade or verify a Linux AppImage with its profile
  update-preflight                              check a signed update and manage recovery files
  mcp-status                                    run an MCP monitor or create a shared budget
  owner-har                                    record an approved signed GET and compare a private HAR
  redirect-report, har-export, har-compare      inspect, export and compare HAR files offline
  chat-proxy                                   preview, start or remove a WhatsApp or Signal proxy on Linux
  whatsapp-proxy                               manage an official chat proxy on a private Linux host
  proxybroker                                  read saved results or serve one private account
  source-sample                                resume a saved sample
  provider-allowlist                            monitor your own provider plan
  oci-cache                                     transfer verified images between local caches
  integrity-batch, template-transfer             compare samples and transfer export patterns
  export-events, vpn-grants activity             inspect delivery and subscription history
  completion, group-plan, profile-gallery        terminal tools and saved settings
  gallery-bundle                                 review and install local profile batches
  source-bundle, check-bundle                    inspect and convert local declarations
  dashboard-widgets                             prepare local group summaries and widgets
  run-eta                                        estimate time to goal and queue completion
  history-snapshots                              verify recovery points and estimate retained storage
  workspace-plan, workspace-transfer            set up or securely move a local workspace
  browser-check, region-run, region-report     test your site and compare regional results
  page-from-countries                         compare page prices and watch for changes
  places                                      export OpenStreetMap places (ODbL-1.0) to CSV/JSON
  polite-check                                find API, RSS and sitemap hints and sign with Web Bot Auth
  explain-local, evidence-self-check            local model and diagnostic evidence
  browser-groups, group-network-lab             export group ports or reproduce TCP faults
  route-policy, pac-review                      preview PAC decisions and import destination rules
  workload-proxy, change-monitor                configure local integrations
  team-access                                   read-only guest access to shared lists and pools
  device-usage, provider-cost                   device limits and provider bills
  audit-compare                                 compare two offline audit periods
  pool-report                                  standalone HTML of the active pool
  launch-local                                  start a browser or program with a local gateway
  antidetect, ipv6-prefix, appsec-tools         antidetect browsers, own IPv6 proxy, Burp/ZAP/mitmproxy
  exit-sample                                   measure one private port using your HTTPS echo
  provider-audit, exit-audit, research-report    private reports and aggregate studies
  pool-alerts, home-metrics                      monitor saved publications
  orphans                                        review or restore offline memberships
  corporate-ca, corporate-chain, corporate-check inspect certificates or check one HTTPS origin
  settings-transfer                             encrypt, decrypt or merge saved views
  vpn, offline-kit                              verify or stage the separate core
  vpn-port-windows                              check local core port ownership on Windows
  vpn-policy, vpn-conflicts, vpn-readiness       review policies and prerequisites
  vpn-leaks, dns-lab, domain-blocklist           local evidence and DNS tests
  vpn-compat                                    compare subscribed devices with a server snapshot
  vpn-grants                                    review or revoke local device grants
  peers                                         one-time WireGuard invites for one port, games or home exit
  Device VPN is not enabled by these commands.

set PROXY_WORKBENCH_LANG=ru for Russian messages."""
EPILOG_RU = """примеры:
  run --want 20 --country DE,NL --protocol socks5   быстро найти 20 рабочих SOCKS5 из Германии/Нидерландов
  run --url https://example.org/health              проверить на своём сервисе
  run --check-as-collected --want 5 --confirm-passed   подтвердить пять адресов во время сбора
  run --want 50 --watch 30                          найти 50 и перепроверять их каждые 30 минут
  get --protocol socks5 --country DE --top 5        вывести 5 рабочих SOCKS5 из Германии
  test --input my-list.txt --url https://example.org/   проверить свои прокси
  run --service chatgpt --service claude            прокси, с которых пускают эти нейросети
  serve                                             API на http://127.0.0.1:8765
  gateway --protocol socks5 --country DE            ротирующий прокси на 127.0.0.1:8899 (HTTP и SOCKS5)

Дополнительные команды (справка по КОМАНДА --help)
  doctor, explain-check, source-assessment       установка и сохранённые результаты
  web-bot-auth                                  подпись и проверка запросов своего HTTPS-клиента
  diagnose vpn-error 809                         что значит ошибка VPN в Windows и что нажать
  diagnose antivirus                             узнать антивирус и безопасные шаги (без сети)
  diagnose vpn-check [show] --yes                проверить путь через систему, сайты могут увидеть ваш адрес
  where                                          показать все адреса программы и зачем они нужны
  tools list|on|off|status|run                   прокси для инструментов разработчика
  group-metrics, dev-clients                     трафик групп и инструменты разработчика
  node-port                                     проверка своих узлов TLS и порт для одного HTTPS-сервиса
  wireguard-port                                личный порт WireGuard без изменения системных маршрутов
  provider-replacement                         кандидаты на замену без изменения настроек у провайдера
  wireguard-profile, trusted-networks            профили, временные подключения и доверенные сети
  allowlist-from-usage                           правила группы и запуск доверенной команды CI
  quick-find                                    поиск адресов, с --cached-only без новых проверок
  stage-inputs                                  подготовить личные TXT для локального API, продолжить после сбоя
  signed-find                                   согласовать поиск с подписанными лимитами через локальный API
  watch-jobs                                    следить за заданиями и сохранённой частью TXT
  service-evidence, vpn-platform-evidence        разбор сохранённых проверок сервисов и ОС
  integrity, network-lab                         целостность ответов и локальная имитация сбоев
  integrity-pair                                сверка текста и JavaScript своего сайта
  ipv6-pair                                     парная проверка своего HTTPS-сайта по IPv4 и IPv6
  provider-invoice                              сверка показаний провайдера с локальным расходом
  asset-catalog                                 подпись, проверка и загрузка данных без активации
  appimage                                      копия, обновление и проверка AppImage с профилем Linux
  update-preflight                              проверка обновления и работа с резервными копиями
  mcp-status                                    запуск MCP и общий лимит для процессов агента
  owner-har                                    запись согласованного подписанного GET и сравнение с HAR
  redirect-report, har-export, har-compare      анализ, экспорт и сравнение локальных файлов HAR
  chat-proxy                                   план, запуск и удаление прокси WhatsApp или Signal на Linux
  whatsapp-proxy                               официальный прокси WhatsApp на своём сервере Linux
  proxybroker                                  сохранённые результаты или порт личной записи
  source-sample                                продолжение сохранённой выборки
  provider-allowlist                            наблюдение за своим планом провайдера
  oci-cache                                     перенос проверенных образов между локальными кэшами
  integrity-batch, template-transfer             сверка образцов и перенос шаблонов экспорта
  export-events, vpn-grants activity             история доставки и выдачи подписок
  completion, group-plan, profile-gallery        автодополнение, группы и профили
  gallery-bundle                                 сверка и установка локальных профилей
  source-bundle, check-bundle                    проверка пакетов источников и проверок
  dashboard-widgets                             сводки и виджеты для локальных групп
  run-eta                                        прогноз до цели и завершения очереди
  history-snapshots                              сверка точек восстановления и оценка объёма копий
  workspace-plan, workspace-transfer            создание и перенос рабочей папки
  browser-check, region-run, region-report     проверка сайта и сравнение по странам
  page-from-countries                         цены и доступность страницы по странам
  places                                      заведения района из OpenStreetMap (ODbL-1.0) в CSV/JSON
  polite-check                                поиск API, RSS и карты сайта и подпись Web Bot Auth
  explain-local, evidence-self-check            локальная модель и данные для диагностики
  browser-groups, group-network-lab             экспорт портов и имитация сбоев TCP
  route-policy, pac-review                      проверка PAC и импорт правил назначения
  workload-proxy, change-monitor                настройка локальных интеграций
  team-access                                   доступ гостя к общим спискам и пулам
  device-usage, provider-cost                   лимиты устройства и счета провайдеров
  audit-compare                                 сравнение двух периодов
  pool-report                                  сводка текущего пула в одном HTML-файле
  launch-local                                  запуск браузера или программы через локальный шлюз
  antidetect, ipv6-prefix, appsec-tools         антидетект-браузеры, свой IPv6-прокси, Burp/ZAP/mitmproxy
  exit-sample                                   проверка стабильности выхода на своём HTTPS-сервисе
  provider-audit, exit-audit, research-report    стоимость и статистика проверок
  pool-alerts, home-metrics                      мониторинг сохранённых публикаций
  peers                                         одноразовые приглашения WireGuard для порта, игры или выхода через дом
  orphans                                        архив и возврат адресов на отдельной копии
  corporate-ca, corporate-chain, corporate-check сертификаты и проверка одного HTTPS-адреса
  settings-transfer                             шифрование, расшифровка и объединение представлений
  vpn, offline-kit                              проверка и установка отдельного ядра
  vpn-port-windows                              проверка владельца локальных портов ядра в Windows
  vpn-policy, vpn-conflicts, vpn-readiness       правила, конфликты и готовность
  vpn-leaks, dns-lab, domain-blocklist           данные об утечках и тесты DNS
  vpn-compat                                    сверка версий клиентов подписок с сервером
  vpn-grants                                    просмотр и отзыв прав устройств
  Эти команды не включают системный VPN.

PROXY_WORKBENCH_LANG=en — сообщения на английском."""


class _SourcesFile(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        namespace._sources_explicit = True


def parser(*, defaults=True):
    """Build the CLI grammar without resolving local settings for completion."""
    # Resolve shared defaults at call time, after proxytool has loaded and
    # callers have had a chance to override its settings and help text.
    from proxy_workbench.proxies.checks.engine import (
        ADMIN_KEY_ENV, DEFAULT_SOURCE_MAX_BYTES, DEFAULT_SOURCE_MAX_CANDIDATES,
        DEFAULT_SOURCE_MAX_LINE_BYTES, DEFAULT_SOURCE_MAX_REDIRECTS, EPILOG_EN, EPILOG_RU,
        PRODUCT_NAME, PRODUCT_VERSION, PROTOCOLS, REQUEST_PROFILES, SORTS, SPEEDTEST_BYTES,
        _SourcesFile, anonymity, bundled_sources_path, cli_messages, geoip, http_outcomes, paths, tr,
    )

    from proxy_workbench.base import project_sign

    environ = os.environ if defaults else {}
    # Installed and `python -m` runs show the command people actually type.
    prog = None if Path(sys.argv[0]).name == 'proxytool.py' else 'proxy-workbench'
    p = cli_messages.Parser(prog=prog, formatter_class=argparse.RawDescriptionHelpFormatter, epilog=tr(EPILOG_RU, EPILOG_EN) + '\n' + project_sign.help_line(),
                                description=tr(f'{PRODUCT_NAME}: сбор и полная проверка публичных прокси под HTTP-сервис', f'{PRODUCT_NAME}: collect public proxies and fully check them against your HTTP services'))
    p.add_argument('--version', action='version', version=f'{PRODUCT_NAME} {PRODUCT_VERSION}')
    p.add_argument('command', type=lambda value: 'source' if value == 'sources' else value,
                   choices=['collect', 'scan', 'run', 'export', 'get', 'test', 'serve', 'gateway', 'clear-data', 'update-geoip',
                                      'import', 'source', 'api-key', 'pool', 'schedule', 'profile',
                                      'preset', 'backup', 'geo', 'diagnose', 'doctor', 'bench', 'where'],
                   help=tr('run — собрать и проверить; collect — только собрать; scan — только проверить; '
                           'export — пересобрать файлы; get — вывести готовые прокси; test — проверить свои прокси; '
                           'serve — локальное API; gateway — ротирующий прокси; '
                           'update-geoip — база стран; bench — замер конвейера на локальной фикстуре; '
                           'import/source — свои списки и подписки; api-key — ключи локального API; '
                           'pool/schedule — постоянные пулы и расписания; profile/preset — профили и наборы сервисов; '
                           'backup — резервные копии; geo — состояние базы стран; doctor — проверка установки; '
                           'where — адреса, с которыми связывается программа; '
                           'clear-data — удалить результаты',
                           'run: collect and check; collect: only collect; scan: only check; '
                           'export: rebuild the files; get: print working proxies; test: check given proxies; '
                           'serve: local API; gateway: rotating proxy; '
                           'update-geoip: country database; bench: pipeline benchmark on a local fixture; '
                           'import/source: your own lists and subscriptions; api-key: local API keys; '
                           'pool/schedule: steady pools and schedules; profile/preset: profiles and service sets; '
                           'backup: database backups; geo: country database state; doctor: offline installation check; '
                           'where: list addresses the program can contact; '
                           'clear-data: delete results'))
    p.add_argument('items', nargs='*', metavar='PROXY',
                   help=tr('test — адреса для проверки в формате схема://хост:порт', 'test — addresses to check in scheme://host:port format'))
    from proxy_workbench.proxies.export.programs import PROGRAM_FORMAT_KEYS
    p.add_argument('--format', choices=['txt', 'hostport', 'json', *PROGRAM_FORMAT_KEYS], default='txt',
                   help=tr('формат get и test, hostport для test требует --passed-only',
                           'get and test format, use hostport with test --passed-only'))
    p.add_argument('--passed-only', action='store_true',
                   help=tr('test: вывести только прошедшие проверку адреса, сохранив общие счётчики JSON',
                           'test: print only passing addresses and keep overall JSON counts'))
    p.add_argument('--random', action='store_true', help=tr('get: в случайном порядке', 'get: in random order'))
    p.add_argument('--yes', action='store_true', help=tr('подтвердить удаление локальных результатов', 'confirm deleting local results'))
    p.add_argument('--progress-file', type=Path, help=argparse.SUPPRESS)
    p.add_argument('--stop-file', type=Path, help=argparse.SUPPRESS)
    p.add_argument('--no-socks4', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--selection-file', type=Path, help=argparse.SUPPRESS)
    p.add_argument('--export-query', default='', help=argparse.SUPPRESS)
    p.add_argument('--export-hosting', choices=('', 'hide'), default='', help=argparse.SUPPRESS)
    p.add_argument('--export-quick', choices=http_outcomes.QUICK_FILTERS, default='', help=argparse.SUPPRESS)
    p.add_argument('--data', type=Path, default=paths.default_data() if defaults else None,
                   help=tr('папка для базы, настроек и экспорта', 'folder for the database, settings and exports'))
    p.add_argument('--input', action='append', default=[], help=tr('локальный список прокси; можно повторять', 'local proxy list file; can be repeated'))
    # Omitted bundle options must not change the digest of a resumable
    # run started before these two arguments existed.
    source_input = p.add_mutually_exclusive_group()
    source_input.add_argument('--source-bundle', metavar='FILE|@signed', default=argparse.SUPPRESS,
                              help=tr('локальный пакет источников версии 1', 'local version 1 source bundle'))
    source_input.add_argument('--sources', type=Path, action=_SourcesFile, default=bundled_sources_path(),
                              help=tr('JSON-массив URL текстовых списков', 'JSON array of source list URLs'))
    p.add_argument('--detect-protocols', action='store_true',
                   help=tr('адреса без протокола из --input пробовать как HTTP, SOCKS4 и SOCKS5',
                           'try addresses without a protocol from --input as HTTP, SOCKS4 and SOCKS5'))
    p.add_argument('--no-sources', action='store_true', help=tr('не загружать публичные списки', 'do not download public lists'))
    p.add_argument('--source-timeout', type=float, default=60, help=tr('таймаут загрузки списка, секунд', 'list download timeout, seconds'))
    p.add_argument('--allow-private-sources', action='store_true',
                   help=tr('разрешить loopback/private/link-local/reserved/metadata источники (только для локальных mock-сервисов)', 'allow loopback/private/link-local/reserved/metadata sources (local mock services only)'))
    p.add_argument('--source-max-bytes', '--max-source-bytes', dest='source_max_bytes', type=int,
                   default=DEFAULT_SOURCE_MAX_BYTES, help=tr('максимум байт одного удалённого источника', 'maximum bytes per remote source'))
    p.add_argument('--source-max-line-bytes', '--max-source-line-bytes', dest='source_max_line_bytes', type=int,
                   default=DEFAULT_SOURCE_MAX_LINE_BYTES, help=tr('максимум байт строки списка', 'maximum bytes per list line'))
    p.add_argument('--source-max-candidates', '--max-source-candidates', dest='source_max_candidates', type=int,
                   default=DEFAULT_SOURCE_MAX_CANDIDATES, help=tr('максимум кандидатов одного источника', 'maximum candidates per source'))
    p.add_argument('--source-max-redirects', '--max-source-redirects', dest='source_max_redirects', type=int,
                   default=DEFAULT_SOURCE_MAX_REDIRECTS, help=tr('максимум redirect hops одного запроса', 'maximum redirect hops per request'))
    target = p.add_mutually_exclusive_group()
    target.add_argument('--url', help=tr('свой URL проверки; по умолчанию https://example.com/', 'your URL to check against; default https://example.com/'))
    # Absent like the others below: the durable resume identity must not change.
    target.add_argument('--service', metavar='NAME', action='append', default=argparse.SUPPRESS,
                        help=tr('готовая проверка: ai для всех нейросетей, chatgpt, claude или id из preset. Можно повторять',
                                'a ready check: ai for all AI services, chatgpt, claude or an id from preset. Repeatable'))
    target.add_argument('--check-bundle', metavar='FILE|@signed', default=argparse.SUPPRESS,
                        help=tr('локальный пакет проверок версии 1', 'local version 1 check bundle'))
    target.add_argument('--config', type=Path, help=tr('JSON с targets, HTTP-кодами и проверкой содержимого', 'JSON with targets, status codes and content checks'))
    # Leave absent options out of the durable resume identity.
    p.add_argument('--region-preset', metavar='CC', default=argparse.SUPPRESS,
                   help=tr('страна установленного подписанного набора', 'country in the installed signed presets'))
    p.add_argument('--region-key', metavar='HEX', default=argparse.SUPPRESS,
                   help=tr('доверенный открытый ключ Ed25519', 'trusted Ed25519 public key'))
    p.add_argument('--region-revision', type=int, default=argparse.SUPPRESS,
                   help=tr('проверенная ревизия набора', 'reviewed preset revision'))
    p.add_argument('--confirm-region', action='store_true', default=argparse.SUPPRESS,
                   help=tr('применить выбранные настройки проверки', 'apply the reviewed check settings'))
    p.add_argument('--request-profile', choices=sorted(REQUEST_PROFILES), default=None,
                   help=tr('нейтральный HTTP request-профиль', 'neutral HTTP request profile'))
    p.add_argument('--attempts', type=int, default=3, help=tr('попыток на каждый сервис', 'attempts per service'))
    p.add_argument('--timeout', type=float, default=8, help=tr('полный deadline одного запроса, секунд', 'full deadline of one request, seconds'))
    p.add_argument('--connect-timeout', type=float, default=4,
                   help=tr('лимит на подключение к прокси, секунд; мёртвые адреса отсеиваются быстрее', 'limit for connecting to a proxy, seconds; dead addresses are dropped sooner'))
    p.add_argument('--fail-fast', dest='fail_fast', action='store_true', default=True,
                   help=tr('прекращать попытки, когда прокси уже не может пройти порог (по умолчанию)', 'stop the attempts once a proxy can no longer pass (default)'))
    p.add_argument('--no-fail-fast', dest='fail_fast', action='store_false',
                   help=tr('всегда выполнять все попытки', 'always run every attempt'))
    p.add_argument('--check-certificates', dest='check_certificates', action='store_true', default=argparse.SUPPRESS,
                   help=tr('проверять сертификаты двух известных сайтов у прошедших прокси (по умолчанию для публичных списков)',
                           'check certificates of two well-known sites on passing proxies (on by default for public lists)'))
    p.add_argument('--no-check-certificates', dest='check_certificates', action='store_false', default=argparse.SUPPRESS,
                   help=tr('не проверять сертификаты других сайтов', 'do not check certificates of other sites'))
    p.add_argument('--workers', type=int, default=128, help=tr('одновременных проверок', 'parallel checks'))
    p.add_argument('--prefilter', type=int, default=512,
                   help=tr('сколько адресов одновременно проверять быстрым TCP-подключением до полной проверки; 0 — выключено',
                           'parallel quick TCP connects that drop dead addresses before the full check; 0 = off'))
    p.add_argument('--prefilter-timeout', type=float, default=3,
                   help=tr('таймаут быстрого TCP-подключения, секунд', 'timeout of the quick TCP connect, seconds'))
    p.add_argument('--rate', type=float, default=100, help=tr('максимум стартов запросов/с, 0 — без лимита', 'maximum request starts per second, 0 = unlimited'))
    p.add_argument('--max-bytes', type=int, default=1048576, help=tr('максимум байт ответа', 'maximum response bytes'))
    p.add_argument('--denylist-file', type=Path, default=None, help=tr('локальный IP/CIDR/proxy denylist', 'local IP/CIDR/proxy denylist file'))
    p.add_argument('--local-denylist', dest='local_denylist', action='store_true', default=None,
                   help=tr('применять локальный denylist', 'apply the local denylist'))
    p.add_argument('--no-local-denylist', dest='local_denylist', action='store_false', default=None,
                   help=tr('не применять локальный denylist', 'do not apply the local denylist'))
    p.add_argument('--dnsbl', dest='dnsbl', action='store_true', default=None,
                   help=tr('включить публичные DNSBL-проверки', 'enable public DNSBL checks'))
    p.add_argument('--dnsbl-zone', dest='dnsbl_zones', action='append', default=[],
                   help=tr('DNSBL-зона; можно указать несколько раз', 'DNSBL zone; can be repeated'))
    p.add_argument('--reputation-timeout', type=float, default=None, help=tr('таймаут одной DNSBL-зоны, секунд', 'timeout per DNSBL zone, seconds'))
    p.add_argument('--strict-clean', dest='strict_clean', action='store_true', default=None,
                   help=tr('не разрешать прокси с неопределённым DNSBL-результатом', 'reject proxies with an unknown DNSBL result'))
    p.add_argument('--speedtest-url',
                   help=tr('файл для замера скорости через каждый рабочий прокси (Мбит/с), например '
                           'https://speed.cloudflare.com/__down?bytes=5000000',
                           'file downloaded through every working proxy to measure Mbit/s, e.g. '
                           'https://speed.cloudflare.com/__down?bytes=5000000'))
    p.add_argument('--speedtest-bytes', type=int, default=SPEEDTEST_BYTES,
                   help=tr('сколько байт скачивать при замере скорости', 'bytes to download for the speed test'))
    p.add_argument('--speedtest-timeout', type=float, metavar='SECONDS',
                   help=tr('общий таймаут одной загрузки для замера скорости (0.1–600 с)',
                           'total timeout for each speed test download (0.1–600 seconds)'))
    p.add_argument('--judge-url', help=tr('echo-endpoint для проверки анонимности (transparent/anonymous/elite)', 'echo endpoint for the anonymity check (transparent/anonymous/elite)'))
    p.add_argument('--min-anonymity', choices=anonymity.MIN_LEVELS, default='any',
                   help=tr('минимальный уровень анонимности для экспорта; нужен --judge-url', 'minimum anonymity level for the export; needs --judge-url'))
    p.add_argument('--recheck', action='store_true', help=tr('заново проверить все адреса текущего профиля', 'check every address of the current profile again'))
    p.add_argument('--recheck-passing', action='store_true',
                   help=tr('заново проверить только прокси, которые сейчас проходят отбор (быстро освежить список)', 're-check only the proxies that currently pass (quick refresh)'))
    p.add_argument('--watch', type=float, default=0,
                   help=tr('после проверки перепроверять рабочие прокси каждые N минут и обновлять экспорт; 0 — выключено', 'after the scan, re-check working proxies every N minutes and refresh the export; 0 = off'))
    p.add_argument('--top', type=int, default=0, help=tr('сколько сохранить; 0 — все прошедшие', 'how many to save; 0 = all that pass'))
    # `exportsvc` imports constants from this module, so it is imported inside a
    # function -- at parse time the module is fully loaded and the cycle is closed.
    from proxy_workbench.proxies.export import service as _exportsvc
    p.add_argument('--credentials', choices=list(_exportsvc.CREDENTIALS_MODES), default='redact',
                   help=tr('что писать для адресов, измеренных через учётные данные: redact — без доступа, '
                           'reference — ссылка на запись хранилища (само значение секрета в артефакт не попадает)',
                           'what to write for addresses measured with credentials: redact writes nothing, '
                           'reference writes a reference to the vault entry (never the secret value)'))
    # F20/area-export §2: the sing-box file has two shapes depending on the
    # client version (rule actions from 1.11, the deprecated `block` outbound
    # before it).  Without a target the versioned compatibility check cannot
    # run and the user receives an unverified file that exportsvc itself
    # refuses for a pinned client.
    p.add_argument('--client-target', default=environ.get('PROXY_WORKBENCH_SINGBOX_TARGET') or None,
                   help=tr('версия клиента sing-box, под которую проверяется файл: 1.11.0, latest, legacy-block',
                           'sing-box client version the export is checked against: 1.11.0, latest, legacy-block'))
    p.add_argument('--client-binary', default=environ.get('PROXY_WORKBENCH_SINGBOX_BIN') or None,
                   help=tr('путь к sing-box, которым проверяется сгенерированный файл',
                           'path to the sing-box binary used to check the generated file'))
    p.add_argument('--sort', choices=list(SORTS), default='recommended',
                   help=tr('quality: стабильность + скорость; speed: задержка; stability: разброс; uptime: живучесть; '
                           'bandwidth: Мбит/с (нужен --speedtest-url); recommended: качество + живучесть + '
                           'редкость в списках + надёжность источника',
                           'quality: reliability + speed; speed: latency; stability: jitter; uptime: survived re-checks; '
                           'bandwidth: Mbit/s (needs --speedtest-url); recommended: quality + survival + '
                           'rarity across lists + source track record'))
    p.add_argument('--protocol', choices=list(PROTOCOLS), default='all', help=tr('экспортировать только этот протокол', 'check and export only this protocol'))
    p.add_argument('--max-latency', type=float, default=0, help=tr('максимальная медианная задержка, мс; 0 — без ограничения', 'maximum median latency, ms; 0 = no limit'))
    p.add_argument('--country', default='', help=tr('только эти страны (ISO-коды через запятую, например DE,NL); '
                   'другие адреса не проверяются', 'only these countries (ISO codes, e.g. DE,NL); '
                   'other addresses are not checked'))
    p.add_argument('--no-hosting', action='store_true',
                   help=tr('пропускать адреса хостинг-провайдеров и дата-центров (нужна база провайдеров: update-geoip)',
                           'skip addresses of hosting providers and data centres (needs the provider database: update-geoip)'))
    # F08 parity: the same rule the GUI and the API express, now expressible
    # from the command line too -- an exit country, a "never here" set, and
    # what an unknown country does.
    p.add_argument('--country-basis', choices=('endpoint', 'exit', 'either'), default='endpoint',
                   help=tr('чью страну сравнивать: адреса, выхода или любую из двух',
                           'which country to compare: the endpoint, the exit, or either'))
    p.add_argument('--country-exclude', default='',
                   help=tr('страны, которых быть не должно ни при каком основании (ISO-коды через запятую)',
                           'countries that must never appear, whatever the basis (ISO codes, comma separated)'))
    p.add_argument('--country-unknown', choices=('exclude', 'include_unverified', 'require_measurement'),
                   default='exclude',
                   help=tr('что делать с адресом, чья страна неизвестна',
                           'what to do with an address whose country is unknown'))
    p.add_argument('--want', type=int, default=0,
                   help=tr('collect: пополнить коллекцию до N адресов. При проверке найти N подходящих прокси. 0 — без ограничения',
                           'collect: fill the collection to N addresses. During checks find N matches. 0 means no limit'))
    p.add_argument('--cancel-on-goal', action='store_true',
                   help=tr('test, scan, run — отменить незавершённые проверки при достижении --want',
                           'test, scan, run — cancel unfinished checks once --want is reached'))
    p.add_argument('--adaptive-timeout', action='store_true',
                   help=tr('подбирать таймаут по задержкам каждой цели в пределах --timeout',
                           'adjust each target timeout within --timeout using recent successful replies'))
    p.add_argument('--confirm-passed', action='store_true',
                   help=tr('подтвердить проход ещё одним успешным HTTP-ответом каждой цели',
                           'confirm a passing result with another successful HTTP response per target'))
    p.add_argument('--prioritize-sources', action='store_true',
                   help=tr('run — сначала источники с большим числом уникальных совпадений за секунду',
                           'run — prefer sources with more unique matches per second'))
    p.add_argument('--check-as-collected', action=argparse.BooleanOptionalAction, default=None,
                   help=tr('run — проверять сохранённые адреса, пока загружаются следующие списки; '
                           'с --want включено само',
                           'run — check committed addresses while the next lists are loading; '
                           'on by itself with --want'))
    p.add_argument('--max-items', '--collect-max-items', dest='collect_max_items', type=int,
                   help=tr('collect/run: сколько новых адресов добавить в выбранную коллекцию',
                           'collect/run: maximum new members to add to the selected collection'))
    p.add_argument('--collect-max-requests', type=int,
                   help=tr('collect/run: общий лимит запросов к источникам',
                           'collect/run: total request limit for source collection'))
    p.add_argument('--collect-max-bytes', type=int,
                   help=tr('collect/run: общий лимит байтов из файлов и источников',
                           'collect/run: total bytes from files and sources'))
    p.add_argument('--geoip-db', type=Path, default=None,
                   help=tr('CSV-база DB-IP Country Lite; по умолчанию data/geoip/' + geoip.DB_NAME, 'DB-IP Country Lite CSV; default data/geoip/' + geoip.DB_NAME))
    p.add_argument('--min-success', type=float, default=2/3, help=tr('минимальная доля успехов КАЖДОГО target, 0..1', 'minimum success share for EACH target, 0..1'))
    p.add_argument('--host', default='127.0.0.1', help=tr('serve: адрес локального API; по умолчанию только этот компьютер', 'serve: API address; default is this computer only'))
    p.add_argument('--lan', action='store_true',
                   help=tr('gateway: явно разрешить прослушивание сетевого адреса',
                           'gateway: explicitly allow listening on a network address'))
    p.add_argument('--port', type=int, default=None,
                   help=tr('serve/gateway: порт; по умолчанию 8765 для API и 8899 для шлюза',
                           'serve/gateway: port; default 8765 for the API and 8899 for the gateway'))
    p.add_argument('--rotate', choices=['round-robin', 'random'], default='round-robin',
                   help=tr('gateway: порядок выбора прокси', 'gateway: how the next proxy is chosen'))
    from .rotation import add_arguments
    add_arguments(p, tr)
    p.add_argument('--max-per-proxy', type=int, default=0,
                   help=tr('gateway: максимум одновременных соединений через один прокси; 0 — без лимита',
                           'gateway: most simultaneous connections through one proxy; 0 = no limit'))
    p.add_argument('--session-ttl', type=float, default=10,
                   help=tr('gateway: сколько минут сессия (session-… в имени пользователя) держит один прокси',
                           'gateway: minutes a session (session-… in the user name) keeps one proxy'))
    p.add_argument('--api-token', default=environ.get('PROXY_WORKBENCH_API_TOKEN') or None,
                   help=tr('serve: токен доступа к API (или переменная PROXY_WORKBENCH_API_TOKEN); '
                        'обязателен, если API слушает не loopback-адрес', 'serve: API access token (or PROXY_WORKBENCH_API_TOKEN); '
                        'required when the API listens on a non-loopback address'))
    # The gateway password is a different identity from the API token.
    # `gateway` used to read `--api-token`, so one value was
    # both the rotating-proxy password and the read-only bearer token: whoever
    # knew the password from a phone in the LAN could read the whole published
    # snapshot, and a leaked API token was a working proxy.
    p.add_argument('--gateway-token', default=environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN') or None,
                   help=tr('gateway: пароль клиентов шлюза (или переменная PROXY_WORKBENCH_GATEWAY_TOKEN); '
                           'не связан с --api-token; на сетевом bind генерируется, если не задан',
                           'gateway: client password for the gateway (or PROXY_WORKBENCH_GATEWAY_TOKEN); '
                           'unrelated to --api-token; generated on a network bind when not given'))
    # F24: the second half of the requirement was a library nothing could reach.
    # Every action that changes data is a two-call contract: it prints what would
    # happen, and only `--apply` performs it.
    p.add_argument('--apply', action='store_true',
                   help=tr('backup: выполнить предпросмотренное действие (восстановление, откат, '
                           'retention, очистка, перепривязка секретов)',
                           'backup: run the previewed action (restore, rollback, retention, cleanup, '
                           'secret rebind)'))
    p.add_argument('--to-data', type=Path, default=None,
                   help=tr('backup: папка назначения для восстановления или отката',
                           'backup: target folder for a restore or a rollback'))
    p.add_argument('--all', dest='verify_all', action='count', default=0,
                   help=tr('backup verify: проверить все локальные копии без открытия рабочей базы',
                           'backup verify: check every local backup without opening the live database'))
    p.add_argument('--counts', dest='backup_counts', action='count', default=0,
                   help=tr('backup verify --all: сравнить число личных списков, записей, профилей и расписаний без имён',
                           'backup verify --all: compare private lists, entries, profiles and schedules by count only'))
    p.add_argument('--backup-sha256', action='append', metavar='SHA256',
                   help=tr('backup preview/restore: выбрать копию по полному SHA-256 из backup verify --all --counts',
                           'backup preview/restore: select a file by its full SHA-256 from backup verify --all --counts'))
    p.add_argument('--pair-id', action='append', metavar='ID',
                   help=tr('backup verify-restore: сверить уже восстановленную папку --to-data с парой из '
                           'предпросмотра по --pair-id и --backup-sha256',
                           'backup verify-restore: compare an existing --to-data folder with the previewed '
                           'pair using --pair-id and --backup-sha256'))
    p.add_argument('--last-good', action='store_true',
                   help=tr('backup list/verify/preview/restore: найти последнюю исправную местную копию',
                           'backup list/verify/preview/restore: find the newest usable local backup'))
    p.add_argument('--before', action='append', metavar='YYYY-MM-DDTHH:MM:SSZ',
                   help=tr('backup --last-good: только копии, созданные строго до указанного времени UTC',
                           'backup --last-good: only consider backups created strictly before this UTC time'))
    p.add_argument('--confirm-restore', metavar='SHA256',
                   help=tr('backup restore --apply: хеш плана из предпросмотра',
                           'backup restore --apply: plan digest from the preview'))
    p.add_argument('--target', default='',
                   help=tr('backup retention: через запятую observations,results',
                           'backup retention: observations,results, comma separated'))
    p.add_argument('--retention-hours', dest='retention_hours', type=float, default=0,
                   help=tr('backup retention: удалять строки старше N часов',
                           'backup retention: delete rows older than N hours'))
    p.add_argument('--include-fresh', action='store_true',
                   help=tr('backup retention: удалять и ещё не истёкшие строки по возрасту',
                           'backup retention: delete rows that have not expired yet, by age'))
    p.add_argument('--protect-history', action='store_true',
                   help=tr('backup retention: только старые самостоятельные измерения в архиве, без связей',
                           'backup retention: only unreferenced measurements in the public archive'))
    p.add_argument('--keep-newest', type=int, default=0,
                   help=tr('backup retention: сохранить N самых свежих строк',
                           'backup retention: keep the N newest rows'))
    p.add_argument('--vacuum', action='store_true',
                   help=tr('backup retention: выполнить VACUUM после удаления',
                           'backup retention: run VACUUM after deleting'))
    p.add_argument('--keep-lock', action='store_true',
                   help=tr('backup cleanup: не удалять файл блокировки', 'backup cleanup: keep the lock file'))
    p.add_argument('--mapping', type=Path, default=None,
                   help=tr('backup rebind: JSON-файл вида {"старая ссылка": "новая ссылка"}',
                           'backup rebind: JSON file like {"old reference": "new reference"}'))

    # Management commands.  These are the user path to the modules the engine is
    # built on: an import, a source, a key, a pool, a schedule, a profile, a
    # preset, a backup, the country database state.  Without them those modules
    # would be reachable only from their own tests.
    p.add_argument('--collection', default='', help=tr('имя или id коллекции для сбора и проверки. По умолчанию публичная база',
                                                       'collection name or ID for collection and checks. Defaults to the public base'))
    p.add_argument('--name', default='', help=tr('своё имя объекта: коллекции, ключа, пула, расписания, профиля',
                                                 'your name for a collection, key, pool, schedule or profile'))
    p.add_argument('--permission', action='append', default=[],
                   help=tr('api-key create: право ключа; можно повторять (см. proxy-workbench api-key create --help)',
                           'api-key create: one permission of the key; may be repeated'))
    p.add_argument('--scope-collection', action='append', default=[],
                   help=tr('api-key create: коллекция в области видимости ключа',
                           'api-key create: a collection in the key scope'))
    p.add_argument('--key-id', default='', help=tr('api-key rotate/revoke/disable/enable/delete: id ключа',
                                                   'api-key rotate/revoke/disable/enable/delete: the key id'))
    p.add_argument('--admin-token', default=environ.get(ADMIN_KEY_ENV) or None,
                   help=tr('административный ключ для команд api-key/pool/schedule; '
                        'или переменная ' + ADMIN_KEY_ENV,
                        'administrator key for the api-key/pool/schedule commands; '
                        'or the ' + ADMIN_KEY_ENV + ' variable'))
    p.add_argument('--grace', type=float, default=0.0,
                   help=tr('api-key rotate: секунд, когда старый секрет ещё работает', 'api-key rotate: seconds the old secret still works'))
    p.add_argument('--ttl-days', dest='ttl_days', type=float, default=None,
                   help=tr('api-key create: срок жизни ключа, дней; 0 — без срока', 'api-key create: key lifetime in days; 0 = no expiry'))
    p.add_argument('--profile-id', dest='profile_id', default='',
                   help=tr('pool/profile: профиль проверки; по умолчанию активный', 'pool/profile: check profile; default is the active one'))
    p.add_argument('--profile-revision', dest='profile_revision', type=int, default=1,
                   help=tr('pool: ревизия профиля проверки', 'pool: check profile revision'))
    p.add_argument('--desired', type=int, default=0, help=tr('pool create: сколько прокси держать', 'pool create: how many proxies to keep'))
    p.add_argument('--reserve', type=int, default=0, help=tr('pool create: сколько держать в резерве', 'pool create: how many to keep in reserve'))
    p.add_argument('--minimum', type=int, default=0, help=tr('pool create: минимум, ниже которого пул пуст', 'pool create: the minimum below which the pool is empty'))
    p.add_argument('--interval', type=float, default=60.0, help=tr('schedule add/preview: интервал запуска, минут', 'schedule add/preview: interval in minutes'))
    p.add_argument('--timezone', default='UTC', help=tr('schedule add/preview: часовой пояс окна', 'schedule add/preview: timezone of the window'))
    p.add_argument('--window', default=None, help=tr('schedule add/preview: окно запуска ЧЧ:ММ-ЧЧ:ММ в --timezone', 'schedule add/preview: run window HH:MM-HH:MM in --timezone'))
    p.add_argument('--budget-requests', type=int, default=None, help=tr('schedule add/preview: потолок запросов в период', 'schedule add/preview: request ceiling per period'))
    p.add_argument('--budget-bytes', type=int, default=None, help=tr('schedule add/preview: потолок байтов в период', 'schedule add/preview: byte ceiling per period'))
    p.add_argument('--json', action='store_true', help=tr('вывести результат как JSON', 'print the result as JSON'))
    p.add_argument('--limit', type=int, default=0, help=tr(
        'сколько строк показать, 0 — все. Для schedule preview от 1 до 100 запусков, при 0 — 5 без записи',
        'rows to show, 0 = all. For schedule preview show 1–100 runs without saving, 0 = 5'))
    p.add_argument('--import-format', default='', choices=('', 'auto', 'txt', 'uri', 'csv', 'json', 'clash', 'singbox'),
                   help=tr('import: формат; clash и singbox читаются через адаптер подписки',
                           'import: format; clash and singbox are read through the subscription adapter'))
    p.add_argument('--merge', choices=['merge', 'replace'], default='merge',
                   help=tr('import: как применить список к выбранной коллекции', 'import: how to apply the list to the chosen collection'))
    p.add_argument('--allow-partial', action='store_true',
                   help=tr('import: принять список, часть строк которого отклонена', 'import: accept a list where some rows were rejected'))
    p.add_argument('--allow-private-endpoints', action='store_true',
                   help=tr('collect/import/test: ваш локальный список может называть имя хоста или непубличный адрес; '
                        'удалённые источники остаются строго публичными, а логин и пароль в URL не принимаются никогда',
                           'collect/import/test: your local list may name a hostname or a non-public address; remote '
                        'sources stay public-only, and credentials in a URL are never accepted'))
    p.add_argument('--commit', action='store_true', help=tr('import: применить предпросмотр', 'import: commit the preview'))
    p.add_argument('--count-what', choices=['endpoint', 'ip', 'exit'], default='endpoint',
                   help=tr('что считает --want: адреса, IP или подтверждённые выходные IP',
                           'what --want counts: endpoints, IPs or confirmed exit IPs'))
    p.add_argument('--deadline', type=float, default=None,
                   help=tr('общий срок задания, секунд; 0 — без общего срока', 'whole-run deadline in seconds; 0 = no global deadline'))
    p.add_argument('--max-requests', type=int, default=None,
                   help=tr('бюджет запросов на задание; 0 — без потолка', 'request budget for the run; 0 = no ceiling'))
    p.add_argument('--run-max-bytes', dest='run_max_bytes', type=int, default=None,
                   help=tr('бюджет байтов на задание; 0 — без потолка', 'byte budget for the run; 0 = no ceiling'))
    p.add_argument('--max-per-host', dest='max_per_host', type=int, default=None,
                   help=tr('лимит одновременных проверок одного узла, включая разные цели одного прокси '
                           '(по умолчанию 1, в конце очереди до 4 портов узла)',
                           'maximum simultaneous checks per host, including independent targets of one proxy '
                           '(default 1, up to 4 ports of a host at the end of the queue)'))
    p.add_argument('--min-host-interval', dest='min_host_interval', type=float, default=0.0,
                   help=tr('минимальная пауза между двумя проверками одного узла, секунд',
                           'minimum pause between two measurements of one host, seconds'))
    p.add_argument('--judge-concurrency', dest='judge_concurrency', type=int, default=2,
                   help=tr('одновременных обращений к judge и замеров скорости; это чужая служба',
                           'simultaneous judge requests and speed tests; it is somebody else’s service'))
    p.add_argument('--bench-items', type=int, default=2000,
                   help=tr('bench: адресов в синтетической фикстуре', 'bench: addresses in the synthetic fixture'))
    p.add_argument('--bench-n', dest='bench_n', type=int, default=20,
                   help=tr('bench: какого N достигать в замере', 'bench: which N to reach in the benchmark'))
    p.add_argument('--text', action='append', default=[],
                   help=tr('значение для проверки, например source redact URL; можно повторять',
                           'value to inspect, e.g. source redact URL; may be repeated'))
    p.add_argument('--include-secret', action='store_true',
                   help=tr('source redact: показать искомую строку, если она утёкла; по умолчанию только факт',
                           'source redact: show the searched string if it leaked; by default only the fact'))
    # source catalog.  `--sources` stays the flat URL list and still wins;
    # these are for the catalog half, which addresses a source by its stable id.
    p.add_argument('--id', default='', dest='id',
                   help=tr('source: идентификатор источника в каталоге', 'source: catalog source id'))
    p.add_argument('--set-id', dest='set_id', default='',
                   help=tr('source set: набор каталога', 'source set: catalog set id'))
    p.add_argument('--source-url', dest='source_url', default='',
                   help=tr('source add: URL своего списка', 'source add: URL of your own list'))
    p.add_argument('--source-name', default='',
                   help=tr('source add: своё имя списка', 'source add: name of your own list'))
    from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
    p.add_argument('--source-format', default='http', choices=list(source_catalog.USER_SOURCE_FORMATS),
                   help=tr('source add: формат списка', 'source add: list format'))
    p.add_argument('--source-query', default='', help=tr('source list: поиск', 'source list: search'))
    p.add_argument('--source-set', default='', help=tr('source list: набор', 'source list: set'))
    p.add_argument('--source-category', default='', help=tr('source list: категория', 'source list: category'))
    p.add_argument('--source-protocol', default='', help=tr('source list: протокол', 'source list: protocol'))
    p.add_argument('--source-format-filter', default='', help=tr('source list: формат', 'source list: format'))
    p.add_argument('--source-access', default='', help=tr('source list: доступ', 'source list: access'))
    p.add_argument('--source-state', default='', choices=('', *source_management.FILTER_STATES),
                   help=tr('source list: состояние', 'source list: state'))
    p.add_argument('--source-limit', type=int, default=None,
                   help=tr('source list: максимум строк', 'source list: maximum rows'))
    p.add_argument('--source-offset', type=int, default=0,
                   help=tr('source list: смещение', 'source list: offset'))
    p.add_argument('--path', type=Path, default=None,
                   help=tr('source update: файл нового каталога', 'source update: file of the new catalog'))
    p.add_argument('--shared', action='store_true',
                   help=tr('source exclude-scope: исключить и общие адреса, а не только уникальные',
                           'source exclude-scope: exclude shared addresses too, not only exclusive ones'))
    p.add_argument('--query', dest='query', default='',
                   help=tr('source list: фильтр каталога (имя, набор, категория, формат, состояние)',
                           'source list: catalog filter (name, set, category, format, state)'))
    # F21: the comparison.  Without a window a comparison is not a comparison,
    # so the window and the admission threshold are named here rather than
    # defaulted to something that would silently widen the question.
    p.add_argument('--suppliers', default='',
                   help=tr('source compare: два своих поставщика через запятую — сравнение на одинаковых условиях',
                           'source compare: two of your own suppliers, comma separated — one comparison, identical terms'))
    p.add_argument('--cohorts', default='',
                   help=tr('source compare: окна "start:end,start:end" (unix seconds) для сравнения когорт',
                           'source compare: "start:end,start:end" windows (unix seconds) to compare cohorts'))
    p.add_argument('--since', default='',
                   help=tr('source compare: начало окна измерений (unix seconds); по умолчанию — все наблюдения',
                           'source compare: start of the measurement window (unix seconds); all observations by default'))
    p.add_argument('--until', default='',
                   help=tr('source compare: конец окна измерений (unix seconds)', 'source compare: end of the measurement window (unix seconds)'))
    p.add_argument('--family-jaccard', dest='family_jaccard', default='',
                   help=tr('source compare: порог jaccard, по которому два источника считаются одним семейством',
                           'source compare: the jaccard threshold at which two sources are one family'))
    p.add_argument('--sample-floor', dest='sample_floor', default='',
                   help=tr('source compare: сколько conclusive измерений нужно, чтобы выборка считалась достаточной',
                           'source compare: conclusive measurements a sample needs before it is called sufficient'))
    p.add_argument('--survival', action='store_true',
                   help=tr('source compare: кривая выживания по окнам, с отметкой «не проверено»',
                           'source compare: the survival curve across windows, with censoring kept visible'))
    p.add_argument('--survival-windows', dest='survival_windows', type=int, default=0,
                   help=tr('source compare: на сколько окон делить период для кривой выживания; 0 — три',
                           'source compare: how many windows to split the survival period into; 0 = three'))
    return p


def _check_arguments(p, argv):
    from proxy_workbench.proxies.checks.engine import tr

    # Pre-populate these options so even an explicit value equal to a default
    # is distinguishable from the absence of an override.
    fields = ('timeout', 'workers', 'max_bytes', 'rate', 'request_profile')
    args = p.parse_intermixed_args(argv, argparse.Namespace(**dict.fromkeys(fields)))
    if args.backup_counts and (args.backup_counts != 1 or not args.verify_all):
        p.reject(tr('Используйте backup verify --all --counts.', 'Use backup verify --all --counts.'))
    if args.pair_id is not None or (args.command == 'backup' and args.items[:1] == ['verify-restore']):
        import re

        flags = [value.partition('=')[0] for value in argv if value.startswith('--')]
        required = {'--backup-sha256', '--pair-id', '--to-data'}
        if (args.command != 'backup' or args.items != ['verify-restore']
                or not required <= set(flags) <= required | {'--data', '--json'}
                or len(flags) != len(set(flags))
                or any(not value.strip() or '://' in value or value in ('--to-data=', '--data=') for value in argv)
                or not all(values and len(values) == 1 and re.fullmatch('[0-9a-fA-F]{64}', values[0])
                           for values in (args.backup_sha256, args.pair_id))):
            p.reject(tr('Для сверки укажите backup verify-restore --backup-sha256 SHA256 --pair-id ID --to-data ПАПКА.',
                        'Use backup verify-restore --backup-sha256 SHA256 --pair-id ID --to-data FOLDER.'))
        args.backup_sha256 = args.backup_sha256[0].lower()
        args.pair_id = args.pair_id[0].lower()
        args.last_good = True
    elif args.backup_sha256 is not None:
        import re

        if (args.command != 'backup' or args.items not in (['preview'], ['restore'])
                or args.verify_all or args.last_good or args.before is not None
                or args.protect_history or args.vacuum or args.keep_lock or args.mapping is not None
                or len(args.backup_sha256) != 1 or not re.fullmatch('[0-9a-fA-F]{64}', args.backup_sha256[0])):
            p.reject(tr('Укажите один полный --backup-sha256 для backup preview или restore без --last-good.',
                        'Supply one full --backup-sha256 for backup preview or restore without --last-good.'))
        args.backup_sha256 = args.backup_sha256[0].lower()
        # Route through standalone recovery before any workspace initialization.
        args.last_good = True
    if args.verify_all:
        if (args.verify_all != 1 or args.command != 'backup' or args.items != ['verify']
                or args.last_good or args.before is not None or args.apply or args.to_data is not None
                or args.confirm_restore is not None or args.protect_history or args.vacuum
                or args.keep_lock or args.mapping is not None):
            p.reject(tr('Используйте backup verify --all без параметров восстановления или очистки.',
                        'Use backup verify --all without restore or cleanup options.'))
        # Use the standalone recovery path before CLI workspace initialization.
        args.last_good = True
    if args.before is not None:
        from datetime import datetime, UTC

        if args.command != 'backup' or not args.last_good:
            p.reject(tr('Для --before укажите backup --last-good.',
                        '--before requires backup --last-good.'))
        try:
            stamp, = args.before
            instant = datetime.fromisoformat(stamp)
            if instant.tzinfo != UTC or instant.isoformat(timespec='seconds').replace('+00:00', 'Z') != stamp:
                raise ValueError
            args.before = instant
        except ValueError:
            p.reject(tr('Укажите --before один раз в формате UTC YYYY-MM-DDTHH:MM:SSZ.',
                        'Supply --before once in UTC format YYYY-MM-DDTHH:MM:SSZ.'))
    if args.command != 'backup' and (args.last_good or args.confirm_restore is not None):
        p.reject(tr('--last-good и --confirm-restore доступны только для backup.',
                    '--last-good and --confirm-restore require backup.'))
    flags = ('region_preset', 'region_key', 'region_revision', 'confirm_region')
    if not any(hasattr(args, name) for name in flags):
        for name in fields:
            if getattr(args, name) is None:
                setattr(args, name, p.get_default(name))
        return args
    if args.command not in ('scan', 'test', 'run') or not all(hasattr(args, name) for name in flags):
        p.reject(tr('Для test, scan или run укажите все параметры', 'For test, scan or run supply all of')
                + ' --region-preset CC --region-key HEX --region-revision N --confirm-region')
    if any(getattr(args, name) is not None for name in fields):
        p.reject(tr('Нельзя совмещать набор с явными параметрами проверки.',
                   'A region preset cannot be combined with explicit check settings.')
                + ' (--workers, --timeout, --rate, --max-bytes, --request-profile)')
    from proxy_workbench.base import i18n
    from proxy_workbench.sites.regions import presets as region_presets
    try:
        selected = region_presets.select(args.data, args.region_preset, args.region_key,
                                         confirmed=args.confirm_region, language=i18n.LANG)
    except region_presets.PresetError as exc:
        p.reject(tr('Проверьте подпись и срок действия набора.', 'Check the preset signature and expiration.')
                + ' (' + exc.code + ')')
    if args.region_revision != selected['revision']:
        p.reject(tr('Ревизия изменилась. Сначала просмотрите новый набор.',
                   'Revision changed. Review the new preset first.'))
    for name in fields:
        setattr(args, name, selected['options'][name])
    return args
