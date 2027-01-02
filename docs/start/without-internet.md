---
layout: guide
lang: en
title: "Pass the app on without internet"
description: "Pass the app and servers on a USB stick, over Bluetooth or on the same Wi-Fi. Check a signed file for four systems."
entrance: open
order: 15
---

# Pass the app on without internet

[Русский](without-internet.ru.md)

The other person cannot open the download page. Give them the app and working servers yourself.

> **Somebody gives the app to you?** Take it only from a person you know. A program from a stranger can do anything on your device.

**The button you need: Share the app**

To assemble a one-click travel kit with a chosen country, installers, iPhone profiles and a memo, see [Prepare before a trip](before-a-trip.md).

## One file for four systems

A `.pwpack` file carries installers for Windows, Mac, Linux and Android and a list of public servers checked by the project. The signature of the project covers all of it. Anyone can copy it by USB, Bluetooth or over a local network, and checking it needs no internet. A VPN still needs a working internet connection.

Starting with the next update after 4.8.0, the project publishes its signed beginning (`one/head`) and server list (`one/fresh.txt`) on the `spare` branch. Anyone who can open GitHub can assemble the complete `.pwpack` file with `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network`, or take [a travel kit](before-a-trip.md) along: you make it yourself, and it opens in the same place.

### Open it on a computer

