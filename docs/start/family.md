---
layout: guide
lang: en
title: "Family and friends: link, help and finds"
description: "Share one server link with family, ask for help without sending keys, manage guest limits and exchange checked public servers over home Wi-Fi."
entrance: open
order: 15.5
---

# Family and friends: link, help and finds

[Русский](family.ru.md)

The **Family and friends** panel brings together four tools for helping people you trust. Open **Internet**, choose **All ways and settings**, then press **Family and friends**.

Nothing goes through a project server. Links hold the server data inside themselves, and you always see what will change before adding anything.

## Add a link from someone close

1. Paste the link into the input field or press **Open a link file** to pick a `.txt` file.
2. Press **See what will change**. The app checks the link, skips servers that are already saved, and leaves your protection settings untouched.
3. Review the address and press **Add to my list**. The VPN does not connect or switch on its own.
4. Changed your mind? Disconnect the VPN if it is running and press **Undo addition** within 10 minutes. The added server is removed from **My servers**.

On an Android phone, follow [the Android guide](phone-android.md). On an iPhone, follow [the iPhone guide](phone-iphone.md). If there is no internet access to download the app, see [how to share the app without internet](without-internet.md).

## Give a server or invite everyone close

Open **Give a server or send a replacement** inside **Family and friends**:

- For a personal server you may share, pick it in the list and press **Make a link and QR code**. You can **Copy link** or **Save file**. Only encrypted servers on supported protocols with public addresses are accepted.
- For one shared home server with separate keys and limits, first press **Share my internet** (see [how to share your internet](help-relatives.md)). Return to **Family and friends**, pick a guest from the list, and view or update their limits with **Change this guest’s limits**. When your home address changes, the panel warns you that the old invitation stopped working so you can create and send a new link.

The link, QR code and file contain the key. Send them only privately.

## Ask for help

1. Press **Ask for help**. The app builds a short status report with counts and a closed category only. No server addresses, names or keys are included.
2. Read the text and send it yourself using **Copy report** or **Save file**.
3. When your helper sends back a new link or `.txt` file, paste or open it in the same panel, review the changes, and confirm each time.

## Share finds on home Wi-Fi

Open **Share finds on home Wi-Fi** to pass recently checked public servers between your own computers on the same home Wi-Fi:

1. Both computers must allow public servers. Personal servers are never sent. This transfer goes directly over Wi-Fi outside the VPN, and it is unavailable when strict protection settings are enabled.
2. On the computer that has working public servers, press **Share once** and press **Copy pairing code**. Access stays open for 5 minutes for up to 8 public servers that passed a check in the last day.
3. On your other computer, paste the code and press **Receive once and review**. Each code works once.
4. Check the preview and press **Add to my list** if you want to keep the servers. To stop early on the sending computer, press **Turn off**.

Learn what different server owners can see in [how safe it is](is-it-safe.md).

## If it did not work

- The link was rejected. Only one complete encrypted link up to 2048 characters with a public address is accepted. Lists, plaintext proxies and local addresses are refused.
- Sharing on home Wi-Fi is unavailable. Check that both computers are on the same home Wi-Fi, allow public servers, and do not use strict protection modes.
- The pairing code stopped working. Codes expire after 5 minutes or one use. Close the offer or press **Turn off**, then press **Share once** again.
- You cannot undo an addition. Stop the VPN first. Undo is also skipped if the server was later disabled, replaced or selected.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
