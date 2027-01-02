---
layout: guide
lang: en
title: "Prepare before a trip"
description: "Save the app, a server reserve and offline files while your usual internet still works."
entrance: open
order: 35
---

# Prepare before a trip

[Русский](before-a-trip.ru.md)

You are leaving on a trip where the download page or usual servers may be blocked, so you want the app and working servers ready before you go.

## Build a travel kit in one click

1. Open **Tools** and press **Travel kit**.
2. Choose your destination country, output format (**ZIP archive** or **Folder**), the installers you need (Windows, Mac, Linux, Android), and keep **Add iPhone setup files** checked if you carry an iPhone.
3. Press **Show size and contents**. The app shows the total size, download size and verification method before downloading anything. Already-checked installers on this computer are reused without downloading again.
4. Press **Build travel kit**. The app:
   - saves fresh signed server lists (`servers/`) prioritizing the chosen country plus an encrypted `.pwopen` file (the password is shown separately and is **not** saved inside the kit);
   - downloads the chosen installers, compares them with the SHA-256 checksums of the release and checks the type of each file (`installers/`);
   - adds iPhone profiles (`iphone/`: sing-box JSON and Clash YAML);
   - writes a short memo in your language (`README-<lang>.html` and `README-<lang>.txt`) plus `SHA256SUMS.txt`.
5. Write the `.pwopen` password separately on paper and copy the folder or ZIP to a USB stick or phone.

## Open the kit on another device

- **On a computer with Proxy Workbench:** choose **Internet** and drop the ZIP file on the page. If the kit is a folder, press **I have my own proxy → What else fits → Open the file**, expand **The travel kit is a folder** and type its full path. The app compares every file, says how old the servers are and shows which installer fits this computer. Press **Add the servers to the reserve** or save the installers. Your own servers are behind the password of the kit: type it in the field **Password, if there is one** before the check.
- **On Android:** open **More → Help → I was given a file**, tap **Open the file** and choose the ZIP file. The phone takes the public servers and a newer app. For your own servers open the file `servers/trip-xx.pwopen` of the kit in the same place, with its password.
- **On a computer without the app:** open the memo `README-<lang>.html` and install the file for your system from `installers/`.

An installer is marked **from the developers** when the kit has the signed note of the project about it, or when your copy of the app knows its checksum. Otherwise it says **origin not confirmed**. Then take the kit only from a person you know. Servers older than three days are not added.

## From the command line

The same builder works from the command line (replace `XX` with a two-letter ISO country code):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

If you already have a `.pwpack` file ([Pass the app on without internet](without-internet.md)), pass `--pack file.pwpack` to build the kit without downloading again.

## Manual steps

1. Update Proxy Workbench on your computer and Android phone while you still have normal internet. Save the installer on a USB stick or phone from the [download page](https://proxyworkbench.com/download.html) and [compare its checksum](../program/download-warnings.md).
2. Open **Internet → Country** (on Android: **Countries**), check a couple of countries you may need, and tap the star on working servers so the app tries them first ([Choose a country](choose-country.md)).
3. Build a reserve on normal Wi-Fi: on a computer, press **Connect** once and allow free servers with **Got it, connect** so the app saves up to 200 servers; on Android, open **More → Closed networks** and tap **Get ready** ([Only approved sites open](allowed-sites-only.md)).
4. If you have your own server, add it under **I have my own proxy** and confirm that it connects ([Connect your own server](i-have-a-key.md)). Free servers come and go and are not safe for passwords or banking.
5. Make an offline `.pwopen` backup file under **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file**, and write the password separately on paper ([Pass the app on without internet](without-internet.md)).
6. If you want automatic protection on cafés and hotel Wi-Fi, open **All ways and settings → Choose which sites go through the connection → Unfamiliar networks** and turn on **Turn the VPN on in networks I have not marked as mine**. Before travelling, check local rules ([Is a VPN legal where you live?](is-vpn-legal.md)).

## If it did not work

- **The reserve is empty or outdated.** Allow free servers once on normal Wi-Fi on a computer, or tap **Get ready** again on Android before leaving.
- **The download page does not open after arrival.** Install from your USB stick or `.pwopen` file, or share the app from a second device over Wi-Fi ([Pass the app on without internet](without-internet.md)).
- **Your destination restricts VPN use.** Check local laws first and keep the app off where required ([Is a VPN legal where you live?](is-vpn-legal.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
