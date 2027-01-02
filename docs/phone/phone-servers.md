# Your servers on the phone
[Русский](phone-servers.ru.md)

This guide shows how to add, check, organize, and share your own servers in [Workbench VPN](../start/phone-android.md) on Android. All your own servers stay encrypted on the phone.

## Add a server subscription and keep it fresh

1. Open **Workbench VPN** and tap **More** at the bottom.
2. Tap **My own server or proxy**.
3. Paste the `https://` subscription link, for example `https://example.org/sub`, into **Paste a link or a line**.
4. Tap **Check and connect**.
5. Review the list that loads and tap **Add and connect**.

To refresh the list later, open **More**, tap **For experienced people**, then **All servers** (or **More**, **My own server or proxy**, and **All servers**). Tap **More details**, then **Refresh the subscription**.

Refreshing replaces the previous servers from that link and keeps any servers you added by hand. One list holds up to 512 servers. The subscription site sees your IP address, so add links only from people or providers you trust.

## Add a WireGuard or AmneziaWG file, a QR code, or a picture

1. Open **Workbench VPN** and tap **More** at the bottom.
2. Tap **My own server or proxy**. You can paste WireGuard or AmneziaWG `.conf` text right into **Paste a link or a line** and tap **Check and connect**, or continue below for a QR code, picture, or file.
3. Tap **Scan a QR code** next to **Check and connect** (for a file, you can also tap **Open a file** right below them).
4. Allow the camera when Android asks.
5. Point the camera at one QR code or a series of codes in any order. The screen shows how many codes are read and which numbers are still missing. If the servers are encrypted, enter **Password** on **A password is needed**, tap **Open**, then tap **Add and connect**.

- **Choose a picture with the code**. Reads a QR code or part of a series from a saved image without using the camera.
- **Open the file**. Opens a WireGuard or AmneziaWG `.conf` file, a `.pwb` or `.pwopen` file, or a plain text list of links. In a `.conf` file, each `[Peer]` section with an `Endpoint` becomes a server.

The camera runs only on this screen and saves no pictures. The same scanner is available from **More** → **Help** → **I was given a file**, **More** → **Help** → **Somebody asked me to check**, and **More** → **For experienced people** → **Ask somebody close to share**.

## Open server links and files from another app

1. In another app, tap a server link (`vless://`, `vmess://`, `trojan://`, `ss://`, `hysteria2://`, `hy2://`, `tuic://`, or `anytls://`) or a `.pwopen` or `.pwb` file.
2. Or use the share menu in that app and choose **Workbench VPN**. This also works for `wireguard://`, a message with a link inside, or an `https://` subscription address.
3. Review what the app found. Enter **Password** if the file is protected, or tap **Load** for an `https://` link.
4. Tap **Add and connect**.

Nothing is saved or contacted before you tap the button. Never use a stranger’s server for passwords or banking.

## Check your servers, pin one, or clean up the list

1. Open **Workbench VPN** and tap **More** at the bottom.
2. Tap **For experienced people**, then **All servers**. If you already have your own server, you can also go to **More**, **My own server or proxy**, and **All servers**.
3. Disconnect the VPN if it is on, tap **More details**, then **Check all**.
4. Wait for the results. Each server shows **fast**, **normal**, or **slow**, or **does not answer** or **downloads break off**. Working servers move to the top.
5. Tap a server and tap **Use only this one** to pin it. The app will not switch away, even if this server stops answering. To go back to automatic selection, tap **Choose automatically again** on the server’s page, or **Best available server** at the top of **Servers**.

- **Delete those that do not work** (with the count in parentheses). Appears under **More details** after a check when some servers failed and at least one answered. Removes all non-working servers after you tap **Delete**.
- **Delete**. On a server’s page, or by pressing and holding a server in **Servers**, removes that server. If it is the last server in an active session, disconnect first.
- **Delete all servers**. Under **More details**, after disconnecting, erases all saved servers, the subscription address, and the Android Keystore encryption key. It does not affect **Your own server pool**.

