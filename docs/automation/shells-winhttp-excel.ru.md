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

| Слой | Действует на | Не затрагивает |
| --- | --- | --- |
| Системный прокси ([Windows](../gateway/system-proxy-windows.md) / [macOS](../gateway/system-proxy-macos.md)) | Браузеры, Excel и программы с системным прокси | PowerShell, терминал Mac, службы Windows |
| WinHTTP (`netsh winhttp`) | Службы Windows, BITS, часть обновлений | Браузеры и Excel. Нужны права администратора |
| Файл терминала (`proxy.ps1` / `proxy.sh`) | PowerShell, терминал Mac, curl, Go, uv, pnpm, ИИ-программы | Действует только в окне, где загружен файл |
| Файлы программ (`tools on`) | git, npm, pip, клиент Docker, VS Code, Cargo, Gradle | Системный прокси и WinHTTP |

## PowerShell (Windows)

```powershell
proxy-workbench tools on powershell
. "$env:LOCALAPPDATA\proxy-workbench\tools\proxy.ps1"
Invoke-WebRequest -Uri "https://example.com/" -UseBasicParsing | Select-Object -ExpandProperty StatusCode
```

Команда покажет точный путь к `proxy.ps1` и спросит разрешение. Профиль PowerShell не меняется. Для одного запуска:

```powershell
proxy-workbench tools run -- pwsh -Command "Invoke-WebRequest https://example.com/ -UseBasicParsing"
```

Вернуть как было: выполните `proxy-workbench tools off env` и закройте окно PowerShell.

## Терминал Mac (bash / zsh / fish)

Системный прокси macOS не действует на команды терминала (`curl`, `git`, `npm`).

```sh
proxy-workbench tools on env
. "/path/to/tools/proxy.sh"
curl -I https://example.com/
```

Один запуск без записи файлов:

```sh
proxy-workbench tools run -- curl -I https://example.com/
```

Вернуть как было: выполните `proxy-workbench tools off env` и закройте эту вкладку терминала.

## WinHTTP (службы Windows)

Обычная команда `tools on` никогда не трогает WinHTTP. Для него есть отдельная команда (нужны права администратора):

```powershell
proxy-workbench tools winhttp status
proxy-workbench tools winhttp on
proxy-workbench tools winhttp off
```

- `on` читает текущую настройку WinHTTP, сохраняет её в `<data>/tools/winhttp.json`, показывает точную команду `netsh` и спрашивает согласие.
- `off` работает без сети и возвращает точно прежнее состояние (прямой доступ либо прежний сервер и список обхода). Если вы потом изменили WinHTTP вручную, новое значение остаётся на месте, а прежнее печатается.

## Excel (Windows и macOS)

Excel читает **системный прокси** (WinINet на Windows, настройки прокси сети на macOS), а не WinHTTP и не переменные терминала.

1. Запустите локальный порт без пароля в Proxy Workbench (или подключите VPN с системным прокси). Диалог пароля прокси работает в Excel не во всех версиях, поэтому используйте [локальный порт без пароля](../gateway/group-ports.md) или подключённый VPN.
2. Включите системный прокси в Proxy Workbench ([Windows](../gateway/system-proxy-windows.md) или [macOS](../gateway/system-proxy-macos.md)).
3. Перезапустите Excel, чтобы он подхватил новые настройки.
4. Проверьте через **Данные > Из Интернета** (Power Query) на `https://example.com/`. Если страница открывается, Excel идёт через системный прокси.
5. Вернуть как было: выключите системный прокси в Proxy Workbench (или выполните `proxy-workbench unblock down`, если был включён VPN) и перезапустите Excel.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
