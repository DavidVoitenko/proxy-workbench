# Workbench VPN for Android

[Workbench VPN](../native/android-vpn/README.md) opens blocked sites on a phone, a tablet, a television or a Chromebook
with **Android 10 or later**. [Which file to take](#which-file-to-take). It works with your own
key, without any server, or with your
[private pool of Trojan servers](#quick-start-transfer-and-run-on-android-10-arm64).
The app has no account and no advertising, sends no statistics and works
without a computer. [Коротко по-русски](#коротко-по-русски).

**This page describes the source after version 3.3.3.** The published 3.3.3 APK
has only the private pool and the USB mode, and its labels are in Russian.

The app speaks the language of the phone: English, Russian, German, Spanish,
French, Italian, Japanese, Polish, Portuguese, Turkish, Ukrainian, Chinese,
Arabic, Persian, Hindi, Indonesian, Korean or Vietnamese.
**More → Language and theme** changes it for this app alone. The app is dark on every phone. The same page also has
**Light** and **As on the phone**.

## Which file to take

| Your device | File |
| --- | --- |
| Nearly every phone and tablet | [android-arm64.apk](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) |
| An older or very small phone, most television boxes and sticks, many televisions | [android-armv7.apk](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) |
| A Chromebook with an Intel or AMD processor, an emulator on a computer | [android-x86_64.apk](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |

Not sure? Take the first one. If it is the wrong one, Android says that the app is not compatible or was not
installed, and nothing happens to the device. Then take the second one. All three are the same app with the same signature. Later the app
updates itself and always takes the file of its own kind.

Android 8 and 9 are not supported. There the app could not tell whether Android itself blocks traffic outside the VPN, and could not ask the
network for a name past the VPN, so it could not keep its promises.

## On a television

The app is for televisions and boxes with Android TV or Google TV too. It stands on the start screen among the other apps.

1. Put the file on the box, for example with an app that downloads by an address, and allow that app to install others.
2. Open Workbench VPN. A bright line shows where you are. The big button has it first, so press **OK**.
3. Agree to the shared servers or not, and allow the VPN when Android asks.

The arrows reach every control, and **Back** returns to the row from which you came. Below the last row the arrow down leads to
**Home**, **Countries** and **More**. A television has no camera: open a picture of a code or a file instead. Some boxes
come without the window in which Android asks about a VPN. The app then says so. Other VPN apps usually do not work there either.

The packages for television boxes and Chromebooks are new. They were not tried on real devices yet. The walk with the keys
was tested on a computer, page by page.

## Open blocked sites

1. Open the app and tap the big button.
2. The first time choose how to connect. A tap on an answer connects at once:
   **Faster: include other people’s servers** also tries servers of strangers. Do not enter
   passwords or open your banking app through them. **Only my keys or no server** never does.
   Then Android asks for the VPN permission. Agree in its window. Its warning is the same for
   every VPN.
3. Wait for **Connected**. This word means that a page really came through. Below it you
   see the server, how fast it answers and whether sites see your address.

The app looks for a way by itself: your own keys, servers of other people, no server at all and
[a reserve](#when-only-approved-sites-open). It also asks whether it may try [WARP and Tor](#two-more-ways-warp-and-tor). Without a server sites see your own address, and the
page says so. When a connection stops working, the button turns
amber, **Weak connection**, and the app reconnects or takes another way.

**You have bought a proxy.** The app needs none: it finds free servers by itself. If you have one, open
**More → My own server or proxy** and paste the line from the seller as it is, for example `203.0.113.7:8000:user:pass`.
A link or a file of your own server goes into the same place: **Open a file** reads it. **Check and connect** tests it first. A proxy that answers is saved and used at once. If it does not answer, the page
says so and waits for you. A proxy does not encrypt: your provider still sees which sites you open, and the app tells
you that.

The same field takes a link to a server, such as `vless://…`, `ss://…` or `https://…`, and a whole list. The button with
the scan sign reads a code, a picture with a code or a file. You can also open a link from another app, or send it
to Workbench VPN with **Share**. Then a page shows what was found, and nothing is contacted or saved before
**Add and connect**. A whole list is tested first. **Add those that work** leaves the silent ones out, **Add all**
keeps them. For lines without `socks5://` or `http://` the app tries both kinds. A list holds up to 512 servers, and the page
says how many did not fit.

The app accepts VLESS (also with Reality), VMess, Trojan, Shadowsocks, Hysteria2,
TUIC, AnyTLS, WireGuard and AmneziaWG, SOCKS5 and HTTP proxies as the seller wrote them, a subscription address, a QR picture and
the `.pwb` and `.pwopen` files of Proxy Workbench. With several servers it uses one
that works and moves to another when it stops answering. Your servers stand on the same page
with a flag, the country and a word for the speed. Tap one to use only this one, to share it or to delete it.
**All servers**, there and under **More → For experienced people**, has the choice **Best available server** and, under **More details**, the check of all of them.
The last server cannot be deleted while you are connected: sites would then see your own address.

**All sites use the server by default.** They see its address and stay closed while no server
answers. In **More → For experienced people → Which sites use the VPN** you can choose **Only blocked ones**. The others then open
directly and see your own address. **Always hide my address** goes further: without a working server no site opens
at all, and nothing of an app passes before the app has compared your address with the one that sites see. Until then the page
says **Checking that your address is hidden**, for some seconds. This holds for every start, also after a change of network. When
sites would see your own address, everything stays closed and the page says why. Some networks close every way to learn your
address. Then the app takes no server of a stranger, unless sites see exactly the address at which the phone reaches it. About a
server of your own it asks you once: **Connect** holds for this server until the phone leaves the network, **Wait** leaves everything closed. **More details** adds sites that always go through the server.

**ChatGPT, Claude and other AI services** let in only some countries and addresses. **More → For AI services** asks nine of them
what they say to the address that sites see now: yours, or the one of your server. Mark those you need and tap **Find a server and
connect**. The app then takes a server with which all of them work, and keeps the present connection until it has found one.
Choose only what you need, because free servers are often refused. **Works** means that the service lets the address
in. The app does not sign in, and the service may still restrict an account.

**More → Which apps use the VPN** shows your apps with a switch. Turn off up to 50 of them, for example
banks and government apps that refuse to work with a VPN. The choice counts when you leave the page.
Choose **Only the chosen ones** to send up to 50 selected apps through the VPN and all others directly. If the VPN is running, tap
**Reconnect now** to apply your changes: for a few seconds sites see your address, unless Android blocks connections without the VPN.

### Double protection: two servers in a row

One server hides you from the sites, but its owner sees which sites you open, and free servers belong to strangers.
**More → For experienced people → Double protection** lets you choose:

| Level | What it means |
| --- | --- |
| **Standard** | One server. Sites see the server, not you. The owner of the server sees the addresses of the sites that you open |
| **Double** | Two servers in two countries. The first one knows you, but not the sites. The second one knows the sites, but not you. Slower |

The choice holds until you change it. If you change it while you are connected, the app finds the new way first and then
switches. **Double** routes all sites through the VPN for the apps it covers. To use the VPN only for blocked sites,
choose **Standard** first. Apps you excluded still go outside the VPN.

**How a pair is found.** The app tests first servers directly. It tests a second server and looks up its name through
a first server. A free server may already have heard from your phone during an earlier search. The app keeps short
identifiers on the phone for up to 4,000 recent direct tests and 1,000 servers used for traffic. It tries previously
tested servers last for the second position and excludes those it remembers using for traffic. A new list entry with
different settings can look like a different server. A pair counts only when

* a page opens through both. The app times up to 40 KiB of the page and ranks short responses after full samples,
* a service on the internet, asked through the servers, names two different countries,
* the checks find no common address, network prefix (the first 16 bits of IPv4 or 32 bits of IPv6), domain, account or list signature. The servers do
  not both stand behind Cloudflare or both behind Fastly, which open the encryption of their customers. When the first
  server is given by its name, the app looks up its address for this,
* when the phone can compare addresses, your own server does not have the same address as the phone,
* the first server can neither read nor imitate the second one: its certificate or its Reality key is checked. A
  Shadowsocks server from a public list can only be the first one, because everybody knows its password.

The app keeps up to three pairs. If one server stops responding, the app tries a reserve pair. It shows the two countries
once it has checked the current exit country against the first country recorded during the search.

**Who is asked.** A service that hears from your phone and from the second server at the same moment could join the two.
So while a pair works, the phone asks Quad9 (`9.9.9.9`) for the names that it needs itself, and `1.1.1.1` and `8.8.8.8` are
asked through the servers. The search also asks Cloudflare (`1.1.1.1`) directly when it includes your own server.
During a session this direct comparison runs only for your own second server. Cloudflare could then link your address
to the servers’ addresses. Without both answers the app cannot confirm that your address changed. The check for a
network that opens only approved sites still goes outside the VPN. See [Privacy](privacy.md).

**When there is no pair.** The app never goes on with one server by itself. It asks: **Connect through one server?** Your
answer counts for that connection, and the main page says **Only one server for now**. If you have turned on **Always
hide my address**, nobody asks, and a connection that was lost stays closed until a pair is found. When nothing was connected
before, the VPN is off after a search in vain, and the page says that sites see your address. If you choose **Double** while
you are connected without a server and no pair is found, that connection goes on, and the main page says **No double protection now**.

**Your own server or proxy** can be part of a pair. The app can try two of your own servers before looking for free ones.
If the connection to your server supports suitable encryption, it can be the second one. A switch on the
same page lets you use it first. In the second position your server sees the first server’s address. The first server learns where
yours stands. During a search several first servers can learn it, because the app tries them in turn. A SOCKS5 or HTTP proxy
without TLS does not hide which sites you open, and Hysteria2, TUIC and WireGuard do not pass through another server here, so
these can only be the first one. A proxy with TLS can be the second one, but then calls and games that need UDP do not work.
When you add a server while a pair works, that pair goes on until a new one with your server has opened a page. A check that
you start yourself on the page of your servers contacts them directly.

On the same page you also choose the country of the first server. The second one has the country of the main page.
**Another pair** starts a new search. If it finds no replacement, the home screen tells you the previous pair is still in use.

**What it does not do.** A site knows you when you sign in. Your provider still sees that you use a VPN. If one person or
one company runs both servers, it can see everything: the app compares countries, addresses and names, but two networks of
one hosting company look different to it, and nobody can prove who owns a free server. For the same reason do not enter passwords. While **Double** is chosen the app does not
measure servers on the page **Countries** and does not collect its reserve, because both would contact second servers
directly.

### Without a server of your own

The big button needs nothing from you. Two more ways are behind other pages:

* **An invitation from someone close.** A relative who lives where sites open
  freely shares their internet from Proxy Workbench on a computer and sends you a link or a code.
  **More → For experienced people → Ask somebody close to share** shows the three steps and takes the invitation.
* **Without a server.** The phone hides the name of a site from a simple
  filter. It is free and needs nobody. Sites still see your own address, and a
  block by address stays. **More → For experienced people → Check sites without a server** opens YouTube, Discord
  and Instagram, tells what works here and can turn this way on.

Servers of other people are free, and strangers run them. The owner sees which sites you open.
Never enter passwords or open your bank through them. You decide about them at the first press of the
big button and can change it under **More → For experienced people**.

### Choose a country

Open **Countries**. **Fastest** stands on top. Below it are the countries where a server has answered lately, with a word
for the speed. Then come all other countries that the free lists name, under **Not checked yet**, with the number of
servers there are to try. A country without any server is not shown. The search field takes the name of a country in the
language of the app or in English, its two letters, everyday names such as `USA`, `England` or `Holland`, and large cities.
If you allowed only your own servers, only their countries are here. **Use public servers** at the end of the page changes that.

Tap a country. The app reads the lists when they are older than a day, asks up to 200 servers that say they stand there,
and shows how far it is, for example **Checking servers: 12 of 200**. A list can be wrong, so a server counts only after
sites have seen that country through it. Your present connection stays on until then. A search usually ends within two minutes.

* **Another server** takes the next one in the same country. The page keeps up to six servers with their speed. Tap one to use it.
* The **star** makes a server the first one to try there.
* When nothing answers, **Keep looking** asks the next servers. Below it are countries where a server
  has answered in the last three days, the nearest one first.
* When the search stops for another reason, for example because the phone has lost its network, the page says so.

What was found is remembered, so the next connection there usually takes a few seconds. The lists together have about three
megabytes. On mobile data they are read again after three days. Without a network the page shows the numbers of the last time.

### Protection from bad servers

**More → For experienced people → What is protected now** shows only what was checked in the present
connection, each line with its time: which address sites see, whether known sites are genuine, whether pages without
encryption are stopped, and which of YouTube, Discord and Instagram open. Without a check there is no tick.

The rest works by itself, for servers of strangers only. Your own server is never touched.

* **Pages without encryption are stopped.** The owner of the server could read and change a page that begins with `http://`.
  When the site has the same page with encryption, the browser goes there by itself. Otherwise it says that the page was
  stopped. Unprotected mail, file transfer, terminals and remote screens are stopped too (ports 21, 23, 25, 80, 110, 143, 389, 587,
  1883, 5900 and 8080, and web pages on any other port). Turn the switch off to open all of them until you disconnect. The app asks
  first, and the next connection is closed again. When you turn the switch on again yourself, everything that goes through the
  server starts anew, so a download may stop.
* **A server that replaces sites is left.** While you use the connection, the app checks every 5 to 10 minutes whether six
  well-known sites show their own certificates: Wikipedia, Apple, GitHub, Mozilla, Microsoft and Cloudflare. The tick appears only
  when none of them was false, and names those that have answered. When the app leaves a server, nothing goes through it any more
  and the search for another one begins at once:
  * Two sites that the phone knows were false, or one that another server shows as genuine. The app never uses a server at this address
    again, under whatever name a list has it.
  * One site that the phone knows was false, or three new to it. The server is not used until the app starts anew.
  * The server opens other pages, but none of the six sites answers three times in a row. The same.

  One or two false sites that are new to the phone are no proof: an old phone may not know who has signed them. The server stays then,
  without a tick, and the main page says that the app could not check whether sites are genuine. A wrong clock of the phone
  is no reason to leave.
* **A server that does not encrypt is not taken** from the public lists, and neither is an address inside a home network.
* **Before the first connection** a server has to open two of four sites that are often blocked, not only a small test page:
  Wikipedia, YouTube, Telegram and the BBC.
* **Ask before another person's server.** If you have a server of your own and it stops answering, everything stays closed. The
  app keeps trying it and asks whether to connect a free server of strangers. Your answer counts for this connection, also when
  Android interrupts it and starts it again. The next time you connect, your own server is tried first, and the app asks again if
  it is silent. The question also comes when the AI services that you have
  ticked do not work through it. For a country in which you have no server the app takes a free one without asking. Turn the switch off if the app may change over without asking.
* **If Android closes the app**, sites open without protection until the VPN is back. Only the setting **Block connections without VPN**
  of Android prevents that. The page shows whether it is on and opens the right place. Apps that you left outside the VPN, such as a
  bank, have no internet under this setting.

What this does not do: the owner of a stranger's server still sees which sites you open and when. The app checks only
the six sites above. A server that leaves them alone can replace any other site, and the app does not notice it. Your browser warns
you then, so do not go on past that warning.

### What the main page says

| Status | Meaning |
| --- | --- |
| Connected | A page came through. Below it you see the server or **No server**, its speed, and whether sites see your address |
| Finding a way | The app tries one way after another and names the present one |
| Weak connection | A connection that worked is being brought back. There is nothing to do |
| Couldn’t connect | One sentence says why: no network, a network without internet, only approved sites, silent keys or a network that blocks every way. **Try again** starts a new search. If the VPN is still on, **Turn off the VPN** ends it. Until then it may keep the internet closed, so that sites do not see your address, and the page says so. Below are the other ways, such as another network or **My own server or proxy** |

If Android did not show its permission window at all, another VPN is probably set as always-on:
tap **Open the settings** and turn that off.

You can change the server or the rules while the VPN runs. The old connections
close, and nothing goes out directly in between.

**If Android ends the app.** A phone with little memory may stop the app in the
background. Then the VPN is gone, and sites see your own address until Android starts
it again. The app connects by itself with the same key and rules. It stays off if you
have disconnected, taken the permission back or turned on another VPN. If the VPN ends
and cannot come back, a separate notification says so. No app can close this gap
completely. If it matters to you, allow the app to work in the background in the battery
settings of the phone, and look for the notification of the VPN before you open a site.

**After a restart of the phone, or an update of the app,** the VPN comes back by itself if it was on. Until then, some
seconds after you have unlocked the phone, sites see your own address. If the phone does not allow such a start, a
notification says that the VPN is off: tap **Connect** in it.

**Let Android start the VPN.** **More → Turn on automatically** opens the VPN settings of Android. Tap
the gear next to Workbench VPN and turn on **Always-on VPN**. The VPN then starts after the phone is unlocked
for the first time, with your saved servers and rules. **Block connections without VPN**, in the
same place, closes the internet whenever the VPN is off, so no site sees your own
address in between. **Always hide my address** needs it for that: the app itself can close the internet only while it runs.
The same page says when notifications of the app are off, and opens the battery settings for a phone that stops
the VPN. To turn all of this off, open the same place. With **Block connections without VPN**, apps that you keep outside the VPN have no internet, and
casting to a TV may stop working. The private pool never starts this way.

### Check speed, address and leaks

While you are connected, tap **Speed and address** in **More**, or one of the two graphs on the main page, and then **Check**.
Three cards fill one after another. It takes about half a minute and up to 25 MB, and on mobile data the app asks first.

| Card | What it measures |
| --- | --- |
| Speed | Download, upload and delay through the present connection, and what that is enough for: from 25 Mbit/s 4K video, from 6 Mbit/s HD video and calls, below that only sites and messages. Upload counts only what the other side has confirmed |
| Clean address | How sites see the address of the server: country, provider, a home or a data center, known as a VPN, proxy or Tor or not, and how many of three black lists name it. The country, the kind of address and Tor need two services that agree. Otherwise the app says **Could not find out** |
| Leaks | Whether your real address, its IPv6 twin or the lookup of site names goes past the VPN, and whether Android sends everything into it |

There is no score, only facts, under **More details**. **Looks like a VPN** is normal for a free server: ChatGPT and shops may ask
you to prove that you are not a robot. When a card is bad, **Another server** opens the list of countries. The last result
stays on the page with its time and without any address, and the list of your servers shows the measured speed. When you are
connected without a server, the page measures the speed and says that sites see your own address, which goes to none of the services.

What the check cannot see: a leak inside a browser (WebRTC). This app is outside its own VPN, so a page opened in it
would prove nothing. Android sends the packets of every other app into the VPN, and the card checks exactly that. If the download
came from the second source, there is no upload: that source takes no files.

### Share the result

After a good check **Share the result** makes a picture: the speed, the country of the server, whether its address is clean, the
link of the project and its QR code. You see the picture first. Choose **Square** or **Wide**, leave the country out if you
like, then tap **Share**, or keep it with **Save to the gallery** or **Copy the picture**. The text with the link goes with it.

Everyone who sees the picture will know that you use a VPN. Show it only where that is safe for you.

The phone draws the picture itself and sends it nowhere. Your address, provider and city are not on it. The country is there
only when the check saw that your address is hidden. With a leak, a very slow line or no server there is no
such button. It stays for ten minutes after the check, because the text says “right now”.

### When the usual places are closed

The big button does all of this by itself. Servers of strangers take part only after your consent.

* **No list can be downloaded.** The app brings some servers with it, chosen on the day of its release, and tests
  them at once. Nobody can say how long they live, so a newer version of the app has a better chance. After the first
  connection a fresh list comes through the server that works.
* **The network closes one kind of server.** The app takes several lists and tests servers of every kind in turn.
* **Servers answer, but pages do not load.** The app notices it before it says **Connected** and takes another server.
  When this network does it to all of them, the page says that long downloads may stop.
* **A slow line.** When every answer takes seconds, the app tests fewer servers at a time and waits longer.
* **A hotel, a train, a cafe.** When the network wants you to sign in on its own page first, the app says so and offers
  **Sign in**, also while the VPN is on. The page opens inside the app and is the only one that goes past the VPN; the app
  keeps no cookies of it. It closes by itself when the network lets you in. **Try again** searches at once anyway.
* **A wrong date.** With a date that is far off, no site and no server can prove itself. The app says that the date of the
  phone is wrong and offers **Open date settings**.
* **Another network.** After a search in vain the app starts again by itself as soon as the phone gets another network
  or you have signed in, while its page is open, for half an hour, or while the VPN keeps the internet closed.

### Two more ways: WARP and Tor

Neither is used before you have said yes to it. The question comes by itself: under the steps while the app still searches,
or as a button after a search in vain. Both are also under **More → For experienced people**.

* **Through Tor.** Slow, but it often passes where nearly everything else is closed. Your pages go through three stations of
  volunteers around the world. The first start takes from half a minute to a few minutes, and the app shows how far it is in
  per cent. Later starts are quicker. Sites see the last station and not you. That station can read pages without
  encryption, so do not enter passwords and do not open your bank. Some sites ask for a captcha or refuse. Calls, games and
  other apps that need datagrams do not work. The network may notice that you use Tor, although the app
  hides it: it talks to Tor only through bridges, which look like an ordinary web page, a video call or nothing at all.
* **My own bridges.** The app brings the public bridges of Tor Browser and asks the Tor Project for others that pass where you
  are. When none of them answers, take your own: the bot `@GetBridgesBot` in Telegram and the address
  `bridges@torproject.org` give them away free of charge. Paste the whole lines on the page **Through Tor** under
  **More details**. Yours are tried first.
* **Through WARP.** A free service of Cloudflare. You accept [its terms](https://www.cloudflare.com/application/terms/)
  yourself on the page **WARP**; the app never does it for you. Then it registers this phone without a name or an e-mail
  address, disguises the connection a little differently on every phone, tries several addresses and ports, and connects only
  through one that has opened a page. WARP needs datagrams, so in some networks it does not pass at all. Cloudflare sees
  your address and may tell it to the sites that it serves. That is why WARP is never used with **Always hide my address**, and
  why a notification tells you when it takes the place of a server that hid you. **Stop using WARP** deletes the
  registration there.

The app tries them after your own servers and those of other people: WARP before the way without a server, Tor as the last
one. While Tor carries your traffic and the app is on the screen, it looks for a quicker way from time to time and moves there
by itself. A chosen country leaves both out, because neither lets you choose one.

**The app remembers what passed in each network** and begins with it the next time: the way, the kind of server, and the form of
the first bytes when no server was needed. Nothing is left out because of that, only the order changes. The phone keeps
no name of a network, only a number that says nothing to anybody else. **Delete all servers** deletes this too.

Nobody has tried these two ways yet on a real phone in a network with real blocks.

### When only approved sites open

In such a network nothing can be downloaded, so the app
prepares for that day. If you have allowed servers of strangers, it keeps up to 100 of them: those that have
answered in a search, those that came with the app, and where lists for such networks exist also live ones from them, once a
day over Wi-Fi without a data limit or a few every third day over mobile data, while the app is open or its VPN runs. Servers
from the codes or a `.pwopen` file of a computer join them. The app tries them right after
your own keys. Do not enter passwords through a stranger's server.

The app recognises such a network in any country: some large sites open, and quiet ones that nobody has a reason to
block are all silent. Whether any server works there depends on the operator, and often none does. Then the page says so
after some seconds. With mobile data it may help to switch airplane mode on and off once, because the list can differ from
one cell to the next.

Operators turn such limits on and off several times a day. When they begin, the app goes to the
reserve by itself. When they end, it moves to your own server or to a fresh public one within a few
minutes, and the connection stays on until then. Without either it stays with the reserve. A download
that runs at the moment of the change can break off.

While you are connected through a server, the app goes on without one only when no server works any
more and its page is open. Then a notification says **Sites see your address again**, with a button to
disconnect. While nobody looks, for example at night, sites stay closed until a server answers. The app goes on
looking, and a notification says **No server answers, the internet is closed**: **Open without a server** lets
sites open with your own address, **Disconnect** ends the VPN. Messages may not arrive during that time. With
**Always hide my address** or a chosen country it never does that.

### Find free proxies

For a browser, a messenger or another program that takes a proxy. **More → Free proxies → Find proxies** reads 13 open
lists and shows HTTP and SOCKS5 proxies as they are found, with the country, the address and the time of an answer. The
first ones usually come within ten seconds.

* A proxy is shown only after a protected page with a genuine certificate has opened through it twice. The country is the
  one that a site saw through the proxy. When no site told it, the page says **Country unknown**.
* The search ends at 30 proxies or after four minutes. It stops when you leave the page, and nothing goes on in the
  background. **Find more** goes on behind the addresses that were asked already.
* The first row opens the list of countries, with a search, and the buttons below it choose **HTTP** or **SOCKS5**. Countries
  with a number have working proxies now. For another one the app has to search, and it may find none. A search that runs
  goes on for the country you choose.
* Tap a proxy to copy its address or a link, to share it, to check it again or to **connect through it**. That opens the same
  check as for [your own proxy](#open-blocked-sites): only a proxy that passes it is saved and used. In the list of your
  servers it has the sign **Free, someone else’s**. **Copy all** takes the whole list, one link on a line.
* With three or more working ones, [**Share the result**](#share-the-result) makes a picture of the search: how many work, in how
  many countries and how long it took. No address of a proxy is on it. Others will learn from it that you use proxies.

Strangers run these proxies. They see which sites you open and can read unprotected pages, so never enter passwords
through them. The app asks once before the first search. While you are connected through a server, the search goes through
it. Without one the lists and the proxies see your address, and the app says so before. On a network that may have a data
limit it also says once that a search takes up to 10 MB. With **Always hide my address** the search goes only through your
server, so connect first. Free proxies often stop within hours. Then search again.

### Your own network

**Hotspot.** Android sends the devices that use this phone as a hotspot past every VPN app. The main page says so while you
share your internet. The cast button does not help either: the TV loads the video itself. Mirror the whole screen instead.

**TV, printer and router.** Devices of your own network stay reachable directly while the
VPN is on.

### A site does not open?

Open **More → A site does not open?**, choose a site or type its address and tap **Check**. The
check takes up to a minute and a half. While you are connected through a server, the app opens the site
through it. When it does not open there, **Find a server that opens this site** looks for another one, and
the present connection goes on meanwhile. Without a connection the app looks at your network itself; the site
sees your address then, so with **Double** protection or **Always hide my address** the app asks before each check. The answer is one
sentence and one button that helps: **Open through Workbench** connects and sends this site through the
connection, **Open the site** shows that nothing blocks it.

**More details** has the reason: the network gives a false address, blocks the address, recognizes
the name or cuts the download, or the site itself refuses you. A weak result is called a guess. There you can
also learn whether only allowed sites open here.

### Check a server for somebody

The desktop wizard for networks with an allowed list makes a task: a link or a QR
code that starts with `pwb-entry://task/`. Open it on a phone in that network, or paste it in
**More → Help → Somebody asked me to check**.

1. Turn off Wi-Fi and every VPN. The app says so when it matters and notices the
   change by itself.
2. Read which address the phone will contact and tap **Check**. Besides it the
   phone contacts only a fixed list of well-known sites.
3. Copy the answer, share it or show its QR code. It holds no address of yours.

### Share the app

**More → Share the app** shows a code at once. A phone camera that reads it opens the project on GitHub, where the newest
version for every system is, so that phone needs internet. **Send the link** hands the same address with a short text to any app.

**GitHub does not open?** is the second way, for a phone without internet or where GitHub is closed:

* **Send as a file** hands the installed APK to Bluetooth, Quick Share or a messenger.
* **Share over Wi-Fi** opens a page for a phone in your Wi-Fi or hotspot. It
  works for 15 minutes and only while you keep the app open.

Only the app is shared. **Change** adds servers of your own. They are encrypted: say
the password that the app shows in person, never together with the file. With servers there is one more
way, **Show the codes of the servers**, for a phone that has the app already.

The other phone opens what it was given in **More → Help → I was given a file** or with
**Scan a QR code**. A `.pwopen` bundle of the desktop opens in the same place. An
app inside a bundle is offered for installation only when Android confirms that
the developers of this app signed it.

### Tell what works, and update

* **More → For experienced people → Share what works here** makes a short text without addresses,
  names or keys. You see every letter of it first, and nothing is sent by itself. While you are connected, the text is
  ready at once: choose the operator and tap **Show the text**. **Open the form on GitHub** takes it to the browser, and you send
  it there yourself. **Share** gives it to any other app and needs no account. For a country or a server that the text has
  no name for there is a **Short form on GitHub** with a few choices.
* The app updates by itself. Once a day, and when you open it, it asks `github.com` for a newer version: through
  your server while you are connected, otherwise directly. On Wi-Fi without a data limit it downloads the file at once,
  on mobile data only when you tap **Download** in **More → For experienced people → Update**.
* On Android 12 and newer the app may install it without a question, and does that while nobody uses the phone. Android 10
  and 11 always ask: a notification says that the new version is ready, and one tap leads to the question of Android.
  A phone with Android 12 or newer may ask as well.
* An installation ends the VPN for a few seconds, and then it comes back with the same choice. It never starts while a
  connection is being made. With **Always hide my address** the app asks you first, and without a working server
  it does not look for a new version by itself. The private pool does not come back by itself, so the app asks there too.
* The file must match the list `SHA256SUMS` of the release and have the same signature as the installed app, whichever place
  it came from. If the project site is blocked, enter another address under **More details**: a GitLab project
  or an https folder with `updates.json` and the APK. Such an address needs no list, but the signature always counts.
* **Update automatically** on the same page turns all of this off. Then only the button looks for a new version.

### The project on GitHub

The app comes from an open project, and **More → About the project** has all of its doors. Everything in the app works without
GitHub, and nothing is given in return for taking part.

* **Without an account:** tell a friend, look at the new versions and at the source code.
* **With a GitHub account:** give a star, tell the project what works here, suggest an idea or vote for one, improve a phrase of a
  translation, send a list of open proxies or servers, or report a problem.

GitHub opens only in your browser, after your tap. The app itself never signs in, posts, votes or gives a star. **What you do on GitHub is
visible to everybody, next to your account name.** If that is dangerous where you live, just tell a friend.

The main page asks for a star once: below everything else, after your third connection that has held for a minute. It never
asks where the clock of the phone names a place in which a public star could harm you. Any answer ends it for good, **Not now** too, and so does a connection in which you have seen it and left it. If the app came
to you as a file from somebody, one line in the first connection says that new versions and the source code are on GitHub.
Android tells a file from a download only since version 13. Before it, the line can also appear after a download.

### What the app can see and keep

| Permission | Why |
| --- | --- |
| VPN | Android asks once before the first connection |
| Camera | Only on the page that scans codes. No pictures are saved. A picture with a code works without it |
| Notifications | The state, the button **Disconnect** and a word when the VPN is off without you |
| Start after a restart | Only to tell that the VPN is off. Android gives it without a question |
| Installing apps | Only for updates of this app. Android 10 and 11 ask every time |
| Updating without a question | Since Android 12, for this app alone. Android gives it without a question |

Keys are encrypted with a key of Android Keystore that never leaves the phone.
They are not part of a backup. Screenshots, recordings and the list of recent
apps show nothing of this app. Texts of keys and addresses never reach the
system log. After you copy a link, it stays in the clipboard until you copy
something else.

If the app closes because of an error, its next start says so. **Show what happened**
opens a short text without sites, servers or addresses, and **Copy** takes it. **Report on GitHub** opens the form for
errors in the browser with that text in it: add what you did, read it and send it yourself. Everybody can see it there. The
same text stays on the page **Help** for 14 days. The app never sends it.

The app fits a small screen, the largest font, both themes and a turned
phone, and every control has a name for TalkBack.

## Коротко по-русски

1. Нажмите большую кнопку. В первый раз выберите, как подключаться: нажатие на ответ сразу
   подключает. Согласитесь в окне Android.
2. Дождитесь слова **Подключено**: оно значит, что страница действительно открылась.
   Ниже видно сервер, его скорость и то, видят ли сайты ваш адрес.

Купили прокси? Приложению он не нужен, бесплатные серверы оно находит само. Если прокси есть, откройте
**Ещё → Свой сервер или прокси**, вставьте строку от продавца как есть и нажмите **Проверить и подключить**. Прокси, который
отвечает, сохранится и сразу подключится. Прокси не шифрует: провайдер по-прежнему видит, какие сайты вы открываете.
Туда же вставляются ссылки `vless://…`, `ss://…` и целые списки, а кнопка сканера читает код или файл.

Нужен прокси для браузера или другой программы? **Ещё → Бесплатные прокси → Найти прокси**. Приложение прочитает 13
открытых списков и покажет HTTP и SOCKS5, через которые дважды открылась защищённая страница: страна, адрес, время ответа.
Нажмите на прокси, чтобы скопировать, отправить, проверить ещё раз или подключиться через него. Среди ваших серверов он
отмечен словами **Бесплатный, чужой**. **Скопировать все** берёт весь список. Поиск останавливается на 30 найденных, через
четыре минуты или когда вы уходите со страницы, **Найти ещё** продолжает его.
Если работают хотя бы три, **Поделиться результатом** сделает картинку поиска: сколько прокси, из скольких стран и за какое
время. Адресов прокси на ней нет, но другие поймут, что вы ими пользуетесь.
Страну и тип можно выбрать сверху. Эти прокси держат незнакомые люди, поэтому не вводите через них пароли. Если вы
подключены через сервер, поиск идёт через него. Без сервера списки и сами прокси увидят ваш адрес, и приложение скажет об
этом до первого поиска. Если включено
**Всегда скрывать мой адрес**, сначала подключитесь: поиск пойдёт только через ваш сервер. Бесплатные прокси часто
перестают работать через несколько часов, тогда поищите снова.

При включённом **Всегда скрывать мой адрес** ни одно приложение не выходит в сеть, пока ваш адрес не сравнён с тем, который видят
сайты. Несколько секунд на странице написано **Проверяем, что адрес скрыт**. Так при каждом подключении и после смены сети. Если
сайты увидели бы ваш собственный адрес, всё остаётся закрытым, и страница говорит почему. Некоторые сети закрывают все способы
узнать ваш адрес. Тогда чужой сервер берётся, только если сайты видят ровно тот адрес, по которому к нему подключается телефон. О
вашем собственном сервере приложение спросит один раз: **Подключиться** действует для этого сервера, пока телефон не вышел из этой
сети, **Ждать** оставляет всё закрытым.

Если связь пропала, кнопка становится янтарной, и приложение переподключается само. Если не
вышло, экран одной фразой говорит почему и предлагает **Попробовать ещё раз**. Окно с
разрешением не появилось — скорее всего, другой VPN включён как постоянный: нажмите
**Открыть настройки** и отключите его там.

**Нужна определённая страна?** Откройте **Страны**. Сверху стоит **Самая быстрая**, ниже страны, где сервер недавно отвечал,
а под словами **Ещё не проверены** все остальные, для которых в бесплатных списках есть серверы. Страну можно найти по
названию на языке приложения или на английском, по двум буквам кода, по обычному имени (**США**, **Англия**,
**Южная Корея**) и по большому городу. Если вы разрешили только свои серверы, здесь будут лишь их страны: остальные
открывает кнопка **Использовать общие серверы** внизу страницы. Нажмите на нужную страну:

* Приложение читает списки, если им больше суток, и проверяет до 200 серверов. Видно, сколько уже проверено: **Проверяем серверы: 12 из 200**.
* Список может ошибаться, поэтому сервер подходит, только если сайты увидели через него именно эту страну. Прежнее
  подключение работает, пока не найдётся новое. Поиск обычно занимает не больше двух минут.
* **Другой сервер** берёт следующий в той же стране, звёздочка ставит сервер первым в очереди. Найденное запоминается,
  и в следующий раз подключение обычно занимает несколько секунд.
* Никто не ответил — **Искать ещё** проверит следующие серверы, а ниже видны страны, где сервер отвечал
  за последние три дня.
* Поиск остановился по другой причине, например пропала сеть, — страница скажет об этом.

Все списки вместе занимают около трёх мегабайт. По мобильной сети приложение перечитывает их раз в три дня.

Обычные места закрыты? Кнопка та же, остальное приложение делает само:

* Списки серверов не скачиваются — оно проверяет серверы, которые пришли вместе с ним, а после подключения берёт
  свежий список через рабочий сервер. Сколько такие серверы живут, заранее сказать нельзя, поэтому новая версия надёжнее.
* Сервер отвечает, но страницы не грузятся — приложение замечает это до слова **Подключено** и берёт другой.
* Сеть медленная — серверов проверяется меньше сразу, а ждёт приложение дольше.
* В гостинице, кафе или поезде сначала нужно войти — экран скажет об этом и предложит **Войти в сеть**, даже если VPN
  включён. Страница входа откроется внутри приложения. Мимо VPN идёт только она, и её cookie приложение не хранит. После
  входа поиск начнётся сам. Так же он начнётся, когда телефон в течение получаса перейдёт в другую сеть, если страница приложения открыта.
* На телефоне неверная дата — тогда не открывается ни один сайт. Экран так и скажет и предложит **Открыть настройки даты**.
* Ночью или в кармане перестали отвечать все серверы — без сервера ничего не откроется. Приложение ищет дальше, а
  уведомление спросит: **Открыть без сервера** или **Отключить**.
* Открываются только разрешённые сайты — приложение узнаёт это в любой стране и пробует запас: до 100 серверов, которые
  отвечали раньше. Сработает ли хоть один, зависит от оператора, и часто не работает ни один. В мобильной сети иногда помогает
  один раз включить и выключить режим полёта.

Серверы других людей при этом участвуют только с вашего согласия.

Ещё два способа приложение пробует, только когда вы на них согласились. Вопрос появится сам, во время поиска или после
неудачи, а страницы обоих есть в **Ещё → Для опытных**.

* **Через Tor.** Медленно, но часто проходит там, где закрыто почти всё. Первый запуск занимает от полуминуты до нескольких
  минут, экран показывает проценты, дальше быстрее. Страницы идут через три станции волонтёров, сайты видят
  последнюю. Она может прочитать страницы без шифрования, поэтому не вводите пароли и не открывайте банк. Звонки и игры не
  работают, некоторые сайты просят проверку или отказывают. Сеть может заметить Tor, хотя приложение его прячет: оно ходит только через мосты,
  похожие на обычную страницу, видеозвонок или ни на что.
* **Свои мосты для Tor.** Если общие не отвечают, бесплатные мосты даёт бот `@GetBridgesBot` в Telegram и почта
  `bridges@torproject.org`. Вставьте строки целиком на странице **Через Tor → Подробнее**. Ваши пробуются первыми.
* **Через WARP.** Бесплатный сервис Cloudflare. [Условия](https://www.cloudflare.com/application/terms/) принимаете вы
  сами на странице **WARP**, приложение за вас этого не делает. Затем оно регистрирует телефон без имени и почты, маскирует
  соединение на каждом телефоне немного по-своему, пробует несколько адресов и портов и подключается только через тот, где
  открылась страница. Cloudflare видит ваш адрес и может сообщить его сайтам, которые обслуживает. Поэтому WARP не участвует, когда включено
  **Всегда скрывать мой адрес**. **Отказаться от WARP** удаляет регистрацию.

Приложение помнит, что прошло в каждой сети, и в следующий раз начинает с этого. Названий сетей оно не хранит. На настоящем телефоне
в сети с настоящими блокировками эти два способа ещё никто не пробовал.
После перезагрузки телефона VPN включится сам, если был включён. До этого момента сайты видят ваш адрес. Чтобы адрес не был
виден ни секунды, откройте **Ещё → Включать автоматически** и включите там оба переключателя Android.

Если телефону не хватает памяти, Android может остановить приложение в фоне. VPN при этом
выключится, и до нового запуска сайты увидят ваш адрес. Приложение подключится снова само, а
если не сможет, покажет отдельное уведомление. Чтобы это случалось реже, разрешите ему
работать в фоне в настройках батареи.

Серверы других людей бесплатные, их держат незнакомцы: сайты и видео смотреть можно, но не вводите пароли
и не открывайте банк. Близкий, у которого сайты открываются свободно, может поделиться своим интернетом:
**Ещё → Для опытных → Попросить близкого поделиться**.

По умолчанию все сайты идут через сервер и видят его адрес. В **Ещё → Для опытных → Какие сайты через VPN** можно выбрать

**Ещё → Для опытных → Что защищено сейчас** показывает, что проверено в этом подключении и когда: какой адрес видят сайты, настоящие
ли известные сайты, останавливаются ли незащищённые страницы и открываются ли YouTube, Discord и Instagram. Нет проверки —
нет и галочки. Остальное работает само и только на чужих серверах, ваш собственный сервер не затрагивается:

* **Незащищённые страницы останавливаются.** Страницу, которая начинается с `http://`, владелец сервера мог бы прочитать и
  изменить. Если у сайта есть такая же страница с шифрованием, браузер сам перейдёт на неё, если нет — скажет, что страница
  остановлена. Почта, передача файлов, терминалы и удалённые экраны без защиты тоже останавливаются (порты 21, 23, 25, 80, 110,
  143, 389, 587, 1883, 5900 и 8080, а веб-страницы — на любом порту). Переключатель открывает всё это до отключения. Приложение сначала
  спросит, а в следующем подключении они снова закрыты. Если вернуть переключатель самому, всё, что идёт через сервер, начнётся
  заново, и загрузка может прерваться.
* **С сервера, который подменяет сайты, приложение уходит.** Пока вы пользуетесь подключением, оно раз в 5–10 минут проверяет, свои ли
  сертификаты показывают шесть известных сайтов: Википедия, Apple, GitHub, Mozilla, Microsoft и Cloudflare. Галочка появляется,
  только если ни один не оказался чужим, и рядом названы те, что ответили. Когда приложение уходит с сервера, через него больше
  ничего не идёт и сразу начинается поиск другого:
  * Чужими оказались два сайта, которые телефон знает, или один, который через другой сервер настоящий. Сервер с таким адресом
    приложение больше никогда не возьмёт, как бы он ни назывался в списке.
  * Чужим оказался один сайт, который телефон знает, или три новых для него. Сервер не используется, пока приложение не запустится заново.
  * Сервер открывает другие страницы, но ни один из шести сайтов не отвечает три раза подряд. То же самое.

  Один или два чужих сертификата у сайтов, новых для телефона, ничего не доказывают: старый телефон может не знать, кто их подписал.
  Тогда сервер остаётся, но без галочки, а главная страница говорит, что проверить сайты не удалось. Неверные часы телефона —
  не причина уходить.
* **Сервер без шифрования** из открытых списков не берётся, как и адрес внутри домашней сети.
* **До первого подключения** через сервер должны открыться два из четырёх сайтов, которые часто блокируют, а не только маленькая
  проверочная страница: Википедия, YouTube, Telegram и BBC.
* **Спрашивать перед чужим сервером.** Если у вас есть свой сервер и он перестал отвечать, всё остаётся закрытым. Приложение
  продолжает его пробовать и спрашивает, подключить ли бесплатный сервер незнакомых людей. Ответ действует на это
  подключение, даже если Android прервёт его и запустит снова. В следующий раз первым проверяется ваш сервер, и если он молчит,
  приложение спросит ещё раз. Вопрос появляется и тогда, когда через ваш
  сервер не работают отмеченные вами ИИ-сервисы. Для страны, где у вас нет сервера, приложение берёт бесплатный без вопроса. Выключите переключатель, если спрашивать не нужно.
* **Если Android закроет приложение**, сайты откроются без защиты, пока VPN не вернётся. От этого спасает только настройка Android
  **Блокировать соединения без VPN**. Страница показывает, включена ли она, и открывает нужное место. Приложения вне VPN, например
  банк, с этой настройкой остаются без интернета.

Чего это не даёт: владелец чужого сервера по-прежнему видит, какие сайты вы открываете и когда. Приложение проверяет
только шесть сайтов, названных выше. Сервер, который их не трогает, может подменить любой другой, и приложение этого не заметит.
Тогда предупредит браузер, и пропускать такое предупреждение нельзя.

По умолчанию все сайты идут через сервер и видят его адрес. В **Ещё → Какие сайты через VPN** можно выбрать
**Только заблокированные**: остальные откроются напрямую и увидят ваш адрес. Банки и государственные приложения,
которые не работают с VPN, выключите в **Ещё → Какие приложения через VPN**, их может быть до 50.
Выберите **Только выбранные**, чтобы направить через VPN до 50 приложений, а остальные напрямую. Если VPN уже работает, нажмите
**Переподключить сейчас**: на пару секунд сайты увидят ваш адрес, если Android не закрывает соединения без VPN.

### Двойная защита

Один сервер скрывает вас от сайтов, но его владелец видит, какие сайты вы открываете, а бесплатные серверы держат
незнакомые люди. Выбор — на странице **Ещё → Для опытных → Двойная защита**:

* **Обычная** — один сервер. Сайты видят сервер, а не вас. Владелец сервера видит адреса сайтов, которые вы открываете.
* **Двойная** — два сервера в двух странах. Первый знает вас, но не сайты. Второй — наоборот. Работает медленнее.

Выбор действует, пока вы его не измените. Если менять его при включённом VPN, приложение сначала найдёт новый путь и
только потом переключится. В режиме **Двойная** все сайты открываются через VPN. Исключения действуют для приложений, которые вы
оставили вне VPN. Чтобы оставить VPN только для заблокированных сайтов, сначала выберите обычную защиту.

Приложение проверяет первый сервер напрямую. Второй сервер оно проверяет через первый и так же узнаёт его адрес по имени.
При прошлом поиске телефон уже мог обращаться к этому бесплатному серверу напрямую. На телефоне сохраняются короткие
идентификаторы до 4 000 недавно проверенных серверов и до 1 000 серверов, через которые шёл трафик. На второе место в паре
приложение сначала пробует незнакомые серверы, затем проверенные. Те, через которые уже шёл трафик, оно пропускает,
пока помнит их. Запись с изменёнными настройками может выглядеть как другой сервер.

Приложение измеряет время загрузки первых 40 КиБ страницы. Пары с более короткими ответами идут после тех, через которые
удалось загрузить все 40 КиБ. При поиске приложение сверяет страны, адреса, домены и учётные записи, сравнивает первые
16 бит адресов IPv4 или 32 бита IPv6 и исключает пары, где оба сервера стоят за Cloudflare или оба за Fastly.
Для второго сервера обязательно шифрование, которое не позволяет первому читать или подменять данные.
Приложение сохраняет до трёх пар. Если один из серверов перестаёт отвечать, оно пробует резервную пару.
Две страны появятся на экране, когда приложение сверит текущую страну выхода со страной первого сервера, записанной при поиске.

Если одна служба в один момент услышит и ваш телефон, и второй сервер, она может связать их. Поэтому, пока работает пара,
нужные самому телефону имена он узнаёт у Quad9 (`9.9.9.9`), а за именами сайтов приложение обращается к `1.1.1.1` и `8.8.8.8` через пару. Напрямую
`1.1.1.1` слышит телефон при поиске с вашим сервером и при подключении через ваш сервер на втором месте. Тогда Cloudflare
может связать ваш адрес с адресами серверов. Без обоих ответов приложение не может подтвердить, что адрес изменился.
Проверка того, не ограничивает ли сеть доступ списком разрешённых сайтов, идёт мимо серверов. Подробнее в [«Приватности»](privacy.ru.md).

Пара не нашлась? Сам на один сервер телефон не перейдёт, а спросит: **Подключиться через один сервер?** Ответ действует до
конца этого подключения, и главная страница говорит **Сейчас только один сервер**. Если включено **Всегда скрывать мой адрес**,
приложение не спрашивает, и прерванная связь остаётся закрытой, пока пара не найдётся. Если до поиска ничего не было
подключено, после неудачи VPN выключен, и страница говорит, что сайты видят ваш адрес. Если выбрать **Двойную**, когда вы
подключены без сервера, и пара не найдётся, это подключение продолжит работать, а главная страница скажет **Двойной защиты сейчас нет**.

Приложение может сначала попробовать два ваших сервера. Если ваш сервер поддерживает подходящее шифрование, он может
стать вторым. Переключатель в **Подробнее** позволяет поставить его первым. На втором месте ваш сервер видит адрес первого
сервера. При поиске несколько первых серверов могут узнать и ваш адрес, и адрес вашего сервера.
Прокси SOCKS5 или HTTP без TLS не скрывает адреса сайтов, а
Hysteria2, TUIC и WireGuard здесь не проходят через другой сервер, поэтому они могут быть только первыми. Прокси с TLS может
быть вторым, но тогда не работают звонки и игры, которым нужен UDP. Если добавить сервер, когда пара уже работает, она
продолжит работать, пока новая пара с вашим сервером не откроет страницу. Проверка, которую вы сами запускаете на странице
своих серверов, обращается к ним напрямую.

Там же можно выбрать страну первого сервера, а на главной странице — второго. **Другая пара** запускает новый
поиск. Если замены нет, на главной странице появится сообщение, что работает прежняя пара.

Чего это не даёт: сайт узнает вас, если вы войдёте в аккаунт. Провайдер видит, что вы пользуетесь VPN. Если оба сервера держит
один человек или одна компания, там могут увидеть всё: приложение сравнивает страны, адреса и имена, но две сети одного
хостинга для него разные, и доказать, кому принадлежит бесплатный сервер, нельзя. Поэтому и здесь не вводите пароли.

### Другие страницы

* **Сайт не открывается?** — выберите сайт или введите адрес и нажмите **Проверить**. Приложение
  ответит одной фразой и предложит одну кнопку. Причина — в **Подробнее**.
* **Скорость и чистота** (в **Ещё** или по нажатию на график скорости на главной) — одно нажатие, около полуминуты и до 25 МБ. Три карточки:
  скорость и на что её хватит; каким сайты видят адрес сервера, известен ли он как VPN и есть ли в чёрных списках; не идёт ли
  что-то мимо VPN. Оценок в баллах нет: если службы молчат или говорят разное, приложение так и пишет — **Не удалось узнать**.
  «Похоже на VPN» для бесплатного сервера обычно. Если карточка плохая, нажмите **Другой сервер**. Утечку внутри браузера
  (WebRTC) эта проверка не видит. Если вы подключены без сервера, приложение измерит скорость и скажет, что сайты видят ваш
  собственный адрес. Службам, которые оценивают адреса, оно его не передаёт.
* **Поделиться результатом** — после хорошей проверки. Телефон сам рисует картинку: скорость, страна сервера, чистый ли адрес,
  ссылка на проект и QR-код. Сначала вы её видите, можете убрать страну и выбрать форму, а потом отправить, сохранить в галерею
  или скопировать. Каждый, кто увидит картинку, поймёт, что у вас VPN: показывайте её там, где это для вас безопасно. Вашего
  адреса, провайдера и города на ней нет, и сама она никуда не уходит. При утечке, очень медленной скорости или без сервера кнопки нет.
  Она видна десять минут после проверки: в тексте сказано «сейчас».
* **Меня попросили проверить** — откройте присланную ссылку, выключите Wi-Fi и VPN, нажмите
  **Проверить** и отправьте ответ обратно.
* **Поделиться приложением** — покажите код или нажмите **Отправить ссылку**. Откроется страница проекта на GitHub, там
  всегда новая версия, поэтому на том телефоне нужен интернет. **GitHub не открывается?** — отправьте приложение
  файлом или раздайте по Wi-Fi. Свои серверы добавляются кнопкой **Изменить**, пароль к ним назовите лично.
* **Мне передали файл** — откройте `.pwopen` или `.pwb`.
* **Рассказать, что здесь работает** — текст без адресов и имён, сначала
  прочитайте его сами. Если вы подключены, он готов сразу: выберите оператора и нажмите **Показать текст**. На GitHub
  его отправляете вы сами, а **Поделиться** передаёт его в любое другое приложение без аккаунта.
* **О проекте** — звезда, идеи и голоса, перевод, списки, сообщение об ошибке. Всё открывается в браузере, само
  приложение ничего не публикует и не ставит. Всё, что вы делаете на GitHub, видно всем рядом с именем аккаунта. Если там, где
  вы живёте, это опасно, просто расскажите другу: приложение полностью работает и без GitHub.
* Главная страница попросит звезду один раз: в самом низу, после третьего подключения, которое продержалось минуту. Она не
  просит там, где по часовому поясу телефона публичная звезда может вам навредить. Любой ответ, и **Не сейчас** тоже, убирает просьбу навсегда. Если вы её увидели и ничего не нажали, она тоже
  больше не появится. Если приложение вам передали файлом, при первом
  подключении одна строка скажет, что новые версии и исходный код — на GitHub. До Android 13 она может появиться и
  после обычной загрузки.
* **Приложение закрылось с ошибкой** — при следующем запуске посмотрите текст, скопируйте его или нажмите **Сообщить на
  GitHub**. Откроется форма с этим текстом, отправляете её вы сами.
* **Обновление** — приложение обновляется само: раз в день и при запуске спрашивает о новой версии, по Wi-Fi скачивает её сразу.
  На Android 10 и 11 установку всегда подтверждаете вы. Подпись файла должна совпасть с подписью установленного
  приложения. Выключается на той же странице.
* **Для опытных** — всё остальное, по группам: способы подключения, сайты и реклама, серверы, обмен и пул, проверки и
  обновления. Там же прежний пул своих серверов Trojan и мобильный прокси по USB.

## Private pool: scope and checks

The rest of this page is about the older mode for your own Trojan/TLS servers.
Open it with **More → For experienced people → Your own server pool**. It has a strict
DNS check and blocks all covered traffic when that check fails. In Russian the
same path is **Ещё → Для опытных → Пул своих серверов**.

The source supports an unsigned local build (`./build.sh`, by default for arm64), an optional
[disposable test build](../native/android-vpn/README.md#build-a-disposable-test-apk)
(`org.proxyworkbench.vpn.test`, one-time key), and signed release
packaging for stable `v3.3.3+` tags (requires the owner's keystore
matching
[`certificate.sha256`](../native/android-vpn/release/certificate.sha256);
an arbitrary key is rejected; CI accepts only a real tag push by the
repository owner; see
[Android APK signing and verification](signing.md#sign-and-verify-the-android-apk)).

The [Android instrumentation check](../native/android-vpn/README.md#reproducible-android-acceptance-b28)
can prepare a matched test pair without contacting a device (requires the
build cache). Host checks verified signatures and app payload. VPN
consent, routing, failover and recovery passed on a virtual Android 13
device; the signed `v3.3.3` candidate was checked on virtual Android 13
with install and reinstall. Physical phones and cellular service remain
untested. **The pages for servers, codes, sharing and updates described above have not
run on a phone or an emulator yet.** Their logic was tested on a computer. See the
[build and device checklist](../native/android-vpn/README.md).

## Quick start: transfer and run on Android 10+ (ARM64)

1. **Prepare your server and phone.** You need your own Trojan/TLS
   server(s) (public IPv4, port 1–65535, lowercase DNS name matching the
   TLS certificate, and a 12–128 character ASCII password using letters,
   digits, hyphens or underscores), a public IPv4 DNS resolver you approve
   (reachable from your servers over TCP and UDP port 53), and an
   arm64-v8a phone running Android 10 or newer. On the computer, install
   the [pinned desktop Mihomo](vpn-distribution.md) before checking nodes.
2. **Get the app.** Download the [signed APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk)
   and its [SHA-256 checksum](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256).
   Verify the checksum and build attestation, then check the v2/v3 signature against
   `native/android-vpn/release/certificate.sha256` (see
   [Android APK signing and verification](signing.md#sign-and-verify-the-android-apk)).
   For local builds or tests, use a
   [source build](../native/android-vpn/README.md#build-and-test) or a
   [disposable test APK](../native/android-vpn/README.md#build-a-disposable-test-apk).
   Never import real credentials into a disposable test build.
3. **Export and verify from Desktop (or CLI).** In
   [Desktop](personal-nodes.md#send-approved-rows-to-workbench-vpn-for-android),
   run a node check, choose **Android pool** and enter the passed Trojan row
   numbers in import order (for example, `2,1`). **Encrypt the Android pool
   (pool.pwb)** is enabled by default. Confirm ownership, credential export,
   saving the encrypted file and broader device scope, enter a passphrase
   twice, then recheck and download `pool.pwb`. In the CLI, pass
   `--encrypt-android-pool` ([encrypted CLI export](#export-an-encrypted-pool)).
   [Plaintext TXT](#export-a-plain-text-pool) is available in Desktop after
   explicitly turning the checkbox off.
4. **Transfer privately.** Copy only `pool.pwb` to the phone over a
   private local channel. Keep the 16–128 character transfer passphrase
   separate from the file and server passwords. After import, the phone
   uses its own embedded core and needs no connection to Desktop.
5. **Import and check on the phone.** Open **More → For experienced people →
   Your own server pool**. While disconnected, tap
   **Open a file** (or **Replace the pool**), select `pool.pwb`, enter the
   passphrase and tap **Unlock** (cancel if **The open TXT…**
   appears unexpectedly). Verify each server, enter the approved DNS
   resolver IPv4 and tap **Confirm**. Delete unneeded transfer files
   and any plaintext copies. Optionally run **Check the pool without VPN** →
   **Check all** and select a passing row with **Select No. …**.
6. **Connect and verify.** Choose optional session settings if needed
   (**If the DNS check fails…**, **Mobile data only…**, or
   **Only selected apps in this session**), tap **Connect** and
   approve Android's VPN prompt. Wait for the TCP DNS check through the
   selected server to succeed. You can switch servers later with
   **Switch server** → **Switch to No. …**.
7. **Disconnect and remove data.** Tap **Disconnect** in the app or
   notification to stop retries and return to ordinary networking. To
   erase the encrypted pool and its Android Keystore key, disconnect first
   and tap **Delete the pool**.

**Limitations:**

- Exported pools contain server credentials and omit desktop destination
  restrictions: covered apps can send traffic to any destination through
  your server.
- The private pool never starts by itself, also not as an always-on VPN; stopping,
  revoking permission or killing the app can restore ordinary networking.
- Ordinary DNS exits unencrypted on port 53 between your server and
  resolver, and other apps may use their own DNS.
- A passing TCP DNS check does not verify UDP, IPv6, throughput or every
  application.
- Physical phones and cellular service remain untested (see
  [Verification scope](#verification-scope)).

## Export from Workbench

Use only [private servers and HTTPS test targets you operate](personal-nodes.md).
The desktop check uses the [pinned desktop Mihomo](vpn-distribution.md);
the phone runs its own embedded core and stores the imported pool locally.

In [Desktop](personal-nodes.md#send-approved-rows-to-workbench-vpn-for-android),
**Encrypt the Android pool (pool.pwb)** is enabled by default;
[plaintext TXT](#export-a-plain-text-pool) is available after explicitly
turning it off. The [CLI export](#export-an-encrypted-pool) requires
`--encrypt-android-pool` for `pool.pwb`; without it, the CLI saves
[plaintext TXT](#export-a-plain-text-pool). Use dedicated credentials and
a private local transfer.

For [a mix of files and subscriptions](personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop)
you can check up to eight HTTPS services that you control. Keep their order
when you export. Every selected row must pass all the services again before
Workbench creates the file. One refusal stops the export. Workbench sends
only the pool entries to the file. The service list stays on the computer.

### Export an encrypted pool

Set `DATA` to your data directory, `CONF` to the private node file,
`TARGET` to your HTTPS hostname and `OUTPUT` to a new directory in a
private folder. Preview the selected Trojan/TLS rows in import order.

```sh
proxy-workbench node-port --data "$DATA" --conf "$CONF" --target "$TARGET" \
  --android-pool 2,1 --encrypt-android-pool --output "$OUTPUT"
```

Check the rows and target, `"filename":"pool.pwb"` and `"encrypted":true`.
Set `APPROVAL` to the preview's `confirm` value and repeat within five
minutes with the same arguments.

```sh
proxy-workbench node-port --data "$DATA" --conf "$CONF" --target "$TARGET" \
  --android-pool 2,1 --encrypt-android-pool --output "$OUTPUT" --confirm "$APPROVAL" \
  --confirm-owner --confirm-credentials --confirm-device-pool
```

Enter a new, unique transfer passphrase twice at the hidden terminal
prompts. Use 16–128 printable characters, including at least one
non-space character. The exact characters and spaces matter. Keep the
phrase separate from the file and server passwords. Never put it in
the command. A missing hidden prompt or a mismatch stops the export.

After all checks pass, transfer only `$OUTPUT/pool.pwb`. Workbench
encrypts the pool in memory before staging the file. The original
`.conf` stays as it was. If you forget the phrase, export again to a
new directory. For [mixed sources](personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-from-the-cli),
add `--encrypt-android-pool` from the first `--android-pool` preview
and keep it through both approvals. Changing the format invalidates
the preview.

### Export a plain text pool

**The TXT contains readable server passwords.** In the Desktop
**Android pool** view, explicitly turn off **Encrypt the Android pool
(pool.pwb)**, then choose **Review Android pool**, confirm the three
prompts and choose **Recheck and download pool.txt**. In the CLI, omit
`--encrypt-android-pool` from both commands.

The CLI saves `$OUTPUT/pool.txt` only if all selected rows pass again.
Each line contains one `trojan://PASSWORD@IPV4:PORT?sni=DNS_NAME` entry
(optional `&security=tls` and `&type=tcp` are also accepted by the app).
Use distinct public IPv4 and port pairs, a lowercase certificate name and
12–128 ASCII letters, digits, hyphens or underscores for the password.
One to eight entries, LF or CRLF, and up to 4,096 bytes are accepted. An
incompatible row rejects the entire export. You can also prepare this
local file yourself.

## On the phone

1. Open **More → For experienced people → Your own server pool**. While
   disconnected, tap **Open a file** or **Replace the pool** and choose
   the local file. For `pool.pwb`, enter the transfer phrase and tap
   **Unlock**. If the review shows **The open TXT…** when you expected
   a protected file, cancel. Check each server and enter the public IPv4 of a
   DNS resolver you approve. It must accept TCP and UDP port 53 from your
   servers. Tap **Confirm** to replace the entire saved pool. A wrong
   phrase, a damaged protected file or **Cancel** keeps the saved pool.
   Leaving the app closes the review. Import starts no VPN or server
   check. The phone stores the approved pool under an Android Keystore
   key. Remove unneeded transfer files and plaintext copies.
2. You can [edit the saved pool](#edit-the-saved-pool) before connecting.
   Choose a server manually or [check the pool first](#check-the-pool-before-connecting).
   To allow trying the rest of the approved list after
   a failed DNS check, select **If the DNS check fails…** before
   connecting. For a [pause on every Wi-Fi network](#pause-on-wi-fi),
   also select **Mobile data only…**. By default the VPN covers
   other apps on the phone. To [choose specific apps](#choose-apps-for-one-session),
   select **Only selected apps in this session** before tapping
   **Connect**. Review the selection if enabled. Approve Android's
   VPN prompt if it appears.
   The phone checks a DNS answer through that server at startup and every
   15 minutes. No public checking service or proxy listener is required.
3. To [switch servers without disconnecting](#switch-servers-without-disconnecting),
   choose another row and tap **Switch server**, then **Switch to No. …**.
   A manual check makes one attempt. During normal operation, automatic
   recovery retries only the current server unless you approved the rest of the pool. With approval
   a failed DNS check advances through the list. If all fail, the service
   normally waits 15 minutes before trying again.
4. If the default network disappears or Android blocks or suspends it,
   the VPN keeps its routes and pauses traffic. When that network returns
   or another eligible one takes over, the app waits at least two seconds and
   checks DNS again before resuming traffic. This can end the 15-minute
   wait early. Repeated network changes trigger at most one new pass per
   minute. Your original backup choice still applies.
5. Tap **Disconnect** in the app or notification to cancel retries and
   return to ordinary networking. Restoring the network will leave the
   VPN off. To forget the encrypted pool and its key tap **Delete the pool**
   while disconnected.

The app routes both IP families for covered apps through Android's
[VpnService](https://developer.android.com/develop/connectivity/vpn) and
excludes its own UID for the encrypted transport.

### Choose apps for one session

While disconnected, select **Only selected apps in this session**.
Enter one to eight exact Android package names, separated by commas,
for example `org.example.reader, org.example.browser`. Replace these
examples with installed apps in your Android profile. Use their package
identifiers from the publisher or store listing, including the original
capitalization. Android must make each app visible to Workbench.

Tap **Connect**. Check the names, server number, DNS, network and
backup settings. **Only those apps use the VPN. All other traffic uses
ordinary networking**, including during Wi-Fi pauses and DNS checks.
An app can open a link in a different app outside the list. Tap
**Connect the selected apps** to approve this session even if Android already
remembers VPN permission. **Cancel** or leaving the preview cancels it.
The preview expires after five minutes, including time in Android's prompt.

An empty list, a duplicate, Workbench itself, a shared UID or an unavailable
app prevents startup. A changed list, pool or installation requires a new
review. A failed setup never switches to full routing. Until the VPN starts,
apps continue to use ordinary networking.

The app shows the active names. Switching servers, retries, mobile-only
pauses and network recovery keep the original selection. If Workbench
detects removal, replacement or loss of access to a selected package, it
stops forwarding and cancels retries while retaining the VPN interface.
Disconnect before changing or reinstalling selected apps. A new installation
may have a different UID outside the old VPN. Tap **Disconnect** to end
the session. The list is kept only in memory. The next connection defaults
to all other apps unless you choose a list again.

### Switch servers without disconnecting

With the VPN running and an eligible network available, select another
number and tap **Switch server**. Check the old and new numbers,
server names, addresses, DNS and session settings. **Cancel** or leaving
the app before confirmation discards the review. If the session or
network changes, review the selection again.

Tap **Switch to No. …**. The VPN keeps its existing Android interface and
both routes. It closes the old connections and blocks covered traffic
until the chosen server passes the TCP DNS check. Existing transfers
can break. Wait for **DNS works through the tunnel** next to the new
number. The pool order, mobile-only restriction and backup permission
stay the same. Normal recovery resumes after success.

**Cancel the switch** cancels a check in progress. After cancellation,
an error or a network interruption during that check, traffic stays
blocked. There is no automatic retry, backup attempt or return to the
previous server, even if the network comes back. On an eligible network
choose another row, or tap **Reconnect and check** and confirm
**Retry No. …** for one attempt on the displayed row. **Disconnect**
ends the VPN and restores ordinary networking.

### Edit the saved pool

Disconnect the VPN and close any check or USB session. Select a server
in the list. For pools with at least two entries, choose one action.

* **Move to the top** moves the selected server to the top. The other
  entries keep their order. The first row is selected by default.
* **Remove the server** removes that entry and its password from the saved
  pool on this phone, including future checks and backup attempts. This
  leaves the source file and server account unchanged. Restoring an entry
  requires a new import. To remove the last entry use **Delete the pool**.

Review the affected server, new order and unchanged DNS address. Tap
**Save** to replace the encrypted pool. **Cancel** or leaving the
app discards the preview. Each save selects the first row and clears
the app list, backup and mobile-only choices. Recheck those options as needed
and tap **Connect** separately. Editing sends no requests and starts
no VPN. Android may remember an earlier system VPN permission.

### Check the pool before connecting

1. Disconnect VPN. If you want to use mobile data only, select
   **Mobile data only…** first. Tap **Check the pool without VPN**.
   Review the server count, DNS address and network mode. Mobile data
   charges can apply.
2. Tap **Check all**. Android has ten seconds to confirm the default
   network. In mobile-only mode it must already be validated cellular data.
   The app checks at most two of your saved servers at a time. Each check
   sends one TCP DNS query for the root name servers through the selected
   Trojan/TLS server to your approved resolver. There are no retries.
3. Compare results in the saved order. Each row shows the server and
   elapsed time in milliseconds, from dispatch to completion. This includes
   local startup, TLS and DNS.
   **DNS works** means a matching answer arrived. **DNS not confirmed**
   means the path check failed. **Check failed** means the app could
   not complete the measurement. A single exchange cannot predict
   throughput or how another app will perform.
4. When all rows finish, tap any row marked **DNS works**, then
   **Select No. …**. This changes the selected row on the main screen.
   **Close** keeps the previous choice, even if you marked another row.
   If no server passed, close the report. The saved order, passwords and
   backup permission stay unchanged.
5. Tap **Connect** separately to start VPN. It checks the chosen
   server again. To make it the default for this saved pool,
   see [editing the saved pool](#edit-the-saved-pool).

Tap **Cancel** or leave the app to stop and discard the report. The
check also stops if the pool changes or the default network changes,
becomes blocked or loses eligibility. Results expire five minutes after
**Check all**, including time spent waiting for replies. Returning
to the app or network does not resume a check. The app never picks a
server or requests VPN permission during the check.

### Pause on Wi-Fi

By default the VPN follows the phone's usable default network. For one
session, select **Mobile data only…** before connecting. This
pauses the tunnel on **every Wi-Fi network**, including home and public
Wi-Fi, and on other non-cellular networks. The app does not identify
trusted networks by name. While paused, the VPN stays on and **blocks
traffic from covered apps**, including DNS. To use ordinary Wi-Fi, tap
**Disconnect**. That also cancels automatic return and clears the choice.

The app waits for Android to select and validate cellular data as the
default. It does not switch networks or change phone settings. Mobile
data charges can apply. After at least two seconds, subject to the
one-minute limit above, the app checks DNS through the chosen server.
Traffic resumes after a successful check. The backup choice is separate.
Manual retry and server changes keep the mobile restriction. Disconnect
before changing it.

## Mobile proxy over USB

**Mobile proxy over USB** is an independent foreground-only mode in
**More → For experienced people**. It lets
one client on your trusted computer reach a single HTTPS service you operate
via your phone's current mobile network. You do not need a Trojan pool.
Mobile data charges can apply. No IP rotation, tethering or root is involved.

1. Use your own unlocked Android phone and a trusted computer with current
   ADB platform-tools. Disconnect VPN first. The phone must already have
   validated mobile data as its default network. A Wi-Fi default is refused.
   Connect by USB, authorize USB debugging only for that computer and use
   `adb devices -l` to identify the USB serial. Keep wireless debugging off.
   Use a local-only ADB server and never expose the forward on the LAN.
2. Tap **Mobile proxy over USB**, enter the lowercase ASCII certificate
   name and a public IPv4 you have independently verified for that service.
   To reduce the allowance, set **Limit, KiB** (1–8192 KiB), **Time, s**
   (1–300 seconds) or both. Enter whole numbers without leading zeros.
   Leave either field empty to use its maximum. For example, enter `256`
   and `90` for 256 KiB combined over 90 seconds, including interruptions.
   Tap **Check**, review the name, address, TCP port 443 and both
   limits, then tap **Confirm and start** within five minutes.
   Keep the app open. The clock runs while the phone waits up to ten
   seconds for Android to confirm mobile data and allow the app to use it.
   Only then does the phone open a temporary port and show its number
   after `--phone-port`, followed by a fresh session
   password. Keep the password private. If confirmation times out,
   [review the service again](#after-a-mobile-interruption).
3. For one HTTPS check, use a temporary forward in
   [Desktop](#check-with-a-temporary-usb-forward-in-desktop) or
   [the CLI](#check-with-a-temporary-usb-forward) and skip the manual ADB commands below. To manage your own forward
   instead, replace `SERIAL` and `PHONE_PORT` with the USB serial and
   the port displayed on the phone.

   ```sh
   adb -s SERIAL forward tcp:0 tcp:PHONE_PORT
   ```

   ADB prints the **computer's** port. Substitute it for `PC_PORT` below
   and use your approved domain in place of `owned.example`. For a single
   check use [Desktop](#verify-a-manual-forward-in-desktop) or
   [the Workbench CLI](#verify-a-forward-from-the-computer) with the exact
   address you approved on the phone. If you need a
   standard HTTP proxy client, the example below sends Basic credentials
   to the local port. Verify the forward first. Enter the displayed
   password at the prompt and keep certificate checks enabled.

   ```sh
   curl -q --noproxy '' --proxy http://127.0.0.1:PC_PORT --proxy-basic \
     --proxy-user workbench --max-time 20 https://owned.example/
   ```

4. Tap **Stop**. If you created the forward manually, remove that
   specific forward while connected. Turn off USB debugging when done.

   ```sh
   adb -s SERIAL forward --remove tcp:PC_PORT
   ```

The phone listens only on IPv4 loopback. Other local apps could try that port.
ADB handles the USB transport. The app cannot identify a USB cable from a
loopback connection, so unplugging alone does not stop the listener. Closing
the panel, leaving the app, a default network change, blocked or suspended
mobile service or either limit ends the session and closes active
connections. Returning to the same network does not reopen the port.
Remove the old ADB forward even after the phone stops listening.

The panel shows uploaded and downloaded bytes separately and the remaining
bytes and seconds. One allowance covers both directions, including the TLS
handshake. The proxy reserves bytes before writing and keeps that charge
even if a write fails. It stops if the next block would exceed the balance.
A very small allowance may run out during setup. The carrier may count
additional traffic, including network overhead and data already in transit.

The app accepts one authenticated CONNECT at a time, checks the first TLS
ClientHello for the exact visible SNI and dials the approved IP directly.
Clients with fragmented or encrypted ClientHello are unsupported. The client
verifies the certificate. The proxy cannot inspect encrypted HTTP headers,
paths or redirects. Use a service you control and avoid shared endpoints
that route other domains internally.

### After a mobile interruption

If the mobile connection changes or fails, the phone closes the listener
and active connections. **The proxy has stopped** shows the approved name
and IPv4. It also appears after a network approval timeout or a failed
connection to the service. Remove any manual ADB forward. For a temporary
forward, let the CLI finish cleanup first.

When mobile data is back, check the service and tap
**Confirm a new session**. The phone checks the network again. If mobile
data is still unavailable, tap again when it returns. Use the displayed
phone port and new password for a fresh check on the computer. Existing
transfers cannot resume.

* **At least one lower limit** keeps both the unused bytes and the original
  deadline for this service. The review shows the remaining balance.
  Time continues to run while offline and while waiting for confirmation.
  For example, after using 96 KiB of a 256 KiB allowance, at most 160 KiB
  remain, including the next TLS handshake.
* **Both limits at their maximum** (including blank fields) give you up
  to five minutes to review the service again. Confirming authorizes a
  separate allowance of 8 MiB for five minutes.

**Cancel**, leaving the app or letting the review expire discards the
destination. After a manual stop, time limit or traffic limit, start again
from step 2. There is no automatic restart or retry on the computer.

### Check with a temporary USB forward

Complete steps 1 and 2 above. Leave the app open. Use the same trusted
platform-tools installation that ran `adb devices -l`. Its local ADB
server must already be running on `127.0.0.1:5037`. Replace the absolute
path to `adb` (`adb.exe` on Windows), the exact serial of your authorized
USB phone, the port **on the phone**, and both approved service values.

```sh
proxy-workbench trusted-networks android-usb \
  --adb /absolute/path/to/platform-tools/adb --serial SERIAL --phone-port PHONE_PORT \
  --host HOSTNAME --address PUBLIC_IPV4 --confirm-forward --confirm-owned-service
```

Enter the phone's temporary password at the hidden prompt or use
`--password-stdin` with a private pipe. Never put it on the command line.
The serial, service and port arguments can appear in the process list.
`--confirm-forward` permits the CLI to request a free computer port from
ADB without rebinding existing ports and remove that forward after the
check. `--confirm-owned-service` permits the single HTTPS request described
[below](#verify-a-forward-from-the-computer). The CLI never changes system
proxy settings or routes. ADB setup and cleanup take additional time.

Keep other tools from editing ADB forwards during the check. The CLI
checks the USB transport, serial and exact port mapping before use and
again before removal. ADB cannot combine the last check and removal into
one atomic operation. On an HTTP response, `"temporary_forward":"removed"`
confirms cleanup. A short-lived helper owns the temporary forward. It
receives the device and port information without the service credentials.
It also checks and removes its mapping after a pairing, TLS or HTTP error,
or when the CLI exits unexpectedly. Keep ADB and the phone connected
until cleanup finishes. Stop the session on the phone and disable USB
debugging when done.

If the CLI was interrupted, allow a few seconds for the helper to finish.
Cleanup can fail if the helper also stops, USB disconnects or the mapping
changes. If unsure, stop the phone session first. Inspect
`adb forward --list` and remove only a leftover forward you can positively
identify as yours using step 4. In particular, `usb_forward_unconfirmed`
and `usb_forward_cleanup_unconfirmed` mean the port might still be open.
The command never guesses a port, retries the request or switches devices.
To try again, check `adb devices -l`, approve a fresh session on the phone
and rerun the command with its new details and both confirmations.

An isolated Linux guest used ADB and Android 13 (ReDroid) over a virtual
USB controller. The CLI rejected an unknown serial and removed its own
mapping after failed pairing and forced CLI termination, preserving a
separate forward.

A second setup connected Android to a simulated cellular network inside
the guest. Android's network monitor checked a local HTTPS endpoint.
The app refused to start both offline and when the endpoint returned 503.
The CLI received HTTP 204 through the Android app before an interruption
and again after a new confirmation. The old password failed on the new
session. The panel retained the two traffic counters and the original
deadline across a new confirmation with 256 KiB and 90 seconds selected.
An interrupted download used part of the allowance, and the proxy stopped
a new download within the remaining balance. A four-second limit expired
during the offline review. The CLI removed
its temporary forwards. Losing the network,
tapping **Stop** and pressing Home each closed an active transfer.
Cancelling the new session kept the proxy off. The traffic cap cut short
a 10 MiB transfer. These checks used test certificates and no external network.
Physical USB, SIM service and carrier behavior remain untested.

### Check with a temporary USB forward in Desktop

This source-checkout option starts **off**. Run Desktop and the CLI under
the same ordinary macOS, Linux or Windows account. Open the full Desktop
app with its own local data folder. The folder must be yours and other
users must not have write access.

On **Windows** use Python 3.13 or later and a regular PowerShell window.
The profile, local AppData and platform-tools must be on fixed drives
with file permissions. Desktop checks the owner and permissions of the
profile and its instance lock. Shared profiles, junctions and mapped drives
are refused. If the profile cannot be verified, use the
[CLI check](#check-with-a-temporary-usb-forward) or
[verify a manual forward](#verify-a-manual-forward-in-desktop).

1. Complete [steps 1–2](#mobile-proxy-over-usb). Leave Android open with
   mobile data active and the existing local ADB server running. In Desktop
   open **Sources**, enable **Show VPN setup for this session** if needed
   and open **Check Android over USB**. Choose **Use a temporary USB forward**.
2. On this computer, in a private terminal, replace `PROFILE` with the
   absolute path of the running Desktop data folder. Use the absolute path
   of your trusted local platform-tools executable and its independently
   verified SHA-256 (64 lowercase hexadecimal characters). Use a regular
   executable file without symbolic links, hard links or group/other write
   access. Substitute the exact USB serial, **phone** port and the service
   you approved on the phone. These arguments can appear in process lists
   and shell history.

   **macOS or Linux**

   ```sh
   proxy-workbench trusted-networks android-usb \
     --allow-desktop-once "/absolute/path/to/PROFILE" \
     --adb "/absolute/path/to/platform-tools/adb" --adb-sha256 SHA256 \
     --serial SERIAL --phone-port PHONE_PORT --host HOSTNAME --address PUBLIC_IPV4 \
     --confirm-forward --confirm-owned-service
   ```

   **Windows PowerShell**

   Check three files against a trusted copy of the same platform-tools
   release. Replace `EXE_SHA256`, `WINAPI_SHA256` and `WINUSBAPI_SHA256`
   with the separate SHA-256 values for `adb.exe`, `AdbWinApi.dll` and
   `AdbWinUsbApi.dll`, respectively. Keep the two DLLs beside `adb.exe`.
   Use the actual profile path in place of `PROFILE`.

   ```powershell
   proxy-workbench trusted-networks android-usb `
     --allow-desktop-once "PROFILE" --adb "C:\platform-tools\adb.exe" `
     --adb-sha256 EXE_SHA256 --adb-winapi-sha256 WINAPI_SHA256 `
     --adb-winusbapi-sha256 WINUSBAPI_SHA256 --serial SERIAL --phone-port PHONE_PORT `
     --host HOSTNAME --address PUBLIC_IPV4 --confirm-forward --confirm-owned-service
   ```

3. The command verifies the files and prints a private 32-character
   `desktop_code`. It runs no ADB command and needs no phone password.
   In Desktop enter that code, the same hostname and IPv4, and the
   43-character password shown on Android. Keep both secrets out of logs
   and command lines. Select **Check once** within five minutes of issuing
   the code, while the phone session is still valid.
4. Confirm the temporary forward only if the displayed phone port matches.
   Then verify your service name and public IPv4 and approve **one**
   HTTPS `HEAD /` on port 443. Declining either prompt spends the reviewed
   code without starting ADB. A fresh code replaces the previous approval.
   Restarting Desktop, letting a code expire or changing a tool file
   requires a fresh approval.
5. The guard verifies each SHA-256 again while making a private copy.
   On Windows it copies only the three approved files and keeps them
   locked against writes and removal while running ADB. It verifies
   the physical USB transport and allocates its own local port.
   Desktop shows the HTTP result and elapsed time after cleanup. **Temporary
   forward removed** confirms removal. **Cancel** requests cancellation,
   which may arrive after the service received the request. Wait for
   cleanup and stop the phone session. Turn off USB debugging when done.

The local profile holds at most one encrypted approval in
`.android-usb.once`. A successful review consumes it. An unused expired
record may remain until replaced. Neither secret is saved in the profile.
The page cannot choose the executable, DLLs, serial or port. The check uses the
[same pairing, TLS and redirect rules](#verify-a-forward-from-the-computer)
as the CLI. There are no automatic checks or retries.

If cleanup is uncertain or Desktop closes during a check, stop Android's
session, wait a few seconds and inspect `adb forward --list`. Remove only
your own leftover mapping as in step 4 of the USB setup. If you need to
retry, recheck the cable, local ADB server, USB authorization, phone limits
and service details. Use a new code and the current phone password.

[Desktop tests](../tests/test_android_usb_desktop179.py) use Chrome, a
simulated ADB executable and loopback TLS. The
[Windows tests](../tests/test_android_usb_windows180.py) exercise the
CLI, Desktop and guard with simulated ADB responses and a loopback phone.
The Windows file and permission checks were exercised in simulation only.
The native Windows tests, physical USB, real Windows ADB and carrier
service remain unverified.

### Verify a manual forward in Desktop

1. Complete steps 1–3 of [Mobile proxy over USB](#mobile-proxy-over-usb)
   through the manual forward. Wait for the phone to display its password.
   Only Android checks that the default network is validated cellular data.
   If no password appears, check the phone's network and session limits.
2. In **Sources**, choose **Show VPN setup for this session** if needed.
   Confirm the reload and open **Check Android over USB**. Enter the
   **computer's** port printed by ADB, the same lowercase HTTPS hostname
   and public IPv4 approved on the phone, and its 43-character session
   password. Never use another local service's port. Desktop cannot
   inspect ADB mappings.
3. Choose **Check once**. Compare the displayed loopback port, destination
   name and address. Confirm only your own forward and service within
   five minutes. Declining clears the password without contacting the
   forward. Approval sends the password to the local Desktop process
   for one attempt. Desktop clears the field and does not save it.
4. Desktop connects to the selected port on `127.0.0.1` using the same
   pairing and certificate checks as the [CLI](#verify-a-forward-from-the-computer).
   It sends one HTTPS `HEAD /` with a 20-second network deadline. No
   redirects or retries. **HTTPS available** means a 2xx response. Other
   HTTP codes show that the service replied. Both include elapsed time.
5. **Cancel** asks Desktop to close the connection. A request may already
   have reached your service. **Always complete step 4 of the USB setup**
   to stop the phone session and remove your manual forward, including
   after cancellation, closing Desktop or an error.

If the local port is unavailable, verify the USB forward. A pairing
failure means Desktop could not authenticate the phone session. Check
the port, name, address and current password. If TLS fails after pairing,
check the mobile connection, limits and service. For a certificate error,
verify the hostname and certificate chain. If HTTP fails after TLS, check
that your service answers `HEAD /` with a valid HTTP/1.x response.
[After an interruption](#after-a-mobile-interruption), approve a fresh
session and create a new forward before checking again.

The [Desktop test](../tests/test_android_usb_desktop169.py) used Chrome,
a loopback phone fixture and a temporary certificate. It did not use a
physical phone, ADB or a carrier network.

### Verify a forward from the computer

For a manual forward from step 3, use the **computer's** local port and your own approved
hostname and IPv4. Replace all three placeholders. Use the current
Android and CLI builds together.

```sh
proxy-workbench trusted-networks android-usb --port PC_PORT \
  --host HOSTNAME --address PUBLIC_IPV4 --confirm-owned-service
```

Enter the temporary password shown by the active Android session when
prompted. For automation, supply one line through a private pipe with
`--password-stdin`. Keep the password out of commands, logs and files.
The hostname and IP in the arguments can appear in the process list.

This command connects only to `127.0.0.1`. The CLI and the phone prove
knowledge of the session password using separate HMAC-SHA256 challenges
bound to the approved name and IP. The CLI never sends the password,
never falls back to Basic authentication, and never opens its own
connection to the destination. An incorrect password, hostname, IP
or incompatible listener can produce `usb_pairing_failed`. Check the
forward and the session details on the phone before trying again.

After pairing, the client verifies the service certificate and sends
one HTTPS `HEAD /` over the tunnel. The total network deadline is
20 seconds. There is no redirect or automatic retry. The JSON prints
the HTTP status and elapsed milliseconds on an HTTP response. Exit 0
means 2xx, exit 1 means another final status and exit 3 means the check
was refused or could not complete. A certificate failure does not
authorize disabling TLS verification. This tests an existing forward.
Finish with step 4 even if the command fails.

The Java listener and Python client exchanged an authenticated HEAD
with a local TLS fixture. Wrong names, passwords, pins and untrusted
certificates were refused. No physical USB or cellular interface was
involved in that check.

## Verification scope

The [CLI and JVM transfer test](../tests/test_androidpool160.py) used
simulated node checks and a Unicode passphrase. The Java reader rejected
the wrong phrase, edits to the header, ciphertext or tag, invalid sizes
and duplicate rows. On an isolated Android 13 guest without a network
adapter, a test build imported a protected CLI file through a content URI.
A wrong phrase and a cancelled review left the previous encrypted bytes
unchanged. Confirmation replaced the saved credentials. A test supplied
the document in place of the system picker. Physical phones remain untested.

A Linux ARM64 guest without an external adapter ran Workbench with two
test servers. The CLI refused missing permissions, rejected a reordered
selection and issued no pool after an HTTP 429. After two 204 replies,
the private file was written with mode 0600. The Android Java parser
read the same bytes and found two servers. The [Desktop scenario](../tests/test_androidpool219.py)
checked the download in Chrome using simulated measurements.

A later run used a file and an HTTPS subscription with one shared node.
The CLI required fresh approvals, checked both selected rows again and
exported them in the requested order. The Android Java parser read both.
In a Linux ARM64 guest the same Go source checked DNS before opening a
TUN. Both test servers passed. Cancellation before socket approval and
an invalid test credential produced no successful result. With a TUN,
each server then carried HTTPS 204. The guest used a Linux socket binding
in place of Android's network callback and binding API.

A disposable ARM64 test build was installed and launched in an isolated
ReDroid Android 13 system (API 33). The [device check](../native/android-vpn/README.md#reproducible-android-acceptance-b28)
passed import, duplicate rejection, recreation, pool changes, selection
errors, cancellation in the system VPN dialog and deletion. The app used
Android Keystore, which kept the AES key non-exportable. The test supplied
a document directly instead of interacting with a file picker. It did not
exercise a physical phone or establish hardware-backed key protection.

The JVM pool test covered removal, promotion, rejected edits, credential
redaction in previews, backup order and all combinations of successful
rows for one to eight servers. Simulated replies arrived out of order.
The test checked the two-worker limit, elapsed times, cancellation,
expiration and selection of any successful row after the pass. Local Go
tests exercised the descriptor-free request, configuration without TUN
and encrypted DNS on loopback. The Android connection is assessed separately from these core tests.

An isolated Android 13 guest without a network adapter ran the test APK.
It rejected a pool check while offline. Cancelling and recreating the
screen left the encrypted pool intact. A separate lab build simulated
network approval and delayed worker replies. It demonstrated the second
server finishing first, selection only after both replies, closing
without applying a choice, and rejection of stale replies and a changed
pool. These UI checks did not measure real network latency or test
parallel connections on a phone.

JVM tests covered app selection, both routing modes, stale approval,
partial setup failures, removal during recovery and retention through a
network change and server switch. Package broadcast delivery still
requires testing when an app is removed or replaced on a phone.

On the same isolated Android 13 system, two test apps with separate UIDs
sent TCP and UDP over IPv4 and IPv6 and made DNS requests. The probes
reached the first approved server, stayed on it after a cancelled switch,
then reached the second after confirmation. A failed TLS identity check
blocked traffic and DNS until a manual return to the first server. With
only one app selected, the other app used the test network directly.
A mobile-only session on Ethernet also blocked the selected app while
the other continued to work. These checks used a private network without
internet access. They do not cover a carrier network or a physical phone.

On loss and return of the isolated Ethernet connection, Android assigned
a new network ID. The app kept the same TUN interface and both default
routes. It repeated the DNS check and both apps resumed over the approved
server without a restart. After explicit backup approval, a bad server
certificate on startup led to a working backup. Disconnecting restored
direct access for both apps.

The [combined Android network check](../native/android-vpn/tests/guest/README.md)
ran 26 sets of probes. Twenty-three reached their expected route and
three were blocked. During a failed server check, neither client had a
direct exit. Four outstanding DNS queries reached the approved server
after recovery. A timeout does not guarantee the system discarded the
pending packet. The ReDroid userdebug image has different security
settings from a production phone.

The JVM recovery test simulated a return to the same network, a change
during the retry wait, repeated network changes, stale worker results,
Wi-Fi pauses, loss of cellular validation and a stop with a retry pending.
It also exercised manual changes, stale confirmations, cancellation,
failure without retries and backup permission after a successful switch.
The Android test checked new flows after switching. Existing open
connections and behavior on physical devices require separate checks.
A loopback test checked that the core waits for socket approval and refuses
a closed control channel. Cellular socket binding for the VPN engine
and Wi-Fi transitions on Android remain untested. The unsigned arm64 APK and the separate
`org.proxyworkbench.vpn.test` build both compiled locally. The latter
passed v2 and v3 signature verification with a disposable test key.

The app's Go core was also compiled for Linux ARM64 and given a real TUN
descriptor over a Unix socket. Both approved servers delivered HTTPS over IPv4 and IPv6,
DNS over TCP and UDP, and a QUIC transfer. The isolated link recorded
238 packets with no unexpected egress and no capture drops. The wrong password failed the DNS check and did not reach the
service. Closing the control channel stopped the child. These Linux tests cover the shared code. Android service startup,
background recovery and device routing have separate acceptance criteria.
