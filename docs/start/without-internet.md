---
layout: guide
lang: en
title: "Pass the app and keys on without the internet"
description: "Carry the app and your keys to another computer on a USB stick."
entrance: open
order: 11
---

# Pass the app and keys on without the internet

[Русский](without-internet.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

The other person cannot open the download page or a message with a key. Bring both on a USB stick. The keys travel in a file with a password.

> **Somebody brings you a stick?** Take it only from a person you know. A program from a stranger's stick can do anything on your computer. The one who brings it checks the app first, see step 1.

**The button you need: Make a file**

## On your computer

1. Download the app for the other computer from the [download page](https://davidvoitenko.github.io/proxy-workbench/download.html), Windows or Mac. [Compare its checksum](../download-warnings.md#step-2-compare-the-checksum) and copy the file to the stick.
2. In Proxy Workbench, choose **Open internet**, then **Phone and other people** and **Give the app and keys without internet**.
3. In **Which keys to give**, choose a key, or all that work.
4. Click **Make a file**. You see the place of a file whose name ends with `.pwopen`, and a password.
5. Copy that file to the stick. Write the password on paper and keep it apart from the stick.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: The file with keys is saved and the app shows its password -->

## On the other computer

1. Copy the app from the stick and [open it safely](../download-warnings.md#step-3-open-the-file). Copy the `.pwopen` file too.
2. Go to the same place in the app and click **I was given a file**.
3. Press the field **The file you were given (.pwopen)** and choose the file.
4. Type the password. Click **Check the file**, then **Add the keys and save the files**.
5. Click **Connect**.

The first connection still fetches about 20 MB from GitHub or from a copy at SourceForge, so that computer needs an open network once.

## If it did not work

- **You cannot find the saved file.** Its folder may be hidden. Click **Copy** next to the path. On a Mac, press Cmd+Shift+G in Finder and paste. On Windows, paste into the address bar of a folder, delete the name of the file at the end and press Enter.
- **“The connection component did not download.”** GitHub and its copy are closed there. Connect that computer to another network once, for example at a friend's home.
- **The password does not fit.** Compare it with the paper, group by group. It never has the letters I, L, O or U.
- **Both devices are in one room.** **Share over Wi-Fi** does the same without a stick.
- **The other person has a phone.** Copy the Android file to the phone by cable. It [works without a key](phone-android.md). A key for an iPhone fits into [a code on your screen](phone-iphone.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
