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
2. Press **Put everything back**. The app disconnects, gives the internet settings back, closes the access for others and no longer starts with the computer. It checks each of these.
3. Wait for **The computer is set up as before.** A line without a tick says what is left to do.
4. You no longer need your servers, passwords and results either? Tick **I understand that nothing can be brought back** and press **Delete everything and close the app**. They cannot be restored.
5. You turned on Telegram here? In Telegram, choose **Settings → Advanced → Connection type** and **Disable proxy**.
6. Quit the app and delete the program.
   - **Windows:** open **Settings → Apps → Installed apps**, find **Proxy Workbench** and press **Uninstall**. You use the portable version? Delete its folder.
   - **Mac:** in **Applications**, drag **Proxy Workbench** to the Trash. It is not there? You installed it by command: in the Finder press `Shift + Command + G` and enter `~/Applications`.
   - **Linux:** delete the AppImage file. You installed a .deb or .rpm file? Remove **Proxy Workbench** in the program catalogue of your system or [with one command](free-vpn-linux.md#update-or-uninstall).

Did the app set up a server for you? Before step 1, press **Remove from the server** as [described here](own-server.md#if-it-did-not-work). Then end the rent on the hosting site, or you will keep paying.

## On a phone

- **Android:** open Workbench VPN and tap **Disconnect**. Then delete it like any other app.
- **iPhone:** delete the application from the App Store. You used the way without apps? Open **Settings → Wi-Fi**, tap the “i” next to your network, then **Configure Proxy** and **Off**.

## If it did not work

- **The internet is gone.** Install the app again, start it and let it [give the settings back](it-does-not-work.md#the-internet-is-gone-completely). Then delete it once more.
- **You have already deleted the program.** Install it again, do steps 1 to 3 and delete it once more.
- **Telegram does not connect.** Its proxy is still on: do step 5.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
