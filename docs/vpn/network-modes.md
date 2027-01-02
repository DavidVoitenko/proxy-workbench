---
layout: guide
lang: en
title: "When the connection is slow or servers do not respond"
description: "Check a stream through your server, reduce background traffic and spot another VPN."
entrance: open
order: 13.1
---

# When the connection is slow or servers do not respond

[Русский](network-modes.ru.md)

The connection service supports three extra modes. All three start off. To turn one on, open Proxy Workbench, choose
**Internet** on the left, then **All ways and settings → Choose which sites go through the connection → More settings →
Network modes**, tick the mode, press **Save**, and connect. To return to the usual settings, turn it off, save, and
reconnect. A suggestion on its own changes nothing.

## Find a way through this network

Disconnect the VPN and open **Internet → All ways and settings → Choose which sites go through the connection → More settings**. Save any changes to network modes before testing.

Select **Find a way through this network**. The app contacts allowed servers and encrypted DNS directly. It opens the site through the server under test. Up to five attempts share a 12-second budget. Starting and stopping may take a little longer. The app skips direct tests when the kill switch, address hiding, a chain, double protection, Tor or an active game session is selected.

If the site opens, the app shows what helped. **Use** starts one connection and keeps your saved keys intact; it does not apply packet splitting in **Only blocked sites** mode or when a different server is pinned. Disconnect the VPN to stop. A suggestion for a known network lasts up to six hours. **Forget** clears the suggestion and cancels any unused result.

## Before you connect

While the VPN is disconnected on the **Internet** screen, the app checks automatically for another VPN or proxy and shows a notice below the country card if it finds one or cannot read settings. The notice includes **Check again** (and **Fix internet** for another VPN or proxy). The check reads settings on this computer and leaves them in place.

- **Another VPN** (`other_vpn`). Open VPN settings. If the connection is yours and you want to replace it, press **Disconnect** in that app. Check again. The network adapter can sometimes tell you the type of VPN.
- **Another proxy** (`other_proxy`). Open the system proxy settings and find out which app set them. A proxy alone does not establish that a VPN is active.
- **No data** (`unknown`). Wait until the network is ready and try again. Some settings may be unavailable.

On a work computer, ask the administrator first. A check with no warning can still miss a VPN. See the [route report](vpn-conflicts.md) for a separate check.

## The page opens but the video freezes

While connected through a server for **Everything** with no app exceptions (and without routing both test hosts away via per-site rules), open **Internet → Speed and cleanliness → Check video**. The service downloads up to 8 MB of test data from Cloudflare within 15 seconds. If the first source sends no usable data, it tries CacheFly within the same limits. The source sees the exit address. You can stop it with **Cancel**.

| Result | What it means |
| --- | --- |
| `ok` | At least 5 Mbit/s with no pause of two seconds or more. |
| `slow` | Steady transfer below 5 Mbit/s. Try a lower video quality. |
| `stalls` | No usable sample arrived, the transfer broke off or a pause lasted at least two seconds. Try another server. |

Under **Details**, the screen shows the speed, the longest pause in milliseconds and the downloaded size. The first pause includes the wait for a reply. A particular video service can have its own limits. Repeat the check if the network or server changes.

## Which mode to choose

**Weak connection** (`weak_link`) helps on slow networks and when roaming. The service allows 12 seconds for a server to respond instead of 5. It checks less often, postpones background updates of the reserve list and pauses **The better way for each new site**. If replies keep taking at least a second for two minutes, the app may offer this mode once. Any protection you chose for a lost connection stays on.

These estimates cover one stable hour with the usual settings.

| What is counted | Normal | Weak connection |
| --- | ---: | ---: |
| Scheduled checks of the current server | 180 | 40 |
| Scheduled checks of a spare server during active use | 60 | 12 |
| Core checks per server during automatic selection | 12 | 3 |
| Checks of one required site | 12 | 3 |
| Sample bytes for that site | 491,520 | 122,880 |

