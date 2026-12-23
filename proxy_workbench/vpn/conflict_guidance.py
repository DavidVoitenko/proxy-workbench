"""Bilingual observations, explanations and next steps for VPN conflict reports.

This catalog is shared by the CLI and the UI. It needs no route export or
local settings to look up a finding or explain an input error.
"""
from __future__ import annotations

from proxy_workbench.base import i18n


_TEXT = {
    'plan_missing': (
        ('План установки не передан; проверки выполнены для полного туннеля без решения по IPv6.',
         'No installation plan was supplied; checks assume a full tunnel with no IPv6 decision.'),
        ('Добавьте раздел plan в конверт v1, чтобы проверить ваш реальный план.',
         'Add a plan section to an envelope v1 to check your actual plan.')),
    'default_absent': (
        ('В выгрузке нет маршрута по умолчанию для IPv{f}.',
         'The export has no IPv{f} default route.'),
        ('Убедитесь, что выгрузка полная и сделана при подключённой сети.',
         'Make sure the export is complete and was taken while the network was connected.')),
    'split_default': (
        ('Интерфейсов с парой маршрутов /1, перекрывающей маршрут по умолчанию IPv{f}: {n}.',
         'Interfaces with a /1 route pair overriding the IPv{f} default: {n}.'),
        ('Пара /1 выигрывает у любого маршрута /0. Отключите другой клиент на время установки '
         'или согласуйте, какой из туннелей будет основным.',
         'A /1 pair wins over any /0 route. Disconnect the other client while installing '
         'or decide which tunnel should be primary.')),
    'half_split': (
        ('Интерфейсов только с одной половиной /1 для IPv{f}: {n}.',
         'Interfaces with only one /1 half for IPv{f}: {n}.'),
        ('Половина адресов уходит другим путём. Проверьте, не осталась ли выгрузка неполной '
         'и не сбоит ли другой клиент.',
         'Half of the address space takes another path. Check whether the export is incomplete '
         'or another client is misbehaving.')),
    'multiple_defaults': (
        ('Интерфейсов с собственным маршрутом по умолчанию IPv{f}: {n}.',
         'Interfaces with their own IPv{f} default route: {n}.'),
        ('Это бывает при нескольких подключениях или при другом VPN. Перед установкой оставьте '
         'один основной путь или проверьте метрики.',
         'This happens with several uplinks or another VPN. Keep one primary path or check the '
         'metrics before installing.')),
    'metric_tie': (
        ('Маршрутов по умолчанию IPv{f} с одинаковой наименьшей метрикой: {n}.',
         'IPv{f} default routes sharing the lowest metric: {n}.'),
        ('Выбор пути неоднозначен. Задайте разные метрики штатными настройками ОС.',
         'Path selection is ambiguous. Assign different metrics in the OS network settings.')),
    'metric_unknown': (
        ('Метрики маршрутов по умолчанию IPv{f} в выгрузке отсутствуют.',
         'The export has no metrics for the IPv{f} default routes.'),
        ('Приоритет путей по этой выгрузке не определить.',
         'Path priority cannot be determined from this export.')),
    'tunnel_capture': (
        ('Интерфейсов, которые по устройству маршрутов похожи на туннель и забирают весь трафик IPv{f}: {n}.',
         'Interfaces that look like a tunnel by route structure and capture all IPv{f} traffic: {n}.'),
        ('Возможно, активен другой VPN. Имя адаптера не используется как доказательство. '
         'Проверьте вручную и отключите другой клиент перед включением полного туннеля.',
         'Another VPN may be active. Adapter names are not used as evidence. Check manually and '
         'disconnect the other client before enabling the full tunnel.')),
    'declared_capture': (
        ('Интерфейсов, отмеченных владельцем как туннель и забирающих весь трафик IPv{f}: {n}.',
         'Interfaces declared by the owner as a tunnel and capturing all IPv{f} traffic: {n}.'),
        ('Отключите этот туннель или выберите режим без полного туннеля.',
         'Disconnect that tunnel or choose a mode without a full tunnel.')),
    'competing_tunnels': (
        ('Туннельных интерфейсов, одновременно претендующих на весь трафик IPv{f}: {n}.',
         'Tunnel interfaces simultaneously claiming all IPv{f} traffic: {n}.'),
        ('Два захвата маршрута по умолчанию ведут к непредсказуемому пути. Оставьте один.',
         'Two default captures make the path unpredictable. Keep only one.')),
    'declared_split': (
        ('Интерфейсов, отмеченных как туннель, без захвата всего трафика IPv{f}: {n}.',
         'Interfaces declared as a tunnel without capturing all IPv{f} traffic: {n}.'),
        ('Раздельный туннель другого клиента может пересекаться с вашими подсетями.',
         'The split tunnel of another client may overlap with your prefixes.')),
    'blocking_default': (
        ('Блокирующих маршрутов по умолчанию IPv{f}: {n}.',
         'Blocking IPv{f} default routes: {n}.'),
        ('Похоже на аварийный выключатель другого клиента. Отключите его штатно перед установкой.',
         'This looks like another client\'s kill switch. Turn it off through that client before installing.')),
    'policy_default': (
        ('Маршрутов по умолчанию IPv{f} в дополнительных таблицах: {n}.',
         'IPv{f} default routes in additional tables: {n}.'),
        ('Без выгрузки `ip rule` неизвестно, применяются ли они. Добавьте её для проверки вручную.',
         'Without an `ip rule` export it is unknown whether they apply. Review it manually.')),
    'policy_rules_missing': (
        ('Правила выбора таблиц маршрутизации не переданы.',
         'Routing policy rules were not supplied.'),
        ('Вывод по дополнительным таблицам предварительный.',
         'Conclusions about additional tables are preliminary.')),
    'pinned_hosts': (
        ('Маршрутов к отдельным адресам через шлюз при наличии туннельного захвата: {n}.',
         'Host routes through a gateway while a tunnel capture exists: {n}.'),
        ('Так часто закрепляют адрес сервера другого VPN. Это предположение, а не факт.',
         'This is a common way to pin another VPN server address. It is an assumption, not a fact.')),
    'duplicate_prefixes': (
        ('Одинаковых подсетей на разных интерфейсах: {n}.',
         'Identical prefixes on different interfaces: {n}.'),
        ('Адреса в этих подсетях могут уйти не тем путём. Измените подсеть VPN или локальной сети.',
         'Addresses in these prefixes may take the wrong path. Change the VPN or local subnet.')),
    'overlapping_prefixes': (
        ('Подсетей, частично перекрытых более узким маршрутом другого интерфейса: {n}.',
         'Prefixes partly covered by a narrower route of another interface: {n}.'),
        ('Часть локальной сети может стать недоступной. Сверьте адресацию сетей.',
         'Part of a local network may become unreachable. Review the address plans.')),
    'ipv6_routes_missing': (
        ('В выгрузке нет маршрутов IPv6.',
         'The export contains no IPv6 routes.'),
        ('Добавьте выгрузку IPv6 или учтите, что путь IPv6 не проверен.',
         'Add the IPv6 export or treat the IPv6 path as unverified.')),
    'ipv6_plan_unknown': (
        ('Есть маршрут по умолчанию IPv6, но план не определяет обработку IPv6.',
         'An IPv6 default route exists, but the plan has no IPv6 decision.'),
        ('Трафик IPv6 может идти мимо туннеля только для IPv4. Выберите в плане tunnel или block.',
         'IPv6 traffic may bypass an IPv4-only tunnel. Choose tunnel or block in the plan.')),
    'ipv6_bypass_planned': (
        ('План оставляет IPv6 вне полного туннеля при наличии маршрута по умолчанию IPv6.',
         'The plan leaves IPv6 outside the full tunnel while an IPv6 default route exists.'),
        ('Убедитесь, что это осознанный выбор.',
         'Make sure this is intentional.')),
    'planned_prefix_overlap': (
        ('Запланированных подсетей, пересекающихся с существующими маршрутами: {n}.',
         'Planned prefixes overlapping existing routes: {n}.'),
        ('Выберите для туннеля свободную подсеть.',
         'Choose a free prefix for the tunnel.')),
    'system_proxy_missing': (
        ('Настройки системного прокси не переданы.',
         'System proxy settings were not supplied.'),
        ('Добавьте раздел system_proxy, чтобы проверить их.',
         'Add a system_proxy section to check them.')),
    'system_proxy_auto': (
        ('Включена автоматическая настройка системного прокси.',
         'Automatic system proxy configuration is enabled.'),
        ('Сценарий автонастройки нельзя оценить офлайн. Проверьте его вручную.',
         'An auto-configuration script cannot be evaluated offline. Review it manually.')),
    'system_proxy_remote': (
        ('Системный прокси указывает на внешний узел: {n}.',
         'The system proxy points to an external host: {n}.'),
        ('Приложения, учитывающие системный прокси, будут выходить через него, а не только через туннель.',
         'Applications that honour the system proxy will exit through it, not only through the tunnel.')),
    'system_proxy_local_other': (
        ('Системный прокси указывает на локальный порт вне плана Workbench: {n}.',
         'The system proxy points to a local port outside the Workbench plan: {n}.'),
        ('Возможно, трафик перехватывает другой локальный клиент. Владелец порта не установлен.',
         'Another local client may intercept traffic. Port ownership is unverified.')),
    'system_proxy_workbench_port': (
        ('Системный прокси указывает на запланированный порт шлюза Workbench: {n}.',
         'The system proxy points to the planned Workbench gateway port: {n}.'),
        ('Владелец порта не установлен; убедитесь, что это ваш шлюз.',
         'Port ownership is unverified; make sure it is your gateway.')),
    'system_proxy_port_clash': (
        ('Системный прокси указывает на порт, запланированный для другой службы Workbench: {n}.',
         'The system proxy points to a port planned for another Workbench service: {n}.'),
        ('Назначьте разные порты, иначе прокси-запросы попадут не в шлюз.',
         'Use different ports, otherwise proxy requests reach the wrong service.')),
    'local_port_duplicate': (
        ('Один номер порта запланирован для нескольких служб: {n}.',
         'One port number is planned for several services: {n}.'),
        ('Укажите разные порты.', 'Choose different ports.')),
    'saved_port_conflict': (
        ('Конфликтов запланированных портов с сохранёнными настройками: {n}.',
         'Planned port conflicts with saved settings: {n}.'),
        ('Подробности: proxy-workbench doctor --port-details.',
         'Details: proxy-workbench doctor --port-details.')),
}


