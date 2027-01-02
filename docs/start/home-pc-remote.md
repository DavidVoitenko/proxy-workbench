---
layout: guide
lang: en
title: "Open one port of your home computer from another city"
description: "Remote access to your home computer by one invitation: screen, files, games"
entrance: open
order: 34.4
---

# Open one port of your home computer from another city

[Русский](home-pc-remote.ru.md)

You are away and need your home computer: its screen, its files or a game. Or you want to let somebody else in, for one evening and for one thing only. Make an invitation and send it. The other computer gets one port of yours, everything else stays closed, and the access ends by itself at the hour you choose.

Both computers need Proxy Workbench. The home computer stays on and awake. Nothing is open until you press the button.

## At home: make an invitation

1. Open **Internet → All ways and settings → Home computer from another city**.
2. Choose what to open, write whom the invitation is for and for how many hours, from 1 to 720.
3. Press **Create invitation**. The app asks your router to open a port for it. If Windows or macOS asks whether the app may accept connections, allow it.
4. Press **Copy the message for the guest** and send it in a private message, or keep it for your own laptop. Whoever has this text can come in.

The program itself has to be switched on first. For example, turn on Remote Desktop in Windows or Screen Sharing on a Mac, and give it a password.

## On the other computer: open it

1. Install Proxy Workbench and open the same page, **Home computer from another city**.
2. Open **I have an invitation**, paste the whole message and press **See what will change**. The app shows what it opens and until when, and contacts nobody yet.
3. Press **Open the invitation**. The app names the address for your program:

| What is opened | At home | On the other computer |
| --- | --- | --- |
| Desktop of Windows (RDP) | TCP `3389` | Connect the remote desktop program to `127.0.0.1:13389` |
| Screen sharing (VNC) | TCP `5900` | Connect the VNC program to `127.0.0.1:5900` |
| Files (SFTP / SSH) | TCP `22` | Server `127.0.0.1`, port `10022` |
| Shared folders (SMB) | TCP `445` | On macOS and Linux `smb://127.0.0.1:10445`. The Explorer of Windows takes no other port, use SFTP there |
| Moonlight | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Add the computer `127.0.0.1` |
| Minecraft | TCP `25565` or UDP `19132` | See [Minecraft with a friend](minecraft-with-friend.md) |
| One port of your choice | TCP, UDP or both | The same number on `127.0.0.1` |

If a number is taken on the other computer, the app chooses another one and shows it.

## Who is connected, and how to close it

The list at home shows every guest by name: connected now, when last here, or not connected yet. If the guest has tried to come in and the program at home is not started, both sides see that nothing answers at its port. For programs that use UDP, such as Minecraft Bedrock, the app cannot know this.

- **Remove** takes the access away from one guest. Open connections end at once.
- **Turn off access** ends all of them and closes the port on the router. The invitations wait until their time is over.
- **Open again** brings them back with one press, also after a restart of the computer. If your provider has changed the address of your home since then, a hint stands next to the guest: copy the invitation and send it again. The access never opens by itself.
- At the hour you chose, open connections end too. This also holds after the computer has slept.
- A connection in which nothing happens for 15 minutes ends, for example a forgotten SSH window. Just connect again.

## What others see

- The guest sees your home address, and you could find out the address of the guest. Your providers see a connection between the two, and what is inside it is encrypted.
- The guest does not reach your other ports, your home network or the internet through your home.
- The program behind the port takes the guest for this very computer. A program that lets its own computer in without a password will let the guest in too.
- One invitation works from two addresses at a time at most.
- The app learns the address of your home from the router and the server `stun.cloudflare.com`. Strangers at the open port get an answer from the cover site `www.samsung.com`, so the home computer contacts that site too.

With Always hide my address, closing at a break, double protection or Tor the app refuses to open the access and closes an open one, on both sides. This way would show an address that you want to hide. A VPN for the whole computer at home also gets in the way: leave it only for the browser.

## When nobody can reach your home

If the router does not open the port, the window says why and what helps. The same table as for the [exit through your home](home-exit.md#when-your-home-cannot-be-reached) applies. If your provider keeps many homes behind one address, ask for a public IPv4 address, or use Tailscale or a server of your own.

## The same in the terminal

```sh
proxy-workbench unblock door open desktop --name Laptop --hours 6
proxy-workbench unblock door join
```

The first command is for home and keeps the access open until Ctrl+C. The second one is for the other computer: paste the message and press Enter. `proxy-workbench unblock door --help` shows the rest. The window and the terminal see the same invitations.

## Another way: WireGuard files

For people who use WireGuard already. On the same page open **Another way: WireGuard files**. The app makes the profiles, and you apply them yourself. WireGuard shows the other device every service of this computer and knows nothing about the time you chose, so it needs a rule in the firewall.

1. Choose what to open and a lifetime from 1 hour to 30 days, press **See what will change** and then **Enable access and get code**.
2. Send the one-time code privately, or press **Prepare WireGuard profile** and import the `.conf` file or the QR code in WireGuard on the second device.
3. Press **Profile for this computer**. First allow only the chosen ports for the addresses `10.66.0.0/24` in the firewall of this computer, then apply the profile in WireGuard.
4. **Disconnect** revokes one device, **Turn off access** all of them. A running WireGuard tunnel does not know about it: turn it off, or apply the new profile for this computer. Do the same when the time runs out.

Connections through WireGuard itself are shown in the WireGuard app, not here.

| Preset | Ports |
| --- | --- |
| `desktop` | TCP `3389` (or a custom port, e.g. `5900` for VNC) |
| `files` | TCP `22` (or a custom port, e.g. `445` for SMB) |
| `single` | One port you choose (`tcp`, `udp`, or `both`) |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` |
| `steam_link` | TCP `27036`; UDP `27031, 27036` |

## WireGuard files from the terminal

### 1. WireGuard · UDP 51820

Keep the home computer awake. Replace HOST with a reachable WireGuard address. Behind CGNAT you may need an existing relay (`--relay HOST:PORT` instead of `--endpoint`). Preview checks your inputs without opening ports or testing reachability. With no address, the default is local to this computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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
