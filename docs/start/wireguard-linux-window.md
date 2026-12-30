---
layout: guide
lang: en
title: "WireGuard on Linux with a window"
description: "Connect your WireGuard or AmneziaWG .conf file in the Proxy Workbench window on Linux."
entrance: expert
order: 37
---

# WireGuard on Linux with a window

[Русский](wireguard-linux-window.ru.md)

You have a WireGuard `.conf` file on Linux and want to connect from the Proxy Workbench window instead of running `wg-quick` by hand.

Proxy Workbench already supports two ways to use a `.conf` file on Linux: pasting it in the **Internet** window (supports both WireGuard and AmneziaWG), or registering a temporary profile in NetworkManager.

1. Open Proxy Workbench on Linux and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Open your `.conf` file in a text editor and copy all of it (both `[Interface]` and `[Peer]`). If you prefer to read the file once from a terminal, run `proxy-workbench unblock add --file tunnel.conf` and skip step 3.
3. Press **I have my own proxy**, paste the contents into the field and press **Check and connect**.
4. Wait for **You are connected**. To send apps outside the browser through WireGuard too, open **All ways and settings** and turn on **Entire computer** (see [Choose what goes through the VPN](whole-computer.md)).
5. Press **Disconnect** when you want your normal internet back.

## Native NetworkManager mode (without pasting keys)

If you want Linux NetworkManager to handle the tunnel without pasting keys into a text box, start Desktop with `PROXY_WORKBENCH_HOST_VPN=1` (needs NetworkManager, `nmcli`, `busctl` with JSON and PyGObject). Turn off LAN access to the gateway, open **Gateway → Temporary WireGuard**, enter the full path to your `.conf` file (permissions `0400` or `0600`), then press **Review registration → Register profile** and **Review connection → Connect VPN**. Full requirements: [WireGuard profile guide](../vpn/wireguard-profile.md) (in Russian).

## If it did not work

- **The text is not recognized.** Make sure you copied both `[Interface]` (`PrivateKey`, `Address`) and `[Peer]` (`PublicKey`, `Endpoint`) completely.
- **Entire computer is hidden on Linux.** Install `polkit` (`pkexec`) and restart Proxy Workbench.
- **Temporary WireGuard rejects the file.** Run `chmod 600 file.conf`, disable LAN gateway access, and remove `PreUp`/`PostUp` commands or AmneziaWG fields. For AmneziaWG, use the **Internet** tab steps above.
- **Need to keep keys private.** Never send a `.conf` file or its keys in chat or public reports.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
