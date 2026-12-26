---
layout: guide
lang: en
title: "Home Assistant as a VPN proxy"
description: "Build a local Home Assistant app and connect a device with HTTP or SOCKS5 proxy settings to your own VLESS server."
entrance: open
order: 34.2
---

# Home Assistant as a VPN proxy

[Русский](home-assistant-vpn.ru.md)

Use this on **Home Assistant OS** with Supervisor on a 64-bit Intel, AMD or ARM computer. The device or app needs fields for a proxy, username and password. **Only requests sent to this proxy use it.** Other apps, DNS and UDP can still go directly. If your TV has only gateway and DNS fields, use the [wired Linux gateway](home-gateway.md).

This local app uses the same container image as the gateway. Supervisor gives it an internal network. It leaves the routes and DNS of Home Assistant alone. The [monitoring panel](../automation/home-assistant.md) is a separate app.

## Install locally

1. On a computer with Proxy Workbench installed, run the following command in a folder you can write to. Choose a new folder name.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Copy the entire folder, including `.dockerignore`, to `/addons/pw_home` on Home Assistant, for example via the local Samba share. Keep keys out of this folder.
3. Open **Settings → Apps → App store** (formerly **Add-ons**). Check for updates in the menu, find **Proxy Workbench Home** under local apps and select **Install**. The build needs the published image for your version. See the [Supervisor instructions](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Open **Configuration**. In `server` paste one personal VLESS link with TLS or Reality. Set `password` to a new random password of 12 to 255 printable ASCII characters without spaces. Protect access to the settings and backups. They contain both secrets.
5. On a trusted home network only, set the host port for `7890/tcp` to `7890` if free. Set `enabled` to true, save and press **Start**. The app starts manually. Each start downloads the VPN component into a fresh temporary folder.

## Connect one app and check

Choose HTTP proxy or SOCKS5 in the client. Use the local address of Home Assistant, your chosen port, username `workbench` and your new password. With SOCKS5, choose remote DNS if available. **The password crosses the local network without encryption.** Keep the port closed to the internet. Turn off automatic fallback to a direct connection in the client.

[Check the address](check-connection.md) in that app. Stop the Home Assistant app and open a fresh page. If it loads, check whether your client switches to a direct connection.

## Undo

Restore the client's previous proxy settings. Stop the app, turn off `enabled`, clear the host port and save. Remove the secrets or uninstall the app if you no longer need it.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
