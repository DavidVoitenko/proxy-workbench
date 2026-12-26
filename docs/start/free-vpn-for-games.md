---
layout: guide
lang: en
title: "Free VPN for games: PC, Android and consoles"
description: "Use Proxy Workbench when a game or its servers are blocked on PC, Android or console, with honest limits on ping, UDP and game rules."
entrance: open
order: 67
---

# Free VPN for games: PC, Android and consoles

[Русский](free-vpn-for-games.ru.md)

Proxy Workbench can help open blocked games or match servers for free without an account on Windows, macOS, Linux and Android. A VPN rarely lowers ping: it mainly helps when a game or its servers are blocked on your network.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to connect a game

1. Download and open Proxy Workbench on your computer or **Workbench VPN** on Android from the [download page](https://proxyworkbench.com/download.html).
2. Press **Connect** and make sure it uses a server, not **On, without a server** (pick a country or turn on **Always hide my address** if needed).
3. On a computer, turn on [**Entire computer**](whole-computer.md) so game launchers and UDP traffic go through the server. On Windows and Linux you can also pick **Only these programs through the VPN** ([details](one-program.md)).
4. On Android, tap **What for: everything → Games**, then open **More → Games and calls → Find a server for games** to look for a UDP server with lower delay ([Android guide](phone-android.md)). Optionally enable **Only the game uses the VPN**.
5. Pick a nearby country under **Country**, launch the game, and avoid switching servers during a match.

Game-specific guides: [Roblox](roblox.md), [PUBG Mobile and Free Fire](pubg-free-fire.md), and [Minecraft](minecraft.md). Free servers belong to strangers: never enter passwords or payment details through them ([How safe is it?](is-it-safe.md)).

## Will a free VPN lower my ping?

Usually no. Routing traffic through another server adds distance, so ping often stays the same or rises. It helps when your network blocks the game or its match servers. If a game is not blocked, playing without a VPN usually gives lower delay.

## Can a game restrict my account for using a VPN?

Some games prohibit circumventing restrictions or flag frequent IP and region changes from shared VPN addresses. Check your game’s terms first, avoid changing countries mid-match, and use a VPN at your own risk.

## How do I connect PlayStation, Xbox or Nintendo Switch?

Consoles cannot run Proxy Workbench directly. Share the VPN from a Windows, Mac or Linux computer, an Android phone (**More → Share the VPN**), or use a router ([console guide](tv-console-router.md), [PlayStation](playstation.md), [Nintendo Switch](nintendo-switch.md), [Xbox](xbox.md)).

## If it did not work

- **“Calls and games may not work on this server.”** That server does not pass UDP reliably. Tap **Find a server for games** (Android) or pick another nearby country.
- **The app shows On, without a server.** Select a country under **Country** or tick **Always hide my address** so ways without a server are skipped.
- **Disconnects during long matches.** Free public servers change often; [your own server](own-server.md) is steadier for ranked play.
- **High delay on an unblocked game.** Press **Disconnect** and close background downloads.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
