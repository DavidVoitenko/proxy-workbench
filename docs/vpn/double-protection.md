# Double protection: two servers instead of one

[Русский](double-protection.ru.md) · [Privacy](../privacy.md#what-connects-and-how-to-opt-out)

With one server its owner knows two things at once: your address and the sites that you open. With two servers nobody on the way knows both.

| | Knows your address | Knows the sites |
| --- | --- | --- |
| First server | yes | no, only the address of the second server |
| Second server | no, only the address of the first server | yes |
| Your internet provider | yes | no, only the address of the first server |
| The site | no, it sees the second server | itself |

## Switch it on

1. On the computer open Proxy Workbench, choose **Internet** on the left, press **All ways and settings** and choose **Protection: usual, sealed, double or Tor**. On an Android phone open the app and tap **More**, then **Protection**.
2. Choose **Double**. The choice stays until you change it.
3. Press **Connect**. If you are connected already, the application finds the pair first and then changes over.

The main page then shows both countries, for example **Double protection: Poland → Japan**. Both countries are measured: they are the ones that sites see behind each server.

Servers of other people need your consent, as before. With two servers of your own in two countries no stranger takes part.

## The free server only as a road

A server of a stranger can do nothing but pass an encrypted stream on. It does not see the sites. There are two ways:

- **Without a server of your own** choose **Sealed**. The path is `you -> free server -> Cloudflare -> site`. Sites see Cloudflare.
- **With a server of your own** choose **Double**, and in **Choose the servers** put your server last. The path is `you -> free server -> your server -> site`. Sites see your server.

Either way the free server knows your address and sees how much data goes, but not where.

## The levels

- **Usual** (on the phone **Standard**). One server. Sites see the server and not you. Its owner sees the addresses of the sites.
- **Sealed** (on the computer and on the phone). A free server (or your own) and the network of Cloudflare behind it: `your device -> server -> Cloudflare WARP -> site`. The owner of the server sees only an encrypted stream to Cloudflare, no sites, no names, and cannot change a page. Cloudflare sees the sites and the address of the server, not your address. Sites see a Cloudflare address.
- **Double.** Two servers in two countries. Slower, because every page makes a detour.
- **Through Tor.** Three servers of volunteers. The slowest way. This choice is on the computer. If Tor is not installed yet, the option stays unavailable until you press **How to get Tor** next to it and let the app download Tor. [Tor and WARP](tor-and-warp.md)

## Sealed protection

| | Knows your address | Knows the sites |
| --- | --- | --- |
| First server | yes | no, only an encrypted stream to Cloudflare |
| Cloudflare WARP | no, only the address of the first server | yes |
| Your internet provider | yes | no, only the address of the first server |
| The site | no, it sees Cloudflare | itself |

### How to switch it on

1. On the computer open Proxy Workbench, choose **Internet** on the left, press **All ways and settings** and choose **Protection: usual, sealed, double or Tor**. On an Android phone open the app and tap **More**, then **Protection**.
2. Choose **Sealed**. The choices stand together, with a drawing of the route.
3. If you have not accepted the terms of Cloudflare WARP yet, choosing **Sealed** opens the page with them on both the phone and the computer. If you return to the Protection page on the computer without accepting, it also shows the button **Open Cloudflare terms**. Terms are never ticked automatically.
4. Press **Connect**. If you are connected already, choosing **Sealed** starts searching for a sealed route automatically, as with **Double**. The app verifies the route before saying that you are connected.

### How Sealed works

- **Consent and registration through a server.** When you hide your address or set up Sealed without a registration yet, device registration goes strictly through a server, so Cloudflare never sees your address. If a registration was created directly earlier, the app tells you honestly and offers to delete it and register again through a server.
- **First server and transport.** The first server must carry UDP and pass the usual checks. Inside the encrypted outer tunnel, WireGuard masking is not used. MTU is sized to fit inside the outer tunnel so large pages do not break.
- **DNS inside the inner tunnel.** Site names are resolved only inside Cloudflare WARP, never directly or by the first server.
- **Proof before connected.** Before claiming connected, the app opens a page through both hops and checks that the trace reports `warp=on` (or `plus`) and an exit address that is neither yours nor that of the first server. The country shown on the main page is the exit country that sites see.
- **No silent fallback.** If the sealed route breaks, traffic stops as with **Double**, another first server is searched beside it, and only you may choose one server for this time through the existing question.
- **What works with it on the phone.** Always hide address, pause, rotation, own server as the first server, country choice for the first server, TV sharing, reserve routes, address checks, and the self check work with Sealed. Forged-site checks do not run in Sealed mode because the first server does not see your sites, and **What is protected now** notes that. Games and **only blocked sites** explain why they are not available while Sealed is on. On the computer the address does not change by the clock with Sealed.
- **Limits.** Slower than one server because traffic goes through both. Cloudflare is one company that sees the sites you open. Some sites refuse WARP addresses or ask more questions. Your provider still sees that a VPN is used. If you sign in to an account, the site knows you.

## Server identity verification

On **What is protected now** (and in connection **Details** on the computer, or on the connection check page on the phone), the app shows one row describing the encryption up to the server: encrypted and its identity is checked (Reality, checked TLS, WireGuard, or Shadowsocks with a modern cipher: on the computer, only for your own Shadowsocks servers), encrypted but the identity of the server is not checked, or (on the computer) not encrypted at all, such as a plain HTTP or SOCKS5 proxy.

In automatic choice, checked servers are preferred even when an unchecked server answers up to 300 ms faster. When connected through an unchecked server and a checked one is found beside it, the app switches to the checked server.

There is a switch **Only with a checked identity** (off by default). On the phone its hint says fewer servers; on the computer it explains that servers whose identity cannot be checked are skipped and fewer servers may be available. On the computer it is on the same page as the levels, under **What else protects you**. On the phone it is under **More → For experienced people → What is protected now**. When turned on, the app refuses unchecked servers.

## How the pair is chosen

- The second server decides which country sites see. Choose it in **Choose the servers**, or leave **Any**.
- The first one is a quick server in another country. You can choose its country as well.
- The two never share an address, a network, a server name, an account or the channel that published them. Two big delivery companies, Cloudflare and Fastly, are recognised as well. Other hosting companies count only if the [provider database](../program/guide.md) is on this computer.
- The second server must prove itself with a key or a checked certificate, so that the first one cannot open what passes through it. The passwords of public servers are published, so a password alone is not enough.
- Your own server is always one of the two. On the computer, the default tries it first and falls back to placing it last if needed; in **Choose the servers** you can pin it first or last. On the phone it is last by default. A bought proxy without encryption can only be the first one, because otherwise the first server would see the sites. Two servers of your own in two countries are tried before all others. They are a pair only if nothing shows one owner: two servers of one provider or with one account do not count as two.
- A server that has carried your connection alone knows your address together with your sites. For 30 days neither it nor another server with the same signs becomes the second one. A server that was only asked in a test has seen your address, but no site. The application takes such a second server only when hardly any others are left, and then the page says so.
- If the core would have to ask a DNS server for the name of a public second server, that server is not taken.
- **Another pair** (or **Another first server** when **Sealed** is on) takes a pair that is ready, or looks for a new one.

## What is checked

Before the application says that you are connected, it opens the sites you need through both servers and asks which address and country sites see. It also reads the list of connections of the network component: a connection to the second server has to go through the first one. Until then the page claims nothing, and no program gets into the pair: those that follow the system proxy wait from the press on. With **Entire computer** it also asks without any proxy settings, and that question has to come out at the second server as well. While it looks for pairs, it asks possible second servers only through a first one, so none of them sees your address during a search. Everybody who was asked directly counts as a possible first server only, and nobody with the same signs becomes a second one, not even when he did not answer or did not fit. While a pair is in use, **Check** and the daily refresh of the reserve leave its second server out, and it is not handed to a phone either: at home the phone has the same address as the computer.

Up to four pairs are kept on the computer (one active and up to three in reserve), and up to three on the phone. When a server stops answering, the next pair takes over, and the application proves it in use in the same way. A pair that fails leaves at once and the next one is asked. When none works, the connection stays closed and the application looks for a new pair. With the system proxy it also stays closed when the very first search finds none, for example after a restart, and when you change from one server to two: the old server does not go on until a pair is found. It never goes over to one server by itself. **Connect through one server** appears as a question, and only if you have not chosen **Always hide my address**.

While the connection is closed, sites do not open at all. **Disconnect** ends that, and sites see your address again. With **Entire computer** the kill switch lets nothing but the running network component out, so the application cannot look for a new pair from inside the closed connection. It says so and does not try: disconnect and connect again. While a pair still works, it looks for spare ones there too.

The same holds for **Through Tor**: when Tor ends, the connection stays closed until Tor is back. If you give up a change of the level while it is being looked for, the connection you had goes on.

## What it does not do

- If you sign in to an account, the site knows you.
- If one person owns both servers, or somebody watches both, the detour does not help. The application compares everything that is visible from outside, but nobody can prove who owns a server.
- If your own first server is a proxy without encryption, your internet provider also sees the address of the second server, but not the sites.
- If the first server is protected only by a published password, as many free servers are, somebody on the way who knows it can also learn the address of the second server, but not the sites. The application takes first servers with a key or a certificate before those.
- If your own server is the first one, the second always sees its address. It does not learn your name, but it can tell that all visits come from one person.
- The second server can read pages without HTTPS. Such pages do not open through servers of other people.
- Sites that you have sent around the connection yourself still see your address.
- A chain that you have put together yourself in **Which sites go through the connection** is not a checked pair. The page calls it your own chain: the application has compared neither its owners nor its countries, nor the encryption.
- Without **Entire computer** only programs that follow the proxy settings of the system use the two servers, as with one server.
- A mistake in the browser, a fingerprint or cookies can still give you away. For serious risks use the Tor Browser.

## What to expect

Numbers of 22 and 23 December 2026, public lists, one computer:

- A first connection took 16 seconds, and 58 seconds while the computer was heavily overloaded. Each left three spare pairs.
- A 3 MB file came at 24–39 Mbit/s through two servers and at 39–40 Mbit/s through one. One of the four downloads through two servers got no answer.
- The system showed connections only to first servers. None of the 42 second servers that were tried was contacted directly.
- With the present rules about half of the servers in the lists can be a second one. Out of 40 such servers 21 had a first server of another owner, and 7 of these pairs opened every test site and showed another country. The application tries up to 48 at once.

The lists change every hour, so your numbers will differ.

## A bought proxy as the third step

This option is off by default and does not change the usual Double protection configuration. It runs a separate local TCP port on `127.0.0.1` that sends traffic through your active proved Double pair and then through one bought HTTP or SOCKS5 proxy with a login and password:

`first server → second server → HTTP/SOCKS5 → site`

1. Connect with **Double** protection and wait until the pair is proved.
2. Run `python -m proxy_workbench.unblock.ways.chain` and paste the `http://` or `socks5://` link with its login and password at the hidden prompt, or pass `--proxy-id ID` for a saved personal proxy from `proxy-workbench unblock list`.
3. Point the program you want to use at the printed `127.0.0.1:PORT` address. Stop with **Ctrl+C**.

The command prints the full order of hops without the login, password or label. The password is never placed in command arguments or logs. The system proxy and routes are not changed.

Only TCP traffic passes through this port. UDP, unencrypted HTTP ports and direct exceptions stay closed. The third hop is checked before the port opens. If the saved proxy, the pair or the level of protection changes, or the connection ends, the port closes. If the bought proxy stops answering, sites stop opening through this port until it answers again. Nothing falls back to one server or a direct connection.

This extra port does not run while **Entire computer** is turned on, and a plain HTTP or SOCKS5 proxy is refused while **Only with a checked identity** is on. Pairs that use WireGuard or public servers with a domain name are not supported on this extra port yet.

## From the command line

The commands of the terminal follow the saved level: `up` finds a pair when **Double** is chosen. If you have no saved servers yet, run `proxy-workbench unblock up --auto`. A command that would use one server is refused with an explanation.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
