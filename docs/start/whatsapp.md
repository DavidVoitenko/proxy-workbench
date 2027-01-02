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

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Calls** so the app picks servers that pass UDP with small, even delay. If you are already connected through a server, it starts looking right away.
2. Tap **Connect** and make sure it connects through a server, not **No server**.
3. If calls still stutter, open **More** → **Games and calls** and tap **Find a server for games** to compare up to 5 servers (up to 20 seconds) by UDP response time and packet loss and switch if another server is at least 15 ms better (unavailable with double or sealed protection).

## Calls and messages on a computer

1. Open Proxy Workbench, choose **Internet**, press **Connect**, then open **All ways and settings** and turn on **Entire computer** (shown if your computer supports it; the system asks for your password or confirmation; [Choose what goes through the VPN](whole-computer.md)).
2. WhatsApp calls need UDP and TCP ports 3478, 3480, and 3484 ([WhatsApp calling FAQ](https://faq.whatsapp.com/1318057905455179)). A browser-only proxy does not carry calls.

## Proxy for messages without a phone VPN

1. On your Linux server with Docker, replace the example with its private IPv4 address. Use a trusted network. Anyone who can reach TCP ports 443 and 587 can use the proxy.

   ```sh
   proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --confirm
   ```

2. Run this in an interactive terminal, read the plan, and type `yes` to download the official image and start it (waits up to 60 seconds for the Docker health check). Omit `--confirm` for a preview only. Save the printed command with `--stop`.
3. Scan the QR on a phone that can reach the server. Opening the link can send the address to WhatsApp. For manual setup, go to **Settings → Storage and data → Proxy** ([WhatsApp help](https://faq.whatsapp.com/520504143274092)) and enter the server address with chat port `443` (TLS) and media port `587`.
4. To finish, turn off the proxy on the phone and run the saved command. For private setup files and the existing `whatsapp-proxy` command, see the [server guide](../gateway/whatsapp-proxy.md).

WhatsApp's built-in chat proxy carries text and media, not voice or video calls. Messages remain end-to-end encrypted by WhatsApp.

## If it did not work

- Calls keep reconnecting. Some free servers block or drop UDP. On Android, press **Another server** in the VPN notification (shown while connected through a server; called **Switch** in discreet mode), or in **Speed and cleanliness** when a check flags a problem (when only one server is available, the button is **Open countries**). On a computer, press **Another server** in **Speed and cleanliness** (shown when a check flags a problem or call issue), or open **Countries** from the country button and press **Another server** for a public server. You can also pick a nearer country. For regular calls, [your own server](own-server.md) is steadier.
- WhatsApp Web works, Desktop app does not. Make sure **Entire computer** is turned on in **All ways and settings**.
- Messages stop after you stop the Docker proxy. Turn off the proxy setting in WhatsApp.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
