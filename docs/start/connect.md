---
layout: guide
lang: en
title: "Open blocked sites with one button"
description: "Press Connect. The app looks for a way that works, for free and without an account."
entrance: open
order: 1
---

# Open blocked sites with one button

[Русский](connect.ru.md)

This is a free VPN for your computer. You press one button, and the app looks for a way that works. You need no account and no settings.

**The button you need: Connect**

## What to do

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **Connect**. The first time, the app asks about free servers. Strangers run them and see which sites you open: fine for sites and video, not for passwords and the bank. Press **Got it, connect**, or **Only without other people’s servers** to go without them.
3. Wait, usually less than a minute.
4. When you see **You are connected** or **On, without a server**, open the site that did not open before.
5. Look at the words under the speed. “The browser and most programs go through the VPN” means that games and calls may go past it. Do you need every program? Press **Turn on “Entire computer”**. You can also do it beforehand: the switch **Entire computer** is in **All ways and settings** before you connect.
6. Finished? Press **Disconnect**.

![The app is connected: the large round button, the country and the speed](../assets/screenshots/open/connected.webp)

> **One thing to know.** When the app connects through a free proxy or in a way without a server, your internet provider still sees which sites you open.

## If it did not work

[Three questions, one step](it-does-not-work.md#tree)

- **“Not yet”.** The internet works, but this network has closed everything the app found. Press **Try again**.
- **It did not help.** Leave the app open and connect to another Wi-Fi or to the hotspot of a phone. For an hour and a half the app notices a new network and searches again by itself. Nothing happens? Press **Try again**.
- **“Your browser goes past the VPN.”** The server works, and the settings of the computer lead past it: the system refused, or another program changed them. Press **Use for the browser and most programs** and answer the system.
- **“Sign in to the Wi-Fi first.”** Open any site in the browser and do that. The search goes on by itself.
- **Nothing helps.** Try again later or in another network: free servers come and go. If you have bought a proxy, [connect through it](own-proxy.md).
- **One site still does not open.** Press **All ways and settings**, then **Find out why a site does not open**, and [type its address](site-does-not-open.md).
- **One program does not go through the VPN.** Turn on [**Entire computer**](whole-computer.md).
- **The bank refuses to work.** Press [**Pause**](#pause): the VPN comes back by itself after some minutes. Or [let the bank go past the VPN](whole-computer.md#only-some-sites).
- **The internet is gone after a crash.** Start the app again. [More about this](it-does-not-work.md#the-internet-is-gone-completely)

## What else you can do here

- **Choose a country.** Press **Country**. At the start it is **The fastest one**. While you are connected, press the card with the name of the country.
- **Simple view and next steps.** The first screen notes that both parts stay in the menu and that the start page can be changed at the bottom of the window. **Simple view** leaves one large connection button, safety messages and the link **All ways and settings**. Empty states and error messages show one clear button for what to do next.
- **Do nothing when a server dies.** The app moves to the next one by itself. If none of your own servers or proxies answers, it asks you before a server of a stranger takes over. Until you answer, no site opens.
- **Close the page.** The connection stays. To disconnect, open Proxy Workbench again or press the [icon next to the clock](#clock-icon).
- **Restart the computer.** Tick **Connect when the computer starts** in **All ways and settings → Choose which sites go through the connection**, and the app starts and connects again. With **Entire computer** on, press **Connect** yourself: the system asks for permission each time.
- **Name the sites that must open.** Press **All ways and settings**, then **Set which sites must open**. Type up to eight and press **Save**. The app connects only through a way that opens all of them.
- **Hide your address every time.** <a id="always-hide"></a>Some ways open a site without a server, and then the site sees your own address. Press **All ways and settings**, then **Choose which sites go through the connection**, tick **Always hide my address** and press **Save**. The app then skips these ways. Calls in the browser and some programs can still go past the VPN: turn on [**Entire computer**](whole-computer.md) too.

<a id="pause"></a>

## Pause for 5, 15 or 60 minutes

Does a bank or a shop refuse VPN? You do not have to disconnect.

1. While you are connected, press **Pause** and choose how long.
2. Sites open directly and see your real address. The screen says until what time.
3. Then the VPN comes back by itself, through the same server. Sooner? Press **Turn on now**.

- **If you hide your address.** With “Always hide my address”, “Stay offline if the connection drops” or a stronger level of protection the app asks first, because sites see your address during the pause.
- **Entire computer.** The pause stays inside the same connection, so no second password is needed.
- **Sleep and restart.** The clock of the computer counts. An app that is opened again during the pause waits for its end and connects, perhaps through another server. Then turn on **Entire computer** yourself: the system asks for a password. Until then the VPN serves the browser only.
- **If the server stops answering meanwhile.** The app looks for another one by your usual rules. Is the page closed? A notice tells whether the VPN is back.
- **Other devices.** Phones and TVs that get the VPN from this computer do without it during the pause. While a console is online through the hotspot of this computer, there is no pause.
- **If pages are open already.** They connect anew at the start and at the end of a pause. A download can break off.

**Turn off completely in an hour** is in the same place: the VPN works as usual and ends by itself. A shorter pause meanwhile changes nothing about that. Changed your mind? Press **Cancel auto turn off**.

<a id="previous-server"></a>

## Return to the previous server

Did you change the server or the country, and the new one is slower? For two minutes the first page and the menu next to the clock have **Return to the previous server**. The app first asks that server whether it answers and whether it fits your protection. If not, you stay on the new one. When the app itself has changed the server there is no such button: the one before did not work.

<a id="clock-icon"></a>

## The icon next to the clock

It shows whether the VPN is on, also when the page is closed. On a Mac it is there from the start. On Windows and Linux the app offers it once after you connect: press **Show the icon**. It never appears without you. If a Linux panel accepts no icons, the page says so. Later you can turn it on or off in **How it works → The background layer**.

In its menu you can:

- connect and disconnect;
- pause the VPN, or turn it off in an hour;
- choose a country: the fastest one, one of the last three, or one with a working server;
- take another server and return to the previous one.

The last countries are kept on this computer only. **Clear the last countries** in this menu and in the list of countries erases them.

<a id="one-command"></a>

## Install with one command

Quit Proxy Workbench first. To read the script before running it, run only the part before `|`.

**macOS and Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 or later**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

The script picks the latest release for your computer and checks its SHA-256 against GitHub. This does not verify the publisher. On a Mac, look in `~/Applications` and [read the first launch warning](../program/download-warnings.md). Linux gets a menu entry and `~/.local/bin/proxy-workbench`. Windows runs the installer for your account.

- **Preview** by replacing `| sh` with `| PW_DRY_RUN=1 sh`. In PowerShell, run `$env:PW_DRY_RUN='1'` first.
- **Choose a version** the same way with `PW_VERSION` instead of `PW_DRY_RUN` and a number like `4.2.0` instead of `1`.
- **Remove the app and keep your data** by replacing `| sh` with `| sh -s -- --uninstall`. In a new PowerShell window, run `$env:PW_UNINSTALL='1'` and then the Windows command above. Close that window to clear the setting. The app first gives the settings of the system back. If that does not work, it stays, and the script says [what to do](remove-the-app.md).

On Linux and macOS the script starts the new app once before it reports success. If your system cannot run it, the script names the reason and what helps. The command still works after the app has [updated itself](../program/auto-update.md). A file that is neither from this script nor from one of our releases stays in place.

## For experienced people

- **Tor.** Press **All ways and settings**, then **For experienced people** and **Tor**. Press **Download Tor** if the app offers it, then **Turn on**, go back to the first page and press **Connect**. Tor is slow, and your provider may see that you use it, but not which sites you open.
- **Cloudflare WARP.** One more free way, through the company Cloudflare. Press **All ways and settings**, then **For experienced people** and **Cloudflare WARP**. Tick **I accept the Cloudflare terms** and press **Get a key**. Then press **Connect** again.
- **More.** [Connect your own server](i-have-a-key.md) or [share your internet](help-relatives.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
