---
layout: guide
lang: en
title: "Prepare a router file for your own VPN server"
description: "Make a WireGuard profile for six router families or a VLESS profile for OpenClash. Check the file offline and keep a way back."
entrance: open
order: 34.1
---

# Prepare a router file for your own VPN server

[Русский](home-router.ru.md)

You need [your own server](own-server.md) and a separate client profile for the router. Do not reuse the same WireGuard client on a phone at the same time. Keep free public lists off the router. The command takes one local file and cannot verify who owns the server.

## Prepare the file

1. **Save a backup on your computer first.** Record the current DNS, routes, device rules and VPN settings. Keep a wired connection to the router while testing. Use a new profile name.
2. On Linux or macOS with Proxy Workbench installed, save your personal profile as `input.conf` in a private local folder. The limit is 16 KiB. Use a regular file and keep the key out of the command line.
3. Choose a name from the first column below. For example, for Keenetic run

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Open `router-kit/steps.txt` before importing. The program checks the profile offline, writes the import file with permissions `0600` and leaves the router unchanged. Choose a new folder each time. Keep the folder and the backup private.

WireGuard needs a standard client file with one interface, one peer, one IPv4 address and `AllowedIPs = 0.0.0.0/0`. If you include an IPv6 address, provide `::/0` with it. An IPv4-only profile may also list `::/0` to stop IPv6 traffic from bypassing the tunnel. Scripts, search domains, AmneziaWG and overlapping routes are refused. The program writes a clean `home.conf` and parses it again. Check your model's support for IPv6, DNS and extra fields before importing.

On OpenWrt 24.10 and 25.12 it is easier to [paste a VLESS, Trojan, Shadowsocks or Hysteria 2 link on the page of our package](openwrt-vpn.md#own-server). There you also choose which devices at home go directly. The command below is for a router that already has OpenClash.

VLESS is for `openwrt` with [OpenClash](https://github.com/vernesong/OpenClash) and a compatible Mihomo core. Save a single VLESS link with TLS certificate checks or Reality in the input file. The command produces `home.yaml`. In OpenClash use **Config Manage → Upload**. Check its routing and DNS settings before enabling it. This is a separate package for OpenWrt. No other target in the table accepts VLESS in this command.

## Where to import WireGuard

Use the manufacturer's guide for your model. If the named client or import option is missing, stop here.

| Name | Import and routing |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) with [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). In Network → Interfaces add a WireGuard VPN interface named `pwhome`. Use Load configuration. Check the firewall zone, forwarding and Route Allowed IPs. A default route can affect the whole home. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) with WireGuard. In Other connections → WireGuard select Import from a file. Check [internet access through the tunnel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) and connection priorities. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) with `wg-import config-file`. Upload `home.conf` in Files, then use the import command in `steps.txt`. Remove the uploaded file after import. Check the interface address, routes, firewall and source NAT. Import alone does not route the TV. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) with WireGuard Client. In VPN → VPN Client choose WireGuard, import the file and set the device rule in VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). In VPN → WireGuard Client add a profile manually and upload the file. Choose the profile and devices in VPN Dashboard. |
| `fritzbox` | [FRITZ!OS with WireGuard provider import](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). In Internet → Permit Access → VPN (WireGuard) add a network connection. Choose an existing configuration for the remote side and import the file. Check which devices will use it. |

## Check and undo

Before enabling, check DNS, IPv6 and the option to block traffic when the tunnel drops. A router may otherwise send traffic directly. If possible start with one device. [Check its address](check-connection.md) and confirm that a fresh page stops loading when you disconnect the VPN server.

To undo, remove your new device rule, disable and delete the new profile, then restore the original routes, firewall and DNS. For OpenWrt, `ifdown pwhome` stops only the interface you created with that name. For OpenClash, stop it and restore its previous file and mode. On MikroTik check the interface name before disabling it. Restoring the full backup also reverses later changes and reboots the router. Read the separate steps in `steps.txt` first.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
