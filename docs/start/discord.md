---
layout: guide
lang: en
title: "Discord: voice and screen sharing"
description: "Fix Discord voice errors over a VPN with UDP and route only Discord through the VPN."
entrance: open
order: 33
---

# Discord: voice and screen sharing

[Русский](discord.ru.md)

Discord chat does not open, voice hangs on RTC Connecting or No Route, or screen sharing fails.

[Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) states that Discord voice needs UDP and works only on VPNs that support UDP. A browser-only proxy does not carry Discord's voice traffic.

## Only Discord through the VPN (Windows and Linux)

1. Open Proxy Workbench and choose **Internet** (on the first start, press **Open blocked sites**). Press **All ways and settings**, then **Choose which sites go through the connection**.
2. Only continue if other programs may use your real address. Under **Programs**, select **Only these programs through the VPN**, press **Choose a program**, and pick Discord (if updates place it in a version folder, select the Discord executable inside it; on Linux, choose Discord's own binary — Snap, Flatpak and AppImage are not supported).
3. Turn on **Whole computer, every program (VPN)** so the app can route per program and carry UDP.
4. Press **Save**, go back to **Internet**, and press **Connect** ([Choose what goes through the VPN](whole-computer.md)).

If your Mac has no program selector, turn on **Whole computer, every program (VPN)** (or **Entire computer** while connected) for voice calls, or list Discord addresses under **Only sites from my list** for web chat.

## On an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything** (or the current task name), and choose **Calls**.
2. Tap **Connect**. If you agree to let other apps connect directly and expose your address to sites, open **More → Which apps use the VPN → Only the chosen ones** and turn on only Discord.
3. Go back and tap **Reconnect now** if prompted. To check UDP delay or switch to a faster UDP server while connected, open **More → Games and calls**. If Android blocks connections without a VPN, other apps will have no internet access.

Some free servers block UDP. For long calls and screen sharing, consider [your own server](own-server.md). Do not enter your Discord password on free public servers ([How safe is it?](is-it-safe.md)).

## If it did not work

- Voice stays on RTC Connecting or No Route. Make sure **Entire computer** is turned on in **All ways and settings → Entire computer**, then open **Speed and cleanliness** and press **Another server** (or choose another server under **Country**) to find one that passes UDP.
- Discord stopped working after an update. An update can move the program file. Remove the old row and pick the new Discord file again.
- Voice works only in a browser. Check local firewall or antivirus rules for Discord as suggested in [Discord Support](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
