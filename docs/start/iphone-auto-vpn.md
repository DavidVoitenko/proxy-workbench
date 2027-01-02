---
layout: guide
lang: en
title: "Auto-start VPN on iPhone: unfamiliar Wi-Fi and chosen apps"
description: "Create a VPN button in Shortcuts and connect when you open an app or join unfamiliar Wi-Fi."
entrance: open
order: 14.1
---

# Auto-start VPN on iPhone: unfamiliar Wi-Fi and chosen apps

[Русский](iphone-auto-vpn.ru.md)

On iPhone or iPad, set up [sing-box](iphone-auto-switch.md) or [your own IKEv2 profile](iphone-built-in-vpn.md). Connect once, allow the VPN configuration and check that it appears in Settings → VPN. The Wi-Fi proxy profile does not create a VPN connection.

## A button to connect or switch

1. Open **Shortcuts**, tap **+**, search for VPN and choose **Set VPN**. This system action is available from iOS 16.4. Choose **Connect** and the saved VPN. Use **Connect** for automatic starts so a second run leaves VPN on.
2. Name the shortcut “Start VPN”. Tap its play button and check the VPN status in Settings. If the app is missing from the list, open it and start the connection once. With [Karing](https://apps.apple.com/app/id6472431552) you can also use its own action set to ON.
3. For one tap, open the shortcut’s menu and choose Add to Home Screen. For a manual switch, duplicate the shortcut and choose Toggle instead of Connect. A second tap can disconnect you and reveal your address. Keep this button separate from the automations.
4. To change to another saved VPN, duplicate “Start VPN” and choose the other configuration. To change servers within sing-box, choose a profile in the app. The automatic profile can switch servers itself.

## When an app opens

1. In **Shortcuts → Automation**, tap **+**, choose **App** and select one or more apps.
2. Choose **Is Opened** and **Run Immediately** if offered. Tap **Next** and choose “Start VPN”. If you see a blank automation, add Run Shortcut and select “Start VPN”.
3. Save, open a chosen app and check Settings → VPN. This starts VPN for the device. It can take a moment to connect, so connect before opening the app if even the first request must use VPN.

## When joining unfamiliar Wi-Fi

1. In **Shortcuts → Automation**, tap **+**, choose **Wi-Fi**, then joining a network and Any Network. Choose **Run Immediately** if available.
2. Open **New Blank Automation** and add Get Network Details. Choose Wi-Fi and Network Name. Allow access when asked so the shortcut can read the name.
3. Add If. If Network Name is your exact home Wi-Fi name, use Stop This Shortcut. Under Otherwise add Run Shortcut → “Start VPN”. Save. This leaves an existing connection alone at home. If you also want VPN at home, run “Start VPN” on every Wi-Fi join without the condition.
4. Try it on another network you trust. A network name can be copied. If there is no Any Network option, select specific networks or start VPN when leaving your home network. On older versions you may need to confirm each run.

[Apple’s guide to automation triggers](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Connect On Demand](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Turn it off

Open **Shortcuts → Automation**, select the rule and disable it, or swipe left to delete it. This leaves a running VPN on. Disconnect in the app or Settings → VPN when you want ordinary internet access. If VPN reconnects by itself, check Connect On Demand in the VPN settings or [remove the configuration](turn-off-vpn.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
