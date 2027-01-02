---
layout: guide
lang: en
title: "Video and streaming services"
description: "Pick a fast server for video, check what it opens, and know why streaming apps block VPNs."
entrance: open
order: 29
---

# Video and streaming services

[Русский](video-services.ru.md)

A video site or streaming app buffers, says content is unavailable, or tells you to turn off your VPN or proxy.

Major streaming platforms actively block known VPN and data-center addresses because of regional licensing. For example, [Netflix Help](https://help.netflix.com/en/node/277) explains why VPNs and proxies trigger proxy errors and notes that VPNs are not supported on ad-supported plans or live events. No VPN can guarantee access to every video catalog.

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Optional: to make sure the app only picks a server that opens a specific site (up to 8), open **All ways and settings** → **Set which sites must open** → **Which sites must open?**, type the site address (for example `youtube.com`), press **Save**, and close the **Connection** dialog.
3. Press **Country** (once connected through one server, this button shows the country name) and pick the country you need ([Choose a country](choose-country.md)): the app connects right away. Or press **Connect** on the **Internet** screen: it tries your own servers first, then free servers (if allowed) and fallback ways.
4. Once connected, open **Speed and cleanliness** and click **Check speed and cleanliness** (up to 25 MB) to measure speed, delay, leaks, and whether the server address is flagged as a VPN, proxy, or listed on blacklists ([Check the speed and the address](check-connection.md)).
5. If you use a desktop video app instead of a browser, open **All ways and settings** and turn on **Entire computer** (shown if your computer supports it; the system asks for your password or confirmation; [Choose what goes through the VPN](whole-computer.md)).

## On an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Video** so the app prefers faster, steadier servers. If you are already connected through a server, it starts looking right away.
2. To pick a country, tap **Countries** and choose one: the app starts searching and connecting right away. Otherwise tap **Connect** on the home screen. Once connected, open **More** → **What opens** and tap **Check what opens** to test common sites and AI services.

## If it did not work

- The service says you use a VPN or proxy. Free public servers are often recognized. On a computer, press **Another server** in **Speed and cleanliness** (shown when a check flags a problem), or open **Countries** from the country button and press **Another server** for a public server. On Android, use **Another server** in the VPN notification (shown while connected through a server; called **Switch** in discreet mode), or in **Speed and cleanliness** when a check flags a problem (when only one server is available, the button is **Open countries**). You can also use [your own proxy](own-proxy.md), or add the site under **All ways and settings** → **Choose which sites go through the connection** → **Everything except** only if you agree to share your IP address with the site and its subdomains (exceptions do not apply while **Always hide my address** or double, sealed, or Tor protection is on).
- Video keeps buffering. On a computer, open **Speed and cleanliness** and press **Check video** (downloads up to 8 MB in 15 seconds; see [When the connection is slow](../vpn/network-modes.md)). This measures speed and pauses. It cannot check your access to a particular film.
- Watching on a TV or console. See [A TV, a console or a router](tv-console-router.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
