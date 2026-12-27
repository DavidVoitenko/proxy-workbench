---
layout: guide
lang: en
title: "PowerShell, Mac terminal, WinHTTP and Excel"
description: "See which proxy layer affects which app, turn each one on only with consent, check it and restore the exact previous state."
entrance: proxies
order: 26
---

# PowerShell, Mac terminal, WinHTTP and Excel

[По-русски](shells-winhttp-excel.ru.md)

Different programs read different proxy settings. Changing one layer does not change the others. Print the summary anytime with:

```sh
proxy-workbench tools scope
```

| Layer | Affects | Does not affect |
| --- | --- | --- |
| System proxy ([Windows](../gateway/system-proxy-windows.md) / [macOS](../gateway/system-proxy-macos.md)) | Browsers, Excel and apps that follow OS settings | PowerShell, Mac terminals, Windows services |
| WinHTTP (`netsh winhttp`) | Windows services, BITS, some updaters | Browsers and Excel. Needs administrator rights |
| Terminal file (`proxy.ps1` / `proxy.sh`) | PowerShell, Mac terminal, curl, Go, uv, pnpm, AI tools | Only the terminal window where you loaded the file |
| Tool files (`tools on`) | git, npm, pip, Docker client, VS Code, Cargo, Gradle | System proxy and WinHTTP |

## PowerShell (Windows)

```powershell
proxy-workbench tools on powershell
. "$env:LOCALAPPDATA\proxy-workbench\tools\proxy.ps1"
Invoke-WebRequest -Uri "https://example.com/" -UseBasicParsing | Select-Object -ExpandProperty StatusCode
```

The command prints the exact path to `proxy.ps1` before asking to write it. Nothing changes in your PowerShell profile. For one command only:

```powershell
proxy-workbench tools run -- pwsh -Command "Invoke-WebRequest https://example.com/ -UseBasicParsing"
```

Undo: run `proxy-workbench tools off env` and close the PowerShell window.

## Mac terminal (bash / zsh / fish)

The macOS system proxy does not apply to Terminal commands such as `curl`, `git` or `npm`.

```sh
proxy-workbench tools on env
. "/path/to/tools/proxy.sh"
curl -I https://example.com/
```

For one command without touching any file:

```sh
proxy-workbench tools run -- curl -I https://example.com/
```

Undo: run `proxy-workbench tools off env` and close that terminal tab.

## WinHTTP (Windows services)

WinHTTP is never touched by a plain `tools on`. It needs a separate command and administrator rights:

```powershell
proxy-workbench tools winhttp status
proxy-workbench tools winhttp on
proxy-workbench tools winhttp off
```

- `on` reads the current WinHTTP value, saves it in `<data>/tools/winhttp.json`, shows the exact `netsh` command and asks before applying.
- `off` works offline and restores the exact previous state (direct access or the previous proxy server and bypass list). If you changed WinHTTP manually later, your new value is left untouched and the old one is printed.

## Excel (Windows and macOS)

Excel reads the **system proxy** (WinINet on Windows, Network proxy settings on macOS), not WinHTTP and not terminal variables.

1. Start a passwordless local port in Proxy Workbench (or connect the VPN with the system proxy option). Excel cannot handle a proxy password prompt reliably on every version, so use a [passwordless local port](../gateway/group-ports.md) or the connected VPN.
2. Turn on the system proxy in Proxy Workbench (see [Windows](../gateway/system-proxy-windows.md) or [macOS](../gateway/system-proxy-macos.md)).
3. Restart Excel so it picks up the new settings.
4. Check with **Data > From Web** (Windows) or a Power Query request to `https://example.com/`. If the page loads, Excel uses the system proxy.
5. Undo: turn off the system proxy in Proxy Workbench (or run `proxy-workbench unblock down` if you connected the VPN) and restart Excel.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
