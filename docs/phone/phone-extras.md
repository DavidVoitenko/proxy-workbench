# Workbench VPN on Android: useful extras

[Русский](phone-extras.ru.md)

These functions are in the Android app after version 4.0.0 and none of them is needed to connect. [The first steps](../start/phone-android.md) are on another page.

## A button in the quick settings

One tap turns the VPN on and off without opening the app.

1. Open **More → Turn on automatically**.
2. Tap **Add a quick settings button** and agree. Before Android 13 the app shows two steps for your finger instead.

The button is lit only after a page has really opened through the connection. On Android 9 and newer, its second line says what is going on: the country that sites see (or **Connected** while the country is not known yet or in pool mode), **Finding a server…**, **No server**, **No network**, **Couldn’t connect** or **Off**.

- The button starts your last choice. If its server is silent, the app looks for another one, as after a press in the app.
- If the app still has to ask you something, or another VPN is on, the tap opens the app.
- On a locked phone the button turns the VPN on at once. Turning it off needs your PIN or fingerprint.
- Some phones remove such buttons by themselves. Add it again on the same page.

## Sites without the VPN

A bank, a shop or an office site may refuse visitors from abroad. Send only this site past the VPN and leave the rest protected.

1. Open **More → For experienced people → Which sites use the VPN → More details**.
2. Write the address under **Without the VPN, directly**, one per line, and tap **Save**. `bank.example` covers `www.bank.example` too.

There is a shorter way: check the site under **A site does not open?** while you are connected. If the server in use cannot open it, the page also offers **Open it without the VPN**.

- These sites see your real address. The main page says so: “except the ones you chose”.
- **Always hide my address** is stronger. While it is on, the list waits and all sites go through the server.
- A site is in one list only. If you write it into the other one, it moves there.
- To send a whole app past the VPN, use **Which apps use the VPN**.

## Android Auto, messages and Wi-Fi calls

Android Auto does not start when its connection is a VPN. RCS chats, calls over Wi-Fi and the voicemail of an operator often fail too, because they expect the usual address of the phone. So the app, after version 4.2.0, can let exactly these parts go past the VPN, and the rest stays in it.

Open **More → Which apps use the VPN**. Above the list stand the lines **Android Auto** and **SMS, RCS chats and Wi-Fi calls**, if your phone has them. As everywhere on this page, a switch that is on sends the line through the VPN, and one that is off lets it past.

What happens before you decide anything:

| Your choice | What happens | Why |
| --- | --- | --- |
| **Only blocked ones** | They go past the VPN by themselves | In this mode most sites see your usual address anyway |
| **All sites**, the usual choice | They stay in the VPN, and the main page asks once: **Let past the VPN** or **No, keep it in the VPN** | The app tells you that sites see the server and not you, so only you can make an exception |
| **Sealed**, **Double** or **Always hide my address** | They stay in the VPN. The page of the apps says what may not work and makes an exception only after a question | You have chosen that your address stays hidden |
| **Block connections without VPN** in Android | They stay in the VPN, whatever you have chosen | Android closes everything outside the VPN then, so there they would have no internet at all |

- After your yes the main page says **Your address is not hidden in every app**, because these parts show it. The sites in your browser still see the server.
- When you turn on a stronger choice later, whatever went past comes back at once. Your earlier yes waits until you turn that choice off. An exception that you allow under **Sealed**, **Double** or **Always hide my address** holds for that choice only. When you turn it off, or turn on another one, the exception waits as well, and the app asks again.
- Only parts of the phone are meant: Android Auto, the telephony, Google Messages and Carrier Services, the apps for SMS and calls that came with the phone, the services for Wi-Fi calls and voicemail. Browsers and messengers never go past the VPN this way.
- Android Auto still does not start? Look whether **Block connections without VPN** is on in the VPN settings of Android. With it Android Auto has no connection outside the VPN and refuses the one inside. Turn it off for the trip, open Workbench VPN for a moment so that it takes the change over, and connect the phone to the car again.

## Banks, payments and seller accounts

With a free server your visit comes from a new country every time. PayPal, Wise, Stripe, eBay, Etsy, Amazon Seller Central, Upwork, Fiverr and banks may take that for a theft and lock the account. The switch **Banks, payments and seller accounts** sends them past other people’s servers. It is in **More → For experienced people → Which sites use the VPN** and on the page **How safe is it?**, which opens from the warning on the main page.

- With **Only blocked ones** it is on from the start. With **All sites** the main page offers it together with the question above. With **Sealed** and **Double** it is off until you turn it on. With **Always hide my address** it waits, and these sites go through the server.
- It counts only while a server of a stranger is in use. Your own server carries these sites as before.
- They then see your usual address, and your internet provider sees that you open them.
- The list is in the app, and nothing is downloaded. [All names](../vpn/finance-domain-sources.md). Your bank is not there? Write it under **Without the VPN, directly**, as described above. A site that you write under **Always through the server** goes through the server.

## An app is not in the list

**Which apps use the VPN** has every app of the phone that can use the internet. At first you see those with an icon and those that you have installed yourself. **Show system apps** above the list adds the parts of the phone. The search looks through all of them, also when that switch is off, and it takes a package name too.

