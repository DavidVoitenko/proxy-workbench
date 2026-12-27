---
layout: guide
lang: en
title: "Free VPN for Linux without registration"
description: "Start the AppImage without FUSE, install with pipx, show a Wayland tray icon and restore proxy settings on GNOME and KDE Plasma."
entrance: open
order: 64
---

# Free VPN for Linux without registration

[Русский](free-vpn-linux.ru.md)

You can run Proxy Workbench without an account or installation. On Ubuntu, Debian, Fedora, Arch Linux, Linux Mint and openSUSE, start with the AppImage. A browser is enough to open the interface.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## Start the AppImage without FUSE

1. Choose the file for your processor on the [download page](https://proxyworkbench.com/download.html). Run `uname -m` to check. Choose x86_64 for `x86_64` or ARM64 for `aarch64`.
2. Save it in a folder you own and can write to. The examples use the name `Workbench.AppImage`. Compare the output of `sha256sum Workbench.AppImage` with the published checksum for your download.
3. Open a terminal in that folder and run these commands as your regular user.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

You only need the first command once. The second unpacks the program for this run. If FUSE is available, you can open the file directly. Your data stays beside it in `Workbench.AppImage.profile`. Keep both names when moving the pair.

Prefer an installation? Try the [one-command installer](connect.md#one-command). For Python 3.11 or newer with pipx, run `pipx install proxy-workbench`, then `proxy-workbench`.

## Connect and restore settings

1. On **GNOME**, start the app as usual. Use a regular account with permission to change GNOME settings. The AppImage needs the `gsettings` and `gdbus` commands.
2. On **KDE Plasma**, the system proxy starts off. To opt in, quit the app completely and start it with the command below. For pipx use `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Open **Internet** and press **Connect**. Read the warning. To use only your own servers, choose **Only without other people’s servers**. Operators of free servers can see destinations and unencrypted data. [Read about the risks](is-it-safe.md).
4. **Disconnect** restores the previous settings. On KDE, omit `PROXY_WORKBENCH_SYSTEM_PROXY=1` the next time you start the app to leave this option off.

The system proxy affects only apps that follow the desktop HTTP and HTTPS settings. Site exceptions stay in place. Other apps and DNS requests can still go directly. KDE needs the usual `~/.config` folder without a configured proxy or administrator policy. Restart any app that still uses the old address.

After a crash a separate process tries to restore your settings. If a warning remains, open the same copy under the same account. For a connection made through **Gateway**, select **Check recovery** if shown, then **Restore previous settings**. The app preserves manual edits. Check them in the desktop network settings.

## Entire computer and sleep

For terminal tools and apps with their own settings, open **Internet → All ways and settings → [Entire computer](whole-computer.md)** and approve the system prompt. You need `pkexec` and a polkit prompt. Run the desktop app as your regular user. If another VPN is present, check its state before switching.

Check the connection after waking up or switching Wi-Fi. For protection during interruptions, enable **Stay offline if the connection drops** ahead of time. On a headless server start with the [five-minute trial](linux-whole-system.md). For a WireGuard file, see [WireGuard on Linux with a window](wireguard-linux-window.md).

## Send only one app through the VPN

In the route settings choose **Programs → Only these programs through the VPN**, add the program file and enable **Entire computer**. In the terminal, pass `--device --only-app /path/to/program`. Other apps and their DNS requests go directly. [Read about choosing apps](whole-computer.md#only-some-programs).

## Tray icon on Wayland

If you want the icon, install with `pipx install --system-site-packages 'proxy-workbench[tray]'`. This lets the app use system Python libraries. You need GTK 3, PyGObject, AppIndicator and a panel with StatusNotifier support. In **How it works**, select **Show the system tray icon** and press **Apply**. Without a panel, reopen the interface using the same file or command.

## Update or uninstall

- Before updating, disconnect and quit the app. Back up the AppImage and its `.profile` folder together. To update in a separate folder, use the [commands that check both copies](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). For a standard pipx installation, run `pipx upgrade proxy-workbench`.
- Before uninstalling, [restore your computer settings](remove-the-app.md). Then delete the AppImage or run `pipx uninstall proxy-workbench`. If you used the one-command installer, run `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. You can keep the data separately.

## If it did not work

- **AppImage does not open.** Check free space and permission to run files in both the app folder and the temporary folder. For an offline check, run `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Only site names fail.** Check which service handles DNS. Use `resolvectl status` for systemd-resolved or `nmcli device show` for NetworkManager. These commands only show status. Keep the full output private.
- **Free servers drop out often.** For regular use you can connect [your own server](own-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
