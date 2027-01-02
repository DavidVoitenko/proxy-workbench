---
layout: guide
lang: en
title: "Open a site from a chosen country"
description: "Set a separate country for one site while other sites keep using your main connection."
entrance: open
order: 13.3
---

# Open a site from a chosen country

[Русский](site-country.ru.md)

You can pick a separate country for a site, for example `example.org`, while the rest of your traffic stays on the main connection. If the list is empty, everything works as before.

If you also pin an exit for the same site, the country rule and the pin have to select the **same server**. Otherwise the site stays closed. Remove the pin or the country rule and retry.

## How to set a country for a site

1. Open **Internet → All ways and settings → Choose which sites go through the connection** (or expand **Servers and settings → Which sites go through the connection**).
2. Find **Open a site from a country**.
3. Enter the site name (for example `example.org`), choose a country from the list, and press **Add**.
4. While disconnected, the rule shows **Selected country:** and the country name. While connected through a working server of that country, it shows **Opens from** and the country name.
5. To clear the rule, press **Remove** beside the site. It returns to the usual connection immediately.

## Limits and checks

- You can add up to **20 sites** and choose up to **4 countries** at once.
- Subdomains follow the same rule as their parent site.
- A server for the chosen country passes the same checks as the main server. Public servers are used only if you allowed them, and only after the app confirms the real exit country.

## If no working server is found

The site never opens directly and never switches silently to another country. Instead, the app blocks that site and shows a message: **No working server (country). The site is closed.** You can press **Find server**, add a key in that country, or press **Remove** to clear the rule. **Find server** cannot search if that country is listed under **Don’t connect through…** or if **Entire computer** or **Stay offline if the connection drops** is on. Turn that off, find the server and turn it on again.

## What takes priority

These settings win over per-site country rules. While any of them is active, the rules wait and do not weaken protection:

- **Always hide my address**
- **Double protection** or **Sealed protection**
- **Tor**
- A server fixed or chosen manually for the entire connection
- Connection without a server
- **Only these programs through the VPN**
- Site mode rules: in **Only sites from my list**, an unlisted site is not sent through the VPN; in **Everything except**, a direct exception stays direct.
- Gateway mode.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
