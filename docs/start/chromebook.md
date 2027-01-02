---
layout: guide
lang: en
title: "VPN on a Chromebook: proxy or Android app"
description: "Connect a Chromebook through a phone or computer proxy, or install Workbench VPN via Linux and ADB on an unmanaged device."
entrance: open
order: 3.6
---

# VPN on a Chromebook: proxy or Android app

[Русский](chromebook.ru.md)

You want a VPN on a Chromebook, but ChromeOS does not install `.apk` files simply by tapping them like an Android phone.

## Simplest way: proxy from a phone or computer

No Linux or developer toggles are needed ([ChromeOS Wi-Fi settings](https://support.google.com/chromebook/answer/1047420)):

1. Connect the VPN through a server and start sharing on an [Android phone](share-from-phone.md) (same Wi-Fi or the phone’s hotspot) or a [computer](tv-console-router.md) on the same Wi-Fi (not a guest network).
2. On the Chromebook, click the time at the bottom right → Settings → Network → Wi-Fi → your network name.
3. Expand Proxy, choose Manual proxy configuration, and turn on Use the same proxy for all protocols. Enter the **Address** and **Port** shown on the Android phone or computer, leaving login and password empty.
4. Open a site, tap **Yes, allow** on the Android phone or computer, and reload the page if the first load failed.

Apps that ignore the proxy can expose your address. Restore the previous proxy setting (Direct internet connection) when you finish, or sites will stop opening once sharing turns off.

## Install the Android app via Linux and ADB

On a personal (unmanaged) Chromebook that supports [Android apps](https://support.google.com/chromebook/answer/7021273) and [Linux](https://support.google.com/chromebook/answer/9145439), you can install Workbench VPN through [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps):

Before enabling ADB, back up local files. Turning it off later may require a factory reset (Powerwash).

1. Open Settings → Developers → Linux development environment and select Turn on.
2. Under Linux development environment, open Develop Android apps and turn on ADB debugging. The Chromebook restarts.
3. Download the `.apk` from the [download page](https://proxyworkbench.com/download.html#android): pick `x86-64` (under “Older phone, TV box, Chromebook?” if collapsed) for Intel/AMD Chromebooks, or `ARM64` for ARM Chromebooks. Save it in Linux files.
4. In the Linux terminal, install the `adb` package if needed (for example, `sudo apt install adb`). Run `adb connect arc`, confirm the prompt and run `adb install filename.apk`.
5. Open Workbench VPN from the launcher, tap **Get started**, then **Connect**, confirm free servers with **Got it, connect**, and allow the VPN connection when asked.

School or work Chromebooks often block both proxy changes and ADB.

## If it did not work

- ADB option is missing or greyed out. Managed school or work Chromebooks disable local ADB; use the proxy way if allowed, or a [router with your own server](home-router.md).
- App fails to install. Make sure the file matches the processor (`x86-64` or `ARM64`).
- Privacy note. Do not enter passwords or open banking through strangers’ free servers ([How safe is it?](is-it-safe.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
