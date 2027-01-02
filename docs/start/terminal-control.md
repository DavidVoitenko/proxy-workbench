---
layout: guide
lang: en
title: "Control Proxy Workbench from a terminal"
description: "Connect, check status and sites, and disconnect without opening the app window."
entrance: expert
order: 35
---

# Control Proxy Workbench from a terminal

[Русский](terminal-control.ru.md)

You want to connect, check whether a site opens, and disconnect from a terminal without opening the window, or control a connection that is already running.

With the Python package the command is `proxy-workbench`. With the Windows installer it is `proxy-workbench-cli`.

1. Install the connection component (Mihomo) once if it is missing: `proxy-workbench unblock install`. If the download is blocked, pass the saved pinned Mihomo archive or a `.pwopen` file with `--file FILE` (no password is needed for this).
2. Optional: save your own key, proxy, or subscription address with `proxy-workbench unblock add` (paste the line and press `Ctrl+D`, or `Ctrl+Z` then `Enter` on Windows) or `proxy-workbench unblock add --file FILE`. Skip this step for automatic mode.
3. Connect and keep this terminal open:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Add `--agree` to allow public servers without a prompt. To use your own keys only, run `proxy-workbench unblock up --own` (without `--auto`). Use `--no-system-proxy` to get only a local `127.0.0.1:PORT` proxy (HTTP and SOCKS5), even if the system proxy was turned on earlier. Add `--try-minutes 5` to disconnect by itself after five minutes.
4. In a second terminal, check the state and sites:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Without a site name, `check` tests AI services.
5. Disconnect by pressing `Ctrl+C` in the first terminal, or run `proxy-workbench unblock down` from another terminal.
6. For scripts, add `--json` to `up`, `status`, `check` or `down`. On `up`, `--json` prints one JSON line per update and does not ask prompts (pass `--install` or `--archive FILE` if the component is missing, and `--agree` to allow public servers).

## If it did not work

- **Component missing (`core_missing`).** Run `proxy-workbench unblock install` first, or add `--install` or `--archive FILE` to `up`.
- **No keys saved.** Run `proxy-workbench unblock add` or pass `--auto --agree` to `up`.
- **Another terminal does not see the connection.** Pass the same `--data FOLDER` to both commands.
- **Network settings stayed changed after a crash.** Run `proxy-workbench unblock recover`.
- **More options.** See [Everything about the connection](../vpn/connection-control.md) and [A Linux server without a screen](../vpn/linux-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
