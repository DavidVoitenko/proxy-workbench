---
layout: guide
lang: en
title: "Free VPN for Linux without registration"
description: "Install the .deb or .rpm with a double click or start the AppImage, connect on GNOME, Mint, KDE, XFCE and other desktops, and get your proxy settings back."
entrance: open
order: 64
---

# Free VPN for Linux without registration

[Русский](free-vpn-linux.ru.md)

Proxy Workbench needs no account. On Ubuntu, Debian, Linux Mint, Kali, Zorin OS, Fedora and openSUSE you can install it like any other program. Or start the AppImage without any installation. The window opens in your browser.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

<a id="package"></a>

## Install it with a double click

1. On the [download page](https://proxyworkbench.com/download.html) take the **.deb** file for Ubuntu, Debian, Linux Mint, Kali or Zorin OS, or the **.rpm** file for Fedora or openSUSE. Run `uname -m` to see your processor: `x86_64` needs the file with `amd64` or `x86_64` in its name, `aarch64` the one with `arm64` or `aarch64`.
2. Double-click the file, press **Install** and enter your password. The system may say that the file does not come from its own catalogue. That is true, so [compare the checksum](../program/download-warnings.md) first.
3. Open **Proxy Workbench** in the menu of programs.

Nothing happens after the double click? Open a terminal in the folder with the file and run the line for your system:

```sh
sudo apt install ./proxy-workbench_*.deb
sudo dnf install ./proxy-workbench-*.rpm
sudo zypper install --allow-unsigned-rpm ./proxy-workbench-*.rpm
```

The first line is for Debian and its relatives, the second for Fedora, the third for openSUSE. You need Ubuntu 22.04, Linux Mint 21, Debian 12, openSUSE Leap 16 or anything newer.

**A new version:** the app downloads and checks the new file by itself. Press **Open the file** under **How it works → Updates**, install it over the old one, then quit the app and open it again. Your servers, lists and settings stay in your home folder. **Arch Linux** has no finished package. Put [`PKGBUILD`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/packaging/linux_packages/PKGBUILD) and [`proxy-workbench.install`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/packaging/linux_packages/proxy-workbench.install) into an empty folder and run `makepkg -si` there. We have put the program into no catalogue of Arch.

The installed program and an AppImage keep their data apart. To take your servers along, use [Move to another computer](new-computer.md) in the app.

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

1. Open **Internet** and press **Connect**. Read the warning. To use only your own servers, choose **Only without other people’s servers**. Operators of free servers can see destinations and unencrypted data. [Read about the risks](is-it-safe.md).
2. The app points your browser at the connection by itself. Which browsers follow depends on the desktop:

   | Desktop | Firefox | Chrome, Chromium, Edge |
   |---|---|---|
   | GNOME (also Ubuntu and Zorin OS), Cinnamon and MATE (Linux Mint), KDE Plasma, Pantheon, Unity, Budgie | yes | yes |
   | XFCE (also Kali and Xubuntu), LXQt and other small desktops | yes | no |

   On a desktop from the last row the first page says so and offers two ways on: **Turn on “Entire computer”**, or **Open … through the VPN** for a separate window of that browser. We checked this with Firefox 161 and Chrome, Chromium and Edge 158.
3. **Disconnect** restores the previous settings.

The app changes only the HTTP and HTTPS proxy of your desktop. Site exceptions stay in place. Programs that ignore these settings and DNS requests can still go directly. A proxy that you or your administrator have set before stays as it is, and the app says that it could not take over. Restart any app that still uses the old address. To leave the settings of the desktop alone, choose [Where the connection applies](whole-computer.md) in **All ways and settings**.

<a id="power-cut"></a>

**The computer lost its power while you were connected?** Your settings come back at the next login, before you open the app. For that the app keeps one file while you are connected: `~/.config/autostart/proxy-workbench-restore-proxy.desktop`. It only restores the settings and deletes itself. It changes nothing if another program has set its own proxy. Bare window managers such as sway do not start such files. There the settings come back when you open the app. You chose **Always hide my address** or **Stay offline if the connection drops**? Then sites stay closed until you open the app.

After a crash a separate process restores your settings at once. If a warning remains, open the same copy under the same account. For a connection made through **Gateway**, select **Check recovery** if shown, then **Restore previous settings**. The app preserves manual edits. Check them in the desktop network settings.

## Entire computer and sleep

For terminal tools and apps with their own settings, open **Internet → All ways and settings → [Entire computer](whole-computer.md)** and approve the system prompt. You need `pkexec` and a polkit prompt. Run the desktop app as your regular user. If another VPN is present, check its state before switching.

Check the connection after waking up or switching Wi-Fi. For protection during interruptions, enable **Stay offline if the connection drops** ahead of time. On a headless server start with the [five-minute trial](linux-whole-system.md). For a WireGuard file, see [WireGuard on Linux with a window](wireguard-linux-window.md).

## Send only one app through the VPN

In the route settings choose **Programs → Only these programs through the VPN**, add the program file and enable **Entire computer**. In the terminal, pass `--device --only-app /path/to/program`. Other apps and their DNS requests go directly. [Read about choosing apps](whole-computer.md#only-some-programs).

## Tray icon on Wayland

If you want the icon, install with `pipx install --system-site-packages 'proxy-workbench[tray]'`. This lets the app use system Python libraries. You need GTK 3, PyGObject, AppIndicator and a panel with StatusNotifier support. In **How it works**, select **Show the system tray icon** and press **Apply**. Without a panel, reopen the interface using the same file or command.

## Update or uninstall

- **Installed package:** install the newer file over it. To uninstall, use the program catalogue of your system or run `sudo apt remove proxy-workbench`, `sudo dnf remove proxy-workbench`, `sudo zypper remove proxy-workbench` or `sudo pacman -R proxy-workbench`. The app then quits, gives the proxy settings back and no longer starts at login. Your servers and lists stay in `~/.local/share/proxy-workbench`. To delete them too, first use [Remove everything from this computer](remove-the-app.md).
- **AppImage and pipx:** before updating, disconnect and quit the app. Back up the AppImage and its `.profile` folder together. To update in a separate folder, use the [commands that check both copies](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). For a standard pipx installation, run `pipx upgrade proxy-workbench`.
- Before you delete an AppImage or a pipx installation, [restore your computer settings](remove-the-app.md). Then delete the AppImage or run `pipx uninstall proxy-workbench`. If you used the one-command installer, run `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. You can keep the data separately.

## If it did not work

- **AppImage does not open.** Check free space and permission to run files in both the app folder and the temporary folder. For an offline check, run `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Only site names fail.** Check which service handles DNS. Use `resolvectl status` for systemd-resolved or `nmcli device show` for NetworkManager. These commands only show status. Keep the full output private.
- **Free servers drop out often.** For regular use you can connect [your own server](own-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
