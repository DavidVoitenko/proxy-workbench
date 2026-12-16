<div align="center">

<img src="docs/assets/social-preview.png" alt="Proxy Workbench — локальный поиск и проверка прокси" width="100%">

# Proxy Workbench

### Найдите прокси, которые работают с нужными вам сайтами

Соберите адреса из открытых списков или своих файлов, проверьте их на выбранных сервисах и используйте результаты в приложениях, файлах экспорта или скриптах. Proxy Workbench работает локально: браузерный интерфейс, CLI, ротирующий прокси-шлюз и API.

**Windows · macOS · Linux** &nbsp;|&nbsp; **HTTP(S) · SOCKS4 · SOCKS5** &nbsp;|&nbsp; **12 языков интерфейса**

[English](README.md) · **Русский**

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
- Получайте результаты по мере готовности через [локальный API](docs/api.md), выгружайте их в TXT, CSV, JSON, PAC, Clash или sing-box либо используйте локальный шлюз на `127.0.0.1:8899`.
- Сравнивайте источники и смотрите, сколько адресов прошли повторную проверку через 5, 15 и 60 минут.

[Скачайте установщик 3.1.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) для Windows или macOS. Если уже установлены Python 3.11+, Git и pipx, выполните одну команду.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0 && proxy-workbench
```

В личном шлюзе можно подключить [список блокировки доменов](docs/personal.ru.md). Для [сводки по группам](docs/group-metrics.md) появился отдельный локальный HTTP-порт.

В локальной версии доступны [фильтры сверки с эталоном](docs/integrity.md) и [проверка типа сети по двум базам](docs/purchase-history.md).

В локальной версии можно задать [общий лимит трафика провайдера](docs/provider-budget.md) и включить [экономию трафика](docs/media-budget.md) при запуске личного шлюза. В [руководстве на русском](docs/personal.ru.md) описаны подсчёт расхода и остановка при исчерпании лимита.

В версии для разработки [личный шлюз и проверки](docs/provider-limits.md) делят лимит провайдера. Можно [проверить истекающие доступы](docs/purchase-history.md) и сохранить [отчёт о пуле в одном HTML-файле](docs/pool-report.md) без адресов и паролей.

## 🚀 Быстрый старт

Выберите сайт, который вы вправе проверять, и запустите проверку. В «Результатах» откройте «Свежие», посмотрите ответы сайта и скопируйте подходящие адреса. Для локального шлюза используйте только доверенные прокси.

Установщики 3.1.0 не подписаны. [Сверьте SHA-256 до запуска](docs/download-warnings.md).

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux и Python](docs/guide.ru.md#-быстрый-старт)

Сравнить [одновременный сбор и проверку](docs/run-overlap.md) с последовательным запуском можно командой `python packaging/benchmark_run_overlap.py` из этой ветки. Стенд использует тестовые данные. Для ручных и плановых личных проверок есть [лимиты по провайдерам](docs/provider-limits.md).

**В разработке после 3.1.0** — [личные прокси, Webshare, Proxy-Cheap и Proxy-Seller](docs/personal.ru.md), [проверки по расписанию](docs/personal-schedule.md), [сравнение провайдеров](docs/provider-report.md) и [порты групп](docs/group-ports.md) с лимитами трафика. [Планы](docs/roadmap-2.ru.md) · [Подготовка VPN](docs/vpn-preview.ru.md). Системный туннель пока выключен. В рабочей ветке доступны [фильтр сети](docs/network-facts.md), [разбор попытки](docs/check-explanation.md) и [метрики группы](docs/group-metrics.md). [Стабильность и паузы после отказов](docs/result-stability.md). [Группы по проверенному сайту](docs/group-ports.md) · [Проверка покупки](docs/purchase-history.md).

[Полное руководство](docs/guide.ru.md) · [Вся документация](docs/README.md) · [Приватность](docs/privacy.ru.md) · [План разработки](docs/roadmap.ru.md) · [Участие](CONTRIBUTING.md) · [MIT](LICENSE)
