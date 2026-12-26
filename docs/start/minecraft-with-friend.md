---
layout: guide
lang: en
title: "Play Minecraft with a friend by invitation"
description: "Connect two computers for Minecraft Java or Bedrock using a one-time expiring invitation with only the game port open."
entrance: open
order: 34.5
---

# Play Minecraft with a friend by invitation

[Русский](minecraft-with-friend.ru.md)

Use this guide when you want to play a private Minecraft world directly with a friend. Only the Minecraft port is opened for that friend. Other ports, your home network, and internet access through your computer remain closed.

If you are trying to join a public Minecraft server that blocks VPNs, read [Minecraft server refuses a VPN or proxy](minecraft.md) instead.

## Which preset to choose

- **Minecraft Java Edition:** `--preset minecraft_java` (default TCP port `25565`). If you use **Open to LAN**, pass the port shown in chat with `--port <LAN_PORT>`.
- **Minecraft Bedrock Edition:** `--preset minecraft_bedrock` (default UDP port `19132`).

## On the host computer

1. Start your Minecraft world or server and note the port number.
2. Preview the invitation (nothing opens until you confirm):

   ```sh
   proxy-workbench peers preview --preset minecraft_java --label "Friend PC" --ttl 43200
   ```

   For an Open-to-LAN world on port `51234`, add `--port 51234`. For Bedrock use `--preset minecraft_bedrock`.
3. Create the one-time invitation with the code from the preview:

   ```sh
   proxy-workbench peers invite --confirm <CODE>
   ```

4. Send the `pinv_...` ticket to your friend in a private message. It works once and expires automatically.

## On your friend's computer

1. Claim the one-time ticket through standard input:

   ```sh
   proxy-workbench peers claim --ticket-stdin
   ```

2. Import the printed WireGuard config (it routes only `10.66.0.1/32` to the host).
3. In Minecraft Java choose **Multiplayer → Direct Connection** and enter `10.66.0.1:25565` (or the LAN port you chose). In Bedrock add a server with address `10.66.0.1` and port `19132`.

## After the game

Revoke your friend's access with one command so the port closes right away:

```sh
proxy-workbench peers revoke --peer <PEER_ID>
```

Use `proxy-workbench peers status` to check who still has access (no keys or tickets are shown).

## Behind NAT or CGNAT?

If the host router sits behind carrier NAT (CGNAT) or double NAT, your friend cannot reach the game port directly. Check with `proxy-workbench peers nat-check --outside-address <ADDRESS>`. When it reports `relay_needed`, use [your own server](own-server.md) as a relay and pass `--relay HOST:PORT` to `peers preview`.

Active protection modes (kill switch, **Always hide my address**, double protection, or Tor) always block peer invitations and stop active sessions.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
