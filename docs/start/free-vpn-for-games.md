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

1. Download and open Proxy Workbench on your computer (on first launch click **Open blocked sites**, or choose **Internet** on the left) or **Workbench VPN** on Android (tap **Get started**) from the [download page](https://proxyworkbench.com/download.html).
2. Press **Connect** (or pick a nearby country first under **Country**, on Android **Countries**). Make sure it uses a server, not **On, without a server**: on a computer you can press **Connect through a server**, or turn on **Always hide my address** (computer: **All ways and settings → Choose which sites go through the connection** and **Save**; Android: **More → For experienced people → Which sites use the VPN**).
3. On a computer, open **All ways and settings → Entire computer** ([guide](whole-computer.md)) and confirm the system prompt so game launchers and UDP traffic go through the server (when the server supports UDP; you can check in **All ways and settings → Games → Check NAT**). On Windows and Linux you can also pick **Only these programs through the VPN** under **All ways and settings → Choose which sites go through the connection → Programs** (requires **Entire computer** and **Always hide my address** turned off; [details](one-program.md)).
4. On Android, tap **What for: everything → Games** on the home screen to look for a UDP server with lower delay, or open **More → Games and calls** to check delay and packet loss and tap **Find a server for games** ([Android guide](phone-android.md)). Under **Only the game uses the VPN** on the same screen, you can toggle your game (or pick it under **All apps**) and reconnect.
5. Launch the game and avoid switching servers during a match.

Game-specific guides: [Roblox](roblox.md), [PUBG Mobile and Free Fire](pubg-free-fire.md), and [Minecraft](minecraft.md). Free servers belong to strangers: never enter passwords or payment details through them ([How safe is it?](is-it-safe.md)).

## Will a free VPN lower my ping?

Usually no. Routing traffic through another server adds distance, so ping often stays the same or rises. It helps when your network blocks the game or its match servers. If a game is not blocked, playing without a VPN usually gives lower delay.

## Can a game restrict my account for using a VPN?

Some games prohibit circumventing restrictions or flag frequent IP and region changes from shared VPN addresses. Check your game’s terms first, avoid changing countries mid-match, and use a VPN at your own risk.

## How do I connect PlayStation, Xbox or Nintendo Switch?

Consoles cannot run Proxy Workbench directly. Proxy sharing from a Windows, Mac or Linux computer or an Android phone (**More → Share the VPN**) covers PlayStation and Nintendo Switch store, downloads and video, while Xbox and most console online play need a Windows hotspot, a wired Linux gateway or a router ([console guide](tv-console-router.md), [PlayStation](playstation.md), [Nintendo Switch](nintendo-switch.md), [Xbox](xbox.md)).

## If it did not work

- **“Calls and games may not work here.”** That server does not pass UDP reliably. On Android tap **Find a server for games**; on a computer open **All ways and settings → Games → Check NAT** and click **Pick a suitable server**, or choose another nearby country.
- **The app shows On, without a server.** Press **Connect through a server** (computer), pick a country under **Country** (on Android **Countries**), or turn on **Always hide my address** so ways without a server are skipped.
- **Disconnects during long matches.** Free public servers change often; [your own server](own-server.md) is steadier for ranked play.
- **High delay on an unblocked game.** Press **Disconnect** and close background downloads.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
