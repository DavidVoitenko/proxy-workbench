---
layout: guide
lang: en
title: "Older iPhone: which free app installs on your iOS version"
description: "Table of free App Store apps by iOS version and what to do on an iPhone running iOS 12, 13 or 14."
entrance: open
order: 14.2
---

# Older iPhone: which free app installs on your iOS version

[Русский](iphone-old.ru.md)

Check your iOS version in **Settings → General → About** ([Apple](https://support.apple.com/109065)). On iOS 15.0 and newer, [sing-box](iphone-auto-switch.md) and four of the five apps in the [five-app table](iphone-apps.md) install directly; Hiddify needs iOS 15.5 or newer. On iOS 12–14, use [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197), or connect through a computer on your home Wi-Fi with no app on the iPhone.

| iOS version | Free app (developer) | Good to know |
| --- | --- | --- |
| iOS 15.5 or newer | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) and every iOS 15.0 app | The [servers page](https://proxyworkbench.com/servers.html) has a one-tap **Hiddify** button |
| iOS 15.0 or newer | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | Paste the subscription link from the [servers page](https://proxyworkbench.com/servers.html); see the [five-app table](iphone-apps.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick supports Shadowsocks, Trojan and VMess; our [encrypted DNS profile](iphone-dns-proxy.md) also works ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 offers encrypted DNS and WARP, though strict networks may block it |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | Supports VLESS, VMess, Trojan and Shadowsocks |

Minimum iOS versions and free pricing were checked via the App Store (`itunes.apple.com/lookup`).

## What to do on iOS 12–14

1. Install [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) or [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+). App availability depends on the country of your Apple account.
2. Open the [servers page](https://proxyworkbench.com/servers.html), scroll to **Countries** and tap **Copy link** in the row of any country except your own (or paste your own server key). Older apps may skip newer protocols (such as REALITY or Hysteria2), so prefer plain VLESS, VMess, Trojan or Shadowsocks entries or your own server.
3. If no app installs on the iPhone, use **Without apps, over this Wi-Fi** from a computer ([guide](phone-iphone.md#2-without-apps-over-this-wi-fi)) or a Linux [home gateway](home-gateway.md). Both work on any iOS version with Wi-Fi.

Other people make these apps, and this project does not control them. Check the developer name in the App Store so you do not install a paid look-alike.

Strangers run the free servers and see which sites you open. Do not type passwords or open your bank through them.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
