---
layout: guide
lang: en
title: "Open one port of your home computer from another city"
description: "Give one person access to Moonlight, Steam Link or a single port on your home computer using a one-time expiring invitation."
entrance: open
order: 34.4
---

# Open one port of your home computer from another city

[Русский](home-pc-remote.ru.md)

Use this when you want to reach your home PC from another city, or let one trusted person open a single program on it, without exposing the rest of the computer or your home network.

Each invitation opens only the selected port or exact preset ports for one person. Everything else stays closed: other ports, your home network, and internet exit through your PC.

## Built-in presets and exact ports

| Preset | Allowed ports | What stays closed |
| --- | --- | --- |
| `single` | One port you choose (`tcp`, `udp`, or `both`) | All other ports, home LAN, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | All other ports, home LAN, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | All other ports, home LAN, internet |

## Create a one-time invitation

1. On the home computer, preview the exact ports and expiry first (nothing opens yet):

   ```sh
   proxy-workbench peers preview --preset moonlight --label "My laptop" --ttl 86400
   ```

   For Steam Link use `--preset steam_link`. For a single custom port use:

   ```sh
   proxy-workbench peers preview --preset single --port 3389 --protocol tcp --ttl 3600
   ```

2. Check the NAT status in the preview. If you see `direct`, a direct connection can work. If you see `relay_needed`, read the NAT section below.
3. Confirm with the one-time token printed by `preview`:

   ```sh
   proxy-workbench peers invite --confirm <CODE>
   ```

4. Send the `pinv_...` ticket over a private chat. It works **once** and expires automatically. Keys and tickets are never written to logs or status output.

## Connect from the other computer

1. On the remote device, claim the ticket via standard input so it does not stay in shell history:

   ```sh
   proxy-workbench peers claim --ticket-stdin
   ```

2. Import the printed WireGuard config (it allows only the tunnel address of the home computer, `10.66.0.1/32`).
3. Open Moonlight, Steam Link or your app and point it to `10.66.0.1`.

## Revoke access in one step

Check active and pending peers without showing any keys:

```sh
proxy-workbench peers status
```

Revoke one peer immediately (this drops open TCP and UDP connections right away):

```sh
proxy-workbench peers revoke --peer <PEER_ID>
```

To close everything and turn peer access off:

```sh
proxy-workbench peers revoke-all
```

## Behind NAT or CGNAT?

If your home internet uses carrier NAT (CGNAT), double NAT, or a router that refuses port mapping, a direct connection from another city cannot reach your computer.

Check honestly with:

```sh
proxy-workbench peers nat-check --outside-address <ADDRESS>
```

When `mode=relay_needed` appears, set up [your own server](own-server.md) with a public address and pass `--relay HOST:PORT` to `peers preview`. Your home PC and remote device will both meet at your own relay server instead of exposing ports at home.

## Safety and protection rules

Active protection modes always win. While kill switch, **Always hide my address**, double protection, or Tor is active, creating new invitations is blocked and running peer sessions stop automatically.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
