---
layout: guide
lang: en
title: "How to turn off or remove any VPN"
description: "Turn off or delete a VPN on an iPhone, Android, Windows or Mac, and get the internet back if it is gone."
entrance: both
order: 6
---

# How to turn off or remove any VPN

[Русский](turn-off-vpn.ru.md)

Turning a VPN off keeps it on the device. Removing it deletes it. A paid plan goes on either way: see [how to cancel it](cancel-vpn-subscription.md). Is the device from your work or school? Ask the people who look after it first.

## iPhone and iPad

1. Open **Settings → General → VPN & Device Management**.
2. To turn a VPN off, disconnect it there.
3. To remove it, tap the “i” next to it, then **Delete VPN**, and confirm ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Delete the VPN's app too: touch and hold its icon, choose **Remove App** and delete it ([Apple](https://support.apple.com/en-us/101550)).

## The VPN on the iPhone turns on by itself

- **Connect On Demand.** Tap the “i” next to the VPN. If you see **Connect On Demand**, turn it off.
- **The app.** A VPN app may add the VPN again. Turn automatic connection off inside it, or delete the app.
- **A profile.** In **Settings → General → VPN & Device Management**, tap a profile you do not want, then **Delete Profile**, and restart the iPhone. The settings and apps that came with the profile go too ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Open **Settings → Network & internet → VPN**. Names differ between phones: if you do not find it, search the settings for “VPN”.
2. Tap the gear next to the VPN. Turn the VPN off. Is **Always-on VPN** on? Turn it off too.
3. To remove it, tap **Forget** ([Google](https://support.google.com/android/answer/9089766)).
4. Did it come with an app? In **Google Play**, tap your profile picture, **Manage apps & devices**, **Manage**, choose the app and tap **Uninstall** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. To turn it off, select the network icon on the taskbar and switch the VPN off. The same VPNs are in **Settings → Network & internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. A VPN with its own program: open **Settings → Apps → Installed apps**, find it, press the three dots and **Uninstall** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. A connection that was added to Windows by hand can be removed in PowerShell: `Get-VpnConnection` shows the names, `Remove-VpnConnection -Name "the name"` removes one ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Open **System Settings** and click **VPN** on the left. Turn the switch off.
2. To remove it, click the “i” next to it, then **Remove Configuration** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connect on demand** is on the same page: turn it off if the VPN comes back.
3. A profile: **System Settings → General → Device Management**, choose it and remove it ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. The app: run its uninstaller if it has one, otherwise drag it from **Applications** to the Trash ([Apple](https://support.apple.com/en-us/102610)).

## No internet after a VPN

A VPN may leave a proxy or a DNS setting behind. Restart the computer first, then look here. On a work computer these settings may be there on purpose.

- **Windows, proxy.** **Settings → Network & internet → Proxy**: press **Set up** beside **Use a proxy server**, turn it off and press **Save**. Do the same for **Use setup script** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Settings → Network & internet → Wi-Fi** or **Ethernet**, open your network, press **Edit** beside **DNS server assignment**, choose **Automatic (DHCP)** and press **Save** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Note the old values first.
- **Mac, proxy.** **System Settings → Network**, your connection, **Details → Proxies**: turn off the proxies that you did not set up, then press **OK**.
- **Mac, DNS.** The same **Details**, then **DNS**: select a server that you did not add and press the minus button ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## If the VPN was Proxy Workbench

- **Disconnect** gives back the internet settings that the app changed.
- After a crash, start the app again. If it says that the settings are not back, press **Restore the settings** (it is also under **Details**).
- Did you turn on encrypted DNS for the whole computer? Open **Servers and settings → Encrypted DNS**, then turn off **Turn on for the whole computer** or press **Put the previous settings back** if that button is shown.
- To take everything off, follow [Remove the app](remove-the-app.md).

The app puts back its own changes only. What another VPN left behind, you remove by hand as above.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
