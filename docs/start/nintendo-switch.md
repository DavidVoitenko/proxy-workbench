---
layout: guide
lang: en
title: "Nintendo Switch and Switch 2 through a VPN"
description: "Enter the address and port from an Android phone or computer in Switch network settings."
entrance: open
order: 18.2
---

# Nintendo Switch and Switch 2 through a VPN

[Русский](nintendo-switch.ru.md)

You cannot install a VPN app on Nintendo Switch or Switch 2, but the network settings include a manual proxy. Use an Android phone or a computer on the same network.

**The button you need: Share the VPN with a TV** (Android)

## From an Android phone

1. Connect **Workbench VPN** on the phone through a server. Direct bypass mode cannot share. How to install the app: [Android](phone-android.md).
2. Open **More → Share the VPN with a TV** and tap **Turn on sharing**. The screen shows an address and a port.
3. Connect the Switch or Switch 2 to the same Wi-Fi, to the phone hotspot, or with a LAN cable to the same router.
4. Open the proxy settings: HOME Menu → System Settings → Internet → Internet Settings. Select your saved network, choose Change Settings, and set Proxy Settings to On. If a label differs slightly between Switch and Switch 2 system updates, open the saved network settings and look for Proxy.
5. Enter the phone address into Server and the port into Port. Keep Auto-Authentication set to Off. Select Save, then **OK**.
6. Connect to the network or start the connection test. The phone asks whether the device is yours: tap **Yes, allow**. Run the test on the console again.

## From a computer

1. Open Proxy Workbench on the computer and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **Phone and other devices**, then **TV and console**, **Console, or a TV with a proxy setting**, and **Show the address and the port**.
3. Enter that address and port on the Switch or Switch 2 under Proxy Settings and save.
4. Run the connection test on the console. Press **Yes, allow** on the computer, then repeat the test.

## What goes through and how to switch back

- Nintendo eShop, updates, downloads and video go through the VPN.
- Online play mostly uses UDP and goes past a proxy. For that you need a router with [your own server](i-have-a-key.md). See [a TV, a console or a router](tv-console-router.md).
- Approval on the phone lasts only for the current session. If the VPN or Wi-Fi drops, sharing stops automatically.
- When sharing stops or the computer is off, the console has no internet. Set Proxy Settings back to Off and save.

## If it did not work

- **The phone or computer does not ask.** The console must be on the same home network. A guest network keeps devices apart. Allow incoming connections if the computer asks about them.
- **It worked and stopped.** The router may have given the phone or computer a new address, or phone sharing stopped. Check the address and enter it again.
- **eShop opens, online play does not.** Game traffic over UDP goes past a proxy. Online play needs a router.

Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
