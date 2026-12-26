---
layout: guide
lang: en
title: "A VPN on iPhone that changes servers by itself"
description: "Add one profile to a free app once. From then on it renews the servers and moves to a live one by itself."
entrance: open
order: 14.05
---

# A VPN on iPhone that changes servers by itself

[Русский](iphone-auto-switch.ru.md)

A free server can fall silent at any minute. Add our profile to let the app choose from up to 48 checked servers. The app checks them and moves to a live one, and the profile renews itself.

## What to do

1. Open the [page VPN on iPhone](https://proxyworkbench.com/iphone.html) on the iPhone.
2. Install the free app **sing-box** from the App Store. **Karing**, **Hiddify** or **Clash Mi** will do too.
3. Choose a country or leave **All countries** selected. To switch countries inside the app, keep **All countries**, choose sing-box or Clash Mi and tick **Add the profile with these controls**.
4. Tap **Add to sing-box** or the button for your chosen app and confirm.
5. Turn the VPN on. The first time the iPhone asks for permission. Tap **Allow** and enter the passcode.

If a server stops answering, the app looks for another one.

## Change settings in one profile

Open **Groups** in sing-box 1.14 or the proxy groups in Clash Mi. The ordinary profile at the old address stays the same. The profile with controls checks extra servers and downloads an ad list from GitHub through the VPN. The first start may fail if the list is unavailable.

- **Country** starts at **Fastest**. Each flag represents at least two servers in that country. The app chooses between them.
- **Sites** have separate groups for YouTube, Instagram and Facebook, TikTok, X, Telegram, ChatGPT and other AI, movies and video, music and games. Pick a country or return to **Same as all**.
- **Ads and tracking** starts at **Show**. Choose **Block** to stop connections to listed addresses. Ads inside a video may still play.
- **Banks and shops** starts at **Via VPN**. If you choose **Direct** here or in a site group, those sites see your IP address. These lists cover known site names only. Other addresses and apps that connect by IP stay on the VPN.
- **Double protection** starts off. Use **Mode** on the sing-box dashboard or the group with this name in Clash Mi. When on, new connections go through two servers in different countries. This pauses country choices and direct exceptions. In sing-box it also pauses ad blocking. If no pair is available, sites wait. We check for signs of shared ownership, but cannot verify who owns each server.

After switching modes, close existing connections and reopen the site. To restore the original settings, turn off double protection and select the first option in each group. To stop the extra checks and list downloads, switch back to the ordinary profile.

## To have the VPN turn on by itself

Open **Settings**, then **VPN**, tap the **i** next to the app and turn on **Connect On Demand**. The iPhone then brings the VPN up after sleep and after a change of network. See [a VPN that starts by itself](iphone-auto-vpn.md).

## Good to know

- While the VPN is on, sites wait if the server drops. Sites you explicitly set to Direct are the exception.
- The printer and the TV in your Wi-Fi stay reachable.
- Strangers run the servers and see which sites you open. Do not enter passwords or open your bank through them. The apps are not made by us.

## If it did not work

- **Nothing opened after the tap.** Install the app first, then tap again.
- **The page does not load the list.** At the bottom of the page open “Button did not work?” and copy the address of the profile into the app yourself.
- **The app keeps old servers.** In sing-box open the profile and turn on **Auto Update**.

For sing-box, Karing and Hiddify the address of the profile is `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, for Clash Mi it is `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

See also [VPN on an iPhone without a computer](iphone-without-computer.md) · [free apps for iPhone](iphone-apps.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
