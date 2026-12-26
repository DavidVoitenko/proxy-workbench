---
layout: guide
lang: en
title: "Bring Telegram back"
description: "Turn on Telegram messages without a server and without an account while the app is running."
entrance: open
order: 7
---

# Bring Telegram back

[Русский](telegram.ru.md)

On a computer you need no server. The app starts a local web-proxy on `127.0.0.1` (MTProto/SOCKS5) and carries Telegram inside TLS WebSocket to the official web entry (`web.telegram.org`, [Telegram MTProto transports](https://core.telegram.org/mtproto/mtproto-transports)), without a server of other people. When a no-server bypass is active it routes the web entry through it, and if the web addresses fail while the VPN is connected it falls back to the running VPN. Your provider can see that address. Telegram encrypts your messages itself, as always. This way is for messages. For calls, [connect with one button](connect.md) and turn on [**Entire computer**](whole-computer.md). Need a checked SOCKS5 proxy instead? See [working free proxies for Telegram](free-telegram-proxy.md).

**The button you need: Turn on for Telegram**

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Free ways: without a server, Telegram** and **Telegram**.
3. Press **Turn on for Telegram**. When the button changes to **Open in Telegram**, press it again.
4. Telegram shows a small window about a proxy server with the address `127.0.0.1`. That is your own computer. Press **Connect Proxy**.
5. In a few seconds your chats start to update.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram is on, with the button Open in Telegram" width="440">

**One thing to know.** Proxy Workbench never asks for a code or a password of your Telegram account.

Keep the app running while you use Telegram. You may close its page in the browser: it works until you quit the app (on a Mac in the menu next to the clock, on Windows with **Quit Proxy Workbench** in the Start menu). After each start of the app, turn it on here once more. This is for Telegram on this computer only.

## On an Android phone

1. Open [Workbench VPN](phone-android.md) and tap **Connect**.
2. Wait for **Connected** and look at the line below. Does it name a country? Then Telegram goes through a server. Open it.
3. The line says **No server**? Other sites may open, but Telegram can stay closed. Tap **Countries**, choose a country and connect again: now the app takes only servers.

On an iPhone, take one of [these three ways](phone-iphone.md).

## When you no longer need it

In Telegram, open **Settings → Advanced → Connection type** and choose **Disable proxy**. If you delete Proxy Workbench and forget this step, Telegram keeps looking for it and does not connect.

## If it did not work

- **Telegram keeps connecting.** In the app, press **Turn off**, then **Turn on for Telegram** and **Open in Telegram** again.
- **Telegram stopped after you closed the app or restarted the computer.** Start the app, open the same place and press **Turn on for Telegram** again. Telegram reconnects by itself. Or turn the proxy off as described above.
- **Nothing helps.** Your network may block the Telegram website too. Then [connect with one button](connect.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
