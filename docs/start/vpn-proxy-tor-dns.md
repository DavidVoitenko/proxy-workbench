---
layout: guide
lang: en
title: "What to choose: proxy, VPN, Tor or DNS"
description: "What a VPN is, what your provider sees, and what each way hides from the provider, the site and the server owner."
entrance: open
order: 4.5
---

# What to choose: proxy, VPN, Tor or DNS

[Русский](vpn-proxy-tor-dns.ru.md)

## What is a VPN and what does the provider see

A VPN is an encrypted path from your device to another computer, the server. Sites are opened from there. Your internet provider sees that you connect to the server, when and how much data goes, but not which sites you open. The owner of the server sees that instead. So a VPN does not make you invisible: it moves your trust from the provider to the owner of the server.

<!-- who-sees -->

## What is hidden from whom

| Way | From the provider: which sites you open | From the site: your address | From the owner of the server |
| --- | --- | --- | --- |
| Proxy | Usually not hidden | Hidden, in the program that uses it | Sees your address and the sites |
| VPN | Hidden | Hidden | Sees your address and the sites (with one server; with double protection no single server sees both) |
| Tor | Hidden | Hidden | No single owner sees both |
| Encrypted DNS | Only the lookups: the provider can often still tell the site | Not hidden | The DNS service sees your address and the names you ask for |

**Proxy.** It is a go-between for one program, for example a browser. Most free proxies use no encryption, so your provider sees the sites too.

**VPN.** It takes the browser, or the whole computer, through a server. Calls in the browser and some programs can go past it unless [the whole computer](whole-computer.md) is covered.

**Tor.** It passes the connection through several servers of different people. It is slow. Your provider may see that you use Tor, and many sites treat its addresses with suspicion. The last server sees the site, but not your address. [Tor in the app](../vpn/tor-and-warp.md).

**Encrypted DNS.** It hides only the question “what is the address of this site” and stops it from being replaced. It helps against simple blocks, and it is not a VPN.

With every way, the site knows you once you sign in. With `https://` the owner of a server sees the name of the site, not what you read and type. Free servers belong to strangers: no bank and no passwords through them. More: [How safe is it?](is-it-safe.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