# ---------------------------------------------------------------- guidance
#
# Constant, reviewed texts only: no input text, interface name, address, host
# or path is ever inserted. The only substitution is the address family
# number in the per-family codes. The UI uses ``guidance_catalog()``.

LANGUAGES = ('ru', 'en')

CATEGORIES = ('other_vpn', 'default_route', 'address_overlap', 'ipv6', 'system_proxy', 'local_ports',
              'missing_data', 'input')
CATEGORY_TITLES = {
    'other_vpn': ('Другой VPN или туннель', 'Another VPN or tunnel'),
    'default_route': ('Маршрут по умолчанию', 'Default route'),
    'address_overlap': ('Пересечение подсетей', 'Overlapping subnets'),
    'ipv6': ('Путь IPv6', 'IPv6 path'),
    'system_proxy': ('Системный прокси', 'System proxy'),
    'local_ports': ('Локальные порты', 'Local ports'),
    'missing_data': ('Недостаточно данных', 'Missing data'),
    'input': ('Файл диагностики', 'Diagnostic file'),
}

_S_RECHECK = ('Сохраните выгрузку заново и повторите проверку.',
              'Save a new export and run this check again.')
_S_RERUN = ('Повторите проверку с исправленным планом.', 'Run the check again with the corrected plan.')
_S_REEXPORT = ('Сохраните выгрузку заново штатной командой ОС и не правьте её вручную (см. подсказку для вашей ОС).',
               'Save the export again with the standard OS command and do not edit it by hand '
               '(see the hint for your OS).')
_S_CORPORATE = ('Рабочий или корпоративный VPN не отключайте без согласия администратора.',
                'Do not disconnect a work or corporate VPN without the administrator\'s consent.')
_S_PRIMARY = ('Решите, какой туннель будет основным. Если Workbench, завершите сеанс другого клиента его '
              'собственной кнопкой «Отключить», а не удалением маршрутов вручную.',
              'Decide which tunnel should be primary. If it is Workbench, end the other client\'s session with '
              'its own Disconnect button instead of deleting routes by hand.')
_S_LINE = ('Откройте файл и посмотрите строку с указанным номером: её содержимое в отчёт не выводится.',
           'Open the file and look at the line with the given number; its content is not shown in the report.')
_S_FORMAT = ('Если форма файла определилась неверно, укажите её явно флагом --format.',
             'If the file form was detected wrongly, set it explicitly with --format.')
_S_DOCS = ('Сверьте конверт v1 с описанием в docs/vpn/vpn-conflicts.md.',
           'Compare the envelope v1 with docs/vpn/vpn-conflicts.md.')

# Hints that depend on the OS of the export. Keys are referenced by the guides below.
OS_HINTS = {
    'vpn_settings': {
        'windows': ('Windows: активные VPN-подключения видны в «Параметры → Сеть и Интернет → VPN»; '
                    'сторонний клиент отключайте в его собственном окне.',
                    'Windows: active VPN connections are listed in Settings → Network & Internet → VPN; '
                    'disconnect a third-party client in its own window.'),
        'macos': ('macOS: активные VPN-подключения видны в «Системные настройки → VPN»; '
                  'сторонний клиент отключайте в его собственном меню.',
                  'macOS: active VPN connections are listed in System Settings → VPN; '
                  'disconnect a third-party client from its own menu.'),
        'linux': ('Linux: активные подключения показывают `nmcli connection show --active` или окно настроек '
                  'сети; отключайте подключение там же или в его собственном клиенте.',
                  'Linux: `nmcli connection show --active` or the network settings window lists active '
                  'connections; disconnect one there or in its own client.'),
    },
    'metric_settings': {
        'windows': ('Windows: метрика задаётся в свойствах адаптера: IP версии 4 или 6 → Дополнительно → '
                    'Метрика интерфейса.',
                    'Windows: set the metric in the adapter properties: Internet Protocol Version 4 or 6 → '
                    'Advanced → Interface metric.'),
        'macos': ('macOS: порядок подключений задаётся в «Системные настройки → Сеть → … → Задать порядок служб».',
                  'macOS: set the connection order in System Settings → Network → … → Set Service Order.'),
        'linux': ('Linux: метрику подключения NetworkManager задают параметрами ipv4.route-metric '
                  'и ipv6.route-metric.',
                  'Linux: set the metric of a NetworkManager connection with ipv4.route-metric '
                  'and ipv6.route-metric.'),
    },
    'proxy_settings': {
        'windows': ('Windows: «Параметры → Сеть и Интернет → Прокси».',
                    'Windows: Settings → Network & Internet → Proxy.'),
        'macos': ('macOS: «Системные настройки → Сеть → подключение → Подробнее → Прокси».',
                  'macOS: System Settings → Network → your connection → Details → Proxies.'),
        'linux': ('Linux (GNOME): «Настройки → Сеть → Сетевой прокси».',
                  'Linux (GNOME): Settings → Network → Network Proxy.'),
    },
    'route_export': {
        'windows': ('Windows: сохраните вывод `route print` или `Get-NetRoute | ConvertTo-Json`.',
                    'Windows: save the output of `route print` or `Get-NetRoute | ConvertTo-Json`.'),
        'macos': ('macOS: сохраните вывод `netstat -rn`.', 'macOS: save the output of `netstat -rn`.'),
        'linux': ('Linux: сохраните `ip route show` и `ip -6 route show` под строками `# ipv4` и `# ipv6`.',
                  'Linux: save `ip route show` and `ip -6 route show` under `# ipv4` and `# ipv6` lines.'),
    },
    'ipv6_export': {
        'windows': ('Windows: `route print` уже содержит IPv6; для Get-NetRoute не фильтруйте семейство адресов.',
                    'Windows: `route print` already includes IPv6; do not filter Get-NetRoute by address family.'),
        'macos': ('macOS: вывод `netstat -rn` должен содержать раздел Internet6.',
                  'macOS: the `netstat -rn` output must include the Internet6 section.'),
        'linux': ('Linux: добавьте вывод `ip -6 route show` после строки `# ipv6`.',
                  'Linux: add the `ip -6 route show` output after a `# ipv6` line.'),
    },
    'proxy_export': {
        'windows': ('Windows: сохраните `reg query "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\'
                    'Internet Settings"`.',
                    'Windows: save `reg query "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\'
                    'Internet Settings"`.'),
        'macos': ('macOS: сохраните вывод `scutil --proxy`.', 'macOS: save the output of `scutil --proxy`.'),
        'linux': ('Linux (GNOME): сохраните `gsettings list-recursively org.gnome.system.proxy`.',
                  'Linux (GNOME): save `gsettings list-recursively org.gnome.system.proxy`.'),
    },
    'policy_rules': {
        'linux': ('Linux: сохраните `ip rule show` и `ip -6 rule show` и просмотрите правила вручную.',
                  'Linux: save `ip rule show` and `ip -6 rule show` and review the rules manually.'),
    },
}

