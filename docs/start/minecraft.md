---
layout: guide
lang: en
title: "Minecraft server refuses a VPN or proxy"
description: "Let Minecraft go directly while other apps stay on the VPN, on a computer or Android."
entrance: open
order: 23
---

# Minecraft server refuses a VPN or proxy

[Русский](minecraft.ru.md)

A Minecraft multiplayer server refuses your connection while a VPN or proxy is turned on.

Many multiplayer servers block known VPN and proxy addresses to stop bots and ban evasion. [Minecraft Help](https://help.minecraft.net/hc/en-us) also recommends checking VPNs, proxies, firewalls, NAT, and ports when multiplayer fails. Only make an exception if you agree to show your IP address to the game server. Other programs using the same Java executable may also go outside the VPN.

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Choose which sites go through the connection**.
3. On Windows or Linux, under **Programs without the VPN**, press **Choose a program** and add both the Minecraft Launcher and the game or Java file it starts (see [One program through the VPN](one-program.md)).
4. If your Mac has no program selector, choose **Everything except** and enter the server’s domain name. This also covers its subdomains.
5. Press **Save**, restart Minecraft, and join the server again.

## On an Android phone

1. Open [Workbench VPN](phone-android.md) and tap **More**, then **Which apps use the VPN**.
2. Choose **All except the chosen ones** and switch Minecraft off. The game server will see your address. If Android blocks connections without a VPN, the game will have no internet access.
3. Go back, tap **Reconnect now** if prompted and restart Minecraft.

On a computer, the exception list pauses while **Always hide my address** is turned on. Always follow each server's own rules on VPNs and proxies.

## If it did not work

- The server still refuses you. Check that you added the Java executable used by the launcher.
- Minecraft itself is blocked on your network. Keep the VPN on, enable **Entire computer**, and try **Another server** or [your own proxy](own-proxy.md) instead of excluding the game.
- Other multiplayer errors. Make sure your game version matches the server and check account or firewall tips on [Minecraft Help](https://help.minecraft.net/hc/en-us).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
