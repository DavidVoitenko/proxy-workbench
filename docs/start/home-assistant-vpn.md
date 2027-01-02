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

Use this on Home Assistant OS with Supervisor on a 64-bit Intel, AMD or ARM computer. The device or app needs fields for a proxy, username and password. Only requests sent to this proxy use it. Other apps, DNS and UDP can still go directly. If your TV has only gateway and DNS fields, use the [wired Linux gateway](home-gateway.md).

This local app uses the same container image as the gateway. Supervisor gives it an internal network. It leaves the routes and DNS of Home Assistant alone. The [monitoring panel](../automation/home-assistant.md) is a separate app.

## Install locally

1. On a computer with Python 3.11 or newer and the `proxy_workbench` package installed (or from the project source folder; the standalone desktop installer does not include this command), run `python -m proxy_workbench.vpn.home_assistant pw_home` in a folder you can write to (`pw_home` must be a new folder that does not exist yet). Copy the entire folder, including `.dockerignore` and `translations`, to `/local_apps/pw_home` (formerly `/addons/pw_home`) on Home Assistant, for example via Samba. Keep keys out of this folder.
2. Open **Settings → Apps → App store** (formerly **Add-ons**). Check for updates in the menu, find **Proxy Workbench Home** under local apps and select **Install**. The build needs the published image for your version. See the [Supervisor instructions](https://developers.home-assistant.io/docs/apps/tutorial/).
3. Open **Configuration**. In "Personal VLESS link" (`server`) paste one personal `vless://` link with TLS or Reality, without spaces and without disabled certificate checks (links with `allowInsecure=1`, local addresses, multiple links, or subscriptions are rejected). Set "Proxy password" (`password`) to a new random password of 12 to 255 printable ASCII characters without spaces. Protect access to the settings and backups; they contain both secrets. On a trusted home network only, set the host port for `7890/tcp` to `7890` if free, turn on "Enable proxy" (`enabled`), save and press **Start**. The app starts manually, and each start downloads the VPN component into a fresh temporary folder, so Home Assistant needs internet access when starting it.

## Connect one app and check

Choose HTTP proxy or SOCKS5 in the client. Use the local address of Home Assistant, your chosen port, username `workbench` and your new password. With SOCKS5, choose remote DNS if available. The password crosses the local network without encryption. Keep the port closed to the internet. Turn off automatic fallback to a direct connection in the client.

[Check the address](check-connection.md) in that app. Stop the Home Assistant app and open a fresh page. If it loads, check whether your client switches to a direct connection.

## Undo

Restore the client's previous proxy settings. Stop the app, turn off "Enable proxy" (`enabled`), clear the host port and save. Remove the secrets or uninstall the app if you no longer need it.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
