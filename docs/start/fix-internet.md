---
layout: guide
lang: en
title: "Fix internet after a VPN"
description: "Find what a turned off or removed VPN left behind on Windows, macOS or Linux, restore settings by consent, and look up Windows VPN error codes."
entrance: both
order: 6.5
---

# Fix internet after a VPN

[Русский](fix-internet.ru.md)

You turned off or removed a VPN, and sites stopped opening. Another program may have left a proxy or a DNS address behind. For turning off or deleting a VPN app first, see [How to turn off or remove any VPN](turn-off-vpn.md).

**The card you need: Fix internet after a VPN**

## 1. Inspect without changes

Open the **Fix internet after a VPN** card and press **Inspect**. The check stays on your computer, changes nothing, and does not open any sites.

It looks at:
- System proxy and automatic proxy selection (PAC or WPAD) on Windows, macOS and Linux.
- DNS addresses, including ones that point to `127.0.0.1` or an unusable address when no DNS service is listening.
- Default routes and network adapters left by VPN apps.
- Background services from known VPN and proxy tools.
- Proxy environment variables (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Windows service proxy (WinHTTP) and Windows DNS rules (NRPT).
- Startup apps and scheduled tasks that may turn the proxy back on.

App names shown next to a row are clues. The real cause may be different.

## 2. Fix by consent and Undo

After inspection, the app shows a checklist of safe changes it can make. Nothing is selected for you.

1. Read the list and tick only the steps you want.
2. Press **Apply selected**. Before each step, the app saves the previous value in `~/.proxy-workbench/repair/undo.json`.
3. To put settings back, press **Inspect**, tick the saved steps and press **Undo**.

Running the check again never breaks saved backups. If an external tool changed a setting after your backup, the app leaves both the setting and the backup alone.

**Work or managed computer.** If group policies, MDM profiles or NRPT rules are present, the card switches to inspection only. Ask your administrator.

**Proxy Workbench itself.** If the app's own connection, protection or recovery is active, the card only inspects so it never fights its own restore flow. To take out everything Proxy Workbench set, see [Remove the app](remove-the-app.md).

<a id="after-a-power-cut"></a>

**The power went out while you were connected (Windows, since 4.8.0).** While the system proxy is on, the app keeps one line for the next sign-in of your account: `ProxyWorkbenchReturnProxy` in the registry key `HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce`. After a power cut Windows deletes the line, runs it once, and the previous proxy settings come back. It opens no window and changes nothing if another program has set its own proxy since. When you disconnect, quit or remove the app, the line goes too. If you asked the app to let nothing past a server, sites stay closed until you open it. On a Mac, open the app once after a power cut: the same thing there would show a notice from the system about a new login item each time you connect.

## 3. The proxy turns back on by itself

Some programs turn the system proxy back on at sign-in or on a timer. The inspection flags:
- **Windows:** Startup items and enabled scheduled tasks whose names or commands mention a VPN or proxy writer (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty`, or `reg add`).
- **macOS:** Enabled plist files in `~/Library/LaunchAgents`.
- **Linux:** Enabled `.desktop` files in `~/.config/autostart`.

Rows marked as writing a proxy mean the command appears to change proxy settings. Open Startup, Task Scheduler, Login Items or your desktop autostart settings, find that name, and turn off automatic proxy setup inside the program.

## 4. WSL 2 and Docker

Both settings are offered separately and only apply when you tick them.

- **WSL 2 (Windows 11 build 22621 or newer):** adds `dnsTunneling=true` and `autoProxy=true` under `[wsl2]` in `~/.wslconfig`, keeping comments, line endings and other sections untouched. Save your work and restart WSL after applying or undoing.
- **Docker:** creates `~/.proxy-workbench/repair/docker-proxy.list` for `docker run --env-file` pointing to `http://host.docker.internal:<port>`. The app never opens Docker credentials. On Linux Engine, add `--add-host=host.docker.internal:host-gateway`. If you set `DOCKER_HOST`, `DOCKER_CONTEXT` or `DOCKER_CONFIG`, review those settings in Docker directly.

## 5. Windows VPN error codes

Enter a code in the **Windows VPN error code** field in the repair card, or run this offline command:

```sh
proxy-workbench diagnose vpn-error 809
```

Supported codes:

- **628:** The server ended the connection. Open **Settings → Network & internet → VPN**. Select the connection, check the address and VPN type with your provider and try again.
- **691:** Sign-in was rejected. In VPN, select the connection → **Advanced options** → **Clear sign-in info**. Enter your details again. If it persists, check access with your administrator.
- **720:** Network protocol negotiation failed. Press Win+R, enter `ncpa.cpl` and open VPN properties → **Networking**. Check that the IPv4 or IPv6 protocol required by your provider is enabled.
- **789:** L2TP/IPsec security negotiation failed. Open VPN properties → **Security** → **Advanced settings**. Verify the authentication method, certificate or shared key with your administrator.
- **806:** The server responded but the tunnel failed. For PPTP ask the administrator to check GRE (protocol 47). In VPN settings choose another type if your provider supports it.
- **809:** The VPN server did not respond in time. Open VPN → **Advanced options** → **Edit** and check the address. For IPsec ask the administrator to check UDP ports 500 and 4500.
- **868:** DNS could not resolve the server name. Open VPN → **Advanced options** → **Edit** and check the name. If correct, press **Inspect** in the repair card and check DNS.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
