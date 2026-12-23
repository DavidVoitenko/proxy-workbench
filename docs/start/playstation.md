---
layout: guide
lang: en
title: "PlayStation: PS5 and PS4 through a VPN"
description: "Enter the address and port from an Android phone or computer in PlayStation network settings."
entrance: open
order: 18.1
---

# PlayStation: PS5 and PS4 through a VPN

[Русский](playstation.ru.md)

You cannot install a VPN app on PlayStation, but its network settings accept a proxy. Use an Android phone or a computer on the same home network.

**The button you need: Share the VPN with a TV** (Android)

## From an Android phone

1. Connect **Workbench VPN** on the phone through a server. Direct bypass mode cannot share. How to install the app: [Android](phone-android.md).
2. Open **More → Share the VPN with a TV** and tap **Turn on sharing**. The screen shows an address and a port. Keep this page open.
3. Connect the PlayStation to the same Wi-Fi, to the phone hotspot, or with a LAN cable to the same home router.
4. Open the proxy settings on the console:
   - On PS5 go to Settings → Network → Settings → Set Up Internet Connection, pick your network, press the Options button on the controller, open Advanced Settings and find Proxy Server.
   - On PS4 go to Settings → Network → Set Up Internet Connection, choose Wi-Fi or LAN Cable, then Custom. Leave IP, DHCP, DNS and MTU on automatic or do not specify until Proxy Server appears.
   - If a label differs after a system update, open the saved network settings and look for Proxy Server.
5. Choose Use and type the address and port from the phone. PlayStation has no login or password fields for a proxy.
6. Run Test Internet Connection. The phone asks whether the device is yours: tap **Yes, allow**. Run the internet test on the PlayStation again.

## From a computer

1. Open Proxy Workbench on the computer and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **Phone and other devices**, then **TV and console**, **Console, or a TV with a proxy setting**, and **Show the address and the port**.
3. Enter that address and port on PS5 or PS4 in the same Proxy Server menu.
4. Run the internet test on PlayStation. Press **Yes, allow** on the computer, then repeat the test on the console.

## What goes through and how to switch back

- PlayStation Store, video apps and game downloads go through the VPN.
- Online play mostly uses UDP and goes past a proxy. For that you need a router with [your own server](i-have-a-key.md). See [a TV, a console or a router](tv-console-router.md).
- Approval on the phone lasts only for the current session. If the VPN or Wi-Fi drops, sharing stops automatically.
- When sharing stops or the computer is off, the PlayStation has no internet. Set Proxy Server back to Do Not Use in the same network menu.

## If it did not work

- **The phone or computer does not ask.** The console must be on the same home network. A guest network keeps devices apart. Allow incoming connections if the computer asks about them.
- **It worked and stopped.** The router may have given the phone or computer a new address, or phone sharing stopped. Check the address and enter it again.
- **The store opens, online play does not.** Game traffic over UDP goes past a proxy. Online play needs a router.

Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
