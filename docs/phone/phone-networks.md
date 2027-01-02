# Networks, rules and messages on the phone
[Русский](phone-networks.ru.md)

Workbench VPN on Android has extra network checks, site and traffic rules, notifications, invitations and help tools. You can test your network, control which sites and traffic use a server, keep home devices reachable and check what the app tells you.

## Check whether my network opens only approved sites

1. Open [Workbench VPN](../start/phone-android.md) on your phone and tap **More** at the bottom.
2. Under **Check**, tap **A site does not open?**
3. Tap **More details**.
4. Tap **Check whether only allowed sites open here**.
5. If you are connected through a server, or if **Always hide my address**, sealed or double protection is on, the app first says: **This check bypasses the VPN, so the site will see your address and your provider will know which site you’re checking.** Tap **Check** to continue.
6. Read the result: the app tells you whether only approved sites open and lists which sites opened or stayed silent. If the phone clock is wrong, it shows **The date or time of this phone is wrong, so sites do not open.** with the button **Open date settings**.

The check contacts sites directly outside the VPN, so your real IP address is visible during it. If the network allows only approved sites, try another network or read [Only approved sites open](../start/allowed-sites-only.md).

## Open blocked sites without a server

1. Open [Workbench VPN](../start/phone-android.md) and tap **More** at the bottom.
2. Tap **For experienced people**.
3. Tap **Check sites without a server**.
4. If **Always hide my address**, **Sealed**, or **Double** protection is on, read **Sites will see your real address. Check anyway?** and tap **Check**.
5. Wait up to half a minute while the app tests YouTube, Discord and Instagram directly.
6. If at least one site shows **opens without a server** (and none of **Always hide my address**, **Sealed**, or **Double** is on), tap **Turn on without a server**.

If none of the three sites opened via bypass and at least one shows **does not open** (or if **Always hide my address**, **Sealed**, or **Double** is on), the app offers **Connect** instead (to connect through a server). If all three already show **opens**, it offers **A site does not open?** to test another address. You can also tap **Check again**.

When you check a single site under **More** → **A site does not open?**, **Turn on without a server** also appears under **More details** if that site opens without a server, you are not already connected through a server or without one, and none of **Always hide my address**, **Sealed**, or **Double** is on.

Without a server, sites see your real IP address and your internet provider sees which sites you open. It does not work in every network.

## Send certain sites through the server

1. Open [Workbench VPN](../start/phone-android.md) and tap **More** at the bottom.
2. Tap **For experienced people**, then **Which sites use the VPN**.
3. Choose **Only blocked ones**. (When **All sites** is chosen, every site already goes through the server.)
4. Tap **More details** to open **Always through the server**. If you already saved sites there, the list is open already.
5. In **Sites, one per line**, enter the domains you need, for example `example.org`. Subdomains are included automatically.
6. Tap **Save**. When you see **Saved.**, the change takes effect right away.

You can list up to 200 domains (separated by lines, spaces, commas or semicolons; full `https://` links are shortened to the domain). Sites outside this list and outside the app’s built-in blocked list open directly and see your real IP address. Turning on **Always hide my address** switches back to **All sites**.

## Turn QUIC (UDP 443) on or off

1. Open [Workbench VPN](../start/phone-android.md) and tap **More** at the bottom.
2. Tap **For experienced people**.
3. Find **QUIC (UDP 443)**.
4. Turn the switch on to allow UDP traffic on port 443, or turn it off to block it.

By default **QUIC (UDP 443)** is off so browsers use TCP, which helps blocked sites open more reliably without a server. Turning it on can make video start sooner, though sites may open less often without a server. The change applies right away.

## Keep my printer, TV and router reachable on home Wi-Fi

1. Open [Workbench VPN](../start/phone-android.md) and connect as usual on your home Wi-Fi.
2. Open your printer, TV or router as usual: ordinary local network addresses and `.local`, `.lan` or `.home.arpa` names bypass the VPN automatically.
3. If a home device stops answering while the VPN is on, tap **More** at the bottom, then **Turn on automatically**.
4. Tap **Open the Android settings**, tap the gear next to Workbench VPN, and check **Block connections without VPN**.
5. Turn **Block connections without VPN** off if you need direct access to home devices on Wi-Fi.

In ordinary mode, local addresses bypass the VPN automatically while **Block connections without VPN** is off.

When **Block connections without VPN** is on, Android blocks traffic outside the tunnel, and with **All sites** enabled local UDP discovery is blocked too, so some TVs or printers may not answer.

In **Your own server pool** mode (**More** → **For experienced people** → **Your own server pool**), local network addresses are not routed past the VPN.

Turning off **Block connections without VPN** means apps can go online directly if the VPN stops.

## Fix disabled notifications and battery limits

