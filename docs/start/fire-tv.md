---
layout: guide
lang: en
title: "Fire TV Stick: install our VPN app"
description: "Put Workbench VPN on a Fire TV with Fire OS 7 or newer, use it with the remote and remove it."
entrance: open
order: 20.6
---

# Fire TV Stick: install our VPN app

[Русский](fire-tv.ru.md)

**The button you need: Connect**

## Will it fit my Fire TV

Open Settings → My Fire TV (or Device & Software) → About and find the system version.

- **Fire OS 7 or newer:** the app can be installed. By [Amazon's list](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) these include Fire TV Stick 4K (2023), 4K Max (2023) and 4K Plus (2025). The 3rd generation Stick, Stick Lite and the first 4K Max fit too.
- **Fire OS 6 or older:** it will not install, because our app needs Android 8 and [Fire OS 6 is Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** our Android file does not install there. Such sticks are, for example, 4K Select and the 2026 sticks, see [the list](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

If it does not fit, use an HDMI cable from a computer or a [router with your own server](tv-console-router.md#for-experienced-people-a-router).

## Install our Android app

1. Open Settings → My Fire TV (or Device & Software) → About, select the device name and press the middle button 7 times. Press Back: Developer Options appear.
2. In the Amazon Appstore install an app that downloads files by address, such as Downloader.
3. In Developer Options [allow apps from unknown sources](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (or Install unknown apps) for that app.
4. In it, open the [download page](https://proxyworkbench.com/download.html) and take the file ending in `android-armv7.apk` ([which file](../phone/personal-vpn-android.md#which-file-to-take)). If the Fire TV refuses it, take the one ending in `android-arm64.apk`.
5. Install it, switch the permission from step 3 off again, and open **Workbench VPN**.
6. On the first launch press **Get started**. Then press **Connect**, choose **Got it, connect** (also servers of strangers) or **Without strangers’ servers**, and agree to the VPN request.

Do not enter passwords or open banking through servers of strangers.

## The remote in our Android app

- The arrows move the bright outline, the middle button presses, Back returns to the previous page.
- Press down below the last row to reach **Home**, **Countries** and **More**.
- A TV has no camera, so it cannot scan a QR code. To add your own server without typing with the remote, open **More → My own server or proxy → Type on a phone** and send it from a phone on the same home Wi-Fi.
- If the app says that Android showed no permission window, the VPN cannot start. Turn off another VPN set as permanent; if that does not help, use the cable or the router.

## Remove the app

Press **Disconnect**, then on the Fire TV open Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
