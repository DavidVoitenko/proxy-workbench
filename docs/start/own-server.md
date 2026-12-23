---
layout: guide
lang: en
title: "Set up your own server"
description: "Rent a small server abroad, and the app turns it into your private way out."
entrance: open
order: 8
---

# Set up your own server

[Русский](own-server.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

You rent a small server in another country, and the app sets it up. Nobody else uses it.

> **This is harder than the other guides.** You type two commands and pay a hosting company. Never opened a terminal? Ask someone who has to sit next to you.

**The button you need: Set up the server**

## What to do

1. Open Terminal on a Mac or PowerShell on Windows. Type `ssh-keygen -t ed25519` and press Enter until it stops asking. This makes a key file instead of a password. If it asks about overwriting, type `n`: you already have one.
2. Type `cat ~/.ssh/id_ed25519.pub`. You see one line that starts with `ssh-ed25519`. Copy it.
3. Order the smallest server abroad with **Debian** or **Ubuntu**. First look at the monthly price and find out whether the company accepts your card. Pay by the month, not by the year. Paste the line where the order asks for an SSH key.
4. In Proxy Workbench, choose **Open internet**, then **More** at the bottom and **Your own server**.
5. Paste the address of the new server into **Server address**. In **SSH key file on this computer**, type `~/.ssh/id_ed25519`.
6. In **Cover site**, type a large foreign site that opens where you are. Outsiders will see it instead of your server.
7. Click **See what will change**. You see a list of changes and the fingerprint of the server.
8. Compare the fingerprint with the one on the hosting site. Different? Stop here.
9. Click **Set up the server** and wait for **Done**.
10. Click **Connect** at the top.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: The list of changes on the server and its fingerprint -->

- The file `id_ed25519` opens your server. Never send it to anyone.
- The hosting company knows who pays for the server.
- An address can be blocked later, and nobody can promise otherwise.

## If it did not work

- **“Could not work with the server.”** Check the address. Some hosting companies use another name instead of `root`, for example `ubuntu`: type it in **User**.
- **You only got a password.** Open the console of the server on the hosting site and log in. Run this command with your line from step 2 instead of `LINE`: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **The hosting site shows no fingerprint.** In the same console, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“This cover site is not suitable.”** Type another large site.
- **It worked and then stopped.** Click **Check the server**. If the server works, its address may be blocked: ask the hosting company for another one.
- **You no longer need it.** Click **Remove from the server**. Then delete the server on the hosting site, or you will keep paying.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