1. Open [Workbench VPN](../start/phone-android.md) and tap **More** at the bottom.
2. Under **Phone**, tap **Turn on automatically**.
3. Scroll below **Open the Android settings** and **Turn on in a strange Wi-Fi**.
4. If you see **Some notifications are off**, tap it and allow notifications for Workbench VPN in Android settings. This warning row appears only when notifications are off and disappears once you allow them.
5. Tap **Does the VPN stop by itself?** (this row is always shown). It opens a guide with your battery status and phone-specific steps, plus **Open the Android settings** (app info) and **Battery settings**.
6. Return to Workbench VPN when done.

- **Some notifications are off.** Opens Android notification settings for the app so Android can warn you if the VPN turns off or your address becomes visible.
- **Does the VPN stop by itself?** Opens an in-app guide to battery limits and background settings so Android stops closing the VPN in the background.

On the same page, **Open the Android settings** also lets you turn on **Always-on VPN** so Android starts the VPN by itself after a restart.

## Accept an invitation from someone close with a computer

1. Ask the person to install Proxy Workbench on their computer and share their internet ([how they set it up](../start/help-relatives.md)). They send you an invitation link or show a QR code.
2. On your phone, open [Workbench VPN](../start/phone-android.md) and tap **More** at the bottom.
3. Tap **For experienced people**, then **Ask somebody close to share**.
4. For a link, copy it first and tap **Paste the invitation**. For a code, tap **Scan a QR code** and point the camera at it (inside the scanner screen you can also tap **Choose a picture with the code** or **Open the file**).
5. Check the server on the next screen and tap **Add and connect**.

The other person’s computer must stay on with sharing turned on, and their internet sees which sites you open. Accept invitations only from people you trust. Through strangers’ servers or proxies, never enter passwords or open your bank.

## Check the app version and open the Help section

1. Open [Workbench VPN](../start/phone-android.md) and tap **More** at the bottom.
2. Tap **Help**.
3. Scroll to the bottom to see the installed **Workbench VPN** version and the core version (**Core: Mihomo 1.19.36.**).

- **Is everything all right.** Checks the phone, the network and the app in one tap and shows what to fix first.
- **It did not work? Write to us.** Opens a form to send a message about a problem.
- **The app has closed because of an error.** Appears only after a crash; shows error details with no sites, servers or addresses so you can copy them if needed.
- **How safe is it?** Explains who sees your sites for each kind of connection and what to do if you entered a password through a stranger’s server.
- **Family and friends.** Lets you share found servers over home Wi-Fi or undo the last change.
- **I was given a file.** Opens a received file with servers or an app update without internet.
- **Move to another phone.** Moves your own servers, starred servers and settings, protected with a one-time phrase.
- **Somebody asked me to check.** Runs a network check task someone sent you and prepares an answer.
- **Licenses.** Shows the GPL-3.0 license, the source code link and third-party notices.

**A site does not open?** is in **More** under **Check**, and **Share what works here** is in **More → For experienced people**.

## Android NAT-T keepalive and system traffic outside VPN

Workbench VPN works through Android's `VpnService` and does not use IPsec or `SocketKeepalive`. Workbench VPN itself does not send NAT-T keepalive packets.

On Android 12 and newer, another installed app can ask Android's `ConnectivityManager` (`SocketKeepalive` with an IPsec UDP encapsulation socket) to send small UDP keepalive packets directly over Wi-Fi or mobile data. According to the GrapheneOS report, these packets can bypass any `VpnService` tunnel and even Android's **Block connections without VPN** setting.

No third-party `VpnService` app can block this from inside the app, because Android sends those packets outside the TUN interface. Similar Android system traffic (network connectivity checks, time sync and carrier services) can also go outside `VpnService`.

To lower the risk, install Android security updates (or use a system where this flaw is patched, such as GrapheneOS), keep **Always-on VPN** and **Block connections without VPN** turned on, and avoid untrusted apps.

Sources:
- [GrapheneOS issue tracker #8617](https://github.com/GrapheneOS/os-issue-tracker/issues/8617)
- [Android VpnService documentation](https://developer.android.com/reference/android/net/VpnService)
- [Android SocketKeepalive documentation](https://developer.android.com/reference/android/net/SocketKeepalive)

## If it did not work

- **A VPN is on and gets in the way. Turn it off and try again.** Turn off the other VPN app in Android settings and run the check again.
- **There is no network, or it changed during the check. Try again.** Turn on Wi-Fi or mobile data, stay on the same network until the check finishes, and try again.
- **Enter a site address, for example example.org.** Remove IP addresses, words without a dot, or underscores from **Always through the server**, and keep at most 200 domains in the list.
- **The clipboard is empty. Copy the link first, then come back here.** Copy the whole invitation link first, or tap **Scan a QR code** instead.
- **Could not find out whether only allowed sites open here. Check the connection and try again.** Wait a few minutes and check again, or test by hand as described in [Only approved sites open](../start/allowed-sites-only.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
