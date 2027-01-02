---
layout: guide
lang: en
title: "Free VPN for Windows without registration"
description: "Install Proxy Workbench on Windows 10 or 11 with no account or ads, verify the file, and connect in one button."
entrance: open
order: 61
---

# Free VPN for Windows without registration

[Русский](free-vpn-windows.ru.md)

Proxy Workbench is a free, open-source VPN for Windows 10 and 11 (64-bit) with no account, no ads and no documents. Press **Connect**, and the app looks for a working server or proxy while keeping your browser settings easy to restore.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to connect on Windows

1. Open **Settings → System → About → System type**. On the [download page](https://proxyworkbench.com/download.html), choose a file with `windows-x64` for an x64 processor. A laptop with an ARM processor, such as Snapdragon, has its own file with `windows-arm64` since version 4.8.0. Windows 11 on ARM can also run the x64 file through emulation. Windows 10 on ARM cannot.
2. [Check the SHA-256](../program/download-warnings.md) for that exact file. Run the installer ending in `setup.exe` from your own account. Keep the suggested folder. Setup speaks the language of your Windows and needs no administrator rights. You can also [install with one command](connect.md#one-command).
3. Open Proxy Workbench, choose **Internet** on the left and press **Connect**.
4. Read the first-time notice about free servers: strangers run them and see which sites you open. Press **Got it, connect**, or **Only without other people’s servers** to skip them.
5. Wait for **You are connected** or **On, without a server**. For apps outside the browser, turn on [**Entire computer**](whole-computer.md). Press **Disconnect** when finished.

Free servers belong to strangers: fine for public pages and video, not for passwords, banking or work documents ([How safe is it?](is-it-safe.md)). The source code is open under AGPL-3.0-only.

## Why does Windows SmartScreen warn about the installer?

SmartScreen may show “Unknown publisher” for an unsigned program. If the checksum matches, you trust the source and the only warning is about an unknown publisher, choose **More info → Run anyway**. If your antivirus names a threat, stop and [check the warning](../program/download-warnings.md). Keep your protection on.

## How to run the ZIP without installing

Choose **Extract all** and open `proxy-workbench-gui.exe` in the extracted folder. Keep all the files together, including the Mihomo archive. If you open the program inside the ZIP, it asks you to extract the files first. By default, the ZIP and installed app share the current Windows user's data in `%LOCALAPPDATA%\proxy-workbench`. Another user can sign in to their own Windows account for a separate profile.

Want to keep data beside the program? Before the first launch, extract the ZIP to a private local folder outside OneDrive. Open PowerShell in that folder and run `.\proxy-workbench-cli.exe --portable`. The folder now holds your settings too. Keep it private. If OneDrive stores files online only, download the whole ZIP and extract it again to an empty local folder.

## How to update or uninstall

Closing the browser tab leaves the app running. Save your work and press **Disconnect** before updating. If Setup asks to close the app, **Yes** continues the update and **No** leaves the app running. You can also choose **Start → Quit Proxy Workbench**. Wait for any commands in open terminals to finish.

Do you have the x64 version on a laptop with an ARM processor? From 4.8.0 on, the next update brings the ARM version by itself. To move at once, run the `windows-arm64` installer and keep the same folder. Your servers, settings and start at login stay.

When uninstalling from **Settings → Apps**, choose **No** when asked to delete data if you want to keep your servers and settings. To remove them too, first [restore your computer settings and delete your data](remove-the-app.md). For a ZIP copy, you can then delete the extracted folder.

## Does it work on Windows 7 or with Smart App Control?

An older PC running Windows 7 can use a connection shared by a newer computer on the same home network ([Windows 7 guide](windows-7.md)). If Smart App Control blocks the unsigned app, keep protection on and use another computer or an [Android phone](phone-android.md).

## Can I route only one Windows program through the VPN?

Yes. Under **All ways and settings → Choose which sites go through the connection → Programs**, choose **Only these programs through the VPN**, add the program and turn on **Whole computer, every program (VPN)** ([details](one-program.md)).

## If it did not work

- **The antivirus removes a file starting with `mihomo-`.** Check [the file name and the warning](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Keep antivirus protection on.
- **Only the browser uses the VPN.** Turn on [**Entire computer**](whole-computer.md) and confirm the Windows permission dialog.
- **After sleep or a Wi-Fi change.** Wait for the network to connect and check the status under **Internet**. If the network asks you to sign in, follow the app's instructions. Keep the kill switch on while troubleshooting.
- **No internet after a crash or power loss.** When you sign out, restart or turn the computer off, the app puts the previous proxy back by itself. After a power cut, Windows does that when you next sign in, and you need not open the app ([how it works](fix-internet.md#after-a-power-cut)). If you turned on **Always hide my address**, more protection or the kill switch, sites stay closed until you open the app, as you asked. Sites still do not open? Open the same copy under the same Windows account. The app will try to restore the previous proxy for your connection. If it shows a recovery notice, choose **Check recovery** and review the settings before you press **Restore previous settings**. If another program changed the proxy, open [Fix internet after a VPN](fix-internet.md) and press **Inspect**. This changes nothing. You no longer have the app? In Windows open **Settings → Network & internet → Proxy → Use a proxy server**. If the address there is `127.0.0.1`, turn the proxy off.
- **The app does not start with Windows.** Turn on [start at login](../program/windows-login.md) in the app again, even if you turned it off in Task Manager.
- **Work proxy and IPv6.** Leave company settings and IPv6 in place. If a policy or configuration script controls the proxy, ask your administrator how to use a VPN on that network.
- **Sites open in Windows but fail in WSL 2.** On Windows 11 build 22621 or later you can [apply the WSL 2 settings](fix-internet.md#4-wsl-2-and-docker) separately and reverse them with **Undo**. Save your work and restart WSL after either change.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
