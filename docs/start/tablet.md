---
layout: guide
lang: en
title: "VPN for a tablet: Android and iPad"
description: "Install Workbench VPN on an Android tablet (Android 8 or later) or use a free App Store app with our open list on an iPad."
entrance: open
order: 3.5
---

# VPN for a tablet: Android and iPad

[Русский](tablet.ru.md)

Yes, it works on tablets. An Android tablet (Android 8 or newer) runs our free **Workbench VPN** app directly. An iPad (iPadOS 15 or newer) connects through a free App Store app with our open server list, or through a computer or Android phone.

**The button you need: Connect**

## On an Android tablet

You need Android 8 or newer and no account.

1. On the tablet, open the [download page](https://proxyworkbench.com/download.html#android) and tap the Android file (`.apk`). Take `ARM64` first; if the tablet refuses it, use `ARMv7` (or `x86-64` on a Chromebook or emulator).
2. Open the downloaded file. Allow your browser to install apps when asked, then tap **Install**.
3. Open **Workbench VPN**, tap **Get started**, then **Connect**.
4. Choose **Got it, connect** to include free servers of strangers, or **Without strangers’ servers** to skip them.
5. Confirm the Android VPN permission request ([Google](https://support.google.com/android/answer/9089766)).
6. Wait for **Connected** (if you chose **Without strangers’ servers** and have no server of your own, the line below may say **No server**, or the app may stop because a server is needed), then turn off the unknown-apps install permission for your browser in Android settings.

For Android installation errors (including Samsung **Auto Blocker**), USB installation and extra options, see [Open blocked sites on an Android phone](phone-android.md#does-not-install).

## On an iPad

Our own app is not in the App Store. Instead, install a free third-party app (made outside this project) and add our open server list, which is checked every 3 hours:

1. Install **Hiddify Proxy & VPN** from the [App Store](https://apps.apple.com/app/id6596777532) (developer Holistic Resilience, iPadOS 15.5 or newer). If it is missing in your region, install **Karing** from the [App Store](https://apps.apple.com/app/id6472431552) (developer Supernova Nebula LLC, iPadOS 15.0 or newer).
2. Open the [servers page](https://proxyworkbench.com/servers.html) on the iPad and scroll to **Countries**.
3. For Hiddify, open it once to finish the first-launch screen (**Region** → **Start**). Then on the servers page tap **Hiddify** in any country row other than your own, confirm **Add profile?** → **OK**, and press **Tap to connect**. For Karing, tap **Copy link** on the servers page and import it as shown in [the iPhone and iPad guide](iphone-without-computer.md#if-hiddify-is-not-in-your-app-store).
4. Allow the VPN configuration when iPadOS asks ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) and wait for **Connected**.

You can also connect an iPad [through a computer](phone-iphone.md) or [from an Android phone](android-hotspot-vpn.md).

## What to know

- Free servers belong to strangers, and their owners see which sites you open. They are fine for sites and video, not for passwords, banking or documents. See [How safe is it?](is-it-safe.md).
- To move your own servers between Android devices, use **More → Move to another phone** (also works on tablets).
- Free servers come and go. For a steady connection every day, add [your own server](i-have-a-key.md) or [your own proxy](own-proxy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
