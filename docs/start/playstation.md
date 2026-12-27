---
layout: guide
lang: en
title: "PlayStation: PS5 and PS4 through a VPN"
description: "Enter the address and port from an Android phone or computer in PlayStation network settings."
entrance: open
order: 17
---

# PlayStation: PS5 and PS4 through a VPN

[Русский](playstation.ru.md)

You cannot install a VPN app on PlayStation, but its network settings accept a proxy. A proxy is an address of your phone or computer that sends the console's web traffic through the VPN.

**What you need:** a PS5 or PS4, and an Android phone or computer connected to the same home Wi-Fi or phone hotspot (or to the same router by cable). A guest Wi-Fi separates devices and will not work.

**The button you need: Share the VPN** (Android)

## From an Android phone

1. Connect **Workbench VPN** on the phone through a server. Direct bypass mode cannot share. How to install the app: [Android](phone-android.md).
2. On the main page tap **Give the VPN to a TV** (or open **More → Share the VPN**) and tap **Turn on sharing**. Keep this page open: the **Address** and **Port** stand right below the steps (the port is usually `8899`).
3. Connect the PlayStation to the same Wi-Fi, to the phone hotspot, or with a LAN cable to the same home router.
4. Open the proxy settings on the console:
   - On PS5 go to Settings → Network → Settings → Set Up Internet Connection. Highlight your Wi-Fi or LAN network, press the Options button on the DualSense controller, choose Advanced Settings, and open Proxy Server.
   - On PS4 go to Settings → Network → Set Up Internet Connection, choose Use Wi-Fi or Use a LAN Cable, then Custom. Leave IP Address Settings on Automatic, DHCP Host Name on Do Not Specify, DNS Settings on Automatic, and MTU Settings on Automatic until Proxy Server appears.
   - If a label differs after a system update, open the saved network settings and look for Proxy Server.
5. Choose Use and type the address and port shown on the phone. PlayStation has no login or password fields for a proxy.
6. Run Test Internet Connection on the console. The phone asks whether the device is yours: tap **Yes, allow**. Run Test Internet Connection again.

**How to see that it works:** the connection test on PlayStation succeeds, the console address appears under **Allowed devices** on the phone, and the store or video opens in the VPN country.

## From a computer

1. Open Proxy Workbench on the computer and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **All ways and settings → Connect a phone, a TV, a console or a router**, then **TV and console**, **Console, or a TV with a proxy setting**, and **Show the address and the port**. The **Address** and **Port** appear on that page (usually port `8888`, `8080` or `3128`). On a public Wi-Fi without a password, the app asks first because strangers share that network.
3. Enter that address and port on PS5 or PS4 in the same Proxy Server menu and choose Use.
4. Run Test Internet Connection on PlayStation. Press **Yes, allow** on the computer, then repeat Test Internet Connection on the console.

**How to see that it works:** the computer shows **It works through this computer.** next to the console address, and the PlayStation test passes.

## What goes through and how to switch back

- PlayStation Store, video apps and game downloads go through the VPN (TCP only).
- Online play mostly uses UDP and goes past a proxy. For online play you need [your own server](i-have-a-key.md) on a router, or [VPN for the whole home](home-gateway.md) on a wired Linux computer with your own server (free servers fit the store, video and downloads, not online play with friends). See [a TV, a console or a router](tv-console-router.md).
- On the Android phone, approval lasts only for this session. If the VPN or Wi-Fi drops, sharing stops automatically. Tap **Disconnect** beside the device or **Turn off sharing** to end it.
- On the computer, access stays saved on the same home network after a restart (up to 8 devices at once). Use **Remove** beside the device or **Turn off for all** to end it.
- When sharing stops or the computer is off, the PlayStation has no internet. Open the same Proxy Server menu and set it back to Do Not Use.

## If it did not work

- **The phone or computer does not ask.** The console must be on the same home network, not on guest Wi-Fi. Allow incoming connections if the computer firewall asks about them.
- **It worked and stopped.** The router may have given the phone or computer a new address, or phone sharing stopped. Check the screen again and enter the current address and port on the console.
- **The store opens, online play does not.** Game traffic over UDP goes past a proxy. Online play needs a router with your own server.
- **No internet after turning sharing off.** Set Proxy Server back to Do Not Use on the PlayStation.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
