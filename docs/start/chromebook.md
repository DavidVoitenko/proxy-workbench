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

1. Start sharing from an [Android phone](share-from-phone.md) or a [computer](tv-console-router.md) on the same Wi-Fi (not a guest network).
2. On the Chromebook, click the time at the bottom right → Settings → Network → Wi-Fi → your network name.
3. Expand Proxy, pick Manual proxy configuration and turn on Use the same proxy for all protocols (or paste the `/proxy.pac` link if offered).
4. Enter the **Address** and **Port** shown on the Android phone or computer, leaving login and password empty.
5. Open a site and tap **Yes, allow** on the Android phone or computer.

When you finish, switch Proxy back to Direct internet connection, or the Chromebook will lose internet. Proxies requiring a login prompt are not supported natively by ChromeOS.

## Install the Android app via Linux and ADB

On a personal (unmanaged) Chromebook that supports [Android apps](https://support.google.com/chromebook/answer/7021273) and [Linux](https://support.google.com/chromebook/answer/9145439), you can install **Workbench VPN** through [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps):

1. Open Settings → Developers → Linux development environment and select Turn on.
2. Under Linux development environment, open Develop Android apps and enable Enable ADB debugging. The Chromebook restarts.
3. Download the `.apk` from the [download page](https://proxyworkbench.com/download.html#android): pick `x86-64` for Intel/AMD Chromebooks, or `ARM64` for ARM Chromebooks. Save it in Linux files.
4. Open Terminal and install the file with `adb install filename.apk` (confirm the ADB prompt if shown).
5. Open **Workbench VPN** from the launcher, tap **Get started** and **Connect**.

Turning ADB debugging off later on a consumer Chromebook may require a factory reset (Powerwash). School or work Chromebooks often block both proxy changes and ADB.

## If it did not work

- **ADB option is missing or greyed out.** Managed school or work Chromebooks disable local ADB; use the proxy way if allowed, or a [router with your own server](home-router.md).
- **App fails to install.** Make sure the file matches the processor (`x86-64` or `ARM64`).
- **Privacy note.** Do not enter passwords or open banking through strangers’ free servers ([How safe is it?](is-it-safe.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
