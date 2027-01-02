---
layout: guide
lang: en
title: "Games without surprises"
description: "Check UDP and NAT before playing, compare ping before and after, keep one server steady and use the ready Minecraft rule."
entrance: open
order: 13.8
---

# Games without surprises

[Русский](game-mode.ru.md)

The **Games** block helps you prepare a connection for online play without weakening protection. To open it, go to **Internet**, press **All ways and settings**, and choose **Games**. Everything starts off.

## Check NAT and UDP

Press **Check NAT** while connected to a server. The app sends short STUN checks through the tunnel to two independent servers within 5 seconds. Your address stays hidden behind the server.

| Result | What it means |
| --- | --- |
| Cone NAT | UDP works and the port stays the same across both servers. Good for online games. |
| Unclear NAT | UDP works, but only one server replied. Try again later if needed. |
| Symmetric NAT | Both servers saw different ports. Peer-to-peer games often fail here. |
| Blocked UDP | No UDP replies came back through the server. Online games will not work here. |

In game mode, servers with blocked UDP or symmetric NAT are not offered. After a check finds the current server unsuitable, **Pick a suitable server** appears so you can look for a better one (it checks up to 8 candidates and is not available with extra protection or a server chain).

## Compare ping before and after

Press **Measure ping** to check median delay, jitter and packet loss through the current server. The app says **Better with this server**, **Worse with this server**, **About the same** or **Not enough data to compare**.

- Without ticking **Allow a direct check before comparison (STUN servers will see my IP address)**, no direct traffic is sent. The app compares against the last saved baseline if one exists. If you are disconnected, you must tick this box to record a direct baseline.
- With that box ticked, the app sends a short direct STUN burst first so the comparison is fresh. Those STUN servers see your IP address.
- Direct checks are never sent while **Stay offline if the connection drops**, **Always hide my address** or extra protection is active, or while whole-computer mode captures traffic.

## Game mode

Turn on **Game mode** before you play (turning it on while already connected applies from the next connection). The connection keeps your current server steady and does not switch to another server just because it looks faster or because a brief hiccup happens.

If the server goes completely silent, protection stays on and traffic does not leak directly. The app shows three choices: **Switch server**, **Keep waiting** or **Disconnect**.

Clear **Keep the current server steady and avoid unsuitable NAT** when you finish to return to normal server selection.

## Ready Minecraft rule

The **Minecraft direct rule** sends the launcher and game directly while other programs stay on VPN. For manual steps see [Minecraft guide](../start/minecraft.md).

Enabling the rule requires explicit consent because the game server will see your real IP address. You can also list up to 20 optional server domains (one per line). The rule stays paused whenever **Always hide my address**, extra protection, a server chain or apps-only mode is active, or if the system cannot separate programs (for example, macOS 27) and no server domain is listed.

After reviewing the domains, tick **I understand the game server will see my real IP address** and press **Turn on rule**. Press **Turn off rule** to return Minecraft to your usual rules. Turning off game mode alone leaves this separate choice in place.

## Invite a friend to Minecraft

In the same **Games** block you can create a one-port invitation for Minecraft Java (TCP 25565 or a custom port) or Bedrock (UDP 19132 or a custom port). After consent, the app shows **Copy link** (a `wireguard://` link), **Copy WireGuard config**, a QR code with the WireGuard config, and **Host WireGuard config**. Closing the **Games** block or switching tabs clears them from the screen. Close the other ports in the firewall yourself: WireGuard does not limit them. **Close access** revokes the invitations; if a tunnel is already running in WireGuard, turn it off there yourself. Active kill switch, **Always hide my address**, extra protection, a server chain or Tor blocks invitations. See the [friend invitation guide](../start/minecraft-with-friend.md).

Something does not work? Ask an AI or write to the project in [Telegram](https://t.me/david1799) or on [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
