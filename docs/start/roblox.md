---
layout: guide
lang: en
title: "Roblox does not open or disconnects"
description: "Connect Roblox on a computer or Android phone, and know what Roblox rules say about VPNs."
entrance: open
order: 21
---

# Roblox does not open or disconnects

[Русский](roblox.ru.md)

Roblox does not open, fails to load games, or disconnects on your network.

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **Connect** and wait for **You are connected**.
3. Open **All ways and settings** and turn on **Entire computer** (it appears while connected if your computer supports this mode, and asks for your system password or confirmation). Roblox is a separate app, not only a browser; see [Choose what goes through the VPN](whole-computer.md).
4. If Roblox needs a different country, return to **Internet**, tap the country card showing the current country (or **Change the country** when using two servers) and pick one. The app connects automatically ([Choose a country](choose-country.md)).
5. Start Roblox and try joining a game.

## On an Android phone

1. Open [Workbench VPN](phone-android.md) and tap **Connect**. Make sure it connects through a server, not **No server**.
2. Tap **More**, then **Games and calls**, and press **Find a server for games** (this button appears after connecting and is unavailable while two servers in a row are on; or choose **What for: everything** → **Games** on the home screen).
3. If you agree to let unselected apps connect directly and expose your address to sites, select Roblox under **Only the game uses the VPN** (if it is not listed, tap **All apps** below). Review the other selections and tap **Reconnect now** if it appears.

## What Roblox rules say

Roblox detects your account location automatically from device signals, including your IP address ([Roblox Account Location](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)). Before connecting, read the [Roblox Terms of Use](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use) and [Community Standards](https://about.roblox.com/community-standards), as rapid location changes can trigger security checks or account restrictions. Free servers are run by strangers: do not enter passwords or payment details through them ([How safe is it?](is-it-safe.md)).

## If it did not work

- High delay or disconnects. A VPN rarely lowers ping; it helps when the game is blocked. On a computer, open the country card and press **Try another server** (for free servers). On Android, tap **Another server** on the home screen. Free servers change often, so [your own server](own-server.md) or [your own proxy](own-proxy.md) is steadier.
- The app says **On, without a server**. Pick a country under **Country**, or turn on **Always hide my address** so the app skips ways without a server (on a computer: **All ways and settings → Choose which sites go through the connection**, then press **Save**; on Android: **More → For experienced people → Which sites use the VPN**).
- Only the browser uses the VPN. Check that **Entire computer** is turned on in **All ways and settings** (shown while connected) and that you confirmed the system permission prompt.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