# key -> (category, title, cause, steps, os hint). Keys match ``_TEXT``; "{f}" is the family number.
_GUIDES = {
    'split_default': ('other_vpn', (
        'Другой туннель забирает весь трафик IPv{f} парой маршрутов /1',
        'Another tunnel captures all IPv{f} traffic with a /1 route pair'), (
        'Два маршрута /1 вместе покрывают все адреса и всегда выигрывают у обычного маршрута по умолчанию. '
        'Так работают многие VPN-клиенты. Второй полный туннель будет бороться с ним за тот же трафик.',
        'Two /1 routes together cover every address and always win over a normal default route. Many VPN '
        'clients work this way. A second full tunnel would compete with it for the same traffic.'), (
        ('Узнайте, какое приложение сейчас подключено к VPN: обычно это видно по его значку или окну.',
         'Find out which application is connected to a VPN right now; its icon or window usually shows this.'),
        _S_PRIMARY, _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'half_split': ('other_vpn', (
        'Только половина адресов IPv{f} направлена на отдельный интерфейс',
        'Only half of the IPv{f} address space goes to a separate interface'), (
        'Туннель обычно ставит два маршрута /1. Если виден один, выгрузку могли сделать в момент подключения '
        'или отключения другого клиента, либо этот клиент работает неправильно.',
        'A tunnel normally adds two /1 routes. If only one is visible, the export may have been taken while '
        'another client was connecting or disconnecting, or that client is misbehaving.'), (
        ('Дождитесь, пока другой клиент полностью подключится или отключится.',
         'Wait until the other client has fully connected or disconnected.'),
        ('Если половина маршрута остаётся, перезапустите этот клиент штатно или обратитесь в его поддержку.',
         'If the half route remains, restart that client normally or contact its support.'),
        _S_RECHECK), 'vpn_settings'),
    'multiple_defaults': ('default_route', (
        'Несколько интерфейсов имеют свой маршрут по умолчанию IPv{f}',
        'Several interfaces have their own IPv{f} default route'), (
        'Так бывает при одновременных Wi-Fi и кабеле, мобильном модеме или другом VPN. Путь выбирают метрики, '
        'и после установки туннеля выбор может измениться.',
        'This happens with Wi-Fi and cable at the same time, a mobile modem or another VPN. Metrics choose '
        'the path, and the choice may change after the tunnel is installed.'), (
        ('Оставьте на время установки одно основное подключение к сети.',
         'Keep one primary network connection while installing.'),
        ('Если нужны оба подключения, задайте им разные метрики в настройках ОС.',
         'If you need both connections, give them different metrics in the OS settings.'),
        _S_RECHECK), 'metric_settings'),
    'metric_tie': ('default_route', (
        'У маршрутов по умолчанию IPv{f} одинаковая метрика',
        'IPv{f} default routes share the same metric'), (
        'При равной метрике система может выбирать путь произвольно или делить трафик между путями, '
        'поэтому соединения через туннель становятся непредсказуемыми.',
        'With equal metrics the system may pick a path arbitrarily or spread traffic across paths, '
        'so connections through the tunnel become unpredictable.'), (
        ('Задайте основному подключению меньшую метрику, чем запасному, в настройках ОС.',
         'Give the primary connection a lower metric than the backup one in the OS settings.'),
        _S_RECHECK), 'metric_settings'),
    'metric_unknown': ('missing_data', (
        'В выгрузке нет метрик маршрутов по умолчанию IPv{f}',
        'The export has no metrics for the IPv{f} default routes'), (
        'Без метрик нельзя понять, какой из нескольких путей используется первым.',
        'Without metrics it is impossible to tell which of several paths is used first.'), (
        ('Сохраните выгрузку полной командой ОС, которая показывает метрики.',
         'Save the export with the full OS command that shows metrics.'),
        _S_RECHECK), 'route_export'),
    'tunnel_capture': ('other_vpn', (
        'Похоже, другой туннель забирает весь трафик IPv{f}',
        'Another tunnel appears to capture all IPv{f} traffic'), (
        'Устройство маршрутов похоже на работающий VPN: путь по умолчанию без шлюза, пара /1 или весь '
        'глобальный IPv6. Это предположение: PPPoE и некоторые мобильные модемы выглядят так же. '
        'Имя адаптера не учитывается.',
        'The route layout resembles an active VPN: a default path without a gateway, a /1 pair or the whole '
        'global IPv6 range. This is an assumption: PPPoE and some mobile modems look the same. '
        'Adapter names are not used.'), (
        ('Проверьте, подключён ли сейчас другой VPN-клиент или рабочий доступ.',
         'Check whether another VPN client or work access is connected right now.'),
        _S_PRIMARY, _S_CORPORATE,
        ('Если это ваше обычное подключение (PPPoE, модем), отметьте интерфейс как physical в разделе '
         'interfaces конверта v1.',
         'If it is your normal connection (PPPoE, modem), mark the interface as physical in the interfaces '
         'section of an envelope v1.'),
        _S_RECHECK), 'vpn_settings'),
    'declared_capture': ('other_vpn', (
        'Отмеченный вами туннель забирает весь трафик IPv{f}',
        'A tunnel you declared captures all IPv{f} traffic'), (
        'Вы указали, что этот интерфейс — туннель, и он уже держит маршрут по умолчанию. '
        'Второй полный туннель вступит с ним в конфликт.',
        'You declared this interface a tunnel, and it already holds the default route. '
        'A second full tunnel would conflict with it.'), (
        ('Завершите сеанс этого туннеля в его приложении на время установки и работы Workbench.',
         'End that tunnel\'s session in its own application while installing and using Workbench.'),
        ('Либо выберите в плане режим без полного туннеля (full_tunnel: false) и только нужные подсети.',
         'Or choose a plan without a full tunnel (full_tunnel: false) and only the subnets you need.'),
        _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'competing_tunnels': ('other_vpn', (
        'Несколько туннелей одновременно претендуют на весь трафик IPv{f}',
        'Several tunnels claim all IPv{f} traffic at once'), (
        'Когда два туннеля одновременно ставят маршрут по умолчанию, путь пакетов зависит от порядка '
        'подключения и метрик: возможны обрывы и трафик мимо нужного туннеля.',
        'When two tunnels set a default route at once, the packet path depends on connection order and '
        'metrics: connections may drop or traffic may miss the intended tunnel.'), (
        ('Оставьте подключённым только один туннель.', 'Keep only one tunnel connected.'),
        _S_PRIMARY, _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'declared_split': ('other_vpn', (
        'Отмеченный вами туннель работает в раздельном режиме IPv{f}',
        'A tunnel you declared works in split mode for IPv{f}'), (
        'Этот туннель забирает только часть адресов. Полному туннелю он напрямую не мешает, '
        'но его подсети могут совпасть с вашими.',
        'This tunnel takes only some addresses. It does not block a full tunnel directly, '
        'but its subnets may coincide with yours.'), (
        ('Укажите в plan.prefixes подсети, которые планируете использовать: проверка покажет совпадения.',
         'List the subnets you plan to use in plan.prefixes; the check will show any overlap.'),
        ('Если оба туннеля нужны одновременно, согласуйте с администратором другого туннеля '
         'непересекающиеся подсети.',
         'If you need both tunnels at once, agree on non-overlapping subnets with the administrator '
         'of the other tunnel.')), None),
    'blocking_default': ('other_vpn', (
        'Блокирующий маршрут по умолчанию IPv{f}',
        'A blocking IPv{f} default route is present'), (
        'Такой маршрут обычно ставит защита от утечек другого VPN-клиента. Пока он есть, '
        'трафик нового туннеля может не пройти.',
        'Such a route is usually set by another VPN client\'s leak protection. While it exists, '
        'traffic of the new tunnel may not pass.'), (
        ('Не удаляйте этот маршрут вручную: он защищает соединение другого клиента.',
         'Do not delete this route by hand: it protects the other client\'s connection.'),
        ('Решите, какой клиент будет основным. Если Workbench, сначала штатно завершите работу другого '
         'клиента в его приложении и только потом устанавливайте Workbench.',
         'Decide which client should be primary. If it is Workbench, first close the other client normally '
         'in its own application and only then install Workbench.'),
        _S_CORPORATE, _S_RECHECK), 'vpn_settings'),
    'policy_default': ('default_route', (
        'Маршрут по умолчанию IPv{f} в дополнительной таблице маршрутизации',
        'IPv{f} default route in an additional routing table'), (
        'Дополнительные таблицы применяются по правилам выбора таблиц. Их используют WireGuard и другие '
        'клиенты; без правил нельзя сказать, какой трафик туда попадает.',
        'Additional tables apply through routing policy rules. WireGuard and other clients use them; '
        'without the rules it is impossible to say which traffic goes there.'), (
        ('Проверьте, работает ли сейчас клиент, использующий отдельные таблицы маршрутизации.',
         'Check whether a client that uses separate routing tables is running now.'),
        ('Сверьте правила вручную: эта проверка их не читает.',
         'Review the rules manually: this check does not read them.')), 'policy_rules'),
    'policy_rules_missing': ('missing_data', (
        'Правила выбора таблиц маршрутизации не переданы',
        'Routing policy rules were not supplied'), (
        'Вывод о дополнительных таблицах IPv{f} предварительный: без правил неизвестно, применяются ли они.',
        'The conclusion about additional IPv{f} tables is preliminary: without the rules it is unknown '
        'whether they apply.'), (
        ('Сохраните правила и просмотрите их вручную вместе с этим отчётом.',
         'Save the rules and review them manually together with this report.'),), 'policy_rules'),
    'pinned_hosts': ('other_vpn', (
        'Отдельные адреса IPv{f} закреплены за обычным шлюзом',
        'Individual IPv{f} addresses are pinned to the regular gateway'), (
        'Работающий VPN обычно направляет адрес своего сервера мимо туннеля. Рядом с туннельным захватом '
        'это ещё один признак другого VPN. Это предположение, а не факт.',
        'An active VPN usually routes its own server address around the tunnel. Next to a tunnel capture '
        'this is one more sign of another VPN. It is an assumption, not a fact.'), (
        ('Отдельно ничего делать не нужно: такие маршруты исчезают, когда другой клиент штатно отключается.',
         'No separate action is needed: such routes disappear when the other client disconnects normally.'),
        ('Не удаляйте их вручную, пока другой клиент подключён.',
         'Do not delete them by hand while the other client is connected.')), None),
    'duplicate_prefixes': ('address_overlap', (
        'Одна и та же подсеть IPv{f} есть на разных интерфейсах',
        'The same IPv{f} subnet exists on different interfaces'), (
        'Если одна подсеть доступна через два интерфейса, адреса из неё могут уходить не тем путём, '
        'например в туннель вместо локальной сети.',
        'When the same subnet is reachable through two interfaces, its addresses may take the wrong path, '
        'for example into a tunnel instead of the local network.'), (
        ('Выясните, какое подключение добавило вторую копию подсети: обычно это другой VPN или виртуальная '
         'машина.',
         'Find out which connection added the second copy of the subnet: usually another VPN or a virtual '
         'machine.'),
        ('Для своего туннеля выберите частную подсеть, которой нет в выгрузке.',
         'For your tunnel, choose a private subnet that does not appear in the export.'),
        _S_RECHECK), None),
    'overlapping_prefixes': ('address_overlap', (
        'Подсеть IPv{f} частично перекрыта более узким маршрутом другого интерфейса',
        'An IPv{f} subnet is partly covered by a narrower route of another interface'), (
        'Более узкий маршрут всегда выигрывает, поэтому часть адресов сети уйдёт на другой интерфейс, '
        'и устройства в этой части сети могут стать недоступны.',
        'A narrower route always wins, so part of the network goes to another interface, and devices '
        'in that part may become unreachable.'), (
        ('Сверьте адресацию локальной сети, виртуальных машин и других туннелей.',
         'Compare the address plans of the local network, virtual machines and other tunnels.'),
        ('Если перекрытие создаёт туннель, выберите для него подсеть вне локальной сети.',
         'If a tunnel creates the overlap, choose a subnet outside the local network for it.'),
        _S_RECHECK), None),
    'planned_prefix_overlap': ('address_overlap', (
        'Запланированная подсеть туннеля IPv{f} уже используется',
        'A planned IPv{f} tunnel subnet is already in use'), (
        'Подсеть из плана пересекается с существующим маршрутом. После установки часть локальной сети '
        'или другого туннеля может стать недоступной.',
        'A subnet from the plan overlaps an existing route. After installing, part of the local network '
        'or another tunnel may become unreachable.'), (
        ('Выберите в плане другую частную подсеть, которой нет в выгрузке маршрутов.',
         'Choose another private subnet in the plan that does not appear in the route export.'),
        ('Не меняйте адресацию чужой сети ради туннеля без согласия её владельца.',
         'Do not renumber someone else\'s network for the tunnel without its owner\'s consent.'),
        _S_RERUN), None),
    'default_absent': ('default_route', (
        'Нет маршрута по умолчанию IPv{f}',
        'No IPv{f} default route'), (
        'Без маршрута по умолчанию трафик IPv{f} не уходит в интернет. Обычно выгрузка сделана без '
        'подключения к сети или неполная.',
        'Without a default route IPv{f} traffic does not reach the internet. Usually the export was taken '
        'while disconnected or is incomplete.'), (
        ('Подключитесь к сети и сохраните полную выгрузку заново.',
         'Connect to the network and save a complete export again.'),
        ('Если в вашей сети нет IPv6, сведение об IPv6 можно оставить без действий.',
         'If your network has no IPv6, a note about IPv6 needs no action.')), 'route_export'),
    'ipv6_routes_missing': ('missing_data', (
        'Маршруты IPv6 не переданы', 'No IPv6 routes were supplied'), (
        'Без маршрутов IPv6 нельзя проверить, не пойдёт ли трафик IPv6 мимо туннеля.',
        'Without IPv6 routes it is impossible to check whether IPv6 traffic would go outside the tunnel.'), (
        ('Добавьте в выгрузку раздел IPv6.', 'Add the IPv6 section to the export.'),
        ('Если в вашей сети IPv6 действительно нет, это сведение можно оставить без действий.',
         'If your network really has no IPv6, this note needs no action.')), 'ipv6_export'),
    'ipv6_plan_unknown': ('ipv6', (
        'В плане не выбрано, что делать с IPv6', 'The plan does not say what to do with IPv6'), (
        'В системе есть маршрут по умолчанию IPv6. Если туннель обрабатывает только IPv4, сайты с IPv6 '
        'будут открываться напрямую, мимо туннеля.',
        'The system has an IPv6 default route. If the tunnel handles only IPv4, sites with IPv6 will be '
        'reached directly, outside the tunnel.'), (
        ('Укажите в плане ipv6: tunnel, если туннель передаёт IPv6, или block, если IPv6 не нужен, '
         'пока туннель включён.',
         'Set ipv6: tunnel in the plan if the tunnel carries IPv6, or block if IPv6 is not needed while '
         'the tunnel is on.'),
        _S_RERUN), None),
    'ipv6_bypass_planned': ('ipv6', (
        'План оставляет IPv6 вне туннеля', 'The plan keeps IPv6 outside the tunnel'), (
        'В плане выбрано ipv6: leave, а в системе есть маршрут по умолчанию IPv6. '
        'Трафик IPv6 пойдёт напрямую через обычное подключение.',
        'The plan uses ipv6: leave while the system has an IPv6 default route. '
        'IPv6 traffic will go directly through the normal connection.'), (
        ('Если это осознанный выбор, ничего менять не нужно.', 'If this is intentional, nothing needs to change.'),
        ('Иначе укажите ipv6: tunnel или block и повторите проверку.',
         'Otherwise set ipv6: tunnel or block and run the check again.')), None),
    'plan_missing': ('missing_data', (
        'План установки не передан', 'No installation plan was supplied'), (
        'Проверка исходила из полного туннеля без решения по IPv6, поэтому часть выводов может не '
        'относиться к вашему случаю.',
        'The check assumed a full tunnel with no IPv6 decision, so some conclusions may not apply to you.'), (
        ('Добавьте в конверт v1 раздел plan: full_tunnel, ipv6, prefixes и ports.',
         'Add a plan section to an envelope v1: full_tunnel, ipv6, prefixes and ports.'),
        _S_DOCS), None),
    'system_proxy_missing': ('missing_data', (
        'Настройки системного прокси не переданы', 'System proxy settings were not supplied'), (
        'Без них нельзя проверить, не уходит ли часть приложений через прокси вместо туннеля.',
        'Without them it is impossible to check whether some applications use a proxy instead of the tunnel.'), (
        ('Сохраните настройки прокси и добавьте их в раздел system_proxy конверта v1.',
         'Save the proxy settings and add them to the system_proxy section of an envelope v1.'),
        ('Если прокси не используется, укажите system_proxy с форматом none.',
         'If no proxy is used, set system_proxy with the format none.')), 'proxy_export'),
    'system_proxy_auto': ('system_proxy', (
        'Включена автоматическая настройка прокси', 'Automatic proxy configuration is enabled'), (
        'Сценарий автонастройки может направлять часть сайтов через прокси. Офлайн его не оценить.',
        'An auto-configuration script may send some sites through a proxy. It cannot be evaluated offline.'), (
        ('Узнайте, кто включил автонастройку: часто это делает работодатель или учебное заведение.',
         'Find out who enabled auto-configuration; an employer or school often does.'),
        ('На управляемом устройстве не меняйте эту настройку без согласия администратора.',
         'On a managed device do not change this setting without the administrator\'s consent.'),
        ('Если настройку сделали вы сами, решите, нужна ли она вместе с туннелем.',
         'If you set it up yourself, decide whether you need it together with the tunnel.')), 'proxy_settings'),
    'system_proxy_remote': ('system_proxy', (
        'Системный прокси ведёт на внешний сервер', 'The system proxy points to an external server'), (
        'Браузеры и другие приложения, учитывающие системный прокси, отправят трафик на этот сервер, '
        'а не только в туннель. Адрес сервера в отчёт не попадает.',
        'Browsers and other applications that honour the system proxy will send traffic to that server, '
        'not only into the tunnel. The server address is not included in the report.'), (
        ('Проверьте в настройках прокси ОС, узнаёте ли вы этот сервер.',
         'Check in the OS proxy settings whether you recognise that server.'),
        ('Если его задал работодатель или администратор, не меняйте настройку без согласия.',
         'If an employer or administrator set it, do not change it without consent.'),
        ('Если прокси настроили вы и он больше не нужен, уберите его в тех же настройках.',
         'If you set the proxy up and no longer need it, remove it in the same settings.')), 'proxy_settings'),
    'system_proxy_local_other': ('system_proxy', (
        'Системный прокси ведёт на локальную программу вне Workbench',
        'The system proxy points to a local program outside Workbench'), (
        'Порт на этом компьютере не входит в план Workbench. Обычно так работает другой прокси-клиент, '
        'антивирус или родительский контроль. Владелец порта не проверяется.',
        'The local port is not part of the Workbench plan. Usually another proxy client, an antivirus or '
        'parental control works this way. Port ownership is not verified.'), (
        ('Выясните, какая программа указала себя системным прокси.',
         'Find out which program set itself as the system proxy.'),
        ('Антивирус, родительский контроль и рабочие средства защиты ради туннеля не отключайте.',
         'Do not turn off an antivirus, parental control or work security tools for the tunnel.'),
        ('Если это другой прокси-клиент, решите, какой будет основным, и закройте лишний штатно.',
         'If it is another proxy client, decide which one is primary and close the other one normally.')),
        'proxy_settings'),
    'system_proxy_workbench_port': ('system_proxy', (
        'Системный прокси указывает на запланированный порт шлюза Workbench',
        'The system proxy points to the planned Workbench gateway port'), (
        'Обычно это ожидаемо, но проверка не устанавливает, что порт занят именно Workbench.',
        'This is usually expected, but the check does not verify that Workbench owns the port.'), (
        ('Убедитесь, что шлюз Workbench работает на этом порту: proxy-workbench doctor --port-details.',
         'Make sure the Workbench gateway runs on that port: proxy-workbench doctor --port-details.'),), None),
    'system_proxy_port_clash': ('system_proxy', (
        'Системный прокси указывает на порт другой службы Workbench',
        'The system proxy points to the port of another Workbench service'), (
        'Порт системного прокси совпадает с портом, запланированным для другой службы Workbench, '
        'поэтому запросы приложений попадут не в шлюз.',
        'The system proxy port matches a port planned for another Workbench service, so application '
        'requests will not reach the gateway.'), (
        ('Назначьте шлюзу и другим службам Workbench разные порты в плане.',
         'Give the gateway and the other Workbench services different ports in the plan.'),
        ('В настройках прокси ОС укажите порт шлюза Workbench.',
         'Set the Workbench gateway port in the OS proxy settings.')), 'proxy_settings'),
    'local_port_duplicate': ('local_ports', (
        'Один порт запланирован для нескольких служб Workbench',
        'One port is planned for several Workbench services'), (
        'Две службы не могут слушать один порт: вторая не запустится.',
        'Two services cannot listen on one port: the second one will not start.'), (
        ('Укажите в plan.ports разные номера для port, api_port и gateway_port.',
         'Set different numbers for port, api_port and gateway_port in plan.ports.'),
        _S_RERUN), None),
    'saved_port_conflict': ('local_ports', (
        'Запланированные порты противоречат сохранённым настройкам Workbench',
        'Planned ports contradict the saved Workbench settings'), (
        'Порт из плана совпадает с портом другой службы в сохранённых настройках: одна из служб может не '
        'запуститься или принимать чужие запросы.',
        'A planned port matches a port of another service in the saved settings: one service may fail to '
        'start or receive requests meant for another.'), (
        ('Посмотрите подробности: proxy-workbench doctor --port-details.',
         'See the details: proxy-workbench doctor --port-details.'),
        ('Измените порт в плане или в настройках Workbench так, чтобы номера не совпадали.',
         'Change the port in the plan or in the Workbench settings so that the numbers differ.')), None),
}

_S_WINDOWS_RECHECK = (
    'Дождитесь стабильного состояния подключения и повторите локальную проверку.',
    'Wait for the connection to settle and repeat the local check.')
_S_WINDOWS_CLIENT = (
    'Откройте настройки VPN в Windows и проверьте состояние сторонних клиентов в их собственных окнах.',
    'Open VPN settings in Windows and check any third-party clients in their own windows.')

_WINDOWS_GUIDES = {
    'windows_vpn_unknown': ('missing_data', (
        'Состояние VPN Windows неизвестно', 'Windows VPN status is unknown'), (
        'Служба удалённого доступа не дала устойчивого снимка. По одной таблице маршрутов нельзя установить, '
        'какой VPN подключён.',
        'Remote Access could not provide a stable snapshot. The route table alone cannot identify a connected VPN.'),
        (_S_WINDOWS_CLIENT, _S_WINDOWS_RECHECK), None),
    'windows_vpn_none': ('other_vpn', (
        'Windows не сообщила об активных VPN через RAS', 'Windows reported no active RAS VPN'), (
        'Отдельные VPN-клиенты используют собственные драйверы и могут отсутствовать в этом списке.',
        'Independent VPN clients may use their own drivers and may be absent from this list.'),
        (_S_WINDOWS_CLIENT,), None),
    'windows_vpn_active': ('other_vpn', (
        'Windows подтверждает активное VPN-подключение', 'Windows confirms an active VPN connection'), (
        'Служба удалённого доступа показывает подключённый VPN. Сопоставление маршрутов IPv4 и IPv6 приведено отдельно.',
        'Remote Access reports a connected VPN. IPv4 and IPv6 route matches are listed separately.'),
        (_S_WINDOWS_CLIENT, _S_CORPORATE), None),
    'windows_vpn_full': ('other_vpn', (
        'Активный VPN Windows уже имеет общий маршрут IPv{f}',
        'An active Windows VPN already has a broad IPv{f} route'), (
        'На интерфейсе VPN найден маршрут по умолчанию, пара /1 или общий префикс глобального IPv6. '
        'Второй полный туннель претендует на тот же диапазон. Какой путь Windows выберет для отдельного адреса, '
        'зависит от более точных маршрутов и метрик.',
        'The VPN interface has a default route, a pair of /1 routes or the global IPv6 prefix. '
        'A second full tunnel would claim overlapping destinations. More specific routes and metrics affect '
        'the path Windows chooses for each destination.'),
        (_S_PRIMARY, _S_CORPORATE, _S_WINDOWS_RECHECK), 'vpn_settings'),
    'windows_vpn_specific': ('other_vpn', (
        'VPN Windows имеет отдельные маршруты IPv{f}', 'Windows VPN has specific IPv{f} network routes'), (
        'Общего маршрута этого VPN не видно. Более точные маршруты могут пересекаться с будущими подсетями.',
        'No broad route was seen for this VPN. More specific routes could overlap future subnets.'), (
        ('Сравните подсети нового туннеля с рабочими сетями. Для точного сравнения укажите plan.prefixes '
         'в локальном файле плана.',
         'Compare the new tunnel subnets with work networks. Supply plan.prefixes in a local plan file '
         'to check for overlaps.'), _S_CORPORATE), None),
    'windows_vpn_absent': ('other_vpn', (
        'У VPN Windows не видно сетевых маршрутов IPv{f}', 'No IPv{f} network route seen on the Windows VPN'), (
        'Интерфейс сопоставлен. В таблице нет его общего или отдельного сетевого маршрута. '
        'Маршруты к единичным узлам и служебным диапазонам здесь не учитываются.',
        'The VPN interface was matched. The table shows no default or specific network route on it. '
        'Host-only and special-purpose routes are excluded here.'),
        (_S_WINDOWS_RECHECK,), None),
    'windows_vpn_unmapped': ('missing_data', (
        'Маршруты IPv{f} активного VPN Windows неизвестны', 'IPv{f} routes of an active Windows VPN are unknown'), (
        'Нет активной таблицы этого семейства или подключение нельзя однозначно связать с её интерфейсом. '
        'Отсутствие маршрута не подтверждено.',
        'This address family has no usable table or the connection could not be tied to a unique interface. '
        'A route may still be present.'),
        (_S_WINDOWS_CLIENT, _S_WINDOWS_RECHECK), None),
}
_GUIDES.update(_WINDOWS_GUIDES)
for _key, (_, _title, _, _steps, _) in _WINDOWS_GUIDES.items():
    _TEXT[_key] = (tuple(text + ' ({n})' for text in _title) if _key != 'windows_vpn_unknown' else _title,
                   _steps[0])


# Code emitted by ``_family`` (without the ipvN_ prefix) -> key of ``_TEXT`` and ``_GUIDES``.
_FAMILY_KEYS = {
    'default_absent': 'default_absent', 'split_default': 'split_default', 'half_split': 'half_split',
    'multiple_defaults': 'multiple_defaults', 'default_metric_unknown': 'metric_unknown',
    'default_metric_tie': 'metric_tie', 'declared_tunnel_capture': 'declared_capture',
    'tunnel_like_capture': 'tunnel_capture', 'competing_tunnel_defaults': 'competing_tunnels',
    'declared_split_tunnel': 'declared_split', 'blocking_default': 'blocking_default',
    'policy_table_default': 'policy_default', 'policy_rules_missing': 'policy_rules_missing',
    'pinned_host_routes': 'pinned_hosts', 'duplicate_prefixes': 'duplicate_prefixes',
    'overlapping_prefixes': 'overlapping_prefixes', 'planned_prefix_overlap': 'planned_prefix_overlap',
    'windows_vpn_full': 'windows_vpn_full', 'windows_vpn_specific': 'windows_vpn_specific',
    'windows_vpn_absent': 'windows_vpn_absent', 'windows_vpn_unmapped': 'windows_vpn_unmapped',
}
_SINGLE_CODES = ('ipv6_routes_missing', 'ipv6_plan_unknown', 'ipv6_bypass_planned', 'plan_missing',
                 'system_proxy_missing', 'system_proxy_auto', 'system_proxy_remote', 'system_proxy_local_other',
                 'system_proxy_workbench_port', 'system_proxy_port_clash', 'local_port_duplicate',
                 'saved_port_conflict', 'windows_vpn_active', 'windows_vpn_none', 'windows_vpn_unknown')


def _code_key(code):
    """(key, family) of a finding code, or None for an unknown code."""
    if code in _SINGLE_CODES:
        return code, 6 if code.startswith('ipv6_') else None
    if type(code) is str and code[:5] in ('ipv4_', 'ipv6_') and code[5:] in _FAMILY_KEYS:
        return _FAMILY_KEYS[code[5:]], int(code[3])
    return None


FINDING_CODES = tuple(f'ipv{f}_{base}' for f in (4, 6) for base in _FAMILY_KEYS) + _SINGLE_CODES

# Invalid input reasons: reason -> (title, cause, steps, os hint).
_REASON_GUIDES = {
    'file_missing': (('Файл не найден', 'File not found'), (
        'По указанному пути нет файла.', 'There is no file at the given path.'), (
        ('Проверьте путь и имя файла.', 'Check the path and the file name.'),), None),
    'file_unreadable': (('Файл не удалось прочитать', 'The file could not be read'), (
        'Нет прав на чтение, или файл занят другой программой.',
        'Read permission is missing, or another program holds the file.'), (
        ('Сохраните выгрузку в свою папку и проверьте права на чтение.',
         'Save the export to your own folder and check the read permission.'),), None),
    'not_a_regular_file': (('Это не обычный файл', 'This is not a regular file'), (
        'Путь ведёт на папку, ссылку или устройство. Ссылки не открываются ради безопасности.',
        'The path leads to a folder, a link or a device. Links are not followed for safety.'), (
        ('Укажите сам файл выгрузки, а не ссылку или папку.',
         'Point to the export file itself, not to a link or a folder.'),), None),
    'unsafe_path': (('Путь к файлу отклонён', 'The file path was refused'), (
        'Путь выглядит небезопасным для чтения.', 'The path does not look safe to read.'), (
        ('Положите выгрузку в обычную папку и укажите путь к самому файлу.',
         'Put the export in an ordinary folder and point to the file itself.'),), None),
    'invalid_size': (('Файл слишком большой', 'The file is too large'), (
        'Размер файла больше 2 МиБ: обычная таблица маршрутов намного меньше.',
        'The file is larger than 2 MiB; an ordinary routing table is much smaller.'), (
        ('Сохраните только таблицу маршрутов, без других данных.',
         'Save only the routing table, without other data.'),), 'route_export'),
    'invalid_encoding': (('Неподдерживаемая кодировка', 'Unsupported encoding'), (
        'Текст не удалось прочитать: файл двоичный или повреждён.',
        'The text could not be read: the file is binary or damaged.'), (
        ('Сохраняйте выгрузку как текст в UTF-8 или UTF-16, как это делает PowerShell.',
         'Save the export as UTF-8 or UTF-16 text, as PowerShell does.'),
        _S_REEXPORT), 'route_export'),
    'invalid_json': (('Повреждённый JSON', 'Damaged JSON'), (
        'Файл похож на JSON, но содержит синтаксическую ошибку или повторяющиеся ключи.',
        'The file looks like JSON but has a syntax error or duplicate keys.'), (
        ('Проверьте файл в редакторе, который подсвечивает ошибки JSON.',
         'Check the file in an editor that highlights JSON errors.'),
        _S_REEXPORT), None),
    'invalid_document': (('Конверт v1 не соответствует описанию', 'The envelope v1 does not match the format'), (
        'В нём есть неизвестные поля, неверная версия или значения неверного типа.',
        'It has unknown fields, a wrong version or values of the wrong type.'), (_S_DOCS,), None),
    'line_too_long': (('Слишком длинная строка', 'A line is too long'), (
        'Строка длиннее 4096 символов: так не выглядит обычная выгрузка маршрутов.',
        'A line is longer than 4096 characters; an ordinary route export does not look like this.'), (
        _S_REEXPORT, _S_FORMAT), 'route_export'),
    'unknown_format': (('Форма файла не распознана', 'The file form was not recognised'), (
        'Файл не похож ни на одну поддерживаемую выгрузку маршрутов.',
        'The file does not look like any supported route export.'), (_S_FORMAT, _S_REEXPORT), 'route_export'),
    'invalid_destination': (('Неверный адрес назначения', 'Invalid destination'), (
        'В строке маршрута не читается адрес или подсеть назначения.',
        'A route line has a destination address or subnet that cannot be read.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_gateway': (('Неверный адрес шлюза', 'Invalid gateway'), (
        'В строке маршрута не читается адрес шлюза.', 'A route line has a gateway address that cannot be read.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_interface': (('Неверный интерфейс', 'Invalid interface'), (
        'Имя или номер интерфейса в строке маршрута пустые или не читаются.',
        'The interface name or number in a route line is empty or cannot be read.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_metric': (('Неверная метрика', 'Invalid metric'), (
        'Метрика маршрута не является целым неотрицательным числом в допустимых пределах.',
        'A route metric is not a non-negative integer within the allowed range.'), (
        _S_LINE, _S_REEXPORT), 'route_export'),
    'invalid_route_row': (('Строка маршрута не распознана', 'A route line was not recognised'), (
        'Строка не соответствует форме выбранной выгрузки.', 'A line does not match the selected export form.'), (
        _S_LINE, _S_FORMAT, _S_REEXPORT), 'route_export'),
    'unknown_route_field': (('Неизвестное поле в строке маршрута', 'Unknown field in a route line'), (
        'В строке `ip route` есть ключевое слово, которое проверка не знает.',
        'An `ip route` line has a keyword that the check does not know.'), (
        _S_LINE,
        ('Сохраните маршруты в JSON: `ip -j route show`.', 'Save the routes as JSON: `ip -j route show`.')),
        None),
    'orphan_nexthop': (('Строка nexthop без маршрута', 'A nexthop line without a route'), (
        'Строка nexthop встретилась без предшествующего многопутевого маршрута.',
        'A nexthop line appears without a preceding multipath route.'), (_S_LINE, _S_REEXPORT), 'route_export'),
    'family_mismatch': (('Смешаны IPv4 и IPv6', 'IPv4 and IPv6 are mixed'), (
        'Адрес в строке не совпадает с семейством раздела или маршрута.',
        'An address in a line does not match the family of its section or route.'), (
        _S_LINE,
        ('Проверьте заголовки `# ipv4` и `# ipv6` перед разделами.',
         'Check the `# ipv4` and `# ipv6` headers before the sections.')), 'route_export'),
    'mixed_families_need_headers': (('Нужны заголовки разделов', 'Section headers are needed'), (
        'В файле есть и IPv4, и IPv6, но нет заголовков разделов.',
        'The file has both IPv4 and IPv6 but no section headers.'), (
        ('Добавьте строку `# ipv4` перед выводом `ip route` и `# ipv6` перед выводом `ip -6 route`.',
         'Add a `# ipv4` line before the `ip route` output and `# ipv6` before the `ip -6 route` output.'),),
        None),
    'invalid_netstat_header': (('Неверный заголовок столбцов netstat', 'Invalid netstat column header'), (
        'После строки раздела нет ожидаемого заголовка столбцов.',
        'The expected column header does not follow a section line.'), (
        ('Сохраните полный вывод `netstat -rn` без обрезки.', 'Save the full `netstat -rn` output, uncut.'),
        _S_FORMAT), None),
    'invalid_netstat_row': (('Строка netstat не распознана', 'A netstat line was not recognised'), (
        'Строка таблицы не соответствует столбцам `netstat -rn`.',
        'A table line does not match the `netstat -rn` columns.'), (_S_LINE, _S_REEXPORT), 'route_export'),
    'netstat_row_outside_section': (('Строка вне разделов таблицы', 'A line outside the table sections'), (
        'Строка маршрута встретилась до заголовка раздела Internet или Internet6. Часто это значит, '
        'что выбрана не та форма файла.',
        'A route line appears before the Internet or Internet6 section header. This often means the '
        'wrong file form was selected.'), (_S_FORMAT, _S_REEXPORT), 'route_export'),
    'netstat_sections_missing': (('Нет разделов Internet и Internet6', 'The Internet sections are missing'), (
        'В выгрузке netstat не найдены разделы Internet и Internet6.',
        'The netstat export has no Internet and Internet6 sections.'), (
        ('Сохраните полный вывод `netstat -rn` без обрезки.', 'Save the full `netstat -rn` output, uncut.'),
        _S_FORMAT), None),
    'route_print_structure_missing': (('Не найдена структура route print', 'route print structure not found'), (
        'Не найдены таблицы активных маршрутов.', 'The active route tables were not found.'), (
        ('Сохраните полный вывод `route print` без обрезки.', 'Save the full `route print` output, uncut.'),
        _S_FORMAT), None),
    'invalid_netroute_json': (('JSON Get-NetRoute не распознан', 'Get-NetRoute JSON was not recognised'), (
        'Ожидается массив объектов Get-NetRoute с назначением, шлюзом и метриками.',
        'An array of Get-NetRoute objects with destination, next hop and metrics is expected.'), (
        ('Сохраните `Get-NetRoute | ConvertTo-Json` без выбора отдельных полей.',
         'Save `Get-NetRoute | ConvertTo-Json` without selecting individual fields.'),), None),
    'invalid_linux_json': (('JSON ip -j route не распознан', 'ip -j route JSON was not recognised'), (
        'Ожидается массив маршрутов из `ip -j route show`, по одному семейству на массив.',
        'An array of routes from `ip -j route show` is expected, one family per array.'), (
        ('Передайте IPv4 и IPv6 отдельными файлами или полями ipv4 и ipv6 конверта v1.',
         'Pass IPv4 and IPv6 as separate files or as the ipv4 and ipv6 fields of an envelope v1.'),), None),
    'invalid_interfaces': (('Неверный раздел interfaces', 'Invalid interfaces section'), (
        'Значения должны быть tunnel, physical или unknown, а ключей не больше допустимого числа.',
        'Values must be tunnel, physical or unknown, and the number of keys is limited.'), (_S_DOCS,), None),
    'invalid_plan': (('Неверный раздел plan', 'Invalid plan section'), (
        'Нет full_tunnel, неизвестное значение ipv6, служебная или неверная подсеть либо порт вне диапазона.',
        'full_tunnel is missing, ipv6 has an unknown value, a subnet is special-purpose or invalid, '
        'or a port is out of range.'), (_S_DOCS,), None),
    'invalid_records': (('Неверные записи records', 'Invalid records'), (
        'Каждая запись должна содержать destination и только допустимые поля.',
        'Each record must contain destination and only the allowed fields.'), (_S_DOCS,), None),
    'invalid_system_proxy': (('Неверный раздел system_proxy', 'Invalid system_proxy section'), (
        'Форма настроек прокси неизвестна или выгрузка повреждена.',
        'The proxy settings form is unknown or the export is damaged.'), (_S_DOCS,), 'proxy_export'),
    'os_format_mismatch': (('Форма выгрузки не совпадает с ОС', 'The export form does not match the OS'), (
        'Поле os конверта не соответствует форме маршрутов.', 'The os field of the envelope does not match '
        'the route form.'), (
        ('Укажите в os ту систему, на которой сохранена выгрузка.',
         'Set os to the system where the export was saved.'),), None),
    'no_routes': (('Маршрутов не найдено', 'No routes found'), (
        'Файл распознан, но не содержит ни одного маршрута.', 'The file was recognised but has no routes.'), (
        _S_REEXPORT,), 'route_export'),
    'too_many_routes': (('Слишком много маршрутов', 'Too many routes'), (
        'Больше 20 000 маршрутов: такая таблица не поддерживается.',
        'More than 20,000 routes: such a table is not supported.'), (
        ('Сохраните только основную таблицу маршрутов этого компьютера.',
         'Save only the main routing table of this computer.'),), None),
}
_REASON_FALLBACK = (('Файл не принят', 'The file was not accepted'), (
    'Файл не соответствует ни одной поддерживаемой форме.', 'The file matches no supported form.'), (
    _S_FORMAT, _S_REEXPORT), 'route_export')
REASON_CODES = tuple(_REASON_GUIDES)


def _lang(lang=None):
    return lang if lang in LANGUAGES else i18n.LANG if i18n.LANG in LANGUAGES else 'en'


def _pick(pair, lang):
    return pair[0] if lang == 'ru' else pair[1]


def _build(code, category, title, cause, steps, hint, lang, os_name, family=None):
    fill = (lambda text: text.replace('{f}', str(family))) if family else (lambda text: text)
    steps = [fill(_pick(step, lang)) for step in steps]
    os_steps = OS_HINTS.get(hint, {}) if hint else {}
    if os_name in os_steps:
        steps.append(_pick(os_steps[os_name], lang))
    return dict(code=code, category=category, category_title=_pick(CATEGORY_TITLES[category], lang),
                title=fill(_pick(title, lang)), cause=fill(_pick(cause, lang)), steps=steps)


def guidance(code, lang=None, os_name=None):
    """Constant guidance for a finding code: category, title, cause and steps. None for an unknown code.

    ``os_name`` (``linux``/``macos``/``windows``) adds the matching OS hint as the last step.
    """
    found = _code_key(code)
    if found is None:
        return None
    key, family = found
    category, title, cause, steps, hint = _GUIDES[key]
    return _build(code, category, title, cause, steps, hint, _lang(lang), os_name, family)


def reason_guidance(reason, lang=None, os_name=None):
    """Constant guidance for an ``invalid_input`` reason; unknown reasons get a generic text."""
    title, cause, steps, hint = _REASON_GUIDES.get(reason, _REASON_FALLBACK)
    return _build(reason, 'input', title, cause, steps, hint, _lang(lang), os_name)


def guidance_catalog():
    """Every code and reason with its category and both languages, for the UI. Pure constants."""
    def entry(item):
        result = {'category': item['ru']['category']}
        for lang in LANGUAGES:
            text = item[lang]
            result[lang] = dict(title=text['title'], cause=text['cause'], steps=text['steps'])
        return result

    def both(make, code):
        item = {lang: make(code, lang) for lang in LANGUAGES}
        result = entry(item)
        hint = (_GUIDES[_code_key(code)[0]][4] if make is guidance
                else _REASON_GUIDES.get(code, _REASON_FALLBACK)[3])
        result['os_hint'] = hint
        return result

    return dict(
        version=1, languages=list(LANGUAGES),
        categories=[dict(id=c, ru=CATEGORY_TITLES[c][0], en=CATEGORY_TITLES[c][1]) for c in CATEGORIES],
        findings={code: both(guidance, code) for code in FINDING_CODES},
        reasons={reason: both(reason_guidance, reason) for reason in (*REASON_CODES, 'unknown')},
        os_hints={hint: {name: dict(ru=pair[0], en=pair[1]) for name, pair in by_os.items()}
                  for hint, by_os in OS_HINTS.items()},
        verdicts={verdict: dict(ru=pair[0], en=pair[1]) for verdict, pair in _VERDICT_TEXT.items()},
    )


def _seen(finding, lang):
    """The observation line in ``lang``, rebuilt from fixed texts and the count."""
    found = _code_key(finding.get('code'))
    if found is None:
        return finding.get('summary', '')
    key, family = found
    fill = dict(n=finding['count'] if finding.get('count') is not None else '', f=family or '')
    return _pick(_TEXT[key][0], lang).format(**fill)


_VERDICT_TEXT = {
    'no_conflict_observed': ('Конфликтов в переданных данных не видно.',
                             'No conflict is visible in the supplied data.'),
    'review_needed': ('Есть признаки, которые стоит проверить перед установкой.',
                      'Some signals should be reviewed before installing.'),
    'conflict_signal': ('Найдены признаки конфликта с планируемой установкой.',
                        'Signals of a conflict with the planned installation were found.'),
    'incomplete': ('Данных недостаточно для вывода.', 'The data is insufficient for a conclusion.'),
    'invalid_input': ('Файл не соответствует ни одной поддерживаемой форме.',
                      'The file matches no supported form.'),
}
