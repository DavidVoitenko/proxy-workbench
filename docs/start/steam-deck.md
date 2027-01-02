---
layout: guide
lang: en
title: "Steam Deck: first update and VPN in Gaming Mode"
description: "Update a new Steam Deck over a VPN network and check whether WireGuard stays connected in Gaming Mode."
entrance: open
order: 19.5
---

# Steam Deck: first update and VPN in Gaming Mode

[Русский](steam-deck.ru.md)

A new Steam Deck cannot download its first update in a restricted network, or your VPN drops when you switch back to Gaming Mode.

## First launch and update

The initial setup screen has no proxy field, and a plain Android hotspot skips VPN. Connect the Steam Deck to a network that already carries VPN:

- A [router with your own server](home-router.md), or a [home gateway on Linux](home-gateway.md).
- A Windows computer running Proxy Workbench with **Entire computer** and internet sharing set up for the hotspot (see [Xbox](xbox.md)).

Per [Valve’s guide](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), LCD models ship in battery storage mode: plug in the power supply briefly before turning the Deck on.

## VPN in Gaming Mode

In Desktop Mode you can add a WireGuard profile to NetworkManager without editing SteamOS files by hand ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Press STEAM → Power → Switch to Desktop (the right trackpad moves the mouse; STEAM + X opens the keyboard).
2. Save a WireGuard `.conf` file from your own WireGuard server or VPN provider (a server set up by Proxy Workbench itself uses VLESS Reality and Hysteria 2, not WireGuard; for connecting other keys see [your own server](i-have-a-key.md)) and copy it onto the Steam Deck.
3. Open System Settings → Connections (or Network) → + → Import VPN connection, select the `.conf` file and save.
4. Click Connect on the new VPN connection and check that a site opens in the browser.
5. Double-click Return to Gaming Mode on the desktop. Check that the VPN is still active after switching modes. Do not assume it will survive sleep or a restart. To turn it off, return to Desktop Mode and disconnect.

Without your own server, you can set a manual HTTP/HTTPS proxy in Desktop Mode network settings using the **Address** and **Port** from [Android Share the VPN](share-from-phone.md) or a computer. When connecting from Android for the first time, tap **Yes, allow** on the phone. Only apps that use the proxy send TCP traffic through it. Online games over UDP can expose your address.

## If it did not work

- VPN disappeared after sleep or an update. Switch to Desktop Mode and reconnect the saved WireGuard profile. Do not install VPN tools through `pacman`, because SteamOS updates wipe system-level changes.
- No internet after stopping sharing. Turn off the manual proxy in Desktop Mode network settings.
- First update stalls. Try a wired Ethernet adapter connected to a router with VPN, or a closer server.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
