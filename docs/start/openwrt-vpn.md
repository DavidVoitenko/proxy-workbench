---
layout: guide
lang: en
title: "One-button VPN on an OpenWrt router"
description: "Install the LuCI package, connect from one page, keep drop protection on, and remove everything cleanly."
entrance: open
order: 34.6
---

# One-button VPN on an OpenWrt router

[Русский](openwrt-vpn.ru.md)

`luci-app-proxy-workbench` adds a simple LuCI page (**Services → Proxy Workbench VPN**) with one **Connect** button, a country picker, status details, and drop protection. It needs no Python on the router.

## What you need

- OpenWrt 23.05 or newer with `fw4` (`nftables`) and LuCI.
- Either `sing-box` or `mihomo` installed from OpenWrt packages.
- A backup of your router settings before you change routing.

The package installs in a disabled state (`enabled='0'`) and does not touch your firewall or routes until you press **Connect**.

## Public list or your own server

Free public server lists are checked and signed by this project, but they can go offline without notice. If your whole home depends on one router, [your own server](own-server.md) and a [router import file](home-router.md) are more reliable.

## Install and connect

1. Install the core package from your OpenWrt feed (`sing-box` or `mihomo`).
2. Install `luci-app-proxy-workbench` from your trusted package feed or a verified `.ipk` built by the OpenWrt workflow.
3. Open LuCI and go to **Services → Proxy Workbench VPN**.
4. Pick a country (or leave **Auto (fastest verified)**). Leave **Block traffic if the VPN drops** turned on.
5. Click **Connect**.

The router downloads the signed server list over HTTPS, verifies the Ed25519 signature with the pinned public keys, tests candidates through a local loopback port, and activates the first working server.

## Drop protection

When drop protection is enabled, the package adds its own isolated `inet proxy_workbench_vpn` nftables table. It does not edit `inet fw4`. If the tunnel drops, forwarded and WAN-bound traffic stops instead of leaking directly. Local network addresses stay reachable.

## Disconnect and remove

- Click **Disconnect** to stop the core, remove the `proxy_workbench_vpn` table and policy routes, delete the active config, and restore normal routing.
- When you uninstall `luci-app-proxy-workbench`, its removal scripts stop the service, disable autostart, remove the firewall table and policy routes, and delete runtime files.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