- Up to version 4.2.0 the app saw only apps with an icon on the start screen. Android hides all others until an app says in advance whom it is looking for. No new permission was needed, and the names of your apps stay on the phone.
- Apps of a work profile or of a second space are not there. Android gives every profile a VPN setting of its own, so install Workbench VPN in that profile as well.
- “This app cannot stay outside the VPN” means that Android runs it under one number with other parts of the system, and they would all go past the VPN with it.

## What Android sends past every VPN

Some traffic comes from Android itself and not from an app. No VPN app can stop all of it, so here is what is known and who can do something about it.

| What | What this app does | What only Android or you can do |
| --- | --- | --- |
| **The check for internet.** In every new network Android asks a server of Google or of the maker of the phone. The server sees your address, but no sites | Nothing. The check goes past every VPN, [also with **Block connections without VPN**](https://mullvad.net/en/blog/2022/10/10/android-leaks-connectivity-check-traffic) | It can be turned off only from a computer, with the developer tools of Android |
| **Names of sites while a VPN reconnects.** For a moment the network could hear which sites the phone looks for | It always gives Android an address for names inside the VPN, and keeps the connection to Android open when the server changes. When the list of apps changes, the new connection takes over before the old one closes | When Android ends the app, everything goes out directly until the VPN is back. **Block connections without VPN** prevents that. For some apps Android has let such questions through [even then](https://mullvad.net/en/blog/2024/5/3/dns-traffic-can-leak-outside-the-vpn-tunnel-on-android) |
| **The last packet of QUIC.** Since Android 16 any app could ask Android to send one small packet for it, and Android sent it past the VPN. An app that wants to learn your address could use that | Nothing. Android sends the packet itself | Install the updates of Android: [since April 2026](https://www.ivpn.net/knowledgebase/android/android-vpn-leak-via-quic/) this is off by default. From a computer: `adb shell device_config put tethering close_quic_connection -1`, then restart the phone |
| **Calls over Wi-Fi.** The phone itself builds the connection to your operator | See above | Turn Wi-Fi calls off in the settings of the phone if the operator should not see the network you are in |

For most people an updated phone is enough. Whoever must never show the address, not even for a second, also needs **Block connections without VPN** in the VPN settings of Android. Android Auto and all apps outside the VPN then have no internet.

## When a server falls silent

Usually you do not have to press anything. When the server you are connected to stops answering, the app changes to another one after about three seconds, and open pages go on loading by themselves. It also notices a network that cuts connections after their first kilobytes.

- When your own servers fall silent, the app first asks whether it may take a free one.
- A server chosen with **Use only this one** is not changed.

## Sites that must open

“Connected” normally means that a page came through the server. Your own site may still be closed for this server. Name up to four sites, and the app takes only a server that opens them all.

1. Open **More → For experienced people → Sites that must open**.
2. Write the addresses, one per line, and tap **Find a server that opens them**. A connection that works goes on until such a server is found.

For one site and one search only, check it under **A site does not open?** while you are connected. That page looks for another server too, and does not keep the site for later.

- After connecting, the main page says **Checked, opens: example.org**. That is what this server showed right before it was taken.
- A refusal, a page of a filter, a question whether you are human, a page that breaks off or silence is a “no”.
- Only the main page of each site is asked for, without cookies or sign-in. The owner of a server sees which sites you open, as with any other visit.
- A site that you also send without the VPN is left out: it goes past every server.
- The quick settings button and always-on VPN start with the server you used last. It was checked when it was taken, and not again at every start. When it stays silent, the app looks for another one by itself.
- If no such server is found, the page says so. **Use any server** forgets these sites and connects without them. A connection that worked before goes on.
- When such a server is lost later, the app takes the next one that opens these sites. If none does, choose **Use any server**.

## Block ads and trackers

Turn on **More → For experienced people → Block ads and trackers**. It works in every browser and app that uses the VPN, and only while the VPN is on. It is off at first (while **Save mobile data** is on, the filter stays on regardless of this switch).

- About 92,000 names of ad and tracking servers are refused. The list is [the one of Steven Black](https://github.com/StevenBlack/hosts) under the MIT licence. It comes with the app, so the phone downloads nothing and tells nobody which sites you open.
- Ads that come from the same address as the video or the page itself stay.
- If a site looks broken, turn the switch off and reload the page. You can also write the site into one of your two lists of sites: names in them are never blocked.

## Do calls and games work through this server?

Messages can arrive while calls do not connect. Calls and games need UDP, and not every server carries it. A few seconds after connecting, the app asks this server and says what it has found under **More → Speed and cleanliness**:

| The page says | What it means |
| --- | --- |
| **Good for calls and games · 84 ms response** | UDP comes back, and quickly |
| **Calls may lag · 310 ms response** | It comes back, but slower than 250 ms |
| **Calls and games may not work here** | No UDP came back. Tap **Find a server for calls** |
| nothing | Not checked: only blocked sites use the server, there is no server, or the answer is still on its way |

- **Find a server for calls** looks for up to about a minute. If none of the servers checked fits, your present connection goes on and the page says so.
- The app sends a few small questions to two public STUN servers, of Cloudflare and Google. They go through the server in use and never past it.
- This proves that UDP works and how long an answer takes. It is no promise for one particular messenger: some block servers themselves.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
