# Protection from strangers’ servers

[На русском](strangers-servers.ru.md)

Free servers belong to people you do not know. The app does not take their word: it checks them while you are connected.

Open **Internet → All ways and settings → Protection: usual, sealed, double or Tor**. The block **What is protected now** shows what was checked in this connection and when. If a check has not finished, the page says so. Detailed controls (such as opening a blocked page without encryption or switching automatic replacement off) are under **What else protects you** on the same page.

## Pages without encryption

The owner of a stranger’s server could read and change everything that is not encrypted. So ordinary `http://` pages, mail and files without encryption do not pass through it. The app stops them by their port: 21, 23, 25, 80, 81, 110, 119, 143, 389, 587, 591, 1883, 2323, 5900, 8000, 8008, 8080 and 8081.

A page on any other port still passes, because encrypted traffic uses those ports too. You recognize it by the number in the address, such as `http://site:8888`. Enter nothing personal there.

Your browser shows an explanation instead of the page, with the button **Open with encryption**. If the site has no secure version, press **Open until I disconnect** in the app (on the notice or under **Protection → What else protects you → Pages without encryption**). That opens only this site with its subdomains, and only until the connection ends. The owner of the server can then read and change it.

If mail stops working, choose port 465 for sending and 993 for receiving in your mail program: encryption is on there from the start. Everything passes through your own server as before.

Tor and Psiphon run on your computer, but your traffic leaves them through the computer of somebody you do not know. So the app treats both like strangers’ servers: the same pages are stopped and the same checks run.

## Forged sites

Every seven minutes the app opens two sites through the server and checks their certificates: well-known ones, and one that you need if you have chosen any. The page names the sites that arrived unforged. A site that arrived forged once is asked first from then on, and there is no tick until it arrives unforged. If two sites are forged, the app:

- closes every connection of that server and moves to another one;
- removes it from the list and never takes it again, even if a list brings it back;
- advises you to change a password that you entered in the last few minutes.

First it makes sure that your computer or network is not the cause. An expired certificate does not count as forged: a wrong clock on your computer looks the same. If there is nothing to compare with, the app leaves the server but does not remember it.

If no other server is left, the connection stays closed until you choose one or press **Disconnect**. Two servers in a row are closed as a pair: neither of them carries your traffic alone. With Tor the app asks for another last computer and checks that one too.

If only listed sites go through the connection, the app checks sites from your list. Other sites go past the server and say nothing about it.

If your own server forges sites, the app warns you and stays on it. You decide.

## Your own server stops answering

A stranger’s server does not replace yours without asking, even if you allowed strangers’ servers before. Sites do not open, and the app asks: **Connect a free one** or **Wait for mine**. When yours answers again, the connection returns by itself. The tick **Next time connect a free one without asking** always allows the replacement. To turn that off later, open **Protection → What else protects you** and turn on **Ask before a stranger’s server**.

The app also asks when your server works but a site you need no longer opens through it (**Stay on mine** or **Connect a free one**), or when your server was left because sites could see your address through it. While a needed site is the reason, you stay on your server until you answer; when your server does not answer or exposed your address, no site opens until you answer.

The question appears when your server disappears during a connection. It also appears after a restart of the app or the computer, if your server carried the connection before and does not answer now. Until you answer, no site opens. When you press **Connect** yourself, the app tries your servers first and strangers’ servers after them, and shows each step.

## Address

“Your address is hidden” appears only after a check. If **Always hide my address** is on and the address cannot be found out, the app takes another server or does not connect. If the server dies, no site opens in the browser until another one works or you press **Disconnect**. Every site goes through the server then, even if you had chosen only some sites.

Lists of servers and subscriptions are downloaded through the connection. If the server refuses a download, the app normally tries without it. With **Always hide my address**, **Stay offline if the connection drops**, or a protection level above **Usual** (**Sealed**, **Double** or **Through Tor**), it does not, and tries again later. While you are not connected, the lists come directly, because there is no other way to find a server.

Plain Cloudflare WARP cannot be used with **Always hide my address**: the check asks Cloudflare which address it sees, and behind WARP it knows your real one. (**Sealed** protection puts another server in front of Cloudflare, so Cloudflare does not see your address.)

If another program takes the browser off the connection, the page says so and shows no ticks.

Without **Entire computer**, the connection carries the browser and the programs that follow the system settings. Calls in the browser and some programs go past it and can show your address. **Entire computer** also turns on **Stay offline if the connection drops**, unless you have chosen otherwise before: a strange Wi-Fi then cannot lead your traffic around the connection.

## Which server is taken

A server whose link switches off encryption or the check of its certificate is taken only if the others did not open the sites you need.

The page shows whether somebody on the way could pretend to be the present server. For many free servers the answer is yes: their password stands in a public list, so anybody can answer with it. Pages with a lock in the address bar stay encrypted even then.

## What this does not protect from

- The owner of the server sees which sites you open.
- The owner of the server can leave the checked sites alone and forge others. Your browser warns you about that: do not open such a page.
- A page without encryption on an unusual port passes, and the owner can read and change it.
- Up to seven minutes pass between two checks.

Do not enter passwords or open your bank through a stranger’s server.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
