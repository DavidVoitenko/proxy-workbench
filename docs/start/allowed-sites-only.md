---
layout: guide
lang: en
title: "Only a few allowed sites open"
description: "Find out whether your network has a list of allowed sites and what you can do about it."
entrance: open
order: 9
---

# Only a few allowed sites open

[Русский](allowed-sites-only.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

Some mobile networks open only sites from an approved list: state services, banks, a few large companies. Everything else stays silent, and so do ordinary keys.

**Nobody can guarantee a way out of such a network, and neither can this app.** One thing decides: whether the network lets through the address of the **entry server**, the first server your connection goes to. The answer depends on the operator and the region and can change within a day.

**The button you need: Check whether only allowed sites open here**

## What to check first

1. On the phone, turn off Wi-Fi and any VPN, then turn on the hotspot in the settings (on an iPhone, **Personal Hotspot**). On the computer, choose the phone in the list of Wi-Fi networks. The computer now uses the mobile internet.
2. In Proxy Workbench, choose **Open internet** and click **Why does this site not open?**
3. Click **Check whether only allowed sites open here** and read the answer.

<!-- screenshot: ../assets/screenshots/open/allowed-check.png | alt: The answer to the check for a list of allowed sites -->

- **“This network has no allowed list.”** An [ordinary key](i-have-a-key.md) is enough.
- **“Only sites from an allowed list open.”** Try another network first. Home internet often has no such list. No other network? Ask the person who gave you the key for one made for allowed lists.

No computer? If your bank opens on the phone, but `wikipedia.org` and `github.com` do not, it looks like an allowed list.

## Before you pay for your own entry server

- **What it costs.** You pay for two servers, one abroad and one inside the country. Each address that does not pass costs money too. Rent by the hour and set a limit for yourself.
- **Who will know you.** The hosting company inside the country knows who rents the server and can tell the authorities. The app cannot hide it. In Russia these companies [must identify customers](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/) since December 2023.
- **The chances may be smaller than before.** In January 2026 [the press reported](https://kod.ru/vpn-fail-bely-spisok) that many such servers had stopped working. The reason was not confirmed officially.

Still want to try? Go to [Your own entry server](own-entry-server.md).

## If it did not work

- **The check gives no clear answer.** Wait a few minutes and try again. The limits come and go.
- **It worked yesterday.** The list changes. Run the check again and try the other network once more.
- **You only need to call or write.** Ordinary phone calls and SMS do not need the internet.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
