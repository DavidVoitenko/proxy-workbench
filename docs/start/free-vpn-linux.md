---
layout: guide
lang: en
title: "Free VPN for Linux without registration"
description: "Run Proxy Workbench on Linux via AppImage, one-command install or CLI, with per-app rules and headless server support."
entrance: open
order: 64
---

# Free VPN for Linux without registration

[Русский](free-vpn-linux.ru.md)

Proxy Workbench is a free, open-source VPN (AGPL-3.0-only) for Linux desktops and servers with no account and no ads. Use the AppImage, the one-command installer or the terminal CLI to route your browser, one program or the whole machine.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to install and connect on Linux

1. Download the Linux AppImage from the [download page](https://proxyworkbench.com/download.html) and verify it with `sha256sum 'FILE'`. Or install with one command: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([details](connect.md#one-command)).
2. If using the AppImage directly, run `chmod u+x 'FILE'` and launch it. The app opens in your browser.
3. Choose **Internet** on the left and press **Connect**.
4. Read the first-time note on free servers and pick **Got it, connect**, or **Only without other people’s servers** to skip them.
5. For terminal tools and apps that ignore the system proxy, turn on [**Entire computer**](whole-computer.md) and confirm the `polkit`/`pkexec` prompt.

Free servers are run by strangers: avoid passwords, banking and work keys on them ([How safe is it?](is-it-safe.md)). If you prefer a WireGuard desktop window, see [WireGuard on Linux with a window](wireguard-linux-window.md).

## Does it work on a Linux server without a screen?

Yes. With kernel 5.12 or newer, `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` routes the whole server through your address and keeps the SSH port reachable. Full steps and `systemd` setup: [Send all of Linux through one address](linux-whole-system.md).

## Can I send only one Linux program through the VPN?

Yes. In the desktop app pick **Only these programs through the VPN** under **Choose which sites go through the connection → Programs** and enable **Entire computer**. In the terminal, pass `--device --only-app /path/to/program` ([details](whole-computer.md#only-some-programs)).

## How do I uninstall Proxy Workbench cleanly?

Run `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` to remove the app while keeping your data, after it restores your system proxy settings. See [Remove the app](remove-the-app.md) if anything needs manual cleanup.

## If it did not work

- **The Entire computer switch is hidden.** Install `polkit` (`pkexec` on some distributions) and restart the app.
- **Another VPN (WireGuard, Tailscale) is active.** `--device` refuses to overwrite it; disconnect it first or use browser-only mode.
- **AppImage does not start.** Check `chmod u+x 'FILE'` and whether your system supports FUSE, or try the terminal CLI.
- **Free servers drop out often.** For daily servers or work machines, [your own server](own-server.md) is steadier.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
