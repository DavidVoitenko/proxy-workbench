---
layout: guide
lang: en
title: "CapCut shows a network or region error"
description: "Require CapCut to open on the chosen server, connect the app, and check speed for uploads."
entrance: open
order: 26
---

# CapCut shows a network or region error

[Русский](capcut.ru.md)

CapCut shows a network error, says the region is unavailable, or fails to load templates and tools.

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Set which sites must open** and **Which sites must open?**. Type `capcut.com` and press **Save**. During the search, the app checks the CapCut templates page (`www.capcut.com/templates`) for availability and region or refusal messages. It does not check signing in, editing tools or video uploads.
3. Press **Country** (or **Change the country** if already connected) and pick a country where CapCut is available. The app starts searching for a server there and connects right away.
4. If you use the CapCut desktop app (not only the browser), open **All ways and settings** after connecting and turn on **Entire computer** ([Choose what goes through the VPN](whole-computer.md)). The switch appears when your computer supports this mode, and the system will ask for your password.
5. Clear CapCut cache or browser cookies and restart CapCut.

## On an Android phone

1. Open [Workbench VPN](phone-android.md) and pick a supported country under **Countries**: the app starts looking for a server there and connects.
2. Open **More** → **What opens** and tap **Check what opens** to test popular sites (it does not include CapCut), or test `capcut.com` in **More** → **A site does not open?**.
3. Clear CapCut cache in Android app settings and reopen CapCut.

Regional access and feature availability are covered by the [CapCut Terms of Service](https://www.capcut.com/clause/terms-of-service). Free servers are often blocked or slow for large video uploads and exports; check speed with **Speed and cleanliness** on a computer ([Check the speed and the address](check-connection.md)). Do not sign in with your password on free public servers ([How safe is it?](is-it-safe.md)).

## If it did not work

- It still shows a network error. On a computer, open **Change the country** and press **Try another server** (for free servers), or pick another country. CapCut blocks many shared free addresses.
- Video uploads or exports crawl. For regular editing and large files, [your own server](own-server.md) or [your own proxy](own-proxy.md) is steadier.
- The site check says “The site opens from here” (or “The site opens” on Android). Then the limit may come from your account or app store region rather than your network. See [A site or messenger does not open](site-does-not-open.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
