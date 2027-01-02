---
layout: guide
lang: en
title: "Signal messages, calls and TLS proxy"
description: "Connect Signal over VPN, open a proxy link or start your own Signal TLS proxy on Linux."
entrance: open
order: 31
---

# Signal messages, calls and TLS proxy

[Русский](signal.ru.md)

Signal does not send messages or fails to connect voice and video calls on your network.

## What to do

1. First try Signal's built-in censorship circumvention (Signal Settings → Privacy → Advanced → Censorship circumvention) if it is available on your device.
2. On a computer, open Proxy Workbench, choose **Internet**, press **Connect**, then open **All ways and settings** and turn on **Entire computer** ([Choose what goes through the VPN](whole-computer.md)) so Signal Desktop and UDP call traffic go through the VPN.
3. On your phone, open a Signal proxy link (`https://signal.tube/#...`) from someone you trust and confirm in Signal ([Signal Proxy Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Run your own Signal proxy

1. You need Docker on Linux (`amd64` or `arm64`), a lower-case domain pointing to the server and existing certificate files (`fullchain.pem` and `privkey.pem`) for that name in `/etc/letsencrypt/live/<domain>/`. Use an address with TCP 443 free. Anyone who can reach that port can use the proxy for Signal.
2. Replace both examples with your server's IPv4 address and domain. Run this in the server terminal.

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Review the plan and type `yes` to start. Without `--confirm` you only see the plan. Scan the QR or open the printed link on your phone. Confirm in Signal. Share the link privately.
4. To finish, disable the proxy in Signal and run the printed command with `--stop`. See the [server guide](../gateway/whatsapp-proxy.md) for certificate renewal and the [official Signal project](https://github.com/signalapp/Signal-TLS-Proxy) for its own installation steps.

## On an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Calls**.
2. Tap **Connect** and check the response time in **More** → **Games and calls** if voice quality is unstable.

Signal encrypts messages and calls end-to-end, so a proxy or VPN server does not read message contents, though a proxy sees your IP address. Signal calls need TCP 443 and work best when UDP (including ports 3478 and 10000 for group calls) is allowed ([Signal Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support)). Your own TLS proxy started with `chat-proxy signal` forwards only TCP 443, not UDP.

## If it did not work

- Messages work, calls fail. The server may block UDP. On a computer, open **All ways and settings → Speed and cleanliness** and press **Another server** if it appears (otherwise pick another country), or open **More → Games and calls** on Android.
- Signal Desktop stays offline. Check that **Entire computer** is turned on in **All ways and settings**.
- A TLS proxy link does not connect. Check with the person who runs it, or switch to the VPN instead.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
