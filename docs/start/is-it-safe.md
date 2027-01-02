---
layout: guide
lang: en
title: "How safe is it?"
description: "Who sees which sites you open, what is fine through a stranger’s server and what is not, and what to do if you have already typed a password."
entrance: open
order: 4
---

# How safe is it?

[Русский](is-it-safe.ru.md)

A stranger's server is fine for sites and videos. Do not use it for passwords, your bank, work or documents.

Strangers run the free servers and proxies. We do not know them and cannot vouch for them. The app takes their addresses from open lists on the internet. Nobody knows why a person has opened a server to everyone: a proxy may even be open by mistake.

## Who sees what

<!-- who-sees -->

| Way | Who sees which sites you open | Good for | Not for |
| --- | --- | --- | --- |
| **Free server** | Its owner, a stranger. The owner also sees your address. | Sites and videos without signing in | Passwords, your bank, work, documents, torrents |
| **Free proxy** | Its owner, a stranger, who also sees your address. Your provider too: the connection to a proxy is usually not encrypted. | Public pages, and seeing how a site looks from another country | Passwords, your bank, work, documents, torrents |
| **Paid proxy or VPN** | The seller, who also sees your address and usually knows who paid. With a proxy without encryption, your provider too. | Whatever you would trust the seller with | Your bank and documents, unless you are sure of the seller |
| [**Your own server**](own-server.md) | The hosting company sees where the traffic of the server goes and usually knows who pays. No strangers. | Accounts, mail and everyday things. A bank may refuse the address of a server. | Sharing it with strangers: whatever they do will look as if you did it |
| **Without a server** | Your provider, as usual. | Everything you do on the ordinary internet, your bank included | Hiding your address: sites see it |

A key that somebody posts for everyone in a chat or a channel is a free server too: a stranger runs it. The app cannot tell such a key from your own and treats it as yours.

A free WARP key is different: there Cloudflare, a company, is in the place of the owner and also sees your address.

Why not torrents: everybody who shares the same file sees the address of the server, and its owner gets the complaints. A torrent program may also go past the connection and show your own address.

## What protects you

- **Encryption of sites: `https://`.** With it the owner of the server sees the name of the site, but not what you read and type. A page that the browser marks “Not secure” can be read and changed. If the browser warns about the certificate, close the page.
- **Certificate checks.** Before connecting, the app opens a real site through the server and checks its certificate. A server that swaps it is not used. While connected through a stranger's server, the app checks well-known sites again every few minutes (every 5 to 10 minutes on Android) and leaves a server that forges them.
- **Pages without encryption.** In the **Internet** connection, the app does not let ordinary `http://` pages through the free servers and proxies that it finds (on Android it first opens the `https://` copy if the site has one, otherwise stops it): the owner could read and change them. On the computer you can allow a stopped site until you disconnect with **Open until I disconnect** (in the notice on the **Internet** page or under **All ways and settings → Protection: usual, sealed, double or Tor → What else protects you**). On the phone, while connected through a stranger's server, you can turn off **Stop pages without encryption** until you disconnect under **More → For experienced people → What is protected now**. Through a key that you add yourself they do open.
- **Two servers.** The connection can go through two servers in a row. The first sees your address but not the sites, the second sees the sites but not your address. It is slower. It does not help if both belong to one person or if the second is a proxy without encryption. There is also **Sealed**, on a computer under **Internet → All ways and settings → Protection: usual, sealed, double or Tor**, on Android under **More → Protection**: a server with Cloudflare WARP behind it, so the server owner does not see your sites and Cloudflare does not see your address. [More about it](../vpn/double-protection.md)

## What the app cannot do

- Tell who runs a free server and what they record. A check shows that the server works, not that you can trust it.
- Check every site. A server may forge one that was not checked, and then only the browser warns you.
- Look after a proxy that you have copied into another program. These checks do not work there.
- Hide you from a site you have signed in to.
- Protect you from a virus in a file or from a fake site.
- Hide from your provider that you use a VPN.

## If you have already entered something through a stranger's server

1. Disconnect. Do the rest over your ordinary internet. If the site does not open there, use your own server or a VPN that you trust.
2. Change the password on that site, and everywhere else you use the same one.
3. Turn on two-step sign-in: a password and a code.
4. In the settings of the account, sign out all other devices.
5. Was it a card? Call the bank on the number printed on the card.

If the address of the site was right, and the browser neither marked it “Not secure” nor warned you, most likely nobody saw the password. It is still worth changing.

## What is up to you

- **The law.** Laws on VPNs and proxies differ between countries. Find out yours: you are responsible for how you use the app ([Is a VPN legal where you live?](is-vpn-legal.md)).
- **At work.** Commercial and internal use is allowed under our licenses; ask your IT administrator first ([Can I use it at work?](use-at-work.md)).
- **No account or ads.** The app needs no registration, ads or documents ([VPN without registration, ads or ID](no-account-no-ads.md)).
- **Other people's servers.** No attacks, no spam, no breaking in and no huge downloads through them. Others use them too.
- **No warranty.** The app is free and comes without a warranty, as its licences say: [for the computer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) and [for Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). This page is not legal advice. [Terms of use](../terms.md)

## Where to find this in the app

- **On the computer:** **Internet → All ways and settings → How safe is it?** The same link is in the question before free servers, in **How it works** (FAQ), and below the list of proxies in **Simple** mode.
- **On an Android phone:** **More → Help → How safe is it?**

## If having a VPN on your phone puts you at risk

On Android, open **More → An app that does not stand out**:

- **Another sign and name.** Pick Calculator, Notes, Weather or Clock for the home screen and Android TV. Notices become neutral and stay hidden on the lock screen. The quick settings button and the home screen widget also stay neutral, or you can remove them. Android still shows the real name in Android settings, the VPN sign in the status bar while connected, and the system notice Android requires.
- **App lock.** Require your phone fingerprint, face, PIN or pattern when opening the app (needs a PIN, pattern or password set in Android settings first), at once or after 1 or 5 minutes in the background. Pages never appear in the list of recent apps. The connection, quick settings button and notice buttons keep working so you are never locked out of turning the connection off.
- **Erase everything.** After one confirmation, deletes all saved connections, settings, lists and reports from the phone and closes the app as after installation.

Not sure what you need? [Proxy, VPN, Tor or DNS](vpn-proxy-tor-dns.md). Want to get rid of a VPN? [Turn it off or remove it](turn-off-vpn.md), and [cancel the payment](cancel-vpn-subscription.md).

Would you rather have no strangers at all? Take [a proxy or a VPN from somebody you trust](i-have-a-key.md), or set up [your own server](own-server.md). Which addresses the app itself asks is written in [Privacy](../privacy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