Your own servers also appear at the top of **Countries**, where you can open a server page to pin or delete it.

## Turn free servers of other people on or off

1. Open **Workbench VPN** and tap **More** at the bottom.
2. Tap **For experienced people**.
3. Turn **Servers of other people** off to use only your own servers, or on to allow free public servers.
4. When turning it on, read the warning and tap **Allow**.

You can also turn free servers back on from **Countries** by tapping **Use public servers** and then **Allow**. Strangers run these servers, see which sites you open, and can read unprotected pages. Do not enter passwords or open your bank through them.

## Pass your servers to another phone with QR codes

1. Open **Workbench VPN** and tap **More** at the bottom.
2. Tap **Share the app**.
3. Tap **GitHub does not open?**, then **Change** next to **Sharing: the app**.
4. Under **Your own servers**, turn on the servers you want to pass on and tap **Done**. To share just one server, open its page and tap **Share**.
5. Tap **Show the codes of the servers**. The app encrypts them with a one-time **Password** and shows one or more QR codes.
6. On the other phone, open **More**, tap **My own server or proxy**, then **Scan a QR code**, and scan each code. When there is more than one code, tap **Next code** on the first phone after each scan. Tell the **Password** in person, separately from the codes, then tap **Done**.

Only your own servers can be shared (up to 200 are shown in the list). Strangers’ servers and your subscription link never leave the phone. Share your servers only with people you trust. For Wi-Fi and USB stick handoff, see [Pass the app on without internet](../start/without-internet.md).

## Open a received `.pwopen` or `.pwb` file without internet

1. Open **Workbench VPN** and tap **More** at the bottom.
2. Tap **Help**, then **I was given a file**.
3. Tap **Open the file** and choose the `.pwopen` or `.pwb` file.
4. For a `.pwopen` file, enter **Password** if the servers are **behind a password**, then tap **Check the file**. For a `.pwb` file, enter **Password** on **A password is needed** and tap **Open**.
5. If the file contains servers, tap **Look at the servers and add them**, then **Add and connect**. If a `.pwopen` file carries a newer verified app file, you can also tap the button starting with **Install version**.

A `.pwpack` file of the project and a travel kit in a ZIP file open in the same place, without a password. The app says whether the file is real and how old its servers are. [One file for four systems](../start/without-internet.md#one-file-for-four-systems).

This works offline. Any `.apk` file inside is checked against your installed app’s signature, so files signed by someone else or damaged files are refused. Computer files inside `.pwopen` are not checked on the phone. Take files only from people you know.

## Accept an invitation from someone close

1. Ask the relative to install Proxy Workbench on a computer where sites open freely and send you an invitation ([Share your internet with someone close](../start/help-relatives.md)).
2. Open **Workbench VPN** and tap **More** at the bottom.
3. Tap **For experienced people**, then **Ask somebody close to share**.
4. Copy the invitation and tap **Paste the invitation**, or tap **Scan a QR code** next to it.
5. Check the server on the screen and tap **Add and connect**.

The connection works while the relative’s computer is on and sharing is active. Sites and their provider see your traffic as coming from their computer.

## If it did not work

- **A VPN is on and gets in the way. Turn it off and try again.** Disconnect **Workbench VPN** or any other VPN before checking your servers.
- **The password does not fit. Check it and try again.** Check every group of characters carefully. Generated passwords never contain I, L, O, or U.
- **This is too much for codes. Choose fewer servers or send a file.** Pick fewer servers on the **What to share** screen, or use **Send as a file** instead.
- **The list of servers did not load. The earlier servers are still here. Check the address or try another network.** Verify that the link starts with `https://` and try another Wi-Fi or mobile network.
- **It pretends to be this app, but somebody else signed it. Do not install it.** Delete the file and ask the person you trust for a genuine copy or download it directly from the project.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
