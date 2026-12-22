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

You do not have to change proxies by hand. Enter one address in your program, once. Each new connection goes through the next proxy that works, and the app skips the ones that fail.

First [find free proxies](find-free-proxies.md) or [check your own list](check-my-list.md): the app needs at least one that works.

**The button you need: Copy address**

## What to do

1. Open Proxy Workbench and choose **Rotating Gateway** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download). At the top you see **Online** and an address, usually `127.0.0.1:8899`.
2. It says **Offline**? Press **Start rotating proxy**.
3. Press **Copy address**.
4. Open the proxy settings of your program and choose the type **SOCKS5** or **HTTP**.
5. Enter `127.0.0.1` as the address and `8899` as the port, or whatever the app shows. If your program asks for a login and password, copy them from the same page.
6. In that program, open any page that shows your IP address. It should not be your own.

![The Rotating Gateway page before the start, with the button Start rotating proxy](../assets/screenshots/gateway-dark.png)

Keep Proxy Workbench running while your program works. You may close its page in the browser. The address is open only to this computer.

**One thing to know.** Strangers run free proxies. Do not set this address in your everyday browser, and never open your mail or bank through it.

## When you need more

- **Another address when a site refuses, or every few minutes.** See [Change the exit automatically](../exit-rotation.md).
- **The same address for a while.** Put a session name into the login. See [the manual](../manual.en.md#gateway).
- **One port for each country or task.** See [Group ports](../group-ports.md).
- **Your own and paid proxies too.** Add them in [My proxies](../personal.md) and switch them on [in the same settings](../exit-rotation.md).

## If it did not work

- **“Proxies in pool” shows 0.** No proxy works at the moment. Search or check again.
- **The program cannot connect at all.** Compare the address and the port with those in the app. Try the other type, HTTP or SOCKS5.
- **Some sites open and others do not.** A proxy that opens one site may be blocked by another. Check the proxies against the site you need.
- **Your program is a script.** See ready examples for [several languages](../clients-other-languages.md) or [connect it to the API](api-mcp-n8n.md).
- **You want to go back.** Turn the proxy off in the settings of your program.
