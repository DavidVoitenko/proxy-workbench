---
layout: guide
lang: en
title: "One-button VPN on an OpenWrt router"
description: "Install the package on OpenWrt 25.12 or 24.10, connect with one button or through your own server, and choose which devices at home go directly."
entrance: open
order: 34.6
---

# One-button VPN on an OpenWrt router

[Русский](openwrt-vpn.ru.md)

`luci-app-proxy-workbench` adds a simple LuCI page (**Services → Proxy Workbench VPN**) with one **Connect** button, a country picker, status details and drop protection. There you can also [paste the link of your own server](#own-server), [choose which devices go directly](#devices) and [keep opened ports reachable](#ports). It needs no Python on the router.

## What you need

- OpenWrt 25.12 or 24.10 with `fw4` (`nftables`) and LuCI. The first page of LuCI shows the version. Every build is tested on OpenWrt 24.10.8 and 25.12.7 for x86-64.
- `sing-box` from the OpenWrt packages. If you already have `mihomo`, it works too.
- A backup of your router settings before you change routing.

After installation the VPN stays off (`enabled='0'`) until you press **Connect**.

## Public list or your own server

Free public server lists are checked and signed by this project, but they can go offline without notice. If your whole home depends on one router, [your own server](own-server.md) is more reliable: paste its link right [on the page of the router](#own-server). For WireGuard there is a [router import file](home-router.md).

## Install and connect

Log in to the router over SSH: open a terminal (PowerShell on Windows) and run `ssh root@192.168.1.1`, unless you have changed the address of the router. Keep the router online. Then run the commands for your version of OpenWrt.

### OpenWrt 25.12

```sh
cd /tmp
wget -O luci-app-proxy-workbench-4.7.0-r1.apk https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/luci-app-proxy-workbench-4.7.0-r1.apk
wget -O luci-app-proxy-workbench-4.7.0-r1.apk.sha256 https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/luci-app-proxy-workbench-4.7.0-r1.apk.sha256
sha256sum -c luci-app-proxy-workbench-4.7.0-r1.apk.sha256
```

The last command has to show the file name and `OK`. Otherwise download both files again. Then install the packages. If you already have `sing-box` or `mihomo`, skip the second line.

```sh
apk update
apk add sing-box
apk add --allow-untrusted /tmp/luci-app-proxy-workbench-4.7.0-r1.apk
proxy-workbench-vpn status
```

`--allow-untrusted` is needed because the file was downloaded on its own and not from the OpenWrt repository. That is why you check its sum first.

### OpenWrt 24.10

`wget` of this version cannot download release files from GitHub, so take them through a computer. Download [`luci-app-proxy-workbench_4.7.0-r1_all.ipk`](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/luci-app-proxy-workbench_4.7.0-r1_all.ipk) and [its SHA-256 checksum](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/luci-app-proxy-workbench_4.7.0-r1_all.ipk.sha256). Open a terminal in their folder and copy both files to the router.

```sh
scp -O luci-app-proxy-workbench_4.7.0-r1_all.ipk luci-app-proxy-workbench_4.7.0-r1_all.ipk.sha256 root@192.168.1.1:/tmp/
```

If `scp` does not know `-O`, leave it out. Then log in to the router over SSH and check the sum.

```sh
cd /tmp
sha256sum -c luci-app-proxy-workbench_4.7.0-r1_all.ipk.sha256
```

The last command has to show the file name and `OK`. Otherwise download both files again. Then install the packages. If you already have `sing-box` or `mihomo`, skip the second line.

```sh
opkg update
opkg install sing-box
opkg install /tmp/luci-app-proxy-workbench_4.7.0-r1_all.ipk
proxy-workbench-vpn status
```

### Connect

1. Right after installation `status` should show `"enabled":false` and `"state":"disconnected"`. Open LuCI and go to **Services → Proxy Workbench VPN**.
2. Pick a country (or leave **Auto (fastest verified)**). Leave **Block traffic if the VPN drops** turned on.
3. Click **Connect**.

The router downloads the signed server list over HTTPS, verifies the Ed25519 signature with the pinned public keys, tries the servers one by one, and activates the first working one. The search takes up to two minutes. The page says **Connected** only after a test page was loaded through the tunnel.

All devices at home use the VPN, except those for which you choose **Directly** yourself. The router page, printers, disks and other addresses of the home network open as before. The router also looks up site names through the tunnel. Free servers rarely have IPv6, so devices use IPv4 while the VPN is on.

After a reboot the router finds a server and connects again by itself. If a server stops answering, the page usually says **Reconnecting** with the reason within a quarter of a minute, and the router looks for another one.

<a id="own-server"></a>

## Your own server

1. Under **Your own server** paste the link. It starts with `vless://`, `trojan://`, `ss://` or `hysteria2://`. Several links of one server may be pasted together.
2. Press **Check**. The page shows the name, the country and the address, then tries to open a page through the server. A VPN that is on keeps working meanwhile.
3. If the server answers, press **Use this server**. With the VPN on, the router changes to it at once. With the VPN off, press **Connect**.

The link is stored on the router in `/etc/proxy-workbench-vpn/own-server`, which only the administrator can read. It is not on the page, in the status or in the log. It does go into a backup of the router settings, so do not give that backup to others.

If your server goes silent, the router waits for it and takes no servers of strangers. To let a free server stand in meanwhile, tick **Use free public servers**. When yours answers again, the router returns to it by itself, usually within a quarter of an hour.

VLESS with TLS or Reality (TCP and WebSocket), Trojan, Shadowsocks with a modern cipher and Hysteria 2 work. VMess, gRPC and XHTTP are not supported. A link that switches off the check of the certificate is refused. Hysteria 2 with a certificate of its own needs `mihomo`, because `sing-box` cannot compare the fingerprint. The Reality link of the same server works in both.

<a id="devices"></a>

## Which devices use the VPN

By default the whole home goes through the VPN. Under **Devices at home** every device has the choice **Through the VPN** or **Directly**. Directly suits a TV with channels of your country or a console that needs quick answers.

- A device set to **Directly** always goes around the VPN, even when the protection has stopped all others. Sites see your home address, and your provider sees which sites this device opens.
- Such a device also asks your provider for site names directly.
- The choice belongs to the address of the network card. If a phone changes its Wi-Fi address, it goes through the VPN again. Switch off the private or random Wi-Fi address for your home network.

<a id="ports"></a>

## Ports opened on the router

If you have opened a port for a camera, a game server or a home disk, nobody reaches it from outside while the VPN is on: the answers go into the tunnel. Tick **Answer from outside while the VPN is on**, and the answers to such connections leave the way the request came. Whoever connects sees your home address, the same as without a VPN. Everything else still goes through the tunnel.

## Drop protection

When drop protection is enabled, the package adds its own isolated `inet proxy_workbench_vpn` nftables table. If the tunnel drops, the core restarts, the package is updated or the router reboots, forwarded and WAN-bound traffic stops instead of leaking directly. Local network addresses stay reachable. The only exception is what you have sent around the VPN yourself: chosen devices and opened ports.

The package does not change `/etc/config/firewall`. While the VPN is on, the OpenWrt firewall (`fw4`) treats the tunnel like the internet: your blocks for single devices work in the VPN too. Nothing of this remains after you disconnect.

## Update

Install the file of the new version with the same commands. The settings, your own server and the choice of devices stay. A VPN that is on connects again for a moment, and the protection holds meanwhile. Before an update from 4.7.0 or older disconnect the VPN first: those versions lifted the protection during the installation.

## Disconnect and remove

- Click **Disconnect** to stop the core, remove the `proxy_workbench_vpn` table, the tunnel rules and policy routes, delete the active config, and restore normal routing.
- To remove the package, run `apk del luci-app-proxy-workbench` on OpenWrt 25.12 or `opkg remove luci-app-proxy-workbench` on 24.10. It stops the service, disables autostart, removes the firewall table and policy routes, and deletes runtime files and the link of your own server.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
