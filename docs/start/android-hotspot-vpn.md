---
layout: guide
lang: en
title: "Android hotspot does not share VPN"
description: "Why a regular Android hotspot skips the VPN, and how to share Workbench VPN with a laptop, tablet, TV or console."
entrance: open
order: 2.2
---

# Android hotspot does not share VPN

[Русский](android-hotspot-vpn.ru.md)

Standard Android sends hotspot traffic straight to your mobile carrier and skips any VPN app ([Android hotspot](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). That is why devices connected to your hotspot see your usual address. To put them through the VPN, turn on **Share the VPN** in **Workbench VPN**.

When the VPN is connected and your hotspot is on, **Workbench VPN** shows this line on the main screen: **“You share your internet. Those devices go past the VPN.”**

**The button you need: Share the VPN** (on Android)

## How to share the VPN on Android

1. Connect **Workbench VPN** through a server. The mode without a server and private pool mode cannot share.
2. Turn on the phone hotspot, or connect both devices to the same Wi-Fi network.
3. On the main page tap **Share the VPN** under the hotspot warning (or **Give the VPN to a TV** when the hotspot is off; you can also open **More → Share the VPN**), then tap **Turn on sharing**. A QR code, **Address** and **Port** appear (usually port `8899`; if it is busy, the phone picks another free port).
4. Connect the other device to the same hotspot or Wi-Fi and configure it:
   - **Phone or tablet:** point the camera at the QR code. A setup page opens with steps and copy buttons. On iPhone and iPad, set **Settings → Wi-Fi → i → Configure Proxy → Automatic**, paste the `/proxy.pac` address from that page into **URL**, and tap **Save**. On another Android phone with **Workbench VPN**, tap **Connect through this phone** on that page, open the downloaded file in **Workbench VPN**, tap Add and connect.
   - **Computer, TV or console:** open network settings, choose manual proxy, and enter the **Address** and **Port** shown on the phone. Leave login and password empty.
5. When the other device actually opens a site through the proxy, the first phone asks whether it is yours. Tap **Yes, allow**.

Opening the setup page or `/proxy.pac` does not trigger the approval prompt. Each allowed device stays approved only for this session.

## What goes through the VPN

- Through a proxy setting (computer, iPhone, iPad, TV, console): browsers, video and downloads go through the phone (TCP only). Most online games over UDP and apps that ignore proxy settings go past it.
- **On another Android phone with Workbench VPN:** all apps go through the first phone, including calls and games over UDP if the active server supports UDP.
- **Android TV or TV box:** it is better to install [Workbench VPN directly on the TV](android-tv.md).

More details and troubleshooting: [A TV, a console or a router: from an Android phone](tv-console-router.md#from-an-android-phone).

## When you finish

1. Tap **Disconnect** next to a single device, or **Turn off sharing** on Android to stop for all. Sharing also stops automatically if the VPN or Wi-Fi drops (during a server switch or hotspot restart, it pauses and waits to resume; after a hotspot restart, allowed devices are cleared).
2. On the other device, turn the manual or automatic proxy back to **Off**, or it will have no internet.

Do not open banking or enter passwords through strangers’ free servers ([How safe is it?](is-it-safe.md)).

For a second phone, a computer over a USB cable, using the phone as a proxy, or three ways with an iPhone, see [Share a phone VPN with another phone or computer](share-from-phone.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
