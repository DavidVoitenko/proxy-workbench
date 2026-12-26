---
layout: guide
lang: en
title: "Use your own home internet while travelling"
description: "Go online through your home computer on a trip with Proxy Workbench home VPN or Tailscale."
entrance: open
order: 34.3
---

# Use your own home internet while travelling

[Русский](home-exit.ru.md)

When you travel, you may want websites to see your home connection instead of a hotel Wi-Fi. The [home gateway guide](home-gateway.md) covers devices that sit inside your home network. This page covers leaving home and routing your laptop or phone back through your home computer.

Everything here starts turned off. You turn it on only when you review the preview and confirm it.

## Way 1: Proxy Workbench home VPN

You can lend your home computer's connection to yourself on a trip in two built-in ways:

### Built-in sharing ("Help someone close")

1. Leave your home computer switched on and connected to your home network.
2. In Proxy Workbench, open **Internet** and choose **Help someone close: share your internet** (or run `proxy-workbench unblock sharing start` in a terminal).
3. Review the ports, daily limit and expiry shown in the preview, then confirm.
4. Send the generated invitation link to your travel device over a private channel and open it in the app on that device.
5. When you return, turn sharing off or revoke that device in one tap.

### WireGuard home exit profile (`peers`)

If you prefer a standard WireGuard client file for your phone or laptop:

1. On the home computer, run:

   ```sh
   proxy-workbench peers preview --preset home_exit --label "Travel laptop"
   ```

2. Review the output. Notice `full_tunnel` is enabled, so all internet traffic on the travel device will pass through your home computer while the home network itself stays closed.
3. Confirm with the one-time code from the preview:

   ```sh
   proxy-workbench peers invite --confirm <CODE>
   ```

4. On your travel device, consume the one-time ticket (it works once and expires automatically):

   ```sh
   proxy-workbench peers claim --ticket-stdin
   ```

5. Import the printed WireGuard config into your WireGuard client. When the trip ends, revoke access in one step:

   ```sh
   proxy-workbench peers revoke --peer <PEER_ID>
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

## Honest limits

- Your home computer must stay turned on and awake the whole time.
- Your travel speed is limited by your home connection's upload speed.
- Home ISP traffic counts twice: once downloading from the website, once uploading to you.
- If your home router is behind carrier NAT (CGNAT) or double NAT, direct WireGuard port forwarding cannot work. Use a Tailscale relay or rent [your own server](own-server.md) and pass `--relay HOST:PORT` to `peers preview`.
- Active protection modes (kill switch, **Always hide my address**, double protection, or Tor) take priority and block creating or running home exit access.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
