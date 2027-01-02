---
layout: guide
lang: en
title: "Play Minecraft with a friend by invitation"
description: "Minecraft with a friend in your own world: one message, one open port, a time limit"
entrance: open
order: 34.5
---

# Play Minecraft with a friend by invitation

[Русский](minecraft-with-friend.ru.md)

Play in your own world together, without renting a server. You send your friend one message, and your world shows up in the game by itself. Your friend gets into the game and nowhere else, and the access ends at the hour you choose.

Both computers need Proxy Workbench and the same version of the game. For public servers see [Minecraft](minecraft.md).

## You have the world

1. Start the world. In Minecraft Java press Esc and then **Open to LAN**. If you run a server on your computer, just start it.
2. Open **Internet → All ways and settings → Games → Invite a friend to Minecraft** and press **Invite a friend**.
3. Choose **Minecraft Java** or **Minecraft Bedrock**. A Java world that is open to the LAN gets a new port each time: press **Find my Minecraft world** and the app fills it in. If it finds nothing, type the port that the game names in its chat. An empty port means the usual one, TCP `25565` for Java and UDP `19132` for Bedrock.
4. Write the name of your friend and the number of hours, press **Create invitation** and then **Copy the message for the guest**. Send it in a private message: whoever has this text can come in.

Keep the computer on and awake while you play. The list shows the name of your friend as soon as the connection stands.

## Your friend joins

1. Install Proxy Workbench and open **Internet → All ways and settings → Games → Invite a friend to Minecraft**.
2. Press **I have an invitation**, paste the whole message, press **See what will change** and then **Open the invitation**.
3. In Minecraft Java open **Multiplayer**: the world stands in the list as “Proxy Workbench”. If it is not there, add a server with the address that the app shows, for example `127.0.0.1:25565`. A Mac asks whether the app may find devices on the local network: without a yes the world does not get into the list by itself.
4. In Minecraft Bedrock open **Servers** and add a server with the address `127.0.0.1` and the port that the app shows.

Some older versions of Bedrock from the Microsoft Store may not connect to their own computer. Allow it once in a terminal opened as administrator:

```sh
CheckNetIsolation LoopbackExempt -a -n=Microsoft.MinecraftUWP_8wekyb3d8bbwe
```

## After the game

**Turn off access** disconnects everybody at once and closes the port on the router. If you do nothing, this happens at the hour you chose. **Open again** brings the same invitation back until its time is over. If the world has got a new port since then, make a new invitation. If the address of your home has changed, copy the old one and send it again.

## What others see

Your friend sees your home address. Other ports of your computer, your home network and your internet stay closed for your friend. Send the invitation only to people you know.

With Always hide my address, closing at a break, double protection or Tor the app does not open the access and closes an open one. If nobody can reach your home, the window says why and [what helps](home-exit.md#when-your-home-cannot-be-reached). More about the invitations: [home computer from another city](home-pc-remote.md).

## Another way: WireGuard files

For people who both use WireGuard already. On the same card open **Another way: WireGuard files**, choose the game and a reachable address (`host:port`), and press **Create invitation**. Your friend gets a WireGuard link, a QR code or a config and connects to `10.66.0.1:25565` (Java) or `10.66.0.1:19132` (Bedrock).

WireGuard itself does not limit ports and knows nothing about the time. First allow only the game port for the addresses `10.66.0.0/24` in the firewall of this computer, then apply the host config in WireGuard. Without this rule your friend sees everything that this computer opens to the network. After the game turn the tunnel off in WireGuard yourself: **Close access** revokes the invitations, but it cannot stop a running tunnel.

The same from the terminal:

### 1. WireGuard · UDP 51820

Keep the home computer awake. Replace HOST with a reachable WireGuard address. Behind CGNAT you may need an existing relay (`--relay HOST:PORT` instead of `--endpoint`). Preview checks your inputs without opening ports or testing reachability. With no address, the default is local to this computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

### 2. CODE → WireGuard

On the same home computer and with the same data folder, replace CODE with the confirmation from the preview within two minutes. Run the two commands in order. Paste the one-time ticket when the second command waits for input. It expires after 15 minutes by default.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Send only the resulting client profile privately to the other device and import it in WireGuard. Keep the host profile from the next command on the home computer. Apply it there and limit access with your firewall before connecting. The commands prepare files. WireGuard, routing and port restrictions need separate setup. This direct connection runs outside the current VPN. Keep it off if that conflicts with your protection.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Turn off the tunnel, look up the ID and replace PEER_ID. After revocation or expiry, apply the updated host profile or remove the peer in WireGuard. A previously imported copy stays active until updated.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
