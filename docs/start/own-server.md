---
layout: guide
lang: en
title: "Set up your own server"
description: "Rent a small server, and the app turns it into a VPN that nobody else uses."
entrance: expert
order: 31
---

# Set up your own server

[Русский](own-server.ru.md)

For experienced people. You rent a small server in another country, and the app sets it up. Nobody else uses it, and the speed is yours alone.

> **This is harder than the other guides.** You type two commands and pay a hosting company, that is, a company that rents out servers. Never opened a terminal? Ask someone who has to sit next to you.

**The button you need: Set up the server**

## First, rent the server

1. Open Terminal on a Mac or PowerShell on Windows. Type `ssh-keygen -t ed25519` and press Enter until it stops asking. This makes a file that opens your server instead of a password. If it asks about overwriting, type `n`: you already have one.
2. Type `cat ~/.ssh/id_ed25519.pub`. You see one line that starts with `ssh-ed25519`. Copy it.
3. Order the smallest server abroad with **Debian** or **Ubuntu**. Look at the monthly price first and pay by the month, not by the year. Paste the line where the order asks for an SSH key.

## Then let the app set it up

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **For experienced people** and **Set up my own server**.
3. Paste the address of the new server into **Server address**. In **SSH key file on this computer**, type `~/.ssh/id_ed25519`.
4. In **Cover site**, type a large foreign site that opens where you are. Outsiders will see it instead of your server.
5. Press **See what will change**. Compare the fingerprint with the one on the hosting site. Different? Stop here.
6. Press **Set up the server** and wait for **Done**.
7. Press **Connect**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: The list of changes on the server and its fingerprint -->

**One thing to know.** The hosting company knows who pays, and an address can be blocked later. The file `id_ed25519` opens your server: never send it to anyone.

## If it did not work

- **“Could not work with the server.”** Check the address. Some companies use another name instead of `root`, for example `ubuntu`: type it in **User**.
- **You only got a password.** Open the console of the server on the hosting site and log in. Run this command with your line instead of `LINE`: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **The hosting site shows no fingerprint.** In the same console, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“This cover site is not suitable.”** Type another large site.
- **It worked and then stopped.** Press **Check the server**. If it works, its address may be blocked: ask the hosting company for another one.
- **You no longer need it.** Press **Remove from the server**. Then delete the server on the hosting site, or you will keep paying.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
