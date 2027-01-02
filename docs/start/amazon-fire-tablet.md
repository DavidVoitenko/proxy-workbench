---
layout: guide
lang: en
title: "VPN on an Amazon Fire tablet"
description: "Check whether your Fire tablet runs Fire OS 7 or newer, then install Workbench VPN or use a Wi-Fi proxy."
entrance: open
order: 3.7
---

# VPN on an Amazon Fire tablet

[Русский](amazon-fire-tablet.ru.md)

Amazon Fire tablets do not include Google Play, and older Fire OS versions are too old for Workbench VPN (Android app).

## Check your Fire OS version

Open **Settings → Device Options → System Updates** to see your Fire OS version (see [Amazon’s tablet model list](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (based on Android 11, API 30) meets the Android version requirement. Examples include Fire 7 (12th gen, 2022), Fire HD 8 (12th gen, 2022 and 2024), Fire HD 10 (13th gen, 2023) and Fire Max 11 (13th gen, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (based on Android 9) also fits.
- Fire OS 6 (based on Android 7.1) or older: Workbench VPN requires Android 8 or later and will not install. Use a Wi-Fi proxy from a [phone](share-from-phone.md) or [computer](tv-console-router.md#old-phone), or a [router](home-router.md).

## Install the Android app on Fire OS 7+

1. Open Silk Browser on the tablet, go to the [download page](https://proxyworkbench.com/download.html#android) and download the `ARM64` `.apk` file. If it refuses to install, try `ARMv7`.
2. Open **Settings → Security & Privacy → Apps from Unknown Sources** (or Install unknown apps).
3. Allow Silk Browser (or the Files app you will open the `.apk` with) to install apps.
4. Open the downloaded `.apk` and tap **Install**.
5. Return to the same setting from step 2 and turn the permission back off.
6. Open Workbench VPN, tap **Get started**, then **Connect**. On the **Free servers** screen tap **Got it, connect** (or **Without strangers’ servers**), then confirm the VPN prompt.

Free servers belong to strangers, who can see which sites you visit. Avoid banking and passwords on them ([How safe is it?](is-it-safe.md)).

## If it did not work

- “There was a problem parsing the package.” Check the Fire OS version first. If you have Fire OS 7+, try downloading the file again.
- Wrong architecture error. Try the `ARMv7` `.apk` from the same download page.
- Warning about an unknown developer. That is normal outside the Amazon Appstore. If a warning names malware or a virus, stop and do not disable security checks.
- Need another option. Share VPN over Wi-Fi proxy from a [computer](tv-console-router.md#old-phone) or [Android phone](share-from-phone.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
