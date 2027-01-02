---
layout: guide
lang: en
title: "Apple TV through a VPN"
description: "Set up VPN on Apple TV (tvOS 17 or newer) with a free App Store app for your own server, or use the Linux home gateway without installing apps."
entrance: open
order: 20.8
---

# Apple TV through a VPN

[Русский](apple-tv.ru.md)

Our own app does not run on Apple TV. With a Windows or macOS computer turned on nearby, the easiest way is to [type four numbers from it](tv-through-computer.md). You have two main options: install a free third-party VPN app on Apple TV (tvOS 17 or newer) where you add your own server or our open list, or run our [home gateway](home-gateway.md) on a wired Linux computer without installing anything on Apple TV.

## 1. Free App Store app on Apple TV (tvOS 17 or newer)

### The same sing-box profile as on your iPhone or iPad

1. Install [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) from the App Store on both devices. Use tvOS 17 or later, iOS or iPadOS 15 or later and the same app version on both devices. Availability depends on your App Store.
2. On the phone or tablet, [add the auto-switching profile](iphone-auto-switch.md). You can scan the code under **Phone and other people → Phone and other devices → iPhone and Apple TV** on the computer (if **Built-in VPN** opens instead, choose **sing-box**). Save the profile and check Auto Update.
3. Join the same home network on both devices. For the transfer, sing-box asks you to turn off VPN on both devices. Traffic may go directly during that time. Postpone the transfer if you need continuous protection. Keep sing-box open on the unlocked phone or tablet.
4. In sing-box on Apple TV choose New Profile → Import from iPhone or iPad → Select Device. Select your device, confirm the request on it and pick the profile on TV. If the device is missing, check local network access for sing-box and make sure you are outside the guest network.
5. Select the imported profile on Apple TV, start VPN, allow the tvOS prompt and open the app you want. If you paused VPN on the phone or tablet, turn it back on. The TV can now connect without a phone or computer. To disconnect, turn VPN off in sing-box on the TV.

[Official sing-box page](https://sing-box.sagernet.org/en/docs/clients/apple/) · [tvOS import](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [Device selection screen](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### Other free apps

Since [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD and Apple TV 4K support native VPN apps. You can also try these free apps. Availability depends on your App Store.

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), developer Supernova Nebula LLC, tvOS 17.0 or newer).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), developer Flyfrog LLC, tvOS 17.6 or newer).

Steps:

1. Open the App Store on Apple TV and install **Karing** or **Happ - Proxy Utility for TV**. Check the developer name so you do not install a look-alike.
2. Prepare a link for [your own server](i-have-a-key.md), or copy a country list link from the [servers page](https://proxyworkbench.com/servers.html).
3. Follow the app’s import screen (from a phone or web address) to add your link to Apple TV.
4. Start the connection and allow the tvOS VPN prompt.

Free servers from the open list belong to strangers who see which sites are opened: do not sign in to sensitive accounts or banking through them ([How safe is it?](is-it-safe.md)).

## 2. Home gateway on Linux (no app on Apple TV)

Works on any Apple TV model, including older ones, without changing your router. You need an always-on Linux computer connected to the router with an Ethernet cable and running Docker. First check [will it fit me](home-gateway.md#will-it-fit-me).

1. Start the container and run the `steps` command from [VPN for the whole home](home-gateway.md#setup).
2. On Apple TV open **Settings → Network** and select your **Wi-Fi** or **Ethernet** connection.
3. Open **Configure IP**, choose **Manual**, and enter the device IP address, subnet mask and router (container address) shown by `steps`.
4. Open **Configure DNS**, choose **Manual**, and enter the container address.
5. Turn IPv6 off in your router settings so traffic does not bypass the IPv4-only gateway ([check IPv6](home-gateway.md#check-ipv6)).

To return Apple TV to normal internet, switch **Configure IP** and **Configure DNS** back to **Automatic**.

## Other ways

- **AirPlay whole-screen mirroring:** turn on VPN on a Mac, iPhone or iPad and mirror the whole screen to Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). The AirPlay button inside a video player skips the VPN because Apple TV fetches the video itself.
- **HDMI cable or router:** connect a computer by HDMI, or set up a [router with your own server](tv-console-router.md#for-experienced-people-a-router).

Consumer Apple TV models have no manual proxy menu under Wi-Fi settings; manual proxies on tvOS require MDM configuration profiles.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
