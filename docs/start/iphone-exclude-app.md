---
layout: guide
lang: en
title: "Turn off VPN for one app on iPhone"
description: "Why iOS usually does not let you exclude one app from a VPN, and what practical workarounds exist on an iPhone."
entrance: open
order: 14.4
---

# Turn off VPN for one app on iPhone

[Русский](iphone-exclude-app.ru.md)

iOS usually does not let a regular VPN app exclude another app by name. Apple restricts Per-App VPN rules to devices managed by an organization through MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). That is why [sing-box](https://apps.apple.com/app/id6785326793), [Hiddify](https://apps.apple.com/app/id6596777532) and [Karing](https://apps.apple.com/app/id6472431552) do not have an app exclusion list like Android does.

## What to use instead

### 1. Rule by site name (domain)

If you use our [profile with controls](iphone-auto-switch.md) in sing-box or Clash Mi, you can switch built-in groups (such as banks and shops) to direct without typing domains. That covers known site names only. For any specific site that refuses VPN, add its domain (for example, your bank's domain) to the direct routing rules in [Karing](https://apps.apple.com/app/id6472431552) or [Streisand](https://apps.apple.com/app/id6450534064). Requests to that domain go directly while other traffic stays inside VPN.

### 2. Turn VPN off while that app is open

With Apple's **Shortcuts** app ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) and **Karing**, create two automations:

1. **Automation → + → App**: choose the app, pick **Is Opened**, choose **Run Immediately** and add the **Karing** action to turn VPN off.
2. Make a second automation with **Is Closed** that turns **Karing** back on.

The [Auto-start VPN on iPhone](iphone-auto-vpn.md) guide shows the same Shortcuts automation steps for turning VPN on (including Apple's Set VPN action on iOS 16.4 and newer, which also works with sing-box). Note that while that app is open, all iPhone traffic goes directly without VPN.

### 3. Regional rules inside the app

Choose your current country during setup: **Region** in [Hiddify](https://apps.apple.com/app/id6596777532) or **Country Or Region** in [Karing](https://apps.apple.com/app/id6472431552). That automatically routes many local sites directly without building your own list.

### 4. Through a computer at home

When your iPhone connects through Proxy Workbench with the manual **Without apps, over this Wi-Fi** setup ([guide](phone-iphone.md#2-without-apps-over-this-wi-fi)), open **Internet → All ways and settings → Choose which sites go through the connection → Everything except** on the computer, add the domains and press **Save**. The one-profile **Home Wi-Fi** method requires routing all sites through the server and does not work with **Everything except**. Site exceptions also do not apply while **Always hide my address**, sealed or double protection, or Tor is on; in this mode the phone proxy carries web and Telegram ports (80, 443 and 5222).

On Android and most computers (except macOS 27, where site lists are used instead), excluding a single app by name works directly ([One program through the VPN](one-program.md)).

## Keep in mind

Any site or app going directly sees your real IP address, and your internet provider sees that you open it. For banking, passwords and payments, going directly is usually safer than using free servers run by strangers.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
