---
layout: guide
lang: en
title: "Spotify through Proxy Workbench"
description: "Enter the local proxy address in Spotify on a computer, or connect Spotify on Android."
entrance: open
order: 25
---

# Spotify through Proxy Workbench

[Русский](spotify.ru.md)

Spotify does not open on your network, or you want only the Spotify desktop app to use Proxy Workbench.

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Choose which sites go through the connection**.
3. If you agree to let other apps use your usual connection and expose your address, under **Where the connection applies** choose **Only programs that I set up myself** and press **Save**. If other apps also need the VPN, keep the usual mode (see [One program through the VPN](one-program.md)).
4. Choose a **Country** if needed. Press **Connect**.
5. Open **Details**, expand **Details** inside the panel, and copy the **Local address** (`127.0.0.1` and the port number).
6. In the Spotify desktop app, open your profile menu → Settings, scroll to Proxy settings, pick HTTP or SOCKS5, enter `127.0.0.1` and that port, and restart Spotify.

## On an Android phone

Spotify on Android has no proxy field. Open [Workbench VPN](phone-android.md), choose a supported country under **Countries**, and tap **Connect**.

## What Spotify rules say

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) notes that VPNs or proxies can trigger a protection error and asks users to disable them. Your account country is tied to where you signed up and your payment method ([Spotify Country or region settings](https://support.spotify.com/us/article/country-region-settings/)). Do not enter your Spotify password or payment card through free public servers ([How safe is it?](is-it-safe.md)).

## If it did not work

- Spotify says it cannot process the request. For a free server, open **Countries** and press **Try another server** (or **Another server** in **All ways and settings → Speed and cleanliness**), or try [your own proxy](own-proxy.md) if a shared address is flagged.
- No Proxy section or it does not work. Set Spotify proxy back to No Proxy or Auto-detect, then in **All ways and settings → Choose which sites go through the connection** keep **Everything** and switch **Where the connection applies** back to **Browser and most programs** (or turn on **Entire computer** in **All ways and settings**; see [Choose what goes through the VPN](whole-computer.md)).
- Spotify stops working after you close Proxy Workbench. Switch Spotify proxy settings back to Auto-detect or No Proxy when the app is not running.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
