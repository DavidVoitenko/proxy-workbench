---
layout: guide
lang: ru
title: "Прокси для инструментов разработчика"
description: "Одна команда включает локальный прокси для git, npm, pip, Docker, VS Code, Codex, Claude Code и других программ, и одна возвращает всё назад."
---

# Прокси для инструментов разработчика

[In English](developer-tools.md)

Одна команда включает прокси Proxy Workbench для инструментов разработчика. Одна команда возвращает всё назад.

Сначала запустите прокси: подключите VPN в программе или запустите [шлюз](../gateway/launch-local.md) без пароля.
Команды ниже находят его сами. Сначала берётся подключённый VPN; иначе проверяется шлюз на `PROXY_WORKBENCH_GATEWAY_PORT` (по умолчанию `8899`). `--vpn` или `--port N` выбирают один из двух.
Команда `proxy-workbench` идёт вместе с пакетом Python. В папке с исходным кодом пишите `python -m proxy_workbench`.

```sh
proxy-workbench tools list          # какие инструменты есть на компьютере
proxy-workbench tools on            # показать каждое изменение, спросить и записать
proxy-workbench tools on git npm    # только эти
proxy-workbench tools status        # работает ли порт и что настроено
proxy-workbench tools off           # вернуть как было
proxy-workbench tools run -- claude # одна программа, файлы не меняются
```

`--yes` отвечает на вопрос за вас, это нужно для скриптов. `--data ПАПКА` задаёт другую папку данных; для `off` укажите ту же.

## Что делает `on`

- Берёт только установленные программы. Каждый файл называется до изменения, потом задаётся вопрос.
- Ваша настройка прокси заменяется только после предупреждения. Старое значение лежит в папке данных, в папке `tools`.
- Остальной файл остаётся как был: комментарии, порядок, концы строк, права доступа.
- Повреждённый файл, ссылка вместо файла или значение с именем и паролем не трогаются.
- Не трогаются и программы, чьи настройки перенесены через `GIT_CONFIG_GLOBAL`, `NPM_CONFIG_USERCONFIG`, `PIP_CONFIG_FILE`, `GRADLE_USER_HOME`, `CARGO_HOME`, `DOCKER_CONFIG`, `VSCODE_PORTABLE` или свой `XDG_CONFIG_HOME`.
- Пароли никуда не записываются: локальному адресу пароль не нужен. Если ваш шлюз просит пароль, оставьте его, [откройте второй локальный порт](../gateway/group-ports.md) без пароля для этих программ и уберите `PROXY_WORKBENCH_GATEWAY_TOKEN` из окружения этого терминала.

**Прокси должен работать.** Пока настройки включены, а порт закрыт, программы не выходят в интернет. `tools status` об этом говорит. `tools off` работает всегда, даже без сети.

`off` убирает только то, что всё ещё наше. Если вы сами изменили или удалили нашу строку, она останется как есть, а прежнее значение будет напечатано.

## По программам

