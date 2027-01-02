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

Before using `tools on`, `tools run` or `tools winhttp on`, start a [passwordless local port](../gateway/group-ports.md) or connect the VPN without a password prompt. `tools scope` and `tools off` work even without a running proxy.

| Layer | Affects | Scope and limits |
| --- | --- | --- |
| System proxy ([Windows](../gateway/system-proxy-windows.md) / [macOS](../gateway/system-proxy-macos.md)) | Browsers, Excel and apps that follow OS settings | Does not affect PowerShell, Mac terminals or Windows services |
| WinHTTP (`netsh winhttp`) | Windows services, BITS, some updaters | Does not affect browsers or Excel. Needs administrator rights to change |
| Terminal file (`proxy.ps1` / `proxy.sh` / `proxy.fish`) | PowerShell, Mac terminal, curl, Go, uv, pnpm, AI tools | Applies only inside the terminal window where you loaded the file |
| Tool files (`tools on`) | git, npm, pip, Docker client, VS Code, Cargo, Gradle | Does not change the system proxy or WinHTTP |

## PowerShell (Windows)

```powershell
proxy-workbench tools on powershell
. "$env:LOCALAPPDATA\proxy-workbench\tools\proxy.ps1"
Invoke-WebRequest -Uri "https://example.com/" -UseBasicParsing | Select-Object -ExpandProperty StatusCode
```

The command prints the exact paths to `proxy.sh`, `proxy.fish` and `proxy.ps1` before asking to write them; use the printed `proxy.ps1` path if your data folder is elsewhere. Nothing changes in your PowerShell profile. For one command only (use `powershell` instead of `pwsh` if PowerShell 7 is not installed):

```powershell
proxy-workbench tools run -- pwsh -Command "Invoke-WebRequest https://example.com/ -UseBasicParsing"
```

Undo: run `proxy-workbench tools off env` (removes the shared terminal files without asking; separate tool files such as `git` or `npm` stay as they are) and close the PowerShell window.

## Mac terminal (bash / zsh / fish)

The macOS system proxy does not apply to Terminal commands such as `curl`, `git` or `npm`.

```sh
proxy-workbench tools on env
. "$HOME/Library/Application Support/proxy-workbench/tools/proxy.sh"
curl -I https://example.com/
```

Use the exact path printed by `tools on env` if your data folder is elsewhere. In `fish`, load the `.fish` file instead:

```fish
source "$HOME/Library/Application Support/proxy-workbench/tools/proxy.fish"
```

For one command without touching any file:

```sh
proxy-workbench tools run -- curl -I https://example.com/
```

Undo: run `proxy-workbench tools off env` (removes the shared terminal files without asking; separate tool files such as `git` or `npm` stay as they are) and close that terminal tab.

## WinHTTP (Windows services)

WinHTTP exists only on Windows and is never touched by a plain `tools on`. It needs a separate command (`on` and `off` need administrator rights):

```powershell
proxy-workbench tools winhttp status
proxy-workbench tools winhttp on
proxy-workbench tools winhttp off
```

- `on` reads the current WinHTTP setting, shows the exact `netsh` command and asks before applying. Only after you confirm does it save the previous value in `<data>/tools/winhttp.json` and run `netsh`.
- `off` works offline without asking and restores the exact previous state (direct access or the previous proxy server and bypass list). If you changed WinHTTP manually later, your new value is left untouched, the old server (or direct access) is printed and the saved record is removed.

## Excel (Windows and macOS)

Excel reads the **system proxy** (WinINet on Windows, Network proxy settings on macOS), not WinHTTP and not terminal variables.

1. Start a passwordless local port in Proxy Workbench (or connect the VPN with the system proxy option). Excel cannot handle a proxy password prompt reliably on every version, so use a [passwordless local port](../gateway/group-ports.md) or the connected VPN.
2. Turn on the system proxy in Proxy Workbench with **Connect system proxy** (see [Windows](../gateway/system-proxy-windows.md) or [macOS](../gateway/system-proxy-macos.md)).
3. Restart Excel so it picks up the new settings.
4. Check with **Data > From Web** (Power Query on Windows) using a page that shows your public IP address, or `https://example.com/` just to test access.
5. Undo: click **Disconnect and restore settings** in Proxy Workbench (or run `proxy-workbench unblock down` if you connected the VPN) and restart Excel.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
