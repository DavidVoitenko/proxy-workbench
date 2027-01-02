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

iOS usually does not let a regular VPN app exclude another app by name. Apple restricts Per-App VPN rules to devices managed by an organization through MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). That is why neither [Hiddify](https://apps.apple.com/app/id6596777532) nor [Karing](https://apps.apple.com/app/id6472431552) has an app exclusion list like Android does.

## What to use instead

### 1. Rule by site name (domain)

If one service refuses VPN, add its domain (for example, your bank's domain) to the direct routing rules in [Karing](https://apps.apple.com/app/id6472431552) or [Streisand](https://apps.apple.com/app/id6450534064). Requests to that domain go directly while other traffic stays inside VPN.

### 2. Turn VPN off while that app is open

With Apple's **Shortcuts** app ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) and **Karing**, create two automations:

1. **Automation → + → App**: choose the app, pick **Is Opened**, choose **Run Immediately** and add the **Karing** action to turn VPN off.
2. Make a second automation with **Is Closed** that turns **Karing** back on.

See full steps in [Auto-start VPN on iPhone](iphone-auto-vpn.md). Note that while that app is open, all iPhone traffic goes directly without VPN.

### 3. Regional rules inside the app

Choose your current country during setup: **Region** in [Hiddify](https://apps.apple.com/app/id6596777532) or **Country Or Region** in [Karing](https://apps.apple.com/app/id6472431552). That automatically routes many local sites directly without building your own list.

### 4. Through a computer at home

When your iPhone connects through Proxy Workbench with **Without apps, over this Wi-Fi** ([guide](phone-iphone.md#2-without-apps-over-this-wi-fi)), open **All ways and settings → Choose which sites go through the connection → Everything except** on the computer, add the domains and press **Save**.

On Android and desktop computers, excluding a single app by name works directly ([One program through the VPN](one-program.md)).

## Keep in mind

Any site or app going directly sees your real IP address, and your internet provider sees that you open it. For banking, passwords and payments, going directly is usually safer than using free servers run by strangers.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
