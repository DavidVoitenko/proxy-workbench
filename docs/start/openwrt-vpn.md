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

- OpenWrt 24.10 with `opkg`, `fw4` (`nftables`) and LuCI. The installation and connection test uses OpenWrt 24.10.1 on x86-64.
- `sing-box` from the OpenWrt packages. If you already have `mihomo`, it works too.
- A backup of your router settings before you change routing.

After installation the VPN stays off (`enabled='0'`) until you press **Connect**.

OpenWrt 25 uses `apk`. It cannot install this `.ipk`. There is no `.apk` for this LuCI page. If you have your own server, you can [prepare a router profile](home-router.md) and import it into a compatible client.

## Public list or your own server

Free public server lists are checked and signed by this project, but they can go offline without notice. If your whole home depends on one router, [your own server](own-server.md) and a [router import file](home-router.md) are more reliable.

## Install and connect

1. Download [`luci-app-proxy-workbench_4.6.1-r1_all.ipk`](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.6.1/luci-app-proxy-workbench_4.6.1-r1_all.ipk) and [its SHA-256 checksum](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.6.1/luci-app-proxy-workbench_4.6.1-r1_all.ipk.sha256) from release 4.6.1. Copy both files to `/tmp` on the router without renaming them.
2. Connect to the router over SSH and check the download.

   ```sh
   cd /tmp
   sha256sum -c luci-app-proxy-workbench_4.6.1-r1_all.ipk.sha256
   ```

   Continue only if the result shows the exact `.ipk` name above and `OK`. Otherwise download both files again.
3. Update the package lists. If you already have `sing-box` or `mihomo`, skip the `opkg install sing-box` line. Keep the router online so `opkg` can install the dependencies.

   ```sh
   opkg update
   opkg install sing-box
   opkg install /tmp/luci-app-proxy-workbench_4.6.1-r1_all.ipk
   proxy-workbench-vpn status
   ```

4. The initial status should show `"enabled":false` and `"state":"disconnected"`. Open LuCI and go to **Services → Proxy Workbench VPN**.
5. Pick a country (or leave **Auto (fastest verified)**). Leave **Block traffic if the VPN drops** turned on.
6. Click **Connect**.

The router downloads the signed server list over HTTPS, verifies the Ed25519 signature with the pinned public keys, tries the servers one by one, and activates the first working one. The search takes up to two minutes. The page says **Connected** only after a test page was loaded through the tunnel.

All devices at home use the VPN. The router page, printers, disks and other addresses of the home network open as before. The router also looks up site names through the tunnel. Free servers rarely have IPv6, so devices use IPv4 while the VPN is on.

After a reboot the router finds a server and connects again by itself. If a server stops answering, it looks for another one, and the page says **Reconnecting** with the reason.

## Drop protection

When drop protection is enabled, the package adds its own isolated `inet proxy_workbench_vpn` nftables table. If the tunnel drops, the core restarts or the router reboots, forwarded and WAN-bound traffic stops instead of leaking directly. Local network addresses stay reachable.

The package does not change `/etc/config/firewall`. While the VPN is on, the OpenWrt firewall (`fw4`) treats the tunnel like the internet: your blocks for single devices work in the VPN too. Nothing of this remains after you disconnect.

## Disconnect and remove

- Click **Disconnect** to stop the core, remove the `proxy_workbench_vpn` table, the tunnel rules and policy routes, delete the active config, and restore normal routing.
- When you uninstall `luci-app-proxy-workbench`, its removal scripts stop the service, disable autostart, remove the firewall table and policy routes, and delete runtime files.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
