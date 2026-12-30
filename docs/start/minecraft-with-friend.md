---
layout: guide
lang: en
title: "Play Minecraft with a friend by invitation"
description: "Minecraft with a friend · WireGuard · minecraft_java"
entrance: open
order: 34.5
---

# Play Minecraft with a friend by invitation

[Русский](minecraft-with-friend.ru.md)

For a LAN world, replace 51234 with the port shown in game chat. Start the world before connecting. For public servers see [Minecraft](minecraft.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## From the app window

The short path is in **Internet → All ways and settings → Games → Invite a friend to Minecraft**:

1. Choose **Minecraft Java** or **Minecraft Bedrock**. Optionally enter a custom LAN port (for example `51234`) and a reachable WireGuard address (`host:port`).
2. Confirm consent and press **Create invitation**. The window shows the in-game address (`10.66.0.1:port`), copy buttons for the `wireguard://` link and client config, and a WireGuard QR code for your friend (the link itself is kept off screen because it contains a private key). Your friend will see this computer's address.
3. Keep the host config on this computer. First allow only the game port for the addresses `10.66.0.0/24` in the firewall, then apply the config in WireGuard. WireGuard itself does not limit ports. Without this rule your friend sees everything that this computer opens to the network. Send only the link, QR code or client config privately to your friend.
4. You see the connection of your friend in the WireGuard app. The status **Friend connected** in the list of invitations appears only for a connection through the local gate of the app.
5. After the game, turn the tunnel off in WireGuard and press **Close access**. The app revokes every Minecraft invitation, but it does not stop a tunnel that is already running. Active protection modes (kill switch, Always hide my address, extra protection or Tor) always take priority and block invitations.

**The WireGuard tunnel runs apart from the app.** When the time is over or you have closed the access in the window, turn the tunnel off in WireGuard too, or put the new profile there: the old one works until you remove it. The other ports are closed by the firewall of this computer, so set it up before you connect.

## 1. WireGuard · UDP 51820

Keep the home computer awake. Replace HOST with a reachable WireGuard address. Behind CGNAT you may need an existing relay (`--relay HOST:PORT` instead of `--endpoint`). Preview checks your inputs without opening ports or testing reachability. With no address, the default is local to this computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

On the same home computer and with the same data folder, replace CODE with the confirmation from the preview within two minutes. Run the two commands in order. Paste the one-time ticket when the second command waits for input. It expires after 15 minutes by default.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Send only the resulting client profile privately to the other device and import it in WireGuard. Keep the host profile from the next command on the home computer. Apply it there and limit access with your firewall before connecting. The commands prepare files. WireGuard, routing and port restrictions need separate setup. This direct connection runs outside the current VPN. Keep it off if that conflicts with your protection.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Turn off the tunnel, look up the ID and replace PEER_ID. After revocation or expiry, apply the updated host profile or remove the peer in WireGuard. A previously imported copy stays active until updated.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
