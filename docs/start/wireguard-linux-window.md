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

Proxy Workbench can open a `.conf` file straight from the window using the **I have a .conf or .ovpn file** button on the **Internet** tab (supports both WireGuard and AmneziaWG), by pasting text, or by registering a temporary profile in NetworkManager.

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **I have a .conf or .ovpn file**, then choose your `.conf` file or drop it onto the box.
3. Review the country (when detected offline or from the file name), the server address, and the type (`WireGuard` or `AmneziaWG`). The owner of this server will see which sites you open. Keys stay hidden and are never written to the log. If the file has an error (or exceeds 256 KB), the app explains it in plain words.
4. Press **Connect** to save the server and connect through the regular connection flow, or **Add only** to keep it in your list for later.
5. Wait for **You are connected**. To send apps outside the browser through WireGuard too, open **All ways and settings** and turn on **Entire computer** (see [Choose what goes through the VPN](whole-computer.md)).
6. Press **Disconnect** when you want your normal internet back.

If you prefer pasting text by hand, open **I have my own proxy** (if the main screen shows help cards after a failure, it appears among them), paste the contents of the file (both `[Interface]` and `[Peer]`), and press **Check and connect** (if you are already connected, the button is **Add**). From a terminal you can also read the file once with `proxy-workbench unblock add --file tunnel.conf`.

## Native NetworkManager mode (without pasting keys)

If you want Linux NetworkManager to handle the tunnel without pasting keys into a text box, start Desktop with `PROXY_WORKBENCH_HOST_VPN=1` (needs NetworkManager, `nmcli`, `busctl` with JSON, and PyGObject with `Gio`, `GLib`, and `NM` 1.0 supporting `keyfile_read`). Turn off LAN access to the gateway, open **Gateway → Temporary WireGuard**, enter the full path to your `.conf` file (permissions `0400` or `0600`), then press **Review registration → Register profile**. Each review expires after 60 seconds. If NetworkManager provides a profile version (`VersionId`), press **Review connection → Connect VPN**; otherwise manage the shown UUID in system settings. Closing Desktop leaves the VPN running. Full requirements: [WireGuard profile guide](../vpn/wireguard-profile.md) (in Russian).

## If it did not work

- **The text is not recognized.** Make sure you copied both `[Interface]` (`PrivateKey`, `Address`) and `[Peer]` (`PublicKey`, `Endpoint`) completely. For the **Internet** tab uploader, the file must end in `.conf` and be 256 KB or smaller.
- **Entire computer is hidden on Linux.** Make sure you are connected first (the switch appears inside **All ways and settings** only while connected). If it is still hidden, install `polkit` (`pkexec`) and restart Proxy Workbench.
- **Temporary WireGuard rejects the file.** Run `chmod 600 file.conf`, disable LAN gateway access, make sure it is a regular file (not a symlink) up to 16 KB and 256 lines with one `[Interface]` and one `[Peer]`, and remove `PreUp`/`PostUp`/`PreDown`/`PostDown`, `Table`/`FwMark`/`SaveConfig`, or AmneziaWG fields. For AmneziaWG, use the **Internet** tab steps above.
- **Need to keep keys private.** Never send a `.conf` file or its keys in chat or public reports.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
