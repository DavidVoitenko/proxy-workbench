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
2. Press **Country** and pick the country you need ([Choose a country](choose-country.md)).
3. Open **All ways and settings** → **Set which sites must open** → **Which sites must open?**, type the site address (for example `youtube.com`), press **Save**, and press **Connect**.
4. Click **Speed and cleanliness** to check throughput and whether the server address is flagged as a proxy ([Check the speed and the address](check-connection.md)).
5. If you use a desktop video app instead of a browser, turn on **Entire computer** ([Choose what goes through the VPN](whole-computer.md)).

## On an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Video** so the app prefers faster, steadier servers.
2. Pick a country under **Countries** if needed and tap **Connect**. Check **More** → **What opens** to test common sites.

## If it did not work

- The service says you use a VPN or proxy. Free public servers are often recognized. Try **Another server**, use [your own proxy](own-proxy.md), or use **Everything except** only if you agree to share your IP address with the site and its subdomains.
- Video keeps buffering. On a computer, [test the video connection](../vpn/network-modes.md) through the current server. This measures speed and pauses. It cannot check your access to a particular film.
- Watching on a TV or console. See [A TV, a console or a router](tv-console-router.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
