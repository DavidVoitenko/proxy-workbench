---
layout: guide
lang: en
title: "Free VPN for Smart TV and TV boxes"
description: "Install Workbench VPN directly on Android TV, Google TV and Fire TV (Fire OS 8+), or see honest options for Samsung, LG and Apple TV."
entrance: open
order: 65
---

# Free VPN for Smart TV and TV boxes

[Русский](free-vpn-tv.ru.md)

On Android TV, Google TV (Android 10+) and Fire TV (Fire OS 8+), you can install **Workbench VPN** directly on the TV for free without an account. On Samsung (Tizen), LG (webOS), Apple TV (tvOS) and Roku, our app cannot install, so use HDMI mirroring, a router or another option below.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to install on Android TV, Google TV or Fire TV

1. Check the system inside your TV under **Settings → About** ([brand guide](tv-brands.md)). You need Android 10 or newer, or Fire OS 8 or newer ([Fire TV guide](fire-tv.md)).
2. Put the APK (`android-arm64.apk`, or `android-armv7.apk` if refused) on the TV via a TV browser/Downloader from the [download page](https://proxyworkbench.com/download.html), a USB stick, or **Share over Wi-Fi** from an Android phone ([details](android-tv.md)).
3. Unlock developer options (press OK 7 times on Build/device name) and allow unknown-app installs for your browser, Downloader or file manager.
4. Install and open **Workbench VPN**. Focus sits on **Connect**: press **OK**, choose **Got it, connect** or **Without strangers’ servers**, and confirm the Android VPN prompt.
5. Turn off the unknown-apps permission afterwards. Use **More → Turn on automatically** if you want Always-on VPN after a restart.

Free servers are run by strangers and can drop during video: do not sign into sensitive accounts through them ([How safe is it?](is-it-safe.md)). For steady daily viewing, [your own server](own-server.md) works better.

## Can I install the app on Samsung, LG or Apple TV?

No. Consumer Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA and Titan OS models cannot run Android APKs. Use an HDMI cable or whole-screen mirror from a computer, a router with [your own server](tv-console-router.md), the Linux [home gateway](home-gateway.md), or a free App Store VPN on tvOS 17+ ([Samsung and LG](tv-samsung-lg.md), [Apple TV](apple-tv.md)).

## Which APK file fits my TV box?

Try `android-arm64.apk` first. If the TV or box rejects it as incompatible, install `android-armv7.apk` from the same [download page](https://proxyworkbench.com/download.html#android).

## Does casting from a phone video player use the phone’s VPN?

Usually no. A cast or AirPlay button inside a video player tells the TV to load the video directly, bypassing the phone’s VPN. Mirror the whole screen or connect a computer over HDMI instead (some paid services block mirroring).

## If it did not work

- **The APK will not install.** Verify Android 10 or newer and try `android-armv7.apk`.
- **No Android VPN prompt appears.** Some TV boxes remove the system VPN dialog. Use an HDMI cable or a router instead.
- **The TV lost internet after manual proxy sharing stopped.** Turn off the manual proxy in the TV’s network settings.
- **Video buffers or stops on free servers.** Switch to another country or use [your own server](own-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
