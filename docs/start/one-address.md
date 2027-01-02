---
layout: guide
lang: en
title: "One address for my program"
description: "Enter one address in your program, and the app changes the proxies behind it."
entrance: proxies
order: 22
---

# One address for my program

[Русский](one-address.ru.md)

This is for a program that has its own proxy settings. For the sites in your browser it is easier to [press one button](connect.md). Proxy Workbench gives you one address. Enter it once: each new connection goes through the next proxy that works, and the ones that fail are skipped.

First [find free proxies](find-free-proxies.md) or [check your own list](check-my-list.md): the app needs at least one that works.

**The button you need: Copy**

## What to do

1. Open Proxy Workbench and choose **Gateway** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). At the top you see **On**, and below it an address, usually `127.0.0.1:8899`.
2. It says **Off**? Turn on the switch next to it.
3. Press **Copy** next to the address.
4. Open the proxy settings of your program. Choose **HTTP** or **SOCKS5** (usually either works).
5. Your program has one field for everything? Paste what you copied in step 3: the login and the password are already in it, with `http://` at the start. If the program wants SOCKS5, replace `http://` with `socks5h://` or `socks5://`. It has several fields? Enter the address `127.0.0.1` and the port `8899`, or whatever the app shows, and copy the **Login** (`workbench`) and **Password** from the same page (press **Show password** to view it). The address does not work without them.
6. In that program, open any page that shows your IP address. It should not be your own.

![The page with the address for your programs](../assets/screenshots/open/gateway.webp)

Keep Proxy Workbench running while your program works. You may close its page in the browser. The address is open only to this computer. The password stays the same after a restart, so you enter it once. Does somebody else know it? Press **New password** next to it and confirm, then enter the new one in your program (the old one stops working at once; while LAN access is on, this button is hidden because LAN uses its own password).

**One thing to know.** Strangers run free proxies. Do not set this address in your everyday browser, and never open your mail or bank through it.

## When you need more

- **Another address on errors, every few minutes or at once when you ask.** See [Change the exit automatically](../gateway/exit-rotation.md).
- **The same address for a while.** Put a session name into the login (in a separate gateway started with `--session-ttl`). See [Sessions and your own IPv6 network](../gateway/gateway-sessions.md).
- **One port for each country or task.** See [Group ports](../gateway/group-ports.md).
- **Your own and paid proxies too.** Add them in [My proxies](../proxies/personal.md) and switch them on [in the same settings](../gateway/exit-rotation.md).

## If it did not work

- **“Proxies in pool” shows 0.** You see it under **More settings**. No proxy works at the moment: search or check again.
- **The program cannot connect at all.** Compare the address, the port, the login and the password with those in the app, and look whether **Gateway** is on. Try the other type, HTTP or SOCKS5.
- **Some sites open and others do not.** A proxy that opens one site may be blocked by another. Check the proxies against the site you need.
- **Your program is a script.** See ready examples for [several languages](../automation/clients-other-languages.md) or [connect it to the API](api-mcp-n8n.md).
- **The names on the left are different.** **Advanced mode** is on. Press it at the top to go back to the simple view that this page describes.
- **You want to go back.** Turn the proxy off in the settings of your program.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
