---
layout: guide
lang: en
title: "WhatsApp messages and calls"
description: "Fix WhatsApp calls over a VPN with UDP, or run the official WhatsApp Chat Proxy for messages."
entrance: open
order: 30
---

# WhatsApp messages and calls

[Русский](whatsapp.ru.md)

WhatsApp messages do not send, or voice and video calls stay on reconnecting and drop.

## Calls and messages on an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Calls** so the app picks servers that pass UDP with small, even delay.
2. Tap **Connect** and make sure it connects through a server, not **No server**.
3. If calls still stutter, open **More** → **Games and calls** and tap **Find a server for games** to compare UDP response times.

## Calls and messages on a computer

1. Open Proxy Workbench, choose **Internet**, press **Connect**, and turn on **Entire computer** ([Choose what goes through the VPN](whole-computer.md)).
2. WhatsApp calls need UDP and TCP ports 3478, 3480, and 3484 ([WhatsApp calling FAQ](https://faq.whatsapp.com/1318057905455179)). A browser-only proxy does not carry calls.

## Proxy for messages without a phone VPN

1. On a Linux computer with Docker, use `proxy-workbench whatsapp-proxy`. Review the plan (`plan`), verify the image, then start the proxy (`start`) and get setup instructions (`guide`) ([WhatsApp proxy guide](../gateway/whatsapp-proxy.md)).
2. Use a trusted network. Anyone who can reach the open ports can use the proxy. On your phone, open WhatsApp Settings → Storage and data → Proxy and enter the address ([WhatsApp proxy FAQ](https://faq.whatsapp.com/520504143274092)).

WhatsApp's built-in chat proxy carries text and media, not voice or video calls. Messages remain end-to-end encrypted by WhatsApp.

## If it did not work

- Calls keep reconnecting. Some free servers block or drop UDP. Press **Another server** or pick a nearer country. For regular calls, [your own server](own-server.md) is steadier.
- WhatsApp Web works, Desktop app does not. Make sure **Entire computer** is turned on.
- Messages stop after you stop the Docker proxy. Turn off the proxy setting in WhatsApp.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
