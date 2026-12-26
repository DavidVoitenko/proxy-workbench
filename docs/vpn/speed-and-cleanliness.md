# Speed, cleanliness and leaks

[Русский](speed-and-cleanliness.ru.md) · [Privacy](../privacy.md)

You are connected and want to know whether the server is any good? One button answers three questions: is it fast, do sites accept its address, and can you be seen. No account and no key.

[Check video and choose a mode for a slow or restricted network](network-modes.md)

## Check the connection

1. Open **Internet** and press **Speed and cleanliness**.
2. Three cards fill one after the other. It usually takes 5 to 30 seconds.
3. If a card is bad, press **Another server** in it. The app moves to the next one and checks again.

Without a connection it checks your ordinary internet.

| Card | What it shows | What the word means |
| --- | --- | --- |
| **Speed** | Download, upload, delay | **Excellent** from 25 Mbit/s: enough for 4K video. **Good** from 5: Full HD. **Slow** from 1.5: sites and music. |
| **Clean address** | Address, country, provider, kind of network, what it is known for, black lists | **Clean**: at least two independent lists answered and none named it. **On black lists**: at least one did. **Not clear**: too few answered. |
| **Leaks** | Your address, names of sites (DNS), a second address (IPv6), this browser (WebRTC) | **No leaks**, **There is a leak**, **Not all was checked**, or **Past the connection** if the browser does not use it now. |

A clean address can still be noticed: a site sees that it is a data centre or a VPN. That is mostly fine, but a bank or a video service may refuse it.

One check moves up to 25 MB. On a slow line it is less: each direction gets 8 seconds. **>** before a number means “at least”.

If you turned on **Always hide my address** and are not connected, the app asks first: this check would show your real address to the asked services.

## Check found proxies

1. Open **Proxies** and press **Check speed and cleanliness**. It checks the proxies of the page, at most 1 MB each. You can stop it at any time.
2. Every row gets its speed and a sign: **clean**, **on black lists**, **not known if clean** or **did not answer**. Clean ones are rare among free proxies.
3. Turn on **Only clean**, **Only fast** (from 5 Mbit/s) or **Fastest first**. **Copy all** then takes what is left on the page.

A button in the card of a proxy checks that one. Results are kept for a day, because free proxies change every day.

To look for such proxies at once, tick “Only fast” or “Only clean” under **Find**. The app finds more proxies, measures each and keeps those that fit. This takes longer than an ordinary search, and fewer may fit than you asked for.

## Share the result

After a good check of the connection and after a search for proxies there is a button **Share the result**. It draws a picture: the speed and the country of the server, or how many proxies were found and how fast. The picture has the link to the project and a QR code.

1. Press the button and look at the picture. Choose **Square** (1080 × 1080) or **Wide** (1200 × 630).
2. Clear the tick if you do not want to show the country of the server.
3. Press **Copy the picture**, **Save** or **Send to…**. Beside it is a ready text with the link, and you can change it.

Everyone who sees the picture will know that you use a VPN or proxies. Show it only where that is safe for you.

Your computer draws the picture and sends it nowhere. It has only measured numbers. Your address, provider, city and sites are not on it. The country is there only if the check saw that your address is hidden. With a leak, a slow line or no server there is no button. It stays for ten minutes after the check or the search, because the text says “right now”.

## What it does not promise

- Being on no list does not make a stranger's proxy safe. Do not enter passwords through it.
- The speed is measured to the network of Cloudflare. A single site can be slower.
- The row about the browser is about the browser that shows this page.
- When a service does not answer, the app says “not checked” and does not guess.

[Who is asked and what they see](../privacy.md#open-internet)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
