---
layout: guide
lang: en
title: "Xbox through a VPN: hotspot, cable or router"
description: "An Xbox has no proxy setting. Working ways: a Windows hotspot, a cable from a computer, or a router."
entrance: open
order: 19
---

# Xbox through a VPN: hotspot, cable or router

[Русский](xbox.ru.md)

Xbox Series X|S and Xbox One have no proxy setting in their network menu. In Settings → General → Network settings → Advanced settings there are only IP, DNS, alternate MAC address, alternate port and QoS tags. You cannot enter an address and port from a phone or computer. Use a Windows computer with the VPN for the whole computer, or a router.

**What you need:** an Xbox Series X|S or Xbox One, and either a Windows computer running Proxy Workbench or a router with your own server.

**The button you need: Entire computer**

## Mobile hotspot on a Windows computer

On Windows 11 24H2 or later, Proxy Workbench can start a temporary Wi-Fi network with the VPN in one button:

1. If you do not have the app yet, [download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Close Proxy Workbench and run it as administrator.
2. Connect through a server (not Tor). In **All ways and settings**, turn on **Entire computer**. In **All ways and settings → Choose which sites go through the connection**, keep **Everything** selected, turn on **Always hide my address**, and remove any app or site exceptions.
3. Open **All ways and settings → Connect a phone, a TV, a console or a router → TV and console** and press **Share VPN over Wi-Fi**.
4. Join the shown Wi-Fi network with the new password on Xbox before leaving this page (the password disappears when you leave), and set manual DNS to `1.1.1.1` and `1.0.0.1` in the console network settings.
5. When you finish, press **Turn off Wi-Fi sharing and restore settings**. Restore your previous DNS settings on the Xbox. While sharing is active, a VPN outage stops traffic from the console.

On older Windows versions, you can try the built-in mobile hotspot manually:

1. Open Proxy Workbench on Windows and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Open **All ways and settings** and turn on **Entire computer**. Press **Yes** when Windows asks for permission, and wait for **All browsers and apps**. See [choose what goes through the VPN](whole-computer.md).
3. In Windows open Settings → Network & internet → Mobile hotspot. Choose the internet connection to share, pick Wi-Fi, note the network name and password, and turn Mobile hotspot on.
4. On Xbox press the Xbox button, open Profile & system → Settings → General → Network settings, and connect to that Windows Wi-Fi network.

On some Windows versions, Mobile hotspot shares the physical Wi-Fi or Ethernet adapter directly instead of the VPN tunnel. Check whether the Xbox store or apps see the VPN country; if Xbox still shows your regular address or region, use the button above on Windows 11 24H2+, the Ethernet cable method or a router below.

## Ethernet cable from a Windows computer

1. Connect the Xbox to the Windows computer with an Ethernet cable. Keep **Entire computer** turned on in Proxy Workbench.
2. On Windows press Win+R, type `ncpa.cpl` and press Enter. Open Properties of the active VPN network adapter, go to the Sharing tab, allow other network users to connect through this computer's internet connection, and choose the Ethernet adapter connected to the Xbox.
3. On Xbox open Profile & system → Settings → General → Network settings → Advanced settings. Keep IP settings and DNS settings on Automatic.

## Four numbers from a computer

This way carries sites as well as games with voice, and works on Windows and macOS without a hotspot. You type an address, a mask, a gateway and a DNS into the Xbox, and the router stays as it was. Step by step: [any TV or console through a computer](tv-through-computer.md).

## A router

This is the most reliable way for Xbox, and the computer can stay off. You need [your own server](i-have-a-key.md). In Proxy Workbench open **All ways and settings → Connect a phone, a TV, a console or a router** → **Router** and save a file for WireGuard or OpenClash. See [a TV, a console or a router](tv-console-router.md) and [router setup](../phone/other-devices.md#router).

If you have an always-on Linux computer connected to the router by Ethernet cable with Docker, you can also use [VPN for the whole home](home-gateway.md): enter a free static IP address and subnet mask for the Xbox, and set both **Gateway** and **DNS** to that container's address without changing the router. For online play and voice chat over UDP, your own server is still better than a free server.

## Xbox Cloud Gaming

According to [Microsoft’s requirements](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), cloud gaming needs at least 20 Mbps download speed (up to 18 Mbps for 1080p and up to 30 Mbps for 1440p), low latency and low packet loss over Ethernet or 5 GHz Wi-Fi. On a computer check [Speed and cleanliness](check-connection.md); on Android open **More → Games and calls** and **More → Speed and cleanliness** ([Android](phone-android.md)). Free servers seldom hold a steady stream; use [your own server](i-have-a-key.md).

## How to see that it works

Run Test network connection on Xbox and open the store or a video app: it should see the VPN country.

## What goes through and how to switch back

- Through a Windows tunnel or router, the store, video and downloads use the VPN; online play and voice over UDP work best with your own server on a router.
- When you finish, press **Turn off Wi-Fi sharing and restore settings** (or turn off Mobile hotspot / internet sharing on older Windows), restore automatic DNS if you changed it, and reconnect Xbox to your home Wi-Fi.

## If it did not work

- **Xbox sees your regular address.** Windows Mobile hotspot bypassed the VPN: use **Share VPN over Wi-Fi** on Windows 11 24H2+, Ethernet cable sharing, or a router.
- **Online play or voice chat fails.** Often UDP or NAT on a free server: try another server or your own server on a router.
- **No internet after unplugging the cable.** Reconnect Xbox to home Wi-Fi with automatic IP and DNS.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
