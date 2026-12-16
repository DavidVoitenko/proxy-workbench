<div align="center">

<img src="docs/assets/social-preview.png" alt="Proxy Workbench — локальный поиск и проверка прокси" width="100%">

# Proxy Workbench

**Предварительная версия 3.2.0b2.** Установите wheel из [предварительного релиза](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0b2) в отдельном окружении Python 3.11+. Используйте отдельную папку данных. Доступны [личные списки](docs/personal.ru.md), [прогноз времени проверки](docs/api.md#estimate-remaining-work) и [приглашения по HTTPS](docs/vpn-preview.ru.md). Можно запускать [проверки без сбора](docs/api.md#checking-only-an-existing-collection) из [n8n](docs/n8n.md). [Системный прокси](docs/system-proxy.md) включается отдельно. Системный VPN в разработке. Ниже остаются стабильные установщики версии 3.1.0.

### Найдите прокси, которые работают с нужными вам сайтами

Соберите адреса из открытых списков или своих файлов, проверьте их на выбранных сервисах и используйте результаты в приложениях, файлах экспорта или скриптах. Proxy Workbench работает локально: браузерный интерфейс, CLI, ротирующий прокси-шлюз и API.

**Windows · macOS · Linux** &nbsp;|&nbsp; **HTTP(S) · SOCKS4 · SOCKS5** &nbsp;|&nbsp; **12 языков интерфейса**

[English](README.md) · **Русский**

[Статус требований](docs/implementation.ru.md) · [Изменения](docs/integrated-workflows.ru.md) · [Продолжение поиска](docs/quick-find.md) · [Сроки и лимиты](docs/provider-budget.md) · [VPN в Linux и macOS](docs/host-vpn.md)

**Установщики 3.1.0 выпущены без подписи издателя.** Windows или macOS могут показать предупреждение. До запуска выполните команду в папке загрузки, заменив `FILE` точным именем файла.

Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
Терминал macOS · `shasum -a 256 'FILE'`

Сверьте все 64 символа SHA-256 с суммой из доверенного источника для той же версии и того же имени файла. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение не подтверждает издателя. [Как проверить загрузку](docs/download-warnings.md)

[![CI](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
[![Последний релиз](https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=release)](https://github.com/DavidVoitenko/proxy-workbench/releases/latest)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Лицензия MIT](https://img.shields.io/badge/license-MIT-2ea44f)

[Скачать](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) · [Сайт](https://davidvoitenko.github.io/proxy-workbench/) · [Быстрый старт](#-быстрый-старт) · [Интерфейс](docs/guide.ru.md#-восемь-вкладок) · [CLI](docs/guide.ru.md#запуск-через-командную-строку) · [API](docs/api.md)

<br>

<img src="docs/assets/demo.gif" alt="Демонстрация интерфейса Proxy Workbench" width="100%">

<sub>Демонстрация с синтетическими данными. Доступность реальных прокси зависит от источников и параметров проверки.</sub>

</div>

**Почему стоит проверить список?** Адрес может отвечать, но возвращать ошибку или не тот контент. Proxy Workbench проверит ответ по коду, тексту или хешу на выбранных вами сервисах.

- Начинайте проверку, пока остальные списки ещё загружаются. Включите повторное подтверждение для адресов, которые прошли первую проверку.
- [Проверяйте изменения без повторной загрузки страницы](docs/api.md#poll-results-without-downloading-an-unchanged-page), получайте результаты через [локальный API](docs/api.md), выгружайте их в TXT, CSV, JSON, PAC, Clash или sing-box либо используйте локальный шлюз на `127.0.0.1:8899`.
- [Проверьте содержимое ответа](docs/integrity.md), [подключите расширение](docs/browser-extension.md) или [испытайте клиент при обрывах связи](docs/network-lab.md).
- [Откройте гостевой доступ к публичным спискам](docs/team-access.md), [ограничьте трафик устройства](docs/listener-usage.md) или [сравните счета провайдеров](docs/provider-cost.md).
- Сравнивайте источники и смотрите, сколько адресов прошли повторную проверку через 5, 15 и 60 минут.

[Скачайте установщик 3.1.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) для Windows или macOS. Если уже установлены Python 3.11+, Git и pipx, выполните одну команду.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0 && proxy-workbench
```

**Только в версии для разработки.** В «Источниках» можно [сравнить 2–5 своих провайдеров](docs/provider-trial-ui.md) на равных выборках. HTTPS-запросы начнутся после подтверждения плана. Провайдер может взимать плату за трафик. По завершении можно оценить стоимость успешной проверки и выгрузить обезличенный отчёт этой пробы. Офлайн доступны [сравнение за общий период](docs/provider-report.md) и [результаты за семь дней по подсетям и ASN](docs/network-overlap.md).

[Личный шлюз](docs/personal.ru.md) · [Лимиты трафика](docs/provider-budget.md) · [Экономия трафика](docs/media-budget.md) · [Метрики групп](docs/group-metrics.md) · [Проверка покупки](docs/purchase-history.md) · [Сверка ответа](docs/integrity.md) · [Отчёт о пуле](docs/pool-report.md) · [Лимиты подключений](docs/provider-limits.md)

## 🚀 Быстрый старт

Выберите сайт, который вы вправе проверять, и запустите проверку. В «Результатах» откройте «Свежие», посмотрите ответы сайта и скопируйте подходящие адреса. Для локального шлюза используйте только доверенные прокси.

Установщики 3.1.0 не подписаны. [Сверьте SHA-256 до запуска](docs/download-warnings.md).

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux и Python](docs/guide.ru.md#-быстрый-старт)

Сравнить [одновременный сбор и проверку](docs/run-overlap.md) с последовательным запуском можно командой `python packaging/benchmark_run_overlap.py` из этой ветки. Стенд использует тестовые данные. Для ручных и плановых личных проверок есть [лимиты по провайдерам](docs/provider-limits.md).

### В разработке после 3.1.0

- [Назначьте сайтам выходы по странам](docs/country-routes.ru.md) или [оставьте лучшие выходы из выбранных](docs/vpn-preview.ru.md#выбор-выходов).
- [Задайте каждому устройству свои выходы, разрешённые сайты и подписку](docs/device-rules.md).
- [Импортируйте личный JSON](docs/personal.ru.md), [получите страницу своего сайта через группу](docs/owner-fetch.md) или [проверьте, какие архивные замеры можно удалить](docs/retention-year.md).
- [Подпишите HTTPS-запросы своего клиента](docs/web-bot-auth.md), [сохраните разбор проверки для печати](docs/check-explanation.md) или [проверьте переносную папку приложения](docs/portable.md).

- [Скачайте контрольные файлы текста и JavaScript для своего сайта](docs/integrity.md) или [сравните выходы провайдеров и сохраните обезличенный HTML-отчёт](docs/provider-trial-ui.md).
- [Запустите браузер через локальный шлюз](docs/launch-local.md), [проверьте, как клиенты передают адреса](docs/gateway-stats.md), или [сравните локальные DNS-серверы](docs/dns-lab.md).

- [Проверьте покупку и сроки продления](docs/purchase-history.md), [измерьте стабильность IP](docs/exit-audit.md), [запланируйте проверку своего сайта и редиректов в 2–20 странах](docs/region-report.md) или [проверьте цепочку сертификатов](docs/corporate-chain.md).
- [Создайте рабочую папку по плану](docs/workspace-plan.md), [перенесите настройки и коллекции в зашифрованном файле](docs/workspace-transfer.md) или [проверьте свою страницу с JavaScript в Chrome](docs/browser-check.md).

- [Загрузите проверки из JSON](docs/check-bundle.md), [посмотрите регион выхода](docs/exit-regions.md) или [проверьте восстановление после сетевого сбоя](docs/network-lab.md) локально.
- [Создайте рабочую папку из YAML](docs/workspace-plan.md), [получите адреса виджетов групп](docs/dashboard-widgets.md) или [сохраните шаблоны выгрузки](docs/export-templates.md).
- В личном шлюзе можно [сохранить в памяти общедоступные HTTP-файлы и повторить запросы без сети](docs/http-asset-cache.md). Режим действует для выбранных сайтов до истечения срока хранения. HTTPS исключён.

- [Подключайте личные прокси](docs/personal.ru.md) из Webshare, Proxy-Cheap или Proxy-Seller, [настраивайте расписание](docs/personal-schedule.md) и [выгружайте историю проверок](docs/research-report.md).
- [Фильтруйте результаты по сети](docs/network-facts.md), [разбирайте отдельные попытки](docs/check-explanation.md) и [сравнивайте перенаправления в разных регионах по сохранённым HAR-файлам](docs/redirect-report.md) без повторных запросов к сайтам.
- После проверки [импортируйте пакеты локальных профилей](docs/gallery-bundle.md), [объединяйте зашифрованные представления](docs/settings-transfer.md) или [задавайте правила доступа при создании групп](docs/group-plan.md). Новые группы остаются выключенными. Для [портов групп](docs/group-ports.md) доступны [лимиты трафика](docs/traffic-budget.md).

[Подготовка VPN](docs/vpn-preview.ru.md) проверяет личные профили без запуска системного туннеля. [Стабильность и паузы после отказов](docs/result-stability.md) · [Уплотнение отдельной офлайн-копии базы](docs/orphans.md#compact-free-pages-into-a-new-file) · [Планы](docs/roadmap-2.ru.md)

[Полное руководство](docs/guide.ru.md) · [Вся документация](docs/README.md) · [Приватность](docs/privacy.ru.md) · [План разработки](docs/roadmap.ru.md) · [Участие](CONTRIBUTING.md) · [MIT](LICENSE)
