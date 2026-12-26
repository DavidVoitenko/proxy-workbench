---
layout: guide
lang: en
title: "Signal messages, calls and TLS proxy"
description: "Connect Signal messages and calls over VPN, or enter a Signal TLS proxy link."
entrance: open
order: 31
---

# Signal messages, calls and TLS proxy

[Русский](signal.ru.md)

Signal does not send messages or fails to connect voice and video calls on your network.

## What to do

1. First try Signal's built-in censorship circumvention (Signal Settings → Privacy → Advanced → Censorship circumvention) if it is available on your device.
2. On a computer, open Proxy Workbench, choose **Internet**, press **Connect**, and turn on **Entire computer** ([Choose what goes through the VPN](whole-computer.md)) so Signal Desktop and UDP call traffic go through the VPN.
3. If you have a trusted Signal TLS proxy link (`https://signal.tube/#...`), enter it in Signal Settings → Data and storage (or Privacy → Advanced) → Proxy ([Signal Proxy Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. To run your own TLS proxy on a server, follow the official [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) guide. Proxy Workbench does not set up a Signal TLS proxy automatically.

## On an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Calls**.
2. Tap **Connect** and check **More** → **Games and calls** if voice quality is unstable.

Signal encrypts messages and calls end-to-end, so a proxy or VPN server does not read message contents, though a proxy sees your IP address. Signal calls need TCP 443 and work best when UDP (including ports 3478 and 10000 for group calls) is allowed ([Signal Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## If it did not work

- **Messages work, calls fail.** The server may block UDP. Press **Another server** on a computer, or use **Games and calls** on Android.
- **Signal Desktop stays offline.** Check that **Entire computer** is turned on.
- **A TLS proxy link does not connect.** Check with the person who runs it, or switch to the VPN instead.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
