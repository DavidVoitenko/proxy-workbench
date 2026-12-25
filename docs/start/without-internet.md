---
layout: guide
lang: en
title: "Pass the app on without internet"
description: "Give the app and your servers to someone near you: over Wi-Fi, with codes or on a USB stick."
entrance: open
order: 15
---

# Pass the app on without internet

[Русский](without-internet.ru.md)

The other person cannot open the download page. Give them the app and working servers yourself.

> **Somebody gives the app to you?** Take it only from a person you know. A program from a stranger can do anything on your device.

**The button you need: Share the app**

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
