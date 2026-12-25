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

If you do not have an always-on wired Linux computer, this guide will not fit you. Xbox, Apple TV and most Samsung or LG TVs have no proxy field, so with a gateway their traffic goes through a VPN without changes in the router. Without a Linux server there are other ways:

- [Xbox](xbox.md): a Windows mobile hotspot, an Ethernet cable from a Windows computer, or a router.
- [PlayStation](playstation.md) and [Nintendo Switch](nintendo-switch.md): a proxy from an Android phone or a computer.
- [Android TV and Google TV](android-tv.md): install Workbench VPN right on the TV.
- Samsung, LG and Apple TV: an HDMI cable, whole-screen mirroring, or a router ([TV, console or router](tv-console-router.md)).

You run one container on that Linux computer and change only **IP**, **Gateway** and **DNS** on the device. Nothing is installed on the console or TV, and the router stays as it is.

> **Honest limits:** free servers belong to strangers, and their owners see which sites your home opens (banks and state services from our list go directly unless you turn on address hiding). Free servers work for the store, video and downloads, **not** for online games with friends: they are slow for online play and often do not pass UDP. For online play or daily home use, [your own server](i-have-a-key.md) is better.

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
5. Print the exact numbers and steps for every device:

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

## Check IPv6

The container handles IPv4 only. If your router gives out IPv6, devices keep the router's IPv6 address and IPv6 DNS, so part of their traffic goes straight through the router past the VPN, even when no VPN server works.

- **How to notice it:** the device's network details show an IPv6 address or IPv6 DNS (long addresses with colons `:`), an IP-check site shows your regular address or country instead of the VPN country, or sites still open while no VPN server answers.
- **How to fix it:** turn IPv6 off in your router settings first (most TVs, consoles and phones have no IPv6 switch of their own). On Windows you can also turn off **Internet Protocol Version 6 (TCP/IPv6)** in the network adapter properties.

## When a server stops and how to switch back

The container must keep running the whole time devices use it. In the default closed mode, the block stands from the first moment the container starts (apart from the brief second or two while the container boots): while no VPN server answers, **IPv4** traffic from those devices stops instead of leaving directly. With IPv6 turned off on the router or device, nothing leaves directly.

To return a device to normal internet, switch its IP and DNS settings back to **Automatic** (on LG: turn **Set Automatically** back on).

Technical options (`PW_VPN_DEVICES`, `PW_VPN_DIRECT_DEVICES`, `PW_VPN_WHEN_DOWN=direct`, `PW_VPN_UDP=yes`, and how it works inside): [Docker deployment](../automation/docker.md#home-gateway).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
