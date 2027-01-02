---
layout: guide
lang: en
title: "Open blocked sites on an Android phone"
description: "Install one app and press one button. You need no computer and no account."
entrance: open
order: 2
---

# Open blocked sites on an Android phone

[Русский](phone-android.ru.md)

The phone has its own free app, Workbench VPN. You need no computer and no account. It is made for phones and [tablets](tablet.md) with Android 8 or later.

**The button you need: Connect**

## What to do

1. On the phone, open the [download page](https://proxyworkbench.com/download.html#android) and tap the Android file, `.apk`. Take it only from there, never from a chat. The main file (`ARM64`) fits almost every phone. It does not install? See [what to do](#does-not-install).
2. Open the file. Android asks whether your browser may install apps. Allow it and tap **Install**.
3. Open **Workbench VPN**, tap **Get started**, then **Connect**. The app tells you about the servers of strangers: tap **Got it, connect**. If you do not want your sites to go through them, tap **Without strangers’ servers** instead.
4. Android warns that the app can monitor your traffic. It says so about every VPN app, because all traffic goes through it. The owner of a free server can see which sites you open. If that is fine for you, agree.
5. When you see **Connected**, open the site that did not open before.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="260">

**One thing to know.** Free servers belong to strangers, and the owner can see which sites you open. Sites and video are fine, passwords and the bank are better without them. When the app uses a way without a server, your internet provider still sees which sites you open.

## What else the app can do

<p><img src="../assets/screenshots/open/android-countries.webp" alt="The page Countries: Fastest and the list, bars show how fast each country answers" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="The page My own server or proxy with the button Check and connect" width="260"></p>

- **Another country.** Tap **Countries** at the bottom and choose. At the start it is **Fastest**. [More about it](choose-country.md)
- **Do not connect through some countries.** Open **Countries**, then **Do not connect through…**, and turn on the ones you do not want. [More about it](#leave-countries-out)
- **Back to the previous server.** You changed the server and it got worse? For two minutes the main page and the notification offer **Back to the previous server**. The app checks that server first, and your connection stays until it answers.
- **What for.** Tap **What for: everything** below the country on the main page and choose **Everything**, **Video** (faster servers first), **Calls** (a steady voice), **Games** (the quickest answer) or **AI** (the services from **For AI services**). The app compares several servers. On mobile data the speed check for video, at most 1 MB for each server, waits for your tap. Your choice stays when the app changes the server. If nothing fits, it connects as usual and says so.
- **Is this server any good?** Tap **More**, then **Speed and cleanliness** and **Check**. [What the words mean](check-connection.md)
- **What opens through this server.** Tap **More**, then **What opens**. The app checks YouTube, Telegram, Instagram, AI services and others. Tap one that did not open, and it looks for a server that opens it.
- **Share a site that does not open.** In the browser tap **Share** and choose **Workbench VPN**. [More about it](#share-a-site)
- **What happened.** Tap **More**, then **What happened**, to see connections, changes of server and of network. [More about it](#what-happened)
- **Traffic.** Tap **More**, then **Traffic**, to see how much went through the VPN in a day, a week and a month, and to set your own limit. [More about it](#traffic)
- **Protection.** Tap **More**, then **Protection**. Choose **Standard** (one server), **Sealed** (a server with Cloudflare WARP behind it, so the server owner does not see your sites and Cloudflare does not see your address) or **Double** (two servers in two countries). [More about it](../vpn/double-protection.md)
- **Networks where only approved sites open.** Tap **More**, then **Closed networks**. You see whether this is such a network and whether the reserve of servers is ready. [More about it](allowed-sites-only.md)
- **Give the VPN to a TV or console.** While you are connected through a server, tap **Give the VPN to a TV** on the main page (or **More**, then **Share the VPN**) to lend the phone VPN over Wi-Fi or your hotspot to a PlayStation, Switch, laptop, tablet or TV with a proxy menu. [Why a regular hotspot skips the VPN](android-hotspot-vpn.md) · [More about it](tv-console-router.md)
- **Keep the bank outside.** Tap **More**, then **Which apps use the VPN**, and turn the bank off in the list. All apps of the phone are there, and the search finds them by name.
- **Android Auto, messages, Wi-Fi calls and payments.** They often break with a VPN on. After connecting, the main page asks once whether to let them past the VPN: tap **Let past the VPN**. With **Only blocked ones** they go past it by themselves. [What exactly and when](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Games and calls.** Tap **More**, then **Games and calls**. You see the server response time and lost packets for calls and games, can search for a server with lower delay and fewer losses, and let only a chosen game use the VPN. A VPN seldom lowers ping; it helps when a game or its servers are blocked.
- **Your own proxy.** Tap **More**, then **My own server or proxy**. Paste the line from the seller and tap **Check and connect**. [More about it](own-proxy.md)
- **ChatGPT and other AI services.** Tap **More**, then **For AI services**. Choose the ones you need, and the app looks for a server that they accept. [More about it](ai-services.md)
- **Turn on by itself.** Tap **More**, then **Turn on automatically**. The page shows three steps in the Android settings.
- **Turn on in a strange Wi-Fi.** In **More → Turn on automatically → Turn on in a strange Wi-Fi** (off by default), the VPN connects by itself in every Wi-Fi not marked **This is home**, using your last country, protection and sites. Mobile networks have their own switch. Networks are recognised without location permission or Wi-Fi names, so mark **This is home** again if you change your router. A VPN turned off by hand stays off until the network changes, and a Wi-Fi with a sign-in page waits until you sign in. While the app is closed, Android always-on VPN is more reliable; without battery limits it can also start in the background, and if Android blocks that, a notification with one **Connect** button appears.
- **Pause and auto turn off.** While connected, tap **Pause** to turn the VPN off for 5 minutes, 15 minutes or 1 hour and bring it back automatically, or choose **Turn off in an hour**.
- **Notification buttons.** While connected, the notification has **Disconnect**, **Another server** and **Pause** (15 minutes). For two minutes after you change the server, **Back to the previous server** stands in the place of **Pause**. On a locked phone **Disconnect**, **Pause** and **Back to the previous server** need your PIN or fingerprint (Android 12 and newer).
- **Home screen widget.** Add the 2x1 button from **More → Turn on automatically → Put a button on the home screen** to see the state and turn the VPN on or off.
- **Recent countries.** On the main page, tap one of the last three country flags to connect there; long press to remove them.
- **Give the app to someone near you.** Tap **More**, then **Share the app**. The code needs internet on the other phone. Without internet tap **GitHub does not open?** on the same page, then **Share over Wi-Fi** or **Send as a file**.
- **Move to another phone.** Tap **More**, then **Move to another phone** (or **I already have this app** on the first page of a new install). See below.
- **Always hide your address.** Tap **More → For experienced people → Which sites use the VPN**, and turn on **Always hide my address**. Sites then open only through a server. If Android closes the app by itself, they see your address again. **Block connections without VPN** in the VPN settings of Android prevents that.
- **Is everything all right.** Tap **More → Help → Is everything all right** to check the phone, the network and the app in one tap and to copy a report without personal data. [More about it](it-does-not-work.md#is-everything-all-right)
- **Get new versions.** The app updates itself. Sometimes Android asks you to confirm. Everything about it is under **More → For experienced people → Update** (and **More → Update** when an update is ready).
- **Free proxies for another app.** Tap **More**, then **Free proxies**. [More about it](find-free-proxies.md#on-an-android-phone)
- **An app that does not stand out.** Under **More → An app that does not stand out** you can pick a neutral sign and name on the home screen (Calculator, Notes, Weather or Clock), turn on a lock with your phone PIN, pattern, fingerprint or face, or tap **Erase everything** to delete saved data and close the app. Android still keeps the real name in Android settings, in the Quick Settings tile and widget pickers, the VPN sign in the status bar while connected, and the system notice Android requires.
- **Your language.** The app speaks 24 languages and follows the phone. **More → Language and theme** changes only the app.

**After the installation.** Take the permission from step 2 back: in the phone settings, search for “unknown apps”, choose your browser and turn it off.

**What the app may do.** Camera: only to scan a code, and Android asks first. Phone lock: only when you turn on the app lock. Install apps: only its own updates. It does not ask for contacts, location, files or messages.

Open **More → Phone → Phone settings**. Each option can be turned off here.

- **Simple view** leaves one big button. Tap **All features** to return.
- **Remember a server for each network** tries the last working server first. Turning it off clears the saved choices.
- Under **On the road**, check the list before allowing **Maps and music outside the VPN**. These apps see your IP. Leave the switch off to keep your usual rules. Stronger protection takes priority.
- **Save mobile data** delays automatic updates until Wi-Fi. Tap **Update server lists now** to check immediately.
- For Tasker, first approve VPN access in Android, then turn on **Allow Tasker to control the VPN** and copy the code before leaving the screen. Turn the option off to revoke access.

<a id="share-a-site"></a>

## Share a site that does not open

1. In the browser open the menu, tap **Share** and choose **Workbench VPN**. You can share a link from a chat the same way.
2. Choose what to do:
   - **Find out why it does not open** checks the site and your network in a few seconds.
   - **Find a server that opens it** looks for a server through which the site opens. Your present connection stays until one is found.
   - **This is a list of servers** loads servers, if somebody sent you an address of a list and not of a site.

Nothing starts before you choose. For the check and the search the app uses only the name of the site, such as `example.org`. The rest of the address, which may hold your personal data, is not used or saved.

If you let banks and payments go past servers of strangers, the page says so for such a site: another server would change nothing.

<a id="leave-countries-out"></a>

## Do not connect through some countries

Open **Countries**, tap **Do not connect through…** and turn on the countries you do not want. The search field finds every country. This counts for the fastest server, for another server, for a change of the address by itself, for two servers in a row, for games and for AI services.

- Some servers do not say where they are. If sites then see one of these countries, the app looks for another server at once.
- If nobody else answers, your connection stays as it is, and the main page says so. Tap **Change countries** or **Try again**.
- A server or a country that you pick yourself counts more. Before you choose a country from the list, the app asks whether to allow it again.
- Tor chooses its countries on its own, and without a server there is no country to choose.

<a id="what-happened"></a>

## What happened

**More → What happened** lists connections, changes of server with the reason, changes of network, pauses, the time when the internet was closed, and moments when sites saw the address of your phone. There are no sites, addresses or names of servers and networks in it.

By itself the list disappears when the app closes. **Keep for 7 days** saves it on the phone, and it never leaves the phone. **Erase** deletes it at once, and so does **Erase everything**. While the app has a neutral sign and name, it keeps no list at all.

<a id="traffic"></a>

## Traffic and your own limit

**More → Traffic** shows today, the last 7 days and the month, mobile data apart from Wi-Fi, and the last two months by days. Only what went through this app is counted. What goes past the VPN is not here, so your operator may count more.

Turn on **Tell me about my limit**, choose the gigabytes and the day on which your month begins. You get a notice at 80 and at 100 percent. The app switches nothing off. If Android shows no notifications of the app, this page says so and opens its settings. By default only mobile data counts.

## Move to another phone

One step moves your own servers with their names, your chosen country, the countries you left out and protection level, starred and hidden servers, app and site rules, rotation, language and theme. Public lists, check results, logs, the list **What happened**, traffic and device registrations (including Cloudflare) stay on the old phone.

1. On the old phone, open **More → Move to another phone** (also in **More → Help**), tap **Send from this phone**, and choose **Code on screen**, **File** or **Over Wi-Fi without internet**. The app makes up a one-time phrase and shows it once.
2. On the new phone, tap **I already have this app** on the first page (or open **More → Move to another phone → Bring to this phone**), then scan the code or open the file and enter the phrase.
3. Read what will arrive, then choose **Replace everything on this phone** or **Add to what is here**. Nothing connects by itself after the move.

Never send the file together with its phrase. An older phone app refuses newer move codes politely. The same `.pwopen` file can also be opened on the computer program: it imports your own servers and leaves phone settings out without an error.

<a id="does-not-install"></a>

## The file does not install

Look at what the phone says.

- **“There was a problem parsing the package.”** Most often the phone is too old. Open **Settings**, then **About phone**: Android 8 or later is needed. The app will not run on an older one, but the phone can [go through a computer](tv-console-router.md). If the Android version is fine, the download is incomplete: delete the file and download it again.
- **“App not installed as app isn’t compatible with your phone.”** This is the wrong file. On the [download page](https://proxyworkbench.com/download.html#android) tap the big button: that file fits nearly every phone. If it does not install either, and the phone is old or it is a TV box, open the other files below the button and take `ARMv7`. A Chromebook or an emulator needs `x86-64`.
- **“App not installed as package conflicts with an existing package.”** The phone already has a Workbench VPN from another place. Remove it and install the file from our page.
- **A Samsung phone does not let you install or update.** Its protection Auto Blocker is in the way. Open **Settings**, then **Security and privacy**, then **Auto Blocker**. Turn it off, install the app, and turn it on again.
- **The phone says that this source may not install apps.** Tap **Settings** in that message and allow the browser to install. Afterwards take the permission back.
- **The phone makes you wait or blocks an app from outside the store.** You can [install on the phone by cable](#by-cable) from Proxy Workbench on a computer over USB.
- **Out of space.** Free at least 200 MB.

Nothing helped? [Write to us](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): the phone model, the Android version and the words on the screen.

<a id="by-cable"></a>

## Install on the phone by cable

Google introduced [Android Developer Verification](https://developer.android.com/developer-verification) (initial rollout in 2026 in select regions, expanding globally in 2027). When Android asks to verify an `.apk` from outside Google Play, you have two choices:

1. If Android offers the advanced installation flow for unverified apps, complete the one-time setup in Developer options (including its waiting period) and install the `.apk` from our download page. Always check SHA-256 there, and never turn off malware warnings.
2. To install over a USB cable from a computer without that waiting period, follow the steps below. Google keeps `adb` USB installation available as before.

In Proxy Workbench on your computer, open **All ways and settings → Connect a phone, a TV, a console or a router → Android phone**, then press **Install on the phone by cable**. The card watches the phone and shows which step you are on.

1. **Connect the phone with the cable.** Use a USB cable that carries data, not only power.
2. **Turn on USB debugging.**
   - **Android:** **Settings → About phone** → tap **Build number** 7 times → go back to **Settings → System → Developer options** → turn on **USB debugging**.
   - **Samsung:** **Settings → About phone → Software information** → tap **Build number** 7 times, then **Developer options → USB debugging** (turn off **Auto Blocker** in **Security and privacy** if Samsung blocks the install).
   - **Xiaomi:** **Settings → About phone** → tap **OS version** 7 times, then **Additional settings → Developer options** → turn on **USB debugging** and **Install via USB**.
3. **Allow this computer on the phone.** Unlock the screen and tap **Allow** when the phone asks about USB debugging.
4. **Press Install.** The program asks the phone for its processor kind, downloads the matching release APK only after you press the button, and checks both SHA-256 and the signing certificate of the project.

If the computer does not have Android Platform Tools (`adb`), the card shows the official Google link ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Download the ZIP, unpack it in your **Downloads** folder so that `platform-tools` is inside it, and press **Check again** (or put `platform-tools` in the standard Android SDK folder: `%USERPROFILE%\AppData\Local\Android\Sdk\` on Windows, `~/Library/Android/sdk/` on macOS, `~/Android/Sdk/` on Linux). The program never downloads `adb` silently.

The phone needs Android 8 or later. If the same or a newer version is already installed, the card says so. A copy signed by someone else is never removed automatically. After the app installs and opens on the phone, turn **USB debugging** off again in **Developer options**.

## If it did not work

- **The phone warns about the file.** “Unknown developer” is usual for an app from outside the store. If the phone names a virus or calls the app harmful, stop and do not turn the protection off.
- **“Couldn’t connect yet”.** Tap **Try again**. If the button **Choose another network** is there, try that.
- **One site does not open.** Tap **More**, then **A site does not open?** Type its address.
- **Another VPN is on.** Android allows only one. Turn the other one off.
- **Android Auto does not start, or RCS chats and Wi-Fi calls do not arrive.** Tap **More**, then **Which apps use the VPN**, and turn off **Android Auto** or **SMS, RCS chats and Wi-Fi calls** above the list. [More about it](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay or a bank asks for more proof or locks the account.** Do not sign in there through a free server. Turn on [**Banks, payments and seller accounts**](../phone/phone-extras.md#banks-payments-and-seller-accounts), and these sites go past it.
- **An app is missing from the list.** Turn on **Show system apps** above it or type the name. [More about it](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Only a few sites open, such as banks.** Read [Only approved sites open](allowed-sites-only.md).

## For experienced people

- **Change the address by itself.** In **More → For experienced people → Change the address by itself**, pick every 10, 30 or 60 minutes; the app looks for another server beside the connection and switches only when it works.
- **Your own server.** The field in **More → My own server or proxy** takes its links too, such as `vless://…`. [Your own server](i-have-a-key.md)
- **Your servers from the computer.** On the computer, press **All ways and settings**, then **Connect a phone, a TV, a console or a router**, choose **Android** and point the camera at the code: it brings the app. Press **The app is installed**. Scan the next code, with your servers, in the app itself: **More → My own server or proxy → Scan a QR code**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
