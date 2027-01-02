---
layout: guide
lang: en
title: "Family and friends: link, help and finds"
description: "One server link for family, a new address in one message, guest limits on a phone, and finds shared between a phone and a computer over home Wi-Fi."
entrance: open
order: 15.5
---

# Family and friends: link, help and finds

[Русский](family.ru.md)

The **Family and friends** panel brings together tools for helping people you trust. On the computer, open **Internet**, choose **All ways and settings**, then press **Family and friends**. On Android, open **More** → **Help** → **Family and friends**.

Nothing goes through a project server. Links hold the server data inside themselves, and you always see what will change before adding anything.

## Add a link from someone close

1. Paste the link into the input field or press **Open a link file** to pick a `.txt` file.
2. Press **See what will change**. The app checks the link, skips servers that are already saved, and leaves your protection settings untouched.
3. Review the address and press **Add to my list**. The VPN does not connect or switch on its own.
4. Changed your mind? Disconnect the VPN if it is running and press **Undo addition** within 10 minutes. The added server is removed from **My servers**.

On an Android phone or tablet the order is the same. Scan the code or paste the link, look at what was found and press **Add and connect**. To take it back, disconnect the VPN, open **Family and friends** and press **Undo addition**. This works for 10 minutes while the system keeps the app open. Servers that you added later stay.

On an Android phone, follow [the Android guide](phone-android.md). On an iPhone, follow [the iPhone guide](phone-iphone.md). If there is no internet access to download the app, see [how to share the app without internet](without-internet.md).

## Give a server or invite everyone close

Open **Give a server or send a replacement** inside **Family and friends**:

- For a personal server you may share, pick it in the list and press **Make a link and QR code**. You can **Copy link** or **Save file**. Only encrypted servers on supported protocols with public addresses are accepted.
- For one shared home server with separate keys and limits, first press **Share my internet** (see [how to share your internet](help-relatives.md)). Return to **Family and friends**, pick a guest from the list, and view or update their limits with **Change this guest’s limits**. When your home address changes, send everyone [one message with the new address](#move-everyone-to-a-new-address-with-one-message). No new invitations are needed.
- Wrong limits? **Bring back the previous limits** works for 10 minutes and restores the earlier term. The traffic of the guest stays counted.

The link, QR code and file contain the key. Send them only privately.

## Move everyone to a new address with one message

A home address or port can change, and then the earlier invitations stop working. You do not have to hand out new ones.

1. The owner opens **Give a server or send a replacement** and presses **Make a message with the new address**. Sharing must be on at that moment.
2. The app shows how many guests can use the message and how many need a new invitation. You can send the text, the QR code or the file to a shared chat.
3. Each guest pastes the whole message into **Family and friends** and presses **See what will change**. On Android it can be pasted or scanned. The app shows the new address.
4. After **Change the address**, the server keeps its place in the list, its name, access and limits. A VPN that is on moves to the new address. **Bring back the old address** works for 10 minutes.

The message is signed with the key of the server, so nobody can put another address into it. It contains no keys. Only guests who still have access can read the address. Somebody you removed cannot open a new message. An old message does not bring back an old address.

A new invitation is still needed if you changed the cover site or started with new keys. Send a new link to guests who use other apps, for example on an iPhone: only Proxy Workbench and our Android app understand this message. If your home has a permanent name instead of an address, nothing has to change.

## See the guests on a phone or tablet

1. On the computer, open **Give a server or send a replacement** and press **Show the guests on a phone or tablet**.
2. Connect the phone or tablet to the same home Wi-Fi and scan the code with its camera. Any device with a browser will do, including an iPhone and an iPad. The browser warns about the certificate of this computer. That is expected.
3. The page shows the name, the traffic of today, the term and the limits of each guest. You can change the limits and bring the previous ones back.

The page opens for one device and for 15 minutes. It has no keys, links or visited sites. To close it earlier, press **Finish** on the phone or **Turn off** on the computer.

## Ask for help

1. Press **Ask for help**. The app builds a short status report with counts and a closed category only. No server addresses, names or keys are included.
2. Read the text and send it yourself using **Copy report** or **Save file**.
3. When your helper sends back a new link or `.txt` file, paste or open it in the same panel, review the changes, and confirm each time.

## Hand over free servers on home Wi-Fi

Two devices of yours on the same home Wi-Fi can pass each other public servers that worked today. This works between two computers, a computer and an Android phone, or two phones. Open **Family and friends** and find **Hand over free servers on home Wi-Fi**.

1. Both devices must allow public servers. Personal servers are never sent. This transfer goes directly over Wi-Fi outside the VPN, and it is unavailable when strict protection settings are enabled.
2. On the device that has working public servers, press **Share once**. Access stays open for 5 minutes for up to 8 public servers that passed a check in the last day.
3. Give the code to the other device. A phone scans it with the camera. For a computer, send the code from the phone to yourself in any chat and paste it. Then press **Receive once and review**. Each code works once, and the transfer is encrypted.
4. Check the preview and press **Add to my list** if you want to keep the servers. To stop early, press **Turn off** on the computer or **Stop sharing** on the Android phone.

Learn what different server owners can see in [how safe it is](is-it-safe.md).

## If it did not work

- The link was rejected. Only one complete encrypted link up to 2048 characters with a public address is accepted. Lists, plaintext proxies and local addresses are refused.
- Sharing on home Wi-Fi is unavailable. Check that both devices are on the same home Wi-Fi, allow public servers, and do not use strict protection modes.
- The pairing code stopped working. Codes expire after 5 minutes or one use. Close the offer or press **Turn off**, then press **Share once** again.
- The message with a new address does not fit. Paste the whole message. If your access has ended or the owner changed the keys, ask for a new invitation.
- You cannot undo an addition. Stop the VPN first. Undo is also skipped if the server was later disabled, replaced or selected.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
