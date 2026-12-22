---
layout: guide
lang: en
title: "Choose what goes through the VPN"
description: "The whole computer or only the browser, all sites or only some of them."
entrance: open
order: 9
---

# Choose what goes through the VPN

[Русский](whole-computer.ru.md)

At the start the VPN serves the browser and most programs. Some programs ignore it and go online as before. One switch takes every program along.

**The switch you need: Entire computer**

## The whole computer

1. Open Proxy Workbench and choose **Open internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Press **Connect** and wait for **You are connected**.
3. Turn on **Entire computer**.
4. The system asks for permission. Enter your password on a Mac or Linux, or press **Yes** on Windows. The window belongs to the system, and the app does not see the password.
5. Wait for the words **All browsers and apps** under the switch.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: The switch Entire computer is on, under it the words All browsers and apps -->

Turn the switch off, and the VPN again serves only the browser and most programs. Nothing is installed in the system, so it asks for permission again after you restart the app.

## Only some sites

1. Press **All ways and settings**, then **Choose which sites go through the connection**.
2. Choose one of three:
   - **Everything.**
   - **Only sites from my list.** All others open directly, as without a VPN.
   - **Everything except.** Good for your bank and other sites that refuse a VPN.
3. Type the sites, one per line.
4. Press **Save**.

Sites that open directly always see your own address.

## Nothing past the VPN

In the same place, tick **Stay offline if the connection drops**. If the VPN breaks, sites wait until it is back. To go online without it, press **Disconnect**.

## If it did not work

- **You closed the window of the system.** Turn the switch on again and agree.
- **You use a computer of your company or school.** It may not let you. Leave the switch off: the browser works without it.
- **Another VPN is on.** Turn the other one off first.
- **Linux shows no window for the password.** The desktop needs `pkexec`. Install the package `polkit`, then try again.
- **A site refuses to open.** Add it to **Everything except**.
