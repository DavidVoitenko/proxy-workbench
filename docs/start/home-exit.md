---
layout: guide
lang: en
title: "Use your own home internet while travelling"
description: "Home internet while travelling · WireGuard · home_exit"
entrance: open
order: 34.3
---

# Use your own home internet while travelling

[Русский](home-exit.ru.md)

When you travel, you may want websites to see your home connection instead of a hotel Wi-Fi. The [home gateway guide](home-gateway.md) covers devices that sit inside your home network. This page covers leaving home and routing your laptop or phone back through your home computer.

Everything here starts turned off. You turn it on only when you review the preview and confirm it.

## Way 1: Proxy Workbench home VPN

You can lend your home computer's connection to yourself on a trip in two built-in ways:

The travel device sends IPv4 traffic through your home computer. Configure forwarding, NAT and DNS at home first. IPv6 may still go directly. Turn the tunnel off to return to your usual network.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Keep the home computer awake. Replace HOST with a reachable WireGuard address. Behind CGNAT you may need an existing relay (`--relay HOST:PORT` instead of `--endpoint`). Preview checks your inputs without opening ports or testing reachability. With no address, the default is local to this computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

## Way 2: Tailscale exit node

If you already use Tailscale on your own devices, it handles NAT traversal for you without router changes:

1. Install Tailscale on your home computer and sign in to your personal account.
2. In Tailscale settings on the home computer, turn on **Advertise exit node** (on Linux: `tailscale set --advertise-exit-node`).
3. Approve the home computer as an exit node in the Tailscale admin console. Keep it personal and untagged if you want Workbench on Linux to manage it.
4. On your travel device:
   - **Linux with Proxy Workbench:** follow [Use a personal Tailscale exit node](../gateway/tailnet-exit.md) or run `proxy-workbench tailnet-exit list`, then `preview`, then `apply --confirm`. You can also open **Gateway → Home exit via Tailscale** in Desktop.
   - **Windows, macOS, Android, iPhone:** open the Tailscale app, choose **Exit Node**, and select your home computer.
5. When you are done, turn the exit node off in Tailscale (or run `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` on Linux).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
