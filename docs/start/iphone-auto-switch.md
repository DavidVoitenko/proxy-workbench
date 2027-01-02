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

## From a computer

No computer nearby? Skip straight to [What to do](#what-to-do) on your iPhone.

In Proxy Workbench on your computer, open **Internet → All ways and settings → Connect a phone, a TV, a console or a router → iPhone and Apple TV** and choose **sing-box** (**Auto-switching VPN**; if **Built-in VPN** opens instead because you already saved an IKEv2 server, switch to **sing-box**). Install free sing-box on the iPhone or iPad. Open it and tap **Install Network Extension** the first time. Then choose **New Profile → Scan QR Code**. [Scan the code on iPhone or iPad](phone-iphone.md), save the profile and optionally [transfer it to Apple TV](apple-tv.md). On a Mac, press **Copy link** and paste it into a Remote profile. The computer can be off after setup.

## What to do

Open the [iPhone VPN page](https://proxyworkbench.com/iphone.html) in Safari.

1. Tap **Install sing-box from the App Store**. If it’s already installed, continue to the next step.
2. Keep **All countries** or tap **Choose a country**. Tap **Add to sing-box**, then **Open** and confirm the import. In sing-box, tap **Import**, then **Create**.
3. The first time, tap **Install Network Extension** in sing-box, then **Allow**, and enter your iPhone passcode. Select the new profile and tap ▶︎. On the setup page, tap **Check VPN**.

Want to pick countries for individual sites or block ads? In step 2, keep **All countries** and select **Profile with controls**. This option starts off. The page checks the list on GitHub. If the profile is missing, the regular one stays selected. Clear the checkbox to choose the regular profile again.

To use Karing, Hiddify or Clash Mi instead of sing-box, open **Choose an iPhone app** in step 1. The install and add buttons will update to the chosen app’s name. The profile with controls is available for sing-box and Clash Mi.

## Change settings in one profile

Open **Groups** in sing-box 1.14 or the proxy groups in Clash Mi. The ordinary profile at the old address stays the same. The profile with controls checks extra servers and downloads an ad list from GitHub through the VPN. The first start may fail if the list is unavailable.

- **Country** starts at **Fastest**. Each flag represents at least two servers in that country. The app chooses between them. Country names now use the profile language. If an update resets an old country code to **Fastest**, select the country by name. Site groups may return to **Same as all**.
- **Sites** have separate groups for YouTube, Instagram and Facebook, TikTok, X, Telegram, ChatGPT and other AI, movies and video, music and games. Pick a country or return to **Same as all**.
- **Ads and tracking** starts at **Show**. Choose **Block** to stop connections to listed addresses. Ads inside a video may still play.
- **Banks and shops** starts at **Via VPN**. If you choose **Direct** here or in a site group, those sites see your IP address. These lists cover known site names only. Other addresses and apps that connect by IP stay on the VPN.
- **Double protection** starts off. Use **Mode** on the sing-box dashboard or the group with this name in Clash Mi. When on, new connections go through two servers in different countries. This pauses country choices and direct exceptions. In sing-box it also pauses ad blocking. If no pair is available, sites do not open instead of falling back to one server. We check for signs of shared ownership, but cannot verify who owns each server.

After switching modes, close existing connections and reopen the site. To restore the original settings, turn off double protection and select the first option in each group. To stop the extra checks and list downloads, switch back to the ordinary profile.

## To have the VPN turn on by itself

In sing-box, open **Settings** → **On Demand Rules** and choose **Always On**. The iPhone then brings the VPN up after sleep and after a change of network. See [a VPN that starts by itself](iphone-auto-vpn.md).

## Good to know

- While the VPN is on, sites wait if the server drops. Sites you explicitly set to Direct are the exception.
- The printer and the TV in your Wi-Fi stay reachable.
- Strangers run the servers and see which sites you open. Do not enter passwords or open your bank through them. The apps are not made by us.

## If it did not work

- **Same country?** The server may be in your country. Check the profile and VPN switch in sing-box. Choose another country and tap **Check VPN** again.
- **Offline?** Connect to Wi-Fi or turn on mobile data and tap **Check VPN**.
- **List over a day old?** Tap **Update list** and refresh the profile in sing-box.
- **Nothing opened after the tap.** Install the app first, then tap again.
- **The page does not load the list.** After a failed load, a checkbox appears below **Choose a country** to switch lists and profiles to the jsDelivr mirror (it sees your IP address and its copy may lag behind GitHub). You can also open “Button did not work?” at the bottom of the page and copy the profile address into the app yourself.
- **The app keeps old servers.** In sing-box open the profile and turn on **Auto Update**.

Only the ordinary profile for all countries uses these addresses. A country or a profile with controls has its own link. Copy it from the setup page after making your choice.

For sing-box, Karing and Hiddify the address of the profile is `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, for Clash Mi it is `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

See also [VPN on an iPhone without a computer](iphone-without-computer.md) · [free apps for iPhone](iphone-apps.md).

To stop, turn off VPN in sing-box. If it reconnects, turn off **On Demand Rules** in sing-box (for other apps, turn off Connect On Demand in iPhone VPN settings).

[Put Proxy Workbench on the Home Screen](iphone-home-screen.md) · [Without apps or the App Store](iphone-built-in-vpn.md) · [Telegram](iphone-telegram.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
