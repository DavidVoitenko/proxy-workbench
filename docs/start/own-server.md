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
4. In **Cover site**, type a large foreign site that opens where you are (or leave it empty so the app chooses one). Outsiders will see it instead of your server.
5. Press **See what will change**. Compare the fingerprint with the one on the hosting site. Different? Stop here.
6. Press **Set up the server** and wait until the app says how many servers it has added (if the hosting panel firewall blocks the ports, the app lists them to open first).
7. Press **Connect**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: The list of changes on the server and its fingerprint -->

**One thing to know.** The hosting company knows who pays, and an address can be blocked later. The file `id_ed25519` opens your server: never send it to anyone.

## Three entrances on one server

Choose this installation instead of the button above if you want spare entrances for a computer and an Android phone. One address hosts VLESS Reality with ML-KEM-768 and X25519 key exchange, Hysteria 2 with Salamander obfuscation and AmneziaWG. Switching entrances cannot help if the whole address is blocked.

On your computer, open the Proxy Workbench source folder. You need Python 3.11 or later with the packages in `requirements.txt`, OpenSSH and the Go version in `native/android-vpn/engine/go.mod`. Only installation needs Go. The server needs Debian or Ubuntu, an x86-64 or ARM64 processor, Python 3, systemd and nftables or iptables.

In Proxy Workbench, open **Set up my own server**. Under **Installation method** select **Your own server with three entrances**. If Go or the source files are missing, select **Use standard installation**.

1. Fill in the fields as above. Press **See what will change**. With the VPN disconnected, the app checks the cover site directly and requests the server key if you left it blank.
2. Review the ports, programs and SSH fingerprint. If the fingerprint matches the one in your hosting panel, confirm the changes and press **Install three entrances**. The app waits for confirmation before logging in.
3. For the computer, press **Copy three keys** and paste the line into the key field. On the phone, scan its QR code. Press **Hide keys**. Both sets remain in the folder shown on screen.

### From the terminal

Replace `SERVER` with the server address and `COVER` with a cover site name without `https://`. Run this command on your computer.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Compare the SSH fingerprint with the hosting panel. If it matches, type `yes`. The defaults are `root`, port 22 and `~/.ssh/id_ed25519`. To change them, add `--user ubuntu`, `--ssh-port 2222` or `--identity PATH` with your own values to each command. The user needs administrator access without a password prompt.
2. Review the changes. The default ports are 443 for TCP and UDP and 51820 for UDP. To choose others, use `--port` and `--awg-port`. The program adjusts the server firewall. If your host has a separate firewall, open the same ports there. Type `yes` to install. The computer downloads any missing Go modules and the server gets Mihomo from GitHub. Both services run under a separate account called `pwb-strong`.
3. Open the folder shown. Paste the entire line from `computer.txt` into the key field under **Internet**. For automatic switching, open **All ways and settings → Choose which sites go through the connection → More settings → How to choose a server** and select **The first working one, in order**. On Android, open the QR scanner in Workbench VPN and scan `phone.svg` on your computer screen. Check that you have three entries and keep automatic selection on. If your list already contains other servers, the app may choose them too.
4. Each device gets its own set. Its `.txt` and `.svg` files grant the same access. Treat them like passwords and keep them out of shared folders.

### Change ports, cover site and keys

Choose two new free ports and replace `NEW-COVER` with a different site name.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

The previous entrances stay open. Add the new sets to both devices and try the new entrances individually. Old keys remain valid until you retire them. Then choose one command.

- To retire the old entrances and keep the new ones, run `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`.
- To keep only the previous entrances, run `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`.

### Updates and removal

Automatic updates are off. Run `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` to check the project's list on GitHub daily for a new Mihomo. The server verifies the SHA-256 checksums of the archive and the program and checks the configuration. Restarting may interrupt Reality and Hysteria 2 connections. If the new core fails to open the ports, the previous version is restored. A fresh installation rebuilds AmneziaWG separately. To turn off updates, run `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`.

Run `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` to remove this installation's services, timer, files, firewall rules and account from the server. Delete old entries and files on your devices and close any ports you opened in the hosting panel. Hosting charges continue until you cancel the rental.

## If it did not work

- **“Could not sign in to the server.”** Check the address. Some companies use another name instead of `root`, for example `ubuntu`: type it in **User**.
- **You only got a password.** Open the console of the server on the hosting site and log in. Run this command with your line instead of `LINE`: `umask 077; mkdir -p ~/.ssh; printf '\n%s\n' 'LINE' >> ~/.ssh/authorized_keys`
- **The hosting site shows no fingerprint.** In the same console, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“This cover site is not suitable.”** Type another large site.
- **It worked and then stopped.** In standard installation, press **Check the server**. If it works, its address may be blocked: ask the hosting company for another one.
- **You no longer need it.** In standard installation, press **Remove from the server** (for three entrances, use the `remove` command above). Then delete the server on the hosting site, or you will keep paying.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
