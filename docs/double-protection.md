# Double protection: two servers instead of one

[Русский](double-protection.ru.md) · [Privacy](privacy.md#what-connects-and-how-to-opt-out)

With one server its owner knows two things at once: your address and the sites that you open. With two servers nobody on the way knows both.

| | Knows your address | Knows the sites |
| --- | --- | --- |
| First server | yes | no, only the address of the second server |
| Second server | no, only the address of the first server | yes |
| Your internet provider | yes | no, only the address of the first server |
| The site | no, it sees the second server | itself |

## Switch it on

1. Open **Internet** and press the line with the shield beside the round button.
2. Choose **Double**. The choice stays until you change it.
3. Press **Connect**. If you are connected already, the application finds the pair first and then changes over.

The main page then shows both countries, for example **Double protection: Poland → Japan**. Both countries are measured: they are the ones that sites see behind each server.

Servers of other people need your consent, as before. With two servers of your own in two countries no stranger takes part.

## Three levels

- **Usual.** One server. Sites see the server and not you. Its owner sees the addresses of the sites.
- **Double.** Two servers in two countries. Slower, because every page makes a detour.
- **Through Tor.** Three servers of volunteers. The slowest way. Tor has to be installed on the computer.

## How the pair is chosen

- The second server decides which country sites see. Choose it in **Choose the servers**, or leave **Any**.
- The first one is a quick server in another country. You can choose its country as well.
- The two never share an address, a network, a hosting company, a server name, an account or the channel that published them. The provider number counts too if the [provider database](guide.md) is on this computer.
- The second server must prove itself with a key or a checked certificate, so that the first one cannot open what passes through it. The passwords of public servers are published, so a password alone is not enough.
- Your own server is always one of the two. By default it is the first one: it knows your address, and a stranger sees the sites. In **Choose the servers** you can make it the last one, so that sites see your server. A bought proxy without encryption can only be the first one, because otherwise the first server would see the sites. Two servers of your own in two countries are tried before all others. They are a pair only if nothing shows one owner: two servers of one provider or with one account do not count as two.
- **Another pair** takes a pair that is ready, or looks for a new one.

## What is checked

Before the application says that you are connected, it opens the sites you need through both servers and asks which address and country sites see. It also reads the list of connections of the network component: a connection to the second server has to go through the first one. While it looks for pairs, it asks possible second servers only through a first one, so none of them sees your address during a search. While a pair is in use, **Check** and the daily refresh of the reserve leave its second server out, and it is not handed to a phone either: at home the phone has the same address as the computer.

Up to four pairs are kept. When a server stops answering, the next pair takes over. When none works, the connection stays closed and the application looks for a new pair. It never goes over to one server by itself. **Connect through one server** appears as a question, and only if you have not chosen to always hide your address.

While the connection is closed, sites do not open at all. **Disconnect** ends that, and sites see your address again. With **Entire computer** the application cannot look for a new pair from inside the closed connection: disconnect and connect again.

The same holds for **Through Tor**: when Tor ends, the connection stays closed until Tor is back. If you give up a change of the level while it is being looked for, the connection you had goes on.

## What it does not do

- If you sign in to an account, the site knows you.
- If one person owns both servers, or somebody watches both, the detour does not help. The application compares everything that is visible from outside, but nobody can prove who owns a server.
- If your own first server is a proxy without encryption, your internet provider also sees the address of the second server, but not the sites.
- The second server can read pages without HTTPS. Such pages do not open through servers of other people.
- Sites that you have sent around the connection yourself still see your address.
- Without **Entire computer** only programs that follow the proxy settings of the system use the two servers, as with one server.
- A mistake in the browser, a fingerprint or cookies can still give you away. For serious risks use the Tor Browser.

## Numbers from one check

On 22 and 23 December 2026 we tried the public lists on one busy computer.

- A first connection took 16 seconds, and 58 seconds while the computer was heavily overloaded. Each left three spare pairs.
- A 3 MB file came at 24–39 Mbit/s through two servers and at 39–40 Mbit/s through one. One of the four downloads through two servers got no answer.
- The system showed connections only to first servers. None of the 42 second servers that were tried was contacted directly.
- With the present rules about half of the servers in the lists can be a second one. Out of 40 such servers 21 had a first server of another owner, and 7 of these pairs opened every test site and showed another country. The application tries up to 48 at once.

The lists change every hour, so your numbers will differ.

## From the command line

The commands of the terminal follow the saved level: `up` finds a pair when **Double** is chosen. A command that would use one server is refused with an explanation.