1. Copy the file from the stick to the computer.
2. Open Proxy Workbench and choose **Internet** on the left. Drop the file anywhere on that page. Or press **I have my own proxy**, expand **What else fits** and press **Open the file**. The search also finds it: **Find a tool → Open a file from a USB stick**.
3. Look at the answer. **This file is from the developers** means that the signature is right and every byte was compared. Below it stand the version, the day on which the servers were collected, and the systems.
4. Press what you need:
   - **Update the program to** VERSION installs the newer version out of the file and opens it again. Your settings and servers stay. On a Mac it opens the new version, and you drag it to **Applications**. If the button offers to save the installer instead, this copy cannot exchange itself: the file is saved and you open it.
   - **Add the servers to the reserve** keeps up to 200 of the public servers for a day without lists. They belong to strangers, and the first connection asks you about that.
   - **Installers inside** saves the files for other devices. Nothing starts by itself. [Open the matching file safely](../program/download-warnings.md#step-3-open-the-file).

### Open it on Android

1. Copy the file to the phone or put the stick into it.
2. In the Android app open **More → Help → I was given a file** and tap **Open the file**.
3. The Android app says whether the file is from the developers. Tap **Install version** or **Look at the servers and add them**. An app counts only with the certificate of the one that you have.

### What is refused

- A file without the signature of the project, or one in which something was changed.
- A file that was copied only in part. Copy it again.
- A version older than yours, older than one that was opened here before, or one that the developers have taken back.
- Servers older than three days. Most of them no longer work. The installers in such a file can still be used.
- Any file, when the date of the computer is earlier than the day on which its servers were collected. Set the clock and open the file again.

From a terminal, `python -m proxy_workbench.delivery.offline_pack verify one.pwpack` checks a file. `unpack one.pwpack --output apps` saves all installers in a new folder. `check-servers one.pwpack --allow-network` tests the servers outside the Workbench VPN, so they can see your address. These commands also refuse a file whose servers are older than three days.

### If you prepare the file or GitHub is unavailable

The publisher puts the installers from one release, its `SHA256SUMS` and the signed `fresh.txt` in one folder. In the source tree, run `python packaging/offline_pack.py --help` for the options. Supply the release version and a separately verified SHA-256 of `SHA256SUMS`. Omit `--output` to see the exact size before signing. Only the publisher needs to sign. Everyone else can pass on the same file.

The optional commands `fetch-list` and `fetch-update` need `--allow-network` for downloads outside the Workbench VPN. For example, to get a new signed list in the current folder, run

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

With `--allow-backup`, the command tries GitHub first, then any backup addresses configured by the project. It keeps a successful switch for an hour. You can also pass your own address with `--mirror https://…` (this implies `--allow-backup`). Omit the option for GitHub alone. If no backup address is configured, only GitHub is available. A bad signature stops the download. For Windows and Mac, `python -m proxy_workbench.delivery.offline_pack fetch-update --help` lists the options for saving a signed update. You need the version and a separately verified SHA-256 of `updates.json`.

### Backup places on desktop and Android

Without any setting the app reads server lists from GitHub and, if it does not respond, from its copies on jsDelivr and other sites. Updates come only from GitHub by default. Backup places add `raw.githubusercontent.com`, `cdn.jsdelivr.net` and your own HTTPS address for updates, and `proxyworkbench.com` and your own address for server lists.

Starting from the next update after 4.8.0, when GitHub is silent, the app looks for a new version in those backup places too. Each place carries only a short note signed with the project's dedicated update key (separate from the server-list key). It names the newest version, the checksum of every file and piece, and the versions that were taken back. The app believes only this note, never the place itself, and it never offers an older or withdrawn version. If backup places are also blocked in your network, ask somebody who can open GitHub for the file, or pass it on [over Wi-Fi](#you-are-in-one-room-over-wi-fi) or [on a USB stick](#you-carry-it-on-a-usb-stick).

- **On desktop:** open **How it works → Updates → Backup download places**, turn on the switch and optionally enter your own HTTPS address. Our lists from another address are accepted only with our signature. An update is accepted only with the signature of the project and the right SHA-256. A large file comes in pieces, each of them is checked, and a cut download goes on with the next piece. **Diagnostics** shows where the latest list and update came from (your own address is never written into a diagnostic package).
- **On Android:** open **More → For experienced people → Update → More details → Backup download places**. The app turns to the places of the project only when GitHub does not answer, or when GitHub names a new version and does not give its file. It asks your own address at every check. A place that it asks sees your IP address. A place of the project is believed only with the signed note, and a file only with the signature of our app. The source of the latest server lists and updates appears on **Is everything all right** and in its plain-text report (without your own address).

## You are in one room: over Wi-Fi

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Share the app**. Open **GitHub does not open?** and press **Give it without internet**.
3. In **Add the app for**, choose the system of the other device.
4. Press **Share over Wi-Fi**. You see a QR code and a number.
5. The other person connects to the same Wi-Fi, points the camera at the QR code and opens the page. The browser may warn about the certificate: that is expected, the page is on your computer. Then they type the number.
6. They download the app from that page and open it.

<img src="../assets/screenshots/open/handoff-page.webp" alt="A code and a number for the other device" width="440">

From an Android phone it is shorter: tap **More**, then **Share the app**, **GitHub does not open?** and **Share over Wi-Fi**. The Wi-Fi does not need internet, the hotspot of a phone is enough.

## You carry it on a USB stick

1. Download the app for the other computer from the [download page](https://proxyworkbench.com/download.html). [Compare its checksum](../program/download-warnings.md#step-2-compare-the-checksum) and copy the file to the stick.
2. Open Proxy Workbench, choose **Internet**, then **All ways and settings** and **Share the app**. Open **GitHub does not open?**, press **Give it without internet** and choose the servers in **Which servers to give**.
3. Press **Make a file**. You see a file whose name ends with `.pwopen`, and a password.
4. Copy that file to the stick. Write the password on paper and keep it apart.
5. On the other computer, copy both files from the stick and [open the app safely](../program/download-warnings.md#step-3-open-the-file).
6. In the app there, open the same place: **Share the app → GitHub does not open? → Give it without internet**. Press **I was given a file**, choose the file that ends with `.pwopen` and type the password.
7. Press **Check the file**, then **Add the servers and save the files**. Now press **Connect**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: The file is saved and the app shows its password -->

**One thing to know.** Whoever gets your servers uses them like you do. Give them only to people you trust.

## Read the guides without internet

The essential guides are built right into the program. Open **How it works → Guides without internet** (switch to **Advanced mode** at the top first if **How it works** is not on the left), or go to `/guide/` while the app runs. They work even when GitHub and proxyworkbench.com are closed.

- Search by title and heading in your language.
- Links from the help tree and other built-in guides stay inside the program; links to pages outside it carry a small arrow and open on the website.
- Press **Print** to print a guide or save it as PDF. Pictures are not stored inside the app and stay on the website.
- If a guide is not yet translated into your language, the program shows the English text with a short notice at the top.

## If it did not work

- **You cannot find the saved file.** Press **Copy** next to its path. On a Mac, press Cmd+Shift+G in Finder and paste. On Windows, paste into the address bar of a folder, delete the name of the file at the end and press Enter.
- **The other computer says that a part of the app is missing.** An antivirus has probably removed it: [what to do](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Or press **Take it from a file** and choose the `.pwopen` file, if you put the app for this system into it.
- **The password does not fit.** Compare it with the paper, group by group. It never has the letters I, L, O or U.
- **The browser warns about the certificate of the page.** That is expected: the page is on your computer. Compare the number.
- **The other person has an iPhone.** See [Connect an iPhone](phone-iphone.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
