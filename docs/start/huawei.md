---
layout: guide
lang: en
title: "VPN on a Huawei phone or tablet"
description: "Check whether your Huawei device runs EMUI/HarmonyOS 2 to 4 or HarmonyOS NEXT (5+) to install Workbench VPN or use a proxy."
entrance: open
order: 2.3
---

# VPN on a Huawei phone or tablet

[Русский](huawei.ru.md)

You want Workbench VPN on a Huawei device, and it is unclear whether the `.apk` file will install or you need a computer proxy instead.

## Check Android compatibility

Check Settings → About phone (see [Huawei Support](https://consumer.huawei.com/en/support/) and [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| System version | Can run Workbench VPN? | What to do |
| --- | --- | --- |
| EMUI 10 to 14 | If the device supports Android 10 or newer | Install Workbench VPN directly below |
| HarmonyOS 2 to 4 with Android app support | If the device supports Android 10 or newer | Install Workbench VPN directly below |
| EMUI 9 or older (Android 9 or older) | No | Use Wi-Fi proxy from a [computer](tv-console-router.md#old-phone) or [another phone](share-from-phone.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | No | Does not run Android `.apk` files; use a proxy from a [computer](tv-console-router.md), [another phone](share-from-phone.md), or a [router](home-router.md) |

## Install on EMUI 10+ or HarmonyOS 2 to 4 (Android)

1. Open the [download page](https://proxyworkbench.com/download.html#android) and download the `ARM64` `.apk` file.
2. Open Settings → Security (or Security & privacy) → More settings → Install apps from external sources, and allow your browser.
3. Open the downloaded `.apk`. If HarmonyOS App Guard warns the app is not from AppGallery, proceed only if you downloaded it from our official page and checked SHA-256.
4. Open Workbench VPN, tap **Get started**, then **Connect**, and agree to the VPN prompt.
5. Turn off the external-sources permission from step 2. Optionally open Settings → Battery → App launch, find Workbench VPN, turn off Manage automatically and keep Run in background enabled so the phone does not close the VPN.

Free servers belong to strangers, who can see which sites you visit. Avoid banking and passwords on them ([How safe is it?](is-it-safe.md)).

## If it did not work

- The file does not open or says incompatible. Your device may run HarmonyOS NEXT (5+) or EMUI 9 or older. Use a Wi-Fi proxy from a [computer](tv-console-router.md) or [Android phone](share-from-phone.md), or a [router with your own server](home-router.md).
- The system reports malware or a virus. Stop immediately and do not bypass the warning; verify the file’s SHA-256 on the download page.
- VPN disconnects when the screen turns off. Check the App launch battery setting from step 5.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
