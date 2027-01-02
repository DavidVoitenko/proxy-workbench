---
layout: guide
lang: en
title: "Remove the app"
description: "One button gives the computer its own settings back. Then you delete the program."
entrance: both
order: 5
---

# Remove the app

[Русский](remove-the-app.ru.md)

You no longer need Proxy Workbench? First let it give the computer its own settings back, then delete it.

**The button you need: Remove everything from this computer**

## On a computer

1. Open the app and choose **Internet** on the left. Press **All ways and settings**, then **Remove everything from this computer**.
2. Press **Put everything back**. The app disconnects and gives the internet settings back, closes the access you gave to others, restores the former DNS settings and stops starting with the computer. If you allowed [connecting without a question](whole-computer.md#connect-without-a-question-each-time), it removes the helper too. If you let it change `git`, `pip` and `npm` settings, it shows a step to put those back too. It checks each step.
3. Wait for **The computer is set up as before.** A line without a tick says what is left to do; after fixing it, press **Check again**.
4. Once disconnecting and restoring the internet settings (and removing the helper, if installed) are ticked and every step has been checked, you can also delete your servers, passwords and results. If the helper could not be removed, deletion stops so the app and instructions stay available. Do not need them? Tick **I understand that nothing can be brought back** and press **Delete everything and close the app**. They cannot be restored. Wait for **Your servers, settings and results are deleted. Checked.** in the browser tab (if any passwords remain in the system store, the tab tells you how many to remove under `proxy-workbench`).
5. You turned on Telegram here? In Telegram, choose **Settings → Advanced → Connection type** and **Disable proxy**.
6. Quit the app if it is still open and delete the program.
   - **Windows:** open **Settings → Apps → Installed apps**, find **Proxy Workbench** and press **Uninstall**. If the `ProxyWorkbenchHelper` service cannot be removed, uninstall stops and shows how to remove it manually. You use the portable version? Remove the helper first (steps 1–3), then delete its folder.
   - **Mac:** in **Applications**, drag **Proxy Workbench** to the Trash. It is not there? You installed it by command: in the Finder press `Shift + Command + G` and enter `~/Applications`.
   - **Linux:** delete the AppImage file. Installed it by command? Remove it with `--uninstall` as [described here](connect.md#install-with-one-command) (that also removes the menu entry and `~/.local/bin/proxy-workbench`). You installed a .deb or .rpm file? Remove **Proxy Workbench** in the program catalogue of your system or [with one command](free-vpn-linux.md#update-or-uninstall).

Did the app set up a server for you? Before step 1, press **Remove from the server** as [described here](own-server.md#if-it-did-not-work). Then end the rent on the hosting site, or you will keep paying.

## On a phone

- **Android:** open Workbench VPN and tap **Disconnect**. Then delete it like any other app.
- **iPhone:** Proxy Workbench has no app of its own on the App Store, so delete the VPN app you installed from there (for example, sing-box). Installed a built-in VPN or Wi-Fi profile? Open **Settings → General → VPN & Device Management**, choose the profile and tap **Remove Profile**. Set up a Wi-Fi proxy by hand? Open **Settings → Wi-Fi**, tap the “i” next to your network, then **Configure Proxy** and **Off**.

## If it did not work

- **The internet is gone.** Install the app again, start it and let it [give the settings back](it-does-not-work.md#the-internet-is-gone-completely). Then delete it once more.
- **You have already deleted the program.** Install it again, do steps 1 to 3 and delete it once more.
- **Telegram does not connect.** Its proxy is still on: do step 5.
- **You deleted the program, and the helper for the whole computer stayed.** It does nothing by itself, but any program that you start can still use it. Install the app again and do steps 1 to 3, or remove it with commands.

On a Mac, in Terminal:

```sh
sudo launchctl bootout system/org.proxyworkbench.helper
sudo rm -rf /Library/LaunchDaemons/org.proxyworkbench.helper.plist /Library/PrivilegedHelperTools/org.proxyworkbench.helper
```

On Linux, in a terminal:

```sh
sudo systemctl disable --now proxy-workbench-helper.socket
sudo rm -rf /etc/systemd/system/proxy-workbench-helper.socket /etc/systemd/system/proxy-workbench-helper@.service /opt/proxy-workbench-helper
```

On Windows, in PowerShell opened with **Run as administrator**:

```powershell
sc.exe delete ProxyWorkbenchHelper
Remove-Item -Recurse -Force "$env:ProgramFiles\proxy-workbench-helper"
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
