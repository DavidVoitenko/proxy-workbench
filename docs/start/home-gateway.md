---
layout: guide
lang: en
title: "VPN for the whole home: console, TV, iPhone"
description: "Connect a PlayStation, Xbox, Switch, Apple TV, TV or phone through one Linux Docker container by changing only Gateway and DNS."
entrance: open
order: 34
---

# VPN for the whole home: console, TV, iPhone

[Русский](home-gateway.ru.md)

## Will it fit me?

**What you need:**

- A Linux computer that stays on all the time and connects to the router with an **Ethernet cable** (a Raspberry Pi with a 64-bit OS, a mini computer, or a NAS that runs Docker with `macvlan`).
- Linux kernel **4.11 or newer**, `/dev/net/tun`, and `nf_tables` (needed for the default closed mode). Many older NAS models, including many Synology models, lack `/dev/net/tun` after a reboot or run kernel 4.4 and do not meet these requirements. Check on the Linux computer first:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  The kernel version must be `4.11` or higher and both paths must exist.
- Wi-Fi on the Linux computer does not work for this mode (`macvlan` needs a wired card), and Docker on Windows and Mac cannot give a container its own address in your home network.

**When another way is better:**

If you do not have an always-on wired Linux computer, the Docker gateway will not fit you. You can still run the [web gateway on Mac or Windows](#without-linux-on-mac-or-windows) for chosen devices (HTTP and HTTPS with a visible site name), or use [DNS-only mode for a TV](#if-you-can-change-only-dns) if the TV lets you change only DNS. Other ways also remain:

- [Xbox](xbox.md): a Windows mobile hotspot, an Ethernet cable from a Windows computer, or a router.
- [PlayStation](playstation.md) and [Nintendo Switch](nintendo-switch.md): a proxy from an Android phone or a computer.
- [Android TV and Google TV](android-tv.md): install Workbench VPN right on the TV.
- Samsung, LG and Apple TV: an HDMI cable, whole-screen mirroring, or a router ([TV, console or router](tv-console-router.md)).

You run one container on that Linux computer and change only **IP**, **Gateway** and **DNS** on the device. Nothing is installed on the console or TV, and the router stays as it is.

> **Honest limits:** free servers belong to strangers, and their owners see which sites your home opens (banks, payment services, seller accounts and state services [from our list](../vpn/finance-domain-sources.md) go directly unless you turn on address hiding). Free servers work for the store, video and downloads, **not** for online games with friends: they are slow for online play and often do not pass UDP. For online play or daily home use, [your own server](i-have-a-key.md) is better.

### If you can change only DNS

On a Mac or Windows computer you can run a small DNS-only mode for a TV that lets you change only DNS:

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

How it works:

- Only the devices named with `--device` get answers. This is not an open resolver, and every request has strict size and rate limits.
- For each site listed with `--site` (and its subdomains), DNS answers with this computer's address and refuses IPv6 and HTTPS/SVCB shortcuts.
- HTTPS connections with a visible site name (SNI) are sent unmodified through your fixed personal server port (`--port`). That port must point to your own TLS, Reality or WireGuard server with address hiding off and single protection on.
- Other sites and their DNS go directly through `--router-dns`. You must pass `--allow-direct` to confirm this explicitly.

Honest limits:

- Only HTTPS with a visible site name is supported. Encrypted ClientHello (ECH) and apps with their own DNS are not caught.
- If a stronger protection is turned on (kill switch, address hiding, double protection or Tor), the program refuses to start.
- To switch back, stop the command with `Ctrl+C` and set the TV DNS back to **Automatic**.

On the Linux Docker container there is still no DNS-only mode. You can also [use a router with your own server](home-router.md). For apps with proxy, user and password fields, see [Home Assistant](home-assistant-vpn.md).

### If you use Starlink

You need an Ethernet port on the router or a compatible adapter. Connect the computer by cable. The TV must be able to reach it on the same home network. An isolated guest network can keep the TV from opening the check page. Use your own network addresses as shown below. Leave the router in its normal mode. No need to enable Bypass or open ports to the internet.

## Setup

1. Download [compose.gateway.yml](../../compose.gateway.yml) to a folder on your wired Linux computer (Raspberry Pi, mini computer or compatible NAS).
2. Create a `.env` file beside it with your wired network card, home subnet, router address and a free address for the container (write values in single quotes):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   The command `ip route` on this computer shows these numbers. In the line `default via 192.168.1.1 dev eth0` the router stands after `via` and the card after `dev`. `PW_NET_CARD` must be the wired Ethernet interface connected to the router by cable, not Wi-Fi. For the container take an address that nobody uses, best near the end of the subnet.

   Have a key or subscription? Put it in `PW_VPN_KEY='...'` and remove `PW_VPN_STRANGERS`.
3. Start the container: `docker compose -f compose.gateway.yml up -d`.
4. Wait until `docker compose -f compose.gateway.yml ps` shows `healthy`.
5. Print the exact numbers and steps for every device, and the country and the delay of the server in use:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. On your PlayStation, Xbox, Switch, Apple TV, TV (Android TV, Google TV, Samsung or LG), iPhone, Android or Windows device, open the network settings, choose **Manual** (or **Static**) IP and DNS, and enter all four values shown by the command above: device IP address, subnet mask (or prefix length), gateway (router) and DNS. On an iPhone, tap **Save** in **Configure IP** first, then open **Configure DNS**, remove the old entries, add the DNS address and tap **Save**.

## Steps for a TV

Menu labels vary slightly by model and year. Enter the four numbers printed by the `steps` command (device IP, subnet mask or prefix length, gateway, and DNS). Both **Gateway** and **DNS** get the container address.

- **Android TV / Google TV:** if the TV allows installing APK files, installing [Workbench VPN right on the TV](android-tv.md) is simpler and needs no Linux computer. To use the home gateway instead, open **Settings → Network & Internet → your Wi-Fi or Ethernet network → IP settings → Static**. Enter the device IP, gateway, prefix length (for example `24`), and DNS 1.
- **Samsung (Tizen):** open **Settings → General (or Connection) → Network → Network Status → IP Settings**. Switch **IP setting** to **Enter manually** (and **DNS setting** to **Enter manually** if it is shown separately), then fill in IP Address, Subnet Mask, Gateway and DNS Server.
- **LG (webOS):** open **Settings (gear icon) → All Settings → General → Network** (on older webOS: **All Settings → Network**). Choose **Wired Connection (Ethernet)** or **Wi-Fi Connection → Other Wi-Fi Settings → Advanced Wi-Fi Settings → Edit**. Turn off **Set Automatically**, fill in IP Address, Subnet Mask, Gateway and DNS Server, then choose **Connect**.
- **Roku:** the gateway cannot be used here. The [network setup of Roku](https://support.roku.com/en-us/article/connect-to-wifi) asks only for wired or Wi-Fi, the network and the password, with no fields for a gateway or DNS. Use a router with your own server or a [Windows hotspot](tv-samsung-lg.md#through-a-windows-computer).

## Is my console really going through the VPN?

**On a device with a browser** (TV, phone, computer) open `http://` and the address of the container, for example `http://192.168.1.250`. After a few seconds the page says one of these:

- *This device goes through the VPN*, with the country and delay.
- *This device does not go through the VPN*, and what to enter.
- *No server works now*, and whether the device is closed or goes directly.

The page only shows. There is nothing to press on it, and it opens only for devices that may use the container.

The green “VPN is working” check mark appears when the browser has reached the gateway's internal page both by address and by name and the gateway is connected to the VPN. This checks the browser setup. It cannot verify every app or IPv6. To share the result, crop a screenshot to just the box with the check mark and the three steps. The device address stays outside it.

**For a console without a browser** ask the container which way each device went in the last ten minutes:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

The address of the console is in its network settings. Open the store on it and look again: the time under **Through the VPN** has to be fresh. **Refused** can also mean a connection without encryption: with free servers the container stops it, because the owner of the server could read it. The list stays in the memory of the container for ten minutes and holds no sites.

## Different rules for different devices

All settings go into the `.env` file. A device is named by its address, several are separated by commas. So give such a device a **fixed address**: enter it by hand on the device, or reserve it in the router. After a change run `docker compose -f compose.gateway.yml up -d`.

### The TV goes on when the VPN drops

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

While a server works, the TV goes through the VPN like everybody. While none works, it goes online directly, and all other devices stay closed. The change takes up to about a minute, and as soon as a server is back the TV goes through it again. While it goes directly, sites see your real address, and what is blocked at your place does not open.

A device that also stands in `PW_VPN_DEVICES` stays closed: that list means "only through the VPN". When the container itself is switched off, no device that uses it has internet.

### Kids mode

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

For these devices the container refuses sites for adults: about 48,000 names from the public [list of Steven Black](https://github.com/StevenBlack/hosts), with everything below them. It downloads the list through the VPN and renews it once a week. If a renewal does not work, the old list stays in force. If there is no list at all, as at the first start, these devices stay **without internet** until it is here.

**It is a help and not a guarantee.** It knows only the names on the list, so a new site gets through, and so do pictures in a search engine, in messengers and in social networks. A child gets around it with mobile internet, another VPN or proxy on the device, another address or gateway in the network settings, IPv6 that is still on in the router, or a browser that hides the names of sites. The container also cannot switch on the family filter of a DNS service for a single device, because it has one DNS for all. Set up the parental controls of the phone, the console or the TV as well.

### Fewer ads

```sh
PW_VPN_BLOCK_ADS='yes'
```

For all devices the container refuses the names of ads and trackers, with the same list as the switch **Block ads and trackers** in the desktop app. This helps on TVs, where no ad blocker can be installed. Ads that come from the same address as the video, as on YouTube, stay. If an app stops working, remove the line.

### Games

```sh
PW_VPN_UDP='yes'
```

Games and voice need UDP, and many free servers do not carry it. With this setting the container tries up to eight working servers after it has connected and keeps the one that carries UDP with the lowest delay. This takes about half a minute, and downloads can break off meanwhile. It does not change the server while somebody plays. `devices` and `steps` show the delay.

## Check IPv6

The container handles IPv4 only. If your router gives out IPv6, devices keep the router's IPv6 address and IPv6 DNS, so part of their traffic goes straight through the router past the VPN, even when no VPN server works.

- **How to notice it:** the device's network details show an IPv6 address or IPv6 DNS (long addresses with colons `:`), an IP-check site shows your regular address or country instead of the VPN country, or sites still open while no VPN server answers.
- **How to fix it:** turn IPv6 off in your router settings first (most TVs, consoles and phones have no IPv6 switch of their own). On Windows you can also turn off **Internet Protocol Version 6 (TCP/IPv6)** in the network adapter properties.

## Without Linux: on Mac or Windows

From version 4.8.0 you can start the desktop IPv4 gateway from the window without typing commands:

1. Open Proxy Workbench and choose **Internet → All ways and settings → Connect a phone, a TV, a console or a router → TV and console**.
2. Open **TV or console through this computer (no router)**.
3. Press **Find devices in this network** (or type the device IPv4 address), pick **Your own server** (TLS, Reality or WireGuard), confirm IPv6 is off, and press **Start gateway**.
4. Enter the four big numbers shown on the page (**IP address**, **Subnet mask**, **Gateway**, **DNS**) in the TV or console network settings (Manual / Static IPv4).
5. The card shows **Last seen through the VPN** so you know the device sends traffic through this computer.
6. Press **Put everything back** to stop the gateway and restore host settings. On the TV or console, switch IP and DNS back to **Automatic**.

Clear refusals stop unsafe starts: occupied ports `53`, `80` or `443`, foreign/public Wi-Fi, IPv6 enabled in the network, or stronger protection (**Always hide my address**, double protection, Tor, strict mode). Public servers of strangers are not offered for consoles without an explicit warning.

> **Mode “Everything” (games and voice, TCP and UDP):** the journal (`HomeGatewayJournal`) and elevated helper module are ready, but this mode stays disabled on each system until the GitHub second-device trial passes for that system. **No real console or TV was tried** with the desktop gateway yet; only virtual adapters and fake servers were tested.

If you prefer the command line, you can still run the foreground IPv4 web gateway manually:

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` is this computer's address in a private home network (not a public Wi-Fi or a virtual adapter).
- `--device` is the address of each device allowed to use the gateway (repeat `--device` for more, up to 16).
- `--port` is a fixed personal server port opened in Proxy Workbench (your own TLS, Reality or WireGuard server, never a stranger's server).
- `--ipv4-only` confirms that IPv6 is turned off on the device.

What stays safe:

- The program does not change routes, firewall rules, system proxy or ARP on this computer, and does not enable packet forwarding. Internet Sharing must be off.
- When you stop it with `Ctrl+C`, or if the program crashes, the network of this computer stays exactly as it was before.
- If the VPN server port stops, changes or becomes unavailable, the gateway stops and does not send the device's web traffic directly.

What you need and honest limits:

- Ports 53, 80 and 443 must be free on `--host` (on macOS, binding ports below 1024 needs administrator rights, for example `sudo`).
- This mode handles IPv4 HTTP and HTTPS with a visible site name (SNI) only. UDP, online games and hidden SNI (ECH) are not supported.
- On each device choose **Manual** (or **Static**) IPv4. Keep its own IP address and subnet mask. Set only **Gateway** and **DNS** to the computer’s address (`--host`). To return a device to normal internet, switch its IP and DNS back to **Automatic**.

## Night traffic of home devices

You can see which home device downloads how much between midnight and 06:00 and where, counted only in memory on this computer. It is off by default, kept for at most 24 hours (or until the next calendar day), capped at 512 rows, never written to a file and never sent outside. It works only in whole-home gateway mode, not in TV DNS-only mode.

- On Mac or Windows, add `--night` to the `gateway` command above. The totals are printed when you press `Ctrl+C`.
- On the Linux Docker gateway, start the container command with `python -m proxy_workbench.vpn.home.night --gateway` and read the current totals with `python -m proxy_workbench.vpn.home.night show`.

## When a server stops and how to switch back

The container must keep running the whole time devices use it. In the default closed mode, the block stands from the first moment the container starts (apart from the brief second or two while the container boots): while no VPN server answers, **IPv4** traffic from those devices stops instead of leaving directly. With IPv6 turned off on the router or device, nothing leaves directly.

To return a device to normal internet, switch its IP and DNS settings back to **Automatic** (on LG: turn **Set Automatically** back on).

Only the TV should go on, or everybody? See [the TV goes on when the VPN drops](#the-tv-goes-on-when-the-vpn-drops). `PW_VPN_WHEN_DOWN='direct'` lets all devices go directly.

All settings and how it works inside: [Docker deployment](../automation/docker.md#home-gateway).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
