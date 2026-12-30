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

A `.pwpack` file carries installers for Windows, Mac, Linux and Android and a list of public servers checked by the project. Anyone can copy it by USB, Bluetooth or over a local network. You can check it without internet. A VPN still needs a working internet connection.

Use a computer with a trusted Python installation of Proxy Workbench that includes `offline_pack`. You need the publisher's **public** key from a separate trusted source, saved as `publisher.pub`. If your copy has the key built in, leave out `--public-key-file publisher.pub`. Never use a key or a checking program supplied with an unknown file.

1. Copy the file to the computer. These commands use the name `one.pwpack`. Check the signatures, expiry and SHA-256 sums before passing it on.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Look for `"ok": true`. The `bytes` field gives the full size. Check the names in `files` for the right processor. To save the installers in a new folder called `apps`, run

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Nothing starts automatically. [Open the matching file safely](../program/download-warnings.md#step-3-open-the-file). For Android, copy the matching APK to the phone.

3. When internet returns, you can test the servers on the receiving computer. This needs the Workbench network component.

   **The checks run outside the Workbench VPN.** Public servers can see your address. Only if you agree, run

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Only servers that answer here can join the public reserve. The command stops if the app is using the profile or protection rules prevent the checks. Keep your protection on.

The file expires three days after the project signed the server list. If the check fails, check your clock and ask for a fresh file. Use the same Workbench profile each time so it remembers newer versions and lists.

### If you prepare the file or GitHub is unavailable

The publisher puts the installers from one release, its `SHA256SUMS` and the signed `fresh.txt` in one folder. In the source tree, run `python packaging/offline_pack.py --help` for the options. Supply the release version and a separately verified SHA-256 of `SHA256SUMS`. Omit `--output` to see the exact size before signing. Only the publisher needs to sign. Everyone else can pass on the same file.

The optional commands `fetch-list` and `fetch-update` need `--allow-network` for downloads outside the Workbench VPN. For example, to get a new signed list in the current folder, run

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

With `--allow-backup`, the command tries GitHub first, then any backup addresses configured by the project. It keeps a successful switch for an hour. You can also pass your own address with `--mirror https://…` (this implies `--allow-backup`). Omit the option for GitHub alone. If no backup address is configured, only GitHub is available. A bad signature stops the download. For Windows and Mac, `python -m proxy_workbench.delivery.offline_pack fetch-update --help` lists the options for saving a signed update. You need the version and a separately verified SHA-256 of `updates.json`.

### Backup places on desktop and Android

Without any setting the app reads server lists from GitHub and, if it does not respond, from its copies on jsDelivr and other sites. Updates come only from GitHub by default. Backup places add proxyworkbench.com and your own HTTPS address.

**For now updates are only on GitHub.** The backup addresses of the project do not have them yet, so the switch gives no new version while GitHub is closed. Ask somebody who can open GitHub for the file, or pass it on [over Wi-Fi](#you-are-in-one-room-over-wi-fi) or [on a USB stick](#you-carry-it-on-a-usb-stick). The setting is useful when you have a place of your own to which you copy the lists.

- **On desktop:** open **How it works → Updates → Backup download places**, turn on the switch and optionally enter your own HTTPS address. Our lists from another address are accepted only with our signature. An update is accepted only with the signature of the publisher and the right SHA-256. An ordinary installation has no publisher key, so it takes no updates from backup places. **Diagnostics** shows where the latest list and update came from (your own address is never written into a diagnostic package).
- **On Android:** open **More → For experienced people → Update → More details → Backup download places**. The app turns to the places of the project only when GitHub does not answer, or when GitHub names a new version and does not give its file. It asks your own address at every check. A place that it asks sees your IP address. A file is accepted only with the signature of our app. The source of the latest server lists and updates appears on **Is everything all right** and in its plain-text report (without your own address).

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

## If it did not work

- **You cannot find the saved file.** Press **Copy** next to its path. On a Mac, press Cmd+Shift+G in Finder and paste. On Windows, paste into the address bar of a folder, delete the name of the file at the end and press Enter.
- **The other computer says that a part of the app is missing.** An antivirus has probably removed it: [what to do](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Or press **Take it from a file** and choose the `.pwopen` file, if you put the app for this system into it.
- **The password does not fit.** Compare it with the paper, group by group. It never has the letters I, L, O or U.
- **The browser warns about the certificate of the page.** That is expected: the page is on your computer. Compare the number.
- **The other person has an iPhone.** See [Connect an iPhone](phone-iphone.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
