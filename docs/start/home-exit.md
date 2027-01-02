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

## In the window of the app

No commands, administrator rights or WireGuard are needed here. The app opens one port on the router, gives each of your devices a code of its own and shows who is connected. If the port cannot be opened, the home and your device can find each other [through a meeting point](#meeting).

You need a home computer that stays on and awake, and the phone or laptop that travels with you. Start at home, before you leave.

1. Open **Internet → All ways and settings → For experienced people → Exit through your home while travelling**.
2. Press **Check my home network**. The app asks your router and the server `stun.cloudflare.com` for the address of your home. The check opens nothing. If a VPN for the whole computer is on, turn it off first.
3. If your home can be reached from outside, name the device and press **See what will change**. The app shows the ports. Then press **Turn on**.
4. A QR code appears. On the phone, scan it in Workbench VPN or another VPN app that knows VLESS. For a laptop, press **Copy invitation** and add it in Proxy Workbench as your own key.
5. Try it before you leave: turn off Wi-Fi on the phone and connect over mobile internet. The window then says “Checked from outside”.

Press **Add a device** for each further one. Your own devices have no traffic or time limit. One code works from two addresses at a time at most.

The list shows which devices are online, when each was last connected and how much it has transferred. The app neither shows nor records the sites you open. If you lose a phone, press **Remove** next to it and its code stops working at once. **Turn off** disconnects everyone and closes the port on the router. The codes are kept for the next time.

Tick **Turn on by itself when the app starts** if you worry about a power cut. After a restart the app waits for the network and the router and opens the way in again. The app itself has to start with the computer, which you turn on in its settings.

### What others see

- Websites see your home address. Everything your devices do looks as if it was done from home.
- Your devices do not get into the home network, the router or this computer. Mail port 25 is closed.
- The traffic passes your home provider twice: first to your home, then to the site. The upload speed of your home internet is the limit.

### When your home cannot be reached

| Answer of the check | What it means | What to do |
| --- | --- | --- |
| The router does not open ports by itself | UPnP and NAT-PMP are off in the router | Turn one of them on and check again. Or open the port by hand as described below |
| Many homes behind one address (CGNAT) | The provider has not given you an IPv4 address of your own | Ask the provider for a public IPv4 address |
| Double NAT | Your router stands behind a second router or the provider’s modem | Switch the outer device to bridge mode, or open the port on both |
| The router has no public address of its own | It stands behind one more router or behind the address of your provider, and it does not say which | If there is a second router or modem at home, switch it to bridge mode or open the port on both. If not, ask the provider for a public IPv4 address |
| Only networks with IPv6 | Your home cannot be reached over IPv4, but it can over IPv6 | Turn it on. Networks without IPv6, such as many hotels, will not connect |

To open a port by hand, find “Port forwarding” on the page of your router. Enter the port number and the computer address that the app has named, with TCP and UDP. The number is the same outside and inside. Then tick “I have opened the port on the router myself” in the window. On the same router page, compare the internet address (WAN) with the one in the window. If they differ, the home is behind your provider’s address and an open port will not help.

You do not have to change anything on the router if your home can wait [at a meeting point](#meeting). The window offers this way after the check. Two more ways work too. [Tailscale](#way-2-tailscale-exit-node) gets through such networks by itself. [A server of your own](buy-own-vpn.md) does not depend on your home internet, but websites see the address of the server and not of your home.

<a id="meeting"></a>

### Without an open port: through a meeting point

A meeting point introduces your home computer and your phone to each other. After that they talk directly, and it neither carries nor sees your traffic. This way works when the provider keeps many homes behind one address, with two routers in a row and with a router that opens no ports.

1. Press **Check my home network**. If no port can be opened, the block **Without an open port: through a meeting point** appears below the answer.
2. Press **Check this way**. The app asks the meeting point `realm.hy2.io` and the servers `stun.cloudflare.com` and `stun.nextcloud.com` whether your network can do it. Nothing opens yet.
3. If it can, name the device, press **See what will change** and then **Turn on**.
4. Scan the code in Workbench VPN. For a laptop, copy the invitation and add it in Proxy Workbench as your own key. Another VPN app fits only if it knows Hysteria 2 with a meeting point (Realms).
5. Before you leave, connect over mobile internet and, if you can, from one more network.

Good to know:

- If the address of your home changes, the phone and the laptop find it by themselves, usually within two minutes. The codes stay the same.
- The meeting point learns the addresses of both sides and when they connect. The two `stun` servers, which tell a network its own address, learn them too.
- `realm.hy2.io` belongs to the authors of Hysteria. It is free and promises nothing, so it may stop at any time. It accepts two homes at most from one address, and a provider can keep many homes behind one.
- Both networks have to let UDP through. A network that uses a new port for every connection, as some mobile providers do, usually cannot be met. Two such networks never meet. The app says so and does not turn the exit on.
- The code of a removed device does not let it in any more, but the device can still ask the meeting point for the address of your home. To end that too, remove all devices and add the others again: the home gets a new name there.

**A meeting point of your own.** The public one is enough to begin with. If you have a server with a domain name and a certificate, you can run the [free program of the authors of Hysteria](https://github.com/apernet/hysteria-realm-server) there:

```sh
./hysteria-realm-server --listen :8443 --token YOUR_LONG_KEY --cert cert.pem --key key.pem
```

Then open **I have a meeting point of my own** in the same block and enter `YOUR_DOMAIN:8443` and the key. It works only over HTTPS. The key goes into every code, so do not use one that opens anything else.

**The home does not answer on the way.** Open **Internet → All ways and settings → Family and friends → A home that does not answer**, choose the home and press **Find out why**. The app tells apart a home that is off, a network without UDP, a network that cannot meet your home and a meeting point that does not answer. It also notices when you are still behind the router of your home: many routers let no such connection through, so turn off Wi-Fi and use mobile internet.

### If you have chosen to hide your address

With **Always hide my address** or double protection on, the app asks before it opens the exit and names who will see the address of your home. Choose **Open anyway** or **Leave closed**. Everything else on the computer stays protected as before.

Your answer is remembered for this exit, so it comes back after a power cut. If you turn the protection on later, an open exit stays open, and the window says so and lets you close it. Without an answer it stays closed after the next restart. An exit that you turned on in an earlier version opens as before until you answer.

### When the address of your home changes

Your provider may give your home another address. Through a meeting point nothing has to be done. With a port on the router the old codes then stop working, and the device in the list asks for a new one. That is hard to do from a trip, so set up a name that follows the address (DDNS) beforehand: many routers can do it. Enter this name in **Internet name of your home (DDNS), if you have one** before you turn the exit on.

## Way 1: commands for WireGuard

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
