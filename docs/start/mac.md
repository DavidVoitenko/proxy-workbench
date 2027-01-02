---
layout: guide
lang: en
title: "Install Proxy Workbench on a Mac"
description: "Choose the right Mac download, connect and restore your settings when you finish."
entrance: open
order: 1.43
---

# Install Proxy Workbench on a Mac

[Русский](mac.ru.md)

The app is free. You do not need an Apple developer account.

## Install with one command

If the app is open, press **Disconnect** and choose **Quit** from the menu bar. Press Command + Space and open Terminal. Run this command only if you trust the project website and its GitHub releases.

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

To read the script first, leave out `| sh`. It chooses the download for your processor and checks the archive's SHA-256 against the release before unpacking. This confirms that the files match. The build has no publisher signature yet. Only the new copy from this verified archive is unpacked without carrying over the quarantine flag. Mac security stays on.

In Finder, press `Shift + Command + G`, enter `~/Applications` and open **Proxy Workbench**. The app opens in your browser.

## If you prefer a download

Choose “About This Mac” from the Apple menu. Pick the matching DMG on the [download page](https://proxyworkbench.com/download.html).

| What you see | File to choose |
| --- | --- |
| Apple chip | `macos-arm64.dmg` |
| Intel processor | `macos-x86_64.dmg` |

[macOS 27 Golden Gate](https://www.apple.com/macos/) supports only Macs with Apple silicon. Use arm64 on these Macs even on earlier macOS versions. [Rosetta](https://support.apple.com/en-us/102527) may be missing after a system upgrade.

[Check the DMG checksum](../program/download-warnings.md), drag the app into **Applications** and eject the disk. Open the copy in **Applications**. If Apple cannot verify it, dismiss the alert and follow the [instructions for your macOS version](../program/download-warnings.md#step-3-open-the-file). Stop if macOS reports damage or malware.

## Connect and check the menu bar

1. Choose **Internet → Connect**. The app asks if it can use free servers run by strangers. Avoid banking and entering passwords on them. [More about the first connection](connect.md).
2. If macOS asks for permission to change proxies after you request a connection, enter your password only in the system dialog. **Browser and most programs** covers [Safari](safari-mac.md) and apps that follow macOS proxy settings.
3. Point to the menu bar icon. A filled circle means connected. A broken ring means the connection was lost. Click the icon for details. With **On, without a server**, sites may see your address. [Check your address](check-connection.md).
4. Closing the tab leaves the app running. To get the page back, click the app in the Dock or open it again. When you finish, press **Disconnect** and choose **Quit** from the menu bar or from the menu of the icon in the Dock.

Choose **Start at login** in that menu to turn background startup on or off. To connect automatically too, open **All ways and settings → Choose which sites go through the connection** and select **Connect when the computer starts**. In **Entire computer** mode macOS asks for permission each time, until you [allow it once and for all](whole-computer.md#connect-without-a-question-each-time). You moved the app to another folder? Turn **Start at login** on again there.

If the icon is missing, reopen the app and check Menu Bar settings and the background items under **System Settings → General**. [macOS 27](https://developer.apple.com/documentation/macos-release-notes/macos-27-release-notes) refuses to load downloaded login files marked for quarantine. Turn the option on again in the installed copy.

## What the Mac may ask

Each of these windows belongs to macOS. The app does not see the password that you type there.

| The question | When it comes | What to do |
| --- | --- | --- |
| Apple could not verify the app or its developer | At the first start of each version from a DMG | [Follow the steps for your macOS](../program/download-warnings.md#step-3-open-the-file) |
| Password to change the network settings | After **Connect** | Type it if you have just pressed **Connect** |
| Password for “Proxy Workbench connects the whole computer to the VPN” | Each time you turn **Entire computer** on, unless you have [allowed it once and for all](whole-computer.md#connect-without-a-question-each-time) | You need the name and password of an administrator of this Mac |
| Password for “Proxy Workbench installs a helper for the VPN of the whole computer” | Once, after you press **Allow** under **Do not ask any more**, and again after an update | The helper stays until you press **Ask me every time again** |
| Devices on your local network, macOS 15 or later | When the app talks to your router or another device at home | Allow it. You refused? Turn Proxy Workbench on in **System Settings → Privacy & Security → Local Network** |
| Confidential information in your keychain | After an update, if you saved passwords in the app | The new version asks for its own saved passwords. Type the password of your Mac and choose **Always Allow** |
| Incoming network connections | If the firewall of the Mac is on | Allow them only if you share the connection with your other devices |
| Background items were added | After you turn **Start at login** on, macOS 13 or later | Nothing. The switch is in **System Settings → General → Login Items** |

## After sleep, a Wi-Fi change or a restart

Check your connection status first. When the network changes, the previous service may go offline. The app uses the saved service identifier to restore its settings. It leaves the new network alone. If you changed proxies yourself, check **System Settings → Network → your service → Details → Proxies**.

After a crash, reopen the app. If you are still offline, choose [Fix internet after a VPN](fix-internet.md). Keep the app and its data until recovery finishes. If you enabled the kill switch, wait for the connection to return.

## Update or remove the app

- **Installed from a DMG?** To update, quit, drag the copy from a new verified DMG to **Applications** and choose **Replace**. macOS checks each new version again, so [open it](../program/download-warnings.md#step-3-open-the-file) as you did the first time. Before removal, choose **Internet → All ways and settings → Remove everything from this computer → Put everything back**. Wait for the check marks, quit and move the app to the Trash. [How to remove your data too](remove-the-app.md).
- **Installed by command?** To update, choose **Quit** and repeat the install command. The script checks that the new version starts before replacing the old one. To restore settings and remove the app while keeping your data, run the command below. If restoring settings fails, the app stays in place.

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall
```

- **Did both?** Then there are two copies: the DMG goes to **Applications** of the whole Mac, the command to `~/Applications`, your own folder. They share your servers and settings. Keep one of them, or the older one may open.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
