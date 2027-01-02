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

Proxy Workbench starts a local web proxy on `127.0.0.1` for MTProto and SOCKS5. You need no server of your own. The proxy uses a TLS WebSocket to the official web entry at `web.telegram.org` ([Telegram transports](https://core.telegram.org/mtproto/mtproto-transports)). If a no-server bypass is running, the web connection goes through it.

**Who sees your address?** This mode can connect directly to Telegram. If a web address fails, the proxy tries other Telegram addresses. It can try a direct connection to a Telegram data center before using a connected VPN. Your provider can see the destination and Telegram can see your IP address. If you need to hide your address or make calls, leave this proxy off, [connect the VPN](connect.md) and turn on [**Entire computer**](whole-computer.md).

For a checked SOCKS5 address, see [free proxies for Telegram](free-telegram-proxy.md). For a server proxy for another app, see [WhatsApp](whatsapp.md) or [Signal](signal.md).

**The button you need: Turn on for Telegram**

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Free ways: without a server, Telegram** and **Telegram**.
3. Press **Turn on for Telegram**. If **Always hide my address** is on, confirm the warning about going out without the server. When the button changes to **Open in Telegram**, press it again.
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

- **One chat opens while another keeps connecting.** Telegram uses several addresses. Wait for the next attempt and check whether new messages arrive. If they do not, disable the proxy in Telegram and try the VPN.
- **Telegram keeps connecting.** In the app, press **Turn off**, then **Turn on for Telegram** and **Open in Telegram** again.
- **Telegram stopped after you closed the app or restarted the computer.** Start the app, open the same place and press **Turn on for Telegram** again. Telegram reconnects by itself. Or turn the proxy off as described above.
- **Nothing helps.** Your network may block the Telegram website too. Then [connect with one button](connect.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
