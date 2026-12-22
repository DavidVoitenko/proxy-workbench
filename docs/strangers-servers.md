# Protection from strangers’ servers

[На русском](strangers-servers.ru.md)

Free servers belong to people you do not know. The app does not take their word: it checks them while you are connected.

Open **Internet → All ways and settings → Protection from strangers’ servers**. The top shows what was checked in this connection and when. If a check has not finished, the page says so.

## Pages without encryption

The owner of a stranger’s server could read and change everything that is not encrypted. So ordinary `http://` pages and the ports 21, 23, 25, 80, 110, 143, 389, 587, 1883, 5900 and 8080 do not pass through it. These are FTP files, mail without a secure sign-in, remote screens and similar old programs.

Your browser shows an explanation instead of the page, with the button **Open with encryption**. If the site has no secure version, press **Open until I disconnect** in the app. That opens only this site with its subdomains, and only until the connection ends. The owner of the server can then read and change it.

If mail stops working, choose port 465 for sending and 993 for receiving in your mail program: encryption is on there from the start. Everything passes through your own server as before.

## Forged sites

Every seven minutes the app opens two well-known sites through the server and checks their certificates. If both are forged, it:

- closes every connection of that server and moves to another one;
- removes it from the list and never takes it again, even if a list brings it back;
- advises you to change a password that you entered in the last few minutes.

First it makes sure that your computer or network is not the cause. An expired certificate does not count as forged: a wrong clock on your computer looks the same. If there is nothing to compare with, the app leaves the server but does not remember it.

If your own server forges sites, the app warns you and stays on it. You decide.

## Your own server stops answering

A stranger’s server does not replace yours without asking, even if you allowed strangers’ servers before. Sites do not open, and the app asks: connect a free server or wait for yours. When yours answers again, the connection returns by itself. **Do not ask again** always allows the replacement. You can turn that off on the same page.

The app also asks when your server works but a site you need no longer opens through it. You then stay connected to your server until you answer.

The question appears when your server disappears during a connection. When you press **Connect**, the app tries your servers first and strangers’ servers after them, and shows each step.

## Address

“Your address is hidden” appears only after a check. If **Always hide my address** is on and the address cannot be found out, the app takes another server or does not connect. If the server dies, no site opens in the browser until another one works or you press **Disconnect**.

Without **Entire computer**, the connection carries the browser and the programs that follow the system settings. Calls in the browser and some programs go past it and can show your address. **Entire computer** also turns on **Stay offline if the connection drops**, unless you have chosen otherwise before: a strange Wi-Fi then cannot lead your traffic around the connection.

## Which server is taken

A server whose link switches off encryption or the check of its certificate is taken only if the others did not open the sites you need.

The page shows whether somebody on the way could pretend to be the present server. For many free servers the answer is yes: their password stands in a public list, so anybody can answer with it. Pages with a lock in the address bar stay encrypted even then.

## What this does not protect from

- The owner of the server sees which sites you open.
- The app may miss it when only one chosen site is forged. Your browser warns you about that: do not open such a page.
- Up to seven minutes pass between two checks.

Do not enter passwords or open your bank through a stranger’s server.
