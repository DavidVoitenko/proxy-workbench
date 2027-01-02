---
layout: guide
lang: ru
title: "PowerShell, терминал Mac, WinHTTP и Excel"
description: "Какая настройка прокси на что действует, как включить её только с согласия, проверить и вернуть точно прежнее состояние."
entrance: proxies
order: 26
---

# PowerShell, терминал Mac, WinHTTP и Excel

[In English](shells-winhttp-excel.md)

Разные программы читают разные настройки прокси. Изменение одного слоя не трогает остальные. Посмотреть сводку можно командой:

```sh
proxy-workbench tools scope
```

Перед `tools on`, `tools run` или `tools winhttp on` запустите [локальный порт без пароля](../gateway/group-ports.md) или подключите VPN без запроса пароля. Команды `tools scope` и `tools off` работают и без запущенного прокси.

| Слой | Действует на | Границы и ограничения |
| --- | --- | --- |
| Системный прокси ([Windows](../gateway/system-proxy-windows.md) / [macOS](../gateway/system-proxy-macos.md)) | Браузеры, Excel и программы с системным прокси | Не действует на PowerShell, терминал Mac и службы Windows |
| WinHTTP (`netsh winhttp`) | Службы Windows, BITS, часть обновлений | Не действует на браузеры и Excel. Для изменения нужны права администратора |
| Файл терминала (`proxy.ps1` / `proxy.sh` / `proxy.fish`) | PowerShell, терминал Mac, curl, Go, uv, pnpm, ИИ-программы | Действует только в том окне терминала, где загружен файл |
| Файлы программ (`tools on`) | git, npm, pip, клиент Docker, VS Code, Cargo, Gradle | Не меняет системный прокси и WinHTTP |

## PowerShell (Windows)

```powershell
proxy-workbench tools on powershell
. "$env:LOCALAPPDATA\proxy-workbench\tools\proxy.ps1"
Invoke-WebRequest -Uri "https://example.com/" -UseBasicParsing | Select-Object -ExpandProperty StatusCode
```

Команда покажет точные пути к `proxy.sh`, `proxy.fish` и `proxy.ps1` и спросит разрешение; если папка данных в другом месте, возьмите напечатанный путь к `proxy.ps1`. Профиль PowerShell не меняется. Для одного запуска (укажите `powershell` вместо `pwsh`, если PowerShell 7 не установлен):

```powershell
proxy-workbench tools run -- pwsh -Command "Invoke-WebRequest https://example.com/ -UseBasicParsing"
```

Вернуть как было: выполните `proxy-workbench tools off env` (удаляет общие файлы терминала без вопроса; отдельные настройки вроде `git` или `npm` остаются на месте) и закройте окно PowerShell.

## Терминал Mac (bash / zsh / fish)

Системный прокси macOS не действует на команды терминала (`curl`, `git`, `npm`).

```sh
proxy-workbench tools on env
. "$HOME/Library/Application Support/proxy-workbench/tools/proxy.sh"
curl -I https://example.com/
```

Если папка данных в другом месте, используйте точный путь из вывода `tools on env`. В `fish` загружайте файл `.fish`:

```fish
source "$HOME/Library/Application Support/proxy-workbench/tools/proxy.fish"
```

Один запуск без записи файлов:

```sh
proxy-workbench tools run -- curl -I https://example.com/
```

Вернуть как было: выполните `proxy-workbench tools off env` (удаляет общие файлы терминала без вопроса; отдельные настройки вроде `git` или `npm` остаются на месте) и закройте эту вкладку терминала.

## WinHTTP (службы Windows)

WinHTTP есть только в Windows, и обычная команда `tools on` его никогда не трогает. Для него есть отдельная команда (`on` и `off` требуют прав администратора):

```powershell
proxy-workbench tools winhttp status
proxy-workbench tools winhttp on
proxy-workbench tools winhttp off
```

- `on` читает текущую настройку WinHTTP, показывает точную команду `netsh` и спрашивает согласие. Только после подтверждения она сохраняет прежнее значение в `<data>/tools/winhttp.json` и запускает `netsh`.
- `off` работает без сети и без вопроса возвращает точно прежнее состояние (прямой доступ либо прежний сервер и список обхода). Если вы потом изменили WinHTTP вручную, новое значение остаётся на месте, прежний сервер (или прямой доступ) печатается, а сохранённая запись удаляется.

## Excel (Windows и macOS)

Excel читает **системный прокси** (WinINet на Windows, настройки прокси сети на macOS), а не WinHTTP и не переменные терминала.

1. Запустите локальный порт без пароля в Proxy Workbench (или подключите VPN с системным прокси). Диалог пароля прокси работает в Excel не во всех версиях, поэтому используйте [локальный порт без пароля](../gateway/group-ports.md) или подключённый VPN.
2. Включите системный прокси в Proxy Workbench кнопкой **Подключить системный прокси** ([Windows](../gateway/system-proxy-windows.md) или [macOS](../gateway/system-proxy-macos.md)).
3. Перезапустите Excel, чтобы он подхватил новые настройки.
4. Проверьте через **Данные > Из Интернета** (Power Query на Windows) на странице, которая показывает ваш внешний IP-адрес, или на `https://example.com/` только для проверки доступа.
5. Вернуть как было: нажмите **Отключить и восстановить настройки** в Proxy Workbench (или выполните `proxy-workbench unblock down`, если был включён VPN) и перезапустите Excel.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
