---
layout: guide
lang: en
title: "VPN broke after an iPhone update: check step by step"
description: "Six checks from simple to advanced when a VPN stops connecting or loading sites after an iOS update."
entrance: open
order: 14.3
---

# VPN broke after an iPhone update: check step by step

[Русский](iphone-after-update.ru.md)

After an iOS update, VPN most often stops because the free server list expired, the app needs an App Store update, or the saved VPN configuration needs to be recreated. Work through the steps below from simple to advanced and stop as soon as sites open.

## 1. Test normal internet and restart the iPhone

Turn VPN off in the app and open any regular site. If VPN turns back on by itself, turn off **On Demand Rules** in sing-box or **Connect On Demand** in iPhone VPN settings. If the regular site loads, move on to step 2; if nothing loads, check your Wi-Fi or cellular data first, then restart the iPhone.

## 2. Refresh the server list

Free servers do not last long.

- In [sing-box](https://apps.apple.com/app/id6785326793), open the profile and refresh it (or pick another country on the [iPhone VPN page](https://proxyworkbench.com/iphone.html)).
- In [Hiddify](https://apps.apple.com/app/id6596777532), tap the button with two arrows on the profile card.
- In [Karing](https://apps.apple.com/app/id6472431552), open **My Profiles** and tap the cloud with an arrow.
- If that does not help, pick another country (except your own) from the [servers page](https://proxyworkbench.com/servers.html).

## 3. Update the app in the App Store

Open the App Store and install any update for [sing-box](https://apps.apple.com/app/id6785326793), [Clash Mi](https://apps.apple.com/app/id6744321968), [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064) or [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690). After a major iOS release, developers often publish tunnel fixes.

## 4. Check a second VPN, Wi-Fi proxy, DNS and date

- Open **Settings → General → VPN & Device Management** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Turn off any other VPN and check **DNS**: an old DNS profile can conflict.
- Open **Settings → Wi-Fi**, tap the “i” next to your network and check **Configure Proxy**. Unless you are sharing from your computer, set it to **Off**.
- Make sure date and time are set automatically: a wrong clock breaks encrypted connections.

## 5. Delete and recreate the VPN configuration

1. Open **Settings → General → VPN & Device Management → VPN** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Tap the “i” next to the app, tap **Delete VPN** and confirm.
3. Open the app again, tap connect (in sing-box, tap **Install Network Extension** first), tap **Allow** and enter your iPhone passcode.

If you use an IKEv2 profile, note that starting with iOS 26 Apple dropped older ciphers (DES, 3DES, SHA-1 and weak key groups). You need a modern profile with AES-256-GCM and SHA2-256.

## 6. Try a second app or reset network settings

If one app still fails, add the same list to a second app from the [five-app table](iphone-apps.md). As a last resort, open **Settings → General → Transfer or Reset iPhone → Reset → Reset Network Settings** ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). This clears saved Wi-Fi passwords and manual VPNs, while keeping your photos, apps and files.

Related guides: [How to turn off or remove any VPN](turn-off-vpn.md) · [Connected, but nothing opens](connected-but-nothing-opens.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
