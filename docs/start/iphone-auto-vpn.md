---
layout: guide
lang: en
title: "Auto-start VPN on iPhone: unfamiliar Wi-Fi and chosen apps"
description: "How to turn VPN on automatically on an iPhone with Shortcuts, Connect On Demand, and what our configuration profile generator supports."
entrance: open
order: 14.1
---

# Auto-start VPN on iPhone: unfamiliar Wi-Fi and chosen apps

[Русский](iphone-auto-vpn.ru.md)

Without a computer, your iPhone can turn VPN on automatically when you open a chosen app or leave home Wi-Fi using Apple's **Shortcuts** app ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) and [Karing](https://apps.apple.com/app/id6472431552). To keep VPN on continuously, use iOS **Connect On Demand** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## With a chosen app

Hiddify has no Shortcuts action to start its tunnel from outside the app, so use **Karing**. Connect manually inside Karing once first so iOS saves the VPN configuration.

1. Open **Shortcuts** and go to the **Automation** tab.
2. Tap **+** and choose **App**.
3. Pick the app you want, keep **Is Opened**, choose **Run Immediately** and tap **Next**.
4. Tap **New Blank Automation**, search for **Karing**, add its VPN toggle action and set **ON** to on.
5. Tap **Done**. To turn VPN off when you close the app, make a second automation with **Is Closed** and the switch set to off.

On some iOS versions, Karing's Shortcuts toggle may fail to update the state: if that happens, tap the shield inside Karing directly.

## On unfamiliar Wi-Fi

Shortcuts triggers on named networks rather than on any unknown Wi-Fi, so target your home network:

1. In **Shortcuts**, open **Automation → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Choose your home network, pick disconnecting from it, choose **Run Immediately** and add the **Karing** action to turn VPN on.
3. Make a second automation that turns **Karing** off when you join your home network.

To keep VPN connected all the time, open **Settings → VPN**, tap the “i” next to **Karing** and turn on **Connect On Demand** (or **Always keep connected** inside Karing). For profiles that also switch dead servers on their own, see [Auto-switching VPN profile on iPhone](iphone-auto-switch.md).

If VPN keeps turning itself on and you want to stop it, see [How to turn off or remove any VPN](turn-off-vpn.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
