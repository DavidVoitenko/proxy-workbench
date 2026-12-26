---
layout: guide
lang: en
title: "Auto-switching VPN profile on iPhone"
description: "Ready sing-box and Clash/Mihomo profiles that refresh themselves and move to a working server when one stops responding."
entrance: open
order: 14.05
---

# Auto-switching VPN profile on iPhone

[Русский](iphone-auto-switch.ru.md)

Free servers change often. With a plain list, a server stops answering and you have to pick another one by hand. Our ready profiles solve this: they hold up to 48 reliable servers (or up to 40 for one country), test them on their own and switch to a working one automatically.

The project refreshes both profiles from checked servers. Your app controls how often it downloads the list.

## Which profile fits your app

- sing-box (SFI), **Karing** and **Hiddify** read `iphone.json` (all countries) or `servers/CC.json` (one country by its code). Inside, an `urltest` group checks servers regularly and moves to a live one.
- Clash Mi and other Clash/Mihomo apps read `iphone.yaml` or `servers/CC.yaml`. Inside, both `url-test` (`Auto`) and `fallback` (`Fallback`) groups check servers automatically, and the `#profile-update-interval: 6` header asks apps to refresh the file every 6 hours.

Other people make these apps, and this project does not control them. Strangers run these free servers and can see which sites you open. Do not enter passwords or open your bank through them.

## From a computer

Open **Phone and other devices → iPhone and Apple TV** and choose sing-box. [Scan the code on iPhone or iPad](phone-iphone.md), save the profile and optionally [transfer it to Apple TV](apple-tv.md). On a Mac, press **Copy link** and paste it into a Remote profile. The computer can be off after setup.

## Add the profile in one tap

1. Open the [iPhone VPN page](https://proxyworkbench.com/iphone.html).
2. Choose sing-box (default), **Karing**, **Hiddify** or Clash Mi. If you do not have the app yet, install it from the App Store link on the page.
3. Choose a country or leave **All countries**.
4. Tap “Add to sing-box” (or the name of your chosen app) and confirm opening the app.
5. Turn on the VPN. The first time, iPhone asks to add a VPN configuration: tap **Allow** and enter your passcode.

If GitHub does not open in your network, the page automatically tries the jsDelivr mirror. You can also copy the profile link under “Button did not work?” and paste it into the app as a remote profile or subscription. The plain server list link (`fresh.txt`) is also there if you prefer it.

## Turn on Auto Update and Connect On Demand

- **Auto Update in sing-box (SFI):** after importing via `sing-box://import-remote-profile`, open the profile settings and make sure Auto Update is enabled. Check the update interval in your app.
- **Connect On Demand in iOS:** open **Settings**, then **VPN**, tap the “i” icon next to the app and turn on **Connect On Demand**. Then iPhone restores the tunnel on its own after switching networks or waking up.

More options for automatic start are in [Auto-start VPN on iPhone](iphone-auto-vpn.md).

## What the profile protects

- **All traffic goes through the VPN.** There is no direct fallback for regular traffic when servers drop (`final` points to `Open`, never `DIRECT`).
- **DNS stays inside the VPN.** Requests on port 53 are hijacked into the tunnel resolver (`dns-open`).
- **No IPv6 leak.** The TUN captures IPv6 and rejects IPv6 traffic while only IPv4 exits are used.
- **Local network stays reachable.** Home devices such as printers keep working inside your Wi-Fi network.

## Direct links

- sing-box, Karing, Hiddify: `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`
- Clash Mi / Mihomo: `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`
- Mirror (jsDelivr): replace the host prefix with `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/`

See also: [a free VPN on an iPhone without a computer](iphone-without-computer.md) · [five free apps table](iphone-apps.md) · [auto-start VPN on iPhone](iphone-auto-vpn.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
