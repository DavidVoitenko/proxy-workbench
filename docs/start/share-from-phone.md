---
layout: guide
lang: en
title: "Share a phone VPN with another phone or computer"
description: "Send an Android VPN to a second phone, over a USB cable or as a proxy, plus three ways that work with an iPhone."
entrance: open
order: 2.25
---

# Share a phone VPN with another phone or computer

[Русский](share-from-phone.ru.md)

You have a VPN running on your phone and want to share it with a second phone or a computer, or you tried sharing from an iPhone and it did not work.

**The button you need: Share the VPN** (on Android)

## Second phone from Android

1. On the first Android phone, connect **Workbench VPN** through a server. Direct bypass mode cannot share.
2. Turn on the phone hotspot, or connect both phones to the same Wi-Fi network (not a guest Wi-Fi).
3. Open **More → Share the VPN** and tap **Turn on sharing**. A QR code, **Address** and **Port** (usually `8899`) appear.
4. On the second phone, scan the QR code:
   - **Android with Workbench VPN:** tap **Connect through this phone**. All apps go through the first phone, including calls and games over UDP when the server supports UDP.
   - **iPhone or a phone without the app:** open the setup page, copy the `/proxy.pac` address, then open Settings → Wi-Fi → i → Configure Proxy → Automatic and paste it into URL (or enter **Address** and **Port** manually).
5. When the second phone opens a site through the proxy, tap **Yes, allow** on the first Android phone.

## Computer over USB cable or as a proxy from Android

Standard [Android hotspot and USB tethering](https://support.google.com/android/answer/9059108) skip VPN apps ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Use **Share the VPN** instead:

1. Connect **Workbench VPN** through a server on the Android phone.
2. For a USB cable (Windows, Linux, or macOS when USB Ethernet is supported), connect a data cable and turn on USB tethering in Android network settings first. For wireless use, turn on the hotspot or use the same Wi-Fi.
3. Open **More → Share the VPN** and tap **Turn on sharing**. The app shows the local **Address**, **Port** (usually `8899`) and `/proxy.pac` link (it detects USB tethering interfaces automatically).
4. On the computer, set that `/proxy.pac` URL or manual HTTP/HTTPS **Address** and **Port** (login and password empty): Windows (Settings → Network & internet → Proxy), macOS (System Settings → Network → Details → Proxies), Linux network settings, or a single program.
5. Open any site on the computer and tap **Yes, allow** on the Android phone.

Through a proxy setting, browsers, downloads and video go through the phone (TCP only). Turn the proxy back to Off on the computer when you stop sharing, or it will lose internet.

## Three ways if you have an iPhone

iOS [Personal Hotspot](https://support.apple.com/en-us/111785) shares mobile data directly and does not pass third-party VPN apps to other devices. Use one of these three ways instead:

1. Turn on Personal Hotspot on the iPhone only for internet, and run [Proxy Workbench on the computer](connect.md) or [Workbench VPN on Android](phone-android.md).
2. Run [Proxy Workbench on a computer](phone-iphone.md) on the same Wi-Fi and share VPN to the iPhone and other devices (or use a [home gateway on Linux](home-gateway.md)).
3. Put [your own server](i-have-a-key.md) on a [router](home-router.md), so every connected device gets VPN automatically.

## If it did not work

- **The Android phone does not ask to allow.** Turn on USB tethering or hotspot before tapping **Turn on sharing**, and avoid guest Wi-Fi networks that isolate devices.
- **No internet after stopping.** Set the proxy back to Off on the second phone or computer.
- **Privacy note.** Do not enter passwords or open banking through strangers’ free servers ([How safe is it?](is-it-safe.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
