---
layout: guide
lang: en
title: "A free VPN on an iPhone without a computer"
description: "Add our open server list to a free App Store app with one tap to open blocked sites on an iPhone or iPad."
entrance: open
order: 14
---

# A free VPN on an iPhone without a computer

[Русский](iphone-without-computer.ru.md)

We have no app of our own in the App Store. Install the free sing-box app and add our profile, or use the built-in VPN. Other people run the public servers. We’re not responsible for them.

[sing-box · Profile with controls](iphone-auto-switch.md) · [Without apps or the App Store](iphone-built-in-vpn.md) · [Put Proxy Workbench on the Home Screen](iphone-home-screen.md)

## sing-box

Open the [iPhone VPN page](https://proxyworkbench.com/iphone.html) in Safari.

1. Tap **Install sing-box from the App Store**. If it’s already installed, continue to the next step.
2. Keep **All countries** or tap **Choose a country**. Tap **Add to sing-box**, then **Open** and confirm the import. In sing-box, tap **Import**, then **Create**.
3. The first time, tap **Install Network Extension** in sing-box, then **Allow**, and enter your iPhone passcode. Select the new profile and tap ▶︎. On the setup page, tap **Check VPN**.

To stop, turn off VPN in sing-box. If it reconnects, turn off **On Demand Rules** in sing-box **Settings** (sing-box overwrites the iPhone **Connect On Demand** switch each time it starts).

[Your iPhone: one way that fits](iphone.md) · [VPN for a tablet: Android and iPad](tablet.md)

Strangers run these servers and see which sites you open. Do not type passwords or open your bank through them.

## Set up with Hiddify

1. Install **Hiddify Proxy & VPN** from the [App Store](https://apps.apple.com/app/id6596777532), developer Holistic Resilience. It is free and needs iOS or iPadOS 15.5 or newer.
2. Open Hiddify. On the first launch, choose the country where you are now under **Region**, or **Other** if it is not there, and tap **Start**.
3. On the iPhone, open the [servers page](https://proxyworkbench.com/servers.html) and scroll down to the **Countries** table. Tap **Hiddify** in the row of any country except your own and allow the app to open.
4. Hiddify asks **Add profile?** Tap **OK** and wait until the list is added.
5. Tap the big round **Tap to connect** button. Hiddify chooses the fastest server on its own.
6. The iPhone asks about a VPN configuration: tap **Allow**, then enter your iPhone passcode. You only do this once.
7. Wait for **Connected** and open the site that did not open before.

To turn the VPN off, tap the same big button. Free servers do not last long. If sites stop opening, tap the button with two arrows on the profile card, and Hiddify takes a fresh list.

## If Hiddify is not in your App Store

App availability depends on the country of your Apple account. If Hiddify is missing, use **Karing** (developer Supernova Nebula LLC, free, iOS or iPadOS 15.0 or newer).

1. Install [Karing](https://apps.apple.com/app/id6472431552) from the App Store. Then open the [servers page](https://proxyworkbench.com/servers.html) and tap **Copy link** in the row of the country you want.
2. Open Karing and tap **Accept & Continue**. Choose your language and tap **Next** at the top right. Under **Country Or Region**, choose where you are now. Then tap **Next**, and **Done** on the last screen, without changing anything else. The menu for adding a list opens on its own.
3. Tap **Import From Clipboard** and allow pasting if the iPhone asks.
4. The address is already filled in on the **Add Profile Link** screen. If **Remark** is empty, type any name there. Tap the check mark at the top right, wait for **Added successfully** and tap **Ok**.
5. Tap the arrow at the top left to get to the main screen, then the round button with the red shield at the bottom. The iPhone asks about a VPN configuration: tap **Allow** and enter your iPhone passcode.
6. When the shield turns green, open the site that did not open before.

To turn the VPN off, tap the same shield. Karing updates the list on its own every 12 hours.

## If it did not work

- **The Hiddify link on the servers page opens nothing.** Tap **Copy link** in the same row. Then tap **+** at the top right in Hiddify and **Clipboard**. If the iPhone asks whether to allow pasting, allow it.
- **The app says that it failed to add the profile.** Next to **Copy link** on the servers page there is a **mirror** link with the same list at another address. Hold your finger on it, copy the link, and add it to the app instead.
- **It keeps connecting, or it worked earlier and stopped.** The free servers in your list may be gone, so get a fresh one. In Hiddify, tap the button with two arrows on the profile card. In Karing, open **My Profiles** and tap the cloud with an arrow. No change? Copy the link of another country and add it in the same way. In Karing, type another name in **Remark** for it.
- **It is connected, but a site does not open.** Choose another server yourself. In Hiddify, tap the server card below the big button. In Karing, tap the line with the server at the very bottom.
- **Neither Hiddify nor Karing is in your App Store.** Availability depends on the country of your Apple account. If you have access to a computer, try the [three ways with a computer](phone-iphone.md), including a way with no app at all.
- **The app asks for money.** Both Hiddify Proxy & VPN and Karing are free. Check the developer name in the App Store (Holistic Resilience for Hiddify, Supernova Nebula LLC for Karing): there are look-alikes.

See also: [auto-switching VPN profile](iphone-auto-switch.md) · [five free apps table](iphone-apps.md) · [older iPhone guide](iphone-old.md) · [help after an iOS update](iphone-after-update.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