| Программа | Что сделать | Как проверить | Документация |
| --- | --- | --- | --- |
| git | `tools on git` пишет `http.proxy` в `~/.gitconfig` | `git config --global --get http.proxy` | [git config](https://git-scm.com/docs/git-config#Documentation/git-config.txt-httpproxy) |
| npm | `tools on npm` пишет `proxy` и `https-proxy` в `~/.npmrc` | `npm config get https-proxy` | [npm config](https://docs.npmjs.com/cli/using-npm/config#https-proxy) |
| pip | `tools on pip` пишет `proxy` в `pip.conf` (на Windows `pip.ini`) | `pip config list` | [pip](https://pip.pypa.io/en/stable/user_guide/#using-a-proxy-server) |
| Docker | `tools on docker` пишет `proxies` в `~/.docker/config.json` (см. ниже) | `docker run --rm alpine sh -c 'env \| grep -i _proxy'` | [клиент Docker](https://docs.docker.com/engine/cli/proxy/) |
| VS Code | `tools on vscode` пишет `http.proxy` в пользовательский `settings.json` | откройте настройки и найдите `proxy` | [VS Code](https://code.visualstudio.com/docs/setup/network) |
| Cargo | `tools on cargo` пишет `[http] proxy` в `~/.cargo/config.toml` | откройте файл | [Cargo](https://doc.rust-lang.org/cargo/reference/config.html#httpproxy) |
| Gradle | `tools on gradle` пишет в `~/.gradle/gradle.properties` | откройте файл | [Gradle](https://docs.gradle.org/current/userguide/networking.html) |
| Claude Code | `tools run -- claude` | `/status`, строка Proxy | [Claude Code](https://code.claude.com/docs/en/network-config) |
| Codex | `tools run -- codex` | дайте ему задачу с включённым прокси | на [странице переменных](https://learn.chatgpt.com/docs/config-file/environment-variables) переменные прокси не названы |
| Gemini CLI | `tools run -- gemini` | дайте ему задачу | [Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/enterprise.md#controlling-network-access-via-proxy) |
| OpenCode | `tools run -- opencode` | дайте ему задачу | [OpenCode](https://opencode.ai/docs/network/) |
| Cursor | закройте его, затем `tools run -- cursor` | откройте функцию, которой нужна сеть | настройку прокси, которую можно было бы подтвердить, в [документации](https://cursor.com/docs) мы не нашли |
| Ollama | `tools run -- ollama serve` | `ollama pull` любой модели | [Ollama FAQ](https://docs.ollama.com/faq) |

Программа, которая продолжает работать в фоне, читает настройки при запуске. Закройте её полностью и откройте снова.

VS Code: настройку `http.proxy` использует сам редактор. Расширения и консольные программы могут её не замечать. Другие профили VS Code и версии из Snap или Flatpak хранят настройки в других местах и не меняются.

## Файл для терминала

curl, wget, Go, uv, pnpm, Yarn, Maven и ИИ-программы читают переменные окружения. `tools on` записывает их в `proxy.sh`, `proxy.fish` и `proxy.ps1` в папке данных и печатает строку, которая загружает каждый файл:

```sh
. "/path/to/tools/proxy.sh"        # sh, bash, zsh
source "/path/to/tools/proxy.fish" # fish
. "C:\path\to\tools\proxy.ps1"     # PowerShell
```

Сам файл не загружается, и файлы запуска оболочки не меняются. Он действует на тот терминал, где вы его загрузили, и заменяет там такие же переменные. После `tools off` закройте этот терминал. PowerShell может не разрешить запуск скриптов, см. [политики выполнения](https://learn.microsoft.com/powershell/module/microsoft.powershell.core/about/about_execution_policies).

Имена для `tools on`: `curl wget go uv pnpm yarn maven powershell codex claude gemini opencode cursor env`. У них общие файлы для терминала. Если они уже используются, перед выбором других имён выполните `tools off env`.

Подробнее о переменных: [curl](https://everything.curl.dev/usingcurl/proxies/env.html), [wget](https://www.gnu.org/software/wget/manual/html_node/Proxies.html), [Go](https://pkg.go.dev/net/http#ProxyFromEnvironment), [uv](https://docs.astral.sh/uv/reference/environment/), [pnpm](https://pnpm.io/npmrc), [Yarn](https://yarnpkg.com/configuration/yarnrc#httpProxy), [Node](https://nodejs.org/api/cli.html#node_use_env_proxy1), [Maven](https://maven.apache.org/configure.html).

## Одна программа, один раз

```sh
proxy-workbench tools run -- codex
proxy-workbench tools run -- git clone https://github.com/owner/project
```

Программа получает ваше окружение (кроме переменных `PROXY_WORKBENCH_*` с окончанием `_TOKEN`, `_KEY`, `_PASSWORD` или `_SECRET`); `HTTP_PROXY`, `HTTPS_PROXY` и `ALL_PROXY` указывают на локальный прокси, а `NO_PROXY` содержит `localhost,127.0.0.1,::1` вместе с вашими адресами. Файлы не меняются. Программа может не замечать эти переменные и подключаться напрямую.

На Windows программы в виде файлов `.cmd` и `.bat` (npm и многие ИИ-программы) тоже запускаются, если в аргументах нет `& | < > ^ % !`, кавычек и переносов строки.

## Docker

У Docker две настройки.

1. **Клиент** (`~/.docker/config.json`): новые сборки и контейнеры получают переменные прокси. Уже запущенные не меняются. Внутри контейнера `127.0.0.1` означает сам контейнер, поэтому на macOS и Windows с Docker Desktop мы пишем [`host.docker.internal`](https://docs.docker.com/desktop/features/networking/): так Docker называет ваш компьютер. На Linux простой `tools on` пропускает Docker; `tools on docker` пишет `127.0.0.1`, и это работает только с `--network host`.
2. **Служба** скачивает образы (`docker pull`). Команда `tools run -- docker pull` её не меняет. В Docker Desktop откройте [Settings, Resources, Proxies](https://docs.docker.com/desktop/settings-and-maintenance/settings/). На сервере Linux сделайте по [инструкции для службы](https://docs.docker.com/engine/daemon/proxy/). Команда `proxy-workbench tools docker` печатает готовый файл для systemd, фрагменты Compose (включая [compose.container-via-vpn.yml](../../examples/docker-vpn/compose.container-via-vpn.yml)) и точные команды возврата. Системные файлы мы не меняем и прав администратора не просим.

## Ollama

Модели скачивает служба Ollama, поэтому одна команда `run -- ollama pull` ничего не меняет. Остановите работающую службу и запустите `tools run -- ollama serve`. Задаётся только `HTTPS_PROXY`: [Ollama не советует `HTTP_PROXY`](https://docs.ollama.com/faq).

## Смотрите также

- [Посмотреть, к каким узлам ходит нейросеть (`tools run --watch`)](watch-ai-traffic.ru.md)
- [PowerShell, терминал Mac, WinHTTP и Excel (`tools scope`, `tools winhttp`)](shells-winhttp-excel.ru.md)
- [Playwright, Selenium и Scrapy через локальный адрес](browsers-and-scrapers.ru.md)
- [Когда рабочий прокси просит учётную запись Windows (`tools check-proxy`)](windows-proxy-407.ru.md)
- [Эмулятор Android через Proxy Workbench (`tools emulator`)](android-emulator.ru.md)
- [Бесплатный список прокси по ссылке без ключа](free-proxy-list-api.ru.md)

## Если не получилось

- **Ничего не выходит в интернет.** Выполните `tools status`. Запустите VPN или шлюз либо выполните `tools off`.
- **«Уже выбран другой порт».** Выполните `tools off`, затем снова `tools on`.
- **Команда называет файл непонятным.** Он оставлен как был. Исправьте файл или настройте эту программу вручную.

Что-то не работает? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
