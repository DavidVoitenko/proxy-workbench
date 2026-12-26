---
layout: guide
lang: en
title: "A VPN on iPhone that changes servers by itself"
description: "Add one profile to a free app once. From then on it renews the servers and moves to a live one by itself."
entrance: open
order: 14.05
---

# A VPN on iPhone that changes servers by itself

[Русский](iphone-auto-switch.ru.md)

A free server can fall silent at any minute. Add our profile and you no longer look for a new one by hand: it holds up to 48 checked servers from many countries. The app checks them and moves to a live one, and the profile renews itself.

## From a computer

Open **Phone and other devices → iPhone and Apple TV** and choose sing-box. [Scan the code on iPhone or iPad](phone-iphone.md), save the profile and optionally [transfer it to Apple TV](apple-tv.md). On a Mac, press **Copy link** and paste it into a Remote profile. The computer can be off after setup.

## What to do

1. Open the [page VPN on iPhone](https://proxyworkbench.com/iphone.html) on the iPhone.
2. Install the free app **sing-box** from the App Store. **Karing**, **Hiddify** or **Clash Mi** will do too.
3. Choose a country or leave all of them.
4. Tap **Add to sing-box** and confirm.
5. Turn the VPN on. The first time the iPhone asks for permission: tap **Allow** and enter the passcode.

That is all. When the connection is lost, the app moves to another server within seconds.

## To have the VPN turn on by itself

Open **Settings**, then **VPN**, tap the **i** next to the app and turn on **Connect On Demand**. The iPhone then brings the VPN up after sleep and after a change of network. Other ways: [a VPN that starts by itself](iphone-auto-vpn.md).

## Good to know

- When the VPN breaks off, sites wait: they do not go past it.
- The printer and the TV in your Wi-Fi stay reachable.
- Strangers run the servers and see which sites you open. Do not enter passwords or open your bank through them. The apps are not made by us.

## If it did not work

- **Nothing opened after the tap.** Install the app first, then tap again.
- **The page does not load the list.** At the bottom of the page open “Button did not work?” and copy the address of the profile into the app yourself.
- **The app keeps old servers.** In sing-box open the profile and turn on **Auto Update**.

For sing-box, Karing and Hiddify the address of the profile is `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, for Clash Mi it is `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

See also: [VPN on an iPhone without a computer](iphone-without-computer.md) · [free apps for iPhone](iphone-apps.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