This calculation uses a 40,960-byte sample for each check of an ordinary page. Total traffic depends on site responses, retries, protocol overhead and the number of servers.

**Strict network** (`strict_network`) can help in a hotel, office or plane. Sign in to the network first if needed. The app can suggest this mode when ordinary servers do not respond. With ordinary protection, the search uses only connections that look like web traffic on ports 443 and 80. Free servers still require your consent. If there are no suitable servers, the search does not switch to a direct connection. Chains, double protection and Tor keep their own rules.

**Two paths** (`two_paths`) checks two servers in parallel during automatic selection. If you use the VPN for all sites, the service can compare the two paths separately for up to eight required sites. Both servers must pass the checks. For each site, the service remembers which server returned the first successful reply. Updating the list keeps that choice while the server is available and allowed.

Other sites share the first server to answer the control request. The service does not duplicate browser requests. Each site keeps its exit address while its server responds. The address can change on failure. If only one server works, it handles all sites. Country selection, excluded countries (**Don’t connect through…**), a pinned server, per-site country or server rules, **Games** mode, Always hide my address, a chain, double protection, WARP and Tor take priority.

## The better way for each new site

Some sites open better past the VPN: they are near you, or they refuse the address of a server. Others open only through it. From version 4.7.0 the app can find this out by itself. The setting starts off.

1. Open **Internet → All ways and settings → Choose which sites go through the connection**.
2. Under **The better way for each new site**, tick **Compare the direct way and the VPN**. It is saved at once, and you do not have to reconnect.
3. Open sites as usual.

The first opening takes the usual way and does not wait. Beside it the app asks for the front page of that site both ways. The better way counts from the next connection on, for 6 hours. A page that is already open stays where it is. Another way is chosen only when the site does not open the usual way, or when the other one takes at least 30 percent and 150 milliseconds less.

**One site goes one way.** A page often has several names, for example `shop.example`, `www.shop.example` and `cdn.shop.example`. The app asks each name by itself and decides for all of them. Names that are open at the same time change their way together. When the new way does not suit one of them, the whole site stays on the usual one. Names of different owners at one host, for example `a.github.io` and `b.github.io`, count as different sites. A name that is opened for the first time takes the usual way until it has been checked.

**What you send goes out once.** Forms, files, logins and payments are never repeated. The questions of the app carry no cookies, no password and nothing from your page. It does not follow a redirect to another site.

### What stays in the VPN

These sites are never compared:

- sites from your own lists, sites that must open, and sites with a country or a server of their own
- AI services, because they look at the country and not only at the speed
- sites that show your address, and those with which the app checks the connection
- everything, while you hide your address, stay offline without the connection, have chosen a country, or use a chain, double protection or Tor
- everything, while **Weak connection** is on, when **Only these programs through the VPN** is chosen, while the connection is shared with other devices (LAN or home gateway), or while connecting without a server

Sites that are often blocked are not asked directly either. If you agree that your provider sees their names, tick **Also compare sites that are often blocked** (this option is hidden in **Only blocked sites** mode, where sites open directly by default). The app cannot know every blocked site in advance. When a direct question meets a block, it asks no other name of that site directly for 6 hours.

A site that opens directly sees your usual address, and your provider sees its name. That is why nothing is compared until you switch it on.

If only sites from your list go through the server, it works the other way round: a site that does not open directly moves into the VPN for 6 hours. When a stranger’s server is in use, speed alone does not move a site there.

### The list of ways

Under the setting you see each compared site, the way it takes and the time of both answers.

- **Do not compare**. The site follows your usual rules again, together with the names below it. **Compare again** takes this back.
- **Forget what was found**. The list is emptied, and sites are compared at their next opening.

The results are kept in memory only. They are gone when you join another network, disconnect, change the routing mode, switch the setting off or close the app. Sites where you pressed **Do not compare** (up to 100) are kept until you press **Compare again**. Many pages take pictures and the login from other sites, and each of those goes its own way. If a site asks you to sign in again after a change, press **Do not compare**.

Something does not work? Ask an AI or write to the project.
