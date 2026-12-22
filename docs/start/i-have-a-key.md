---
layout: guide
lang: en
title: "Use my own server or proxy"
description: "Paste the link from your VPN service, a friend or your own server and connect."
entrance: open
order: 6
---

# Use my own server or proxy

[Русский](i-have-a-key.ru.md)

This is optional: the app finds free servers without it. A server of your own is steadier and safer, because you know who runs it.

You get a line of text from a VPN service, from a friend or from [your own server](own-server.md). It starts with `vless://`, `ss://`, `trojan://` or something similar. Some people call it a key. A link that starts with `https://` may bring several servers at once.

**The button you need: Add and connect**

## What to do

1. Copy the whole line, from the first letter to the last.
2. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
3. Press **My own server or proxy (optional)**, then choose where the line came from, for example **Bought a VPN?** A large field opens.
4. Paste the line. The app says what it recognized.
5. Press **Add and connect**. The first time, the app also downloads a missing part of its own, about 20 MB.
6. When you see **You are connected**, open the site that did not open before.

<!-- screenshot: ../assets/screenshots/open/own-server-added.png | alt: The field with a pasted link and the button Add and connect -->

**One thing to know.** The owner of the server sees which sites you open, so use links only from people and services you trust. This project sells nothing. Nobody needs a code from an SMS or the password of your bank to give you a link: whoever asks is a scammer.

## Several servers

- Paste as many as you like. The app takes the fastest and moves on when one fails.
- Your own servers always come before free ones.
- A paid VPN shows how much traffic is left and when it ends, if the seller sends that.
- Want to move them to a phone? See [Android](phone-android.md) and [iPhone](phone-iphone.md).

## If it did not work

- **The app does not recognize the line.** A part is missing. Copy it again.
- **It is a file or a picture with a square code.** On an Android phone, scan it with **Scan a QR code**. On a computer, ask for the link as text. A file whose name ends with `.pwopen` opens in the same place: press **Got it from a friend?**, then **Open the file**.
- **No server answered.** The server is off or blocked here. Ask the seller or your friend for another link.
- **The server refused you.** The link is out of date or not paid. Ask for a new one.
- **You have a proxy with a login and password.** See [My own proxy](own-proxy.md).
