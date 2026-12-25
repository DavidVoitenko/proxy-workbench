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

Xbox and Apple TV have no proxy field in their network settings, so setting a gateway is the only simple way to send their traffic through a VPN without changing the router. You run one container on a Linux home server (a NAS, a Raspberry Pi or a mini computer with Docker) and change the **Gateway** and **DNS** fields on the device. Nothing is installed on the console or TV, and the router stays as it is.

Docker on Windows and Mac cannot give a container its own address in your home network, so this method works only on Linux.

> **Honest limits:** free servers belong to strangers, and their owners see which sites your home opens (banks and state services from our list go directly unless you turn on address hiding). For daily home use, [your own server](i-have-a-key.md) is better. Free servers work for the store, video and downloads; online play with friends through a free server of a stranger is slow and needs a server that passes UDP.

1. Download [compose.gateway.yml](../../compose.gateway.yml) to a folder on your Linux server, NAS or Raspberry Pi.
2. Create a `.env` file beside it with your network card, home subnet, router address and a free address for the container (write values in single quotes):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   The command `ip route` on this computer shows these numbers. In the line `default via 192.168.1.1 dev eth0` the router stands after `via` and the card after `dev`. For the container take an address that nobody uses, best near the end of the subnet.

   Have a key or subscription? Put it in `PW_VPN_KEY='...'` and remove `PW_VPN_STRANGERS`.
3. If the Linux machine connects over Wi-Fi instead of a cable, add `PW_NET_DRIVER='ipvlan'` to `.env`.
4. Start the container: `docker compose -f compose.gateway.yml up -d`.
5. Wait until `docker compose -f compose.gateway.yml ps` shows `healthy`.
6. Print the exact numbers and steps for every device:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

7. On your PlayStation, Xbox, Switch, Apple TV, iPhone, Android or Windows device, open the network settings, choose **Manual** (or **Static**) IP and DNS, and enter the gateway and DNS address shown by the command above.

The container must keep running the whole time devices use it. If no VPN server answers, traffic from those devices stops instead of leaving directly. To return a device to normal internet, switch its IP and DNS settings back to **Automatic**.

Technical options (`PW_VPN_DEVICES`, `PW_VPN_DIRECT_DEVICES`, `PW_VPN_WHEN_DOWN=direct`, `PW_VPN_UDP=yes`, and how it works inside): [Docker deployment](../automation/docker.md#home-gateway).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
