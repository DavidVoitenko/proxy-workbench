---
layout: guide
lang: en
title: "Your iPhone: one way that fits"
description: "Answer at most three short questions and get one clear way to open blocked sites on an iPhone or iPad, with every step."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Your iPhone: one way that fits

[Русский](iphone.ru.md)

We have no app of our own in the App Store. Install the free sing-box app and add our profile, or use the built-in VPN. Other people run the public servers. We’re not responsible for them.

[sing-box · Profile with controls](iphone-auto-switch.md) · [Without apps or the App Store](iphone-built-in-vpn.md) · [Put Proxy Workbench on the Home Screen](iphone-home-screen.md)

sing-box renews itself from the App Store, and a new version can read a profile in another way. So every day a robot gives our profiles to the newest version of the sing-box core and to its next trial version, and opens a page through them. We learn about a problem there before your app is renewed.

In the desktop app open **Phone and other devices → iPhone and Apple TV**. You can [transfer a profile by QR code](phone-iphone.md), [set up Apple TV](apple-tv.md) and [start VPN with Shortcuts](iphone-auto-vpn.md).

<div class="caution iphone-intro-caution" role="note"><p><strong>About free servers:</strong> strangers run them and see which sites you open. Do not open your bank or type passwords through free servers.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Question {done} of {total}" data-done-label="Your way is ready" data-next-tpl="Try {way}" data-announce-tpl="Recommended way: {way}" data-reset-announce="Answers cleared. Start from the first question." markdown="1">
<section class="iphone-picker plate" aria-label="Choose a way for your iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Question 1 of 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Start over</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Do you have a computer beside you?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Yes</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">No</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Do you have your own key or server?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Yes</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">No</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">I do not know what that is</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>What do you want to open?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Sites in the browser</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">All apps</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Tap an answer above to see the next step.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="sing-box" data-short="sing-box with our profile" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Best match for you</span></p>

## sing-box with our profile in one tap

Works for all apps on iPhone and iPad with no computer needed. The list refreshes itself and switches away from silent servers.

1. Install **sing-box** from the [App Store](https://apps.apple.com/app/id6785326793). It is free and open source.
2. On the iPhone, tap the one-tap button below to add our profile. Allow sing-box to open.

   <p class="actions"><a class="button" href="sing-box://import-remote-profile?url=https%3A%2F%2Fraw.githubusercontent.com%2FDavidVoitenko%2Fproxy-workbench%2Fservers%2Fiphone.json#Workbench">Add our profile to sing-box</a></p>

3. In sing-box, tap **Import**, then **Create**.
4. The first time, tap **Install Network Extension**, then **Allow**, and enter your iPhone passcode. You only do this once.
5. Select the new profile and tap the start button (**▶︎**).

If the one-tap link does not open, open the [free VPN on iPhone page](https://proxyworkbench.com/iphone.html), expand **Button did not work?**, copy the profile link, and add it inside sing-box as a remote profile.

<div class="caution" role="note"><p>Strangers run these free servers and see which sites you open. Do not type passwords or open your bank through them.</p></div>

More details: [sing-box · Profile with controls](iphone-auto-switch.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">It does not work?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Try the next way</button>
    <button type="button" class="station iphone-prev" hidden>Previous way</button>
    <a class="iphone-alt-link" href="it-does-not-work.html" hidden>Open the help guide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="hiddify" data-short="Hiddify with our list" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Best match for you</span></p>

## Hiddify with our list in one tap

This works for all apps on your iPhone or iPad, with no computer needed. You install one free app from the App Store and add our open server list (checked every 3 hours).

1. Install **Hiddify Proxy & VPN** from the [App Store](https://apps.apple.com/app/id6596777532), developer Holistic Resilience. It is free and needs iOS or iPadOS 15.5 or newer.
2. Open Hiddify. On the first launch, choose the country where you are now under **Region**, or **Other** if it is not there, and tap **Start**.
3. On the iPhone, tap the one-tap button below to add our full server list (or open the [servers page](https://proxyworkbench.com/servers.html) and tap **Hiddify** in the row of any country except your own). Allow Hiddify to open.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Add our list to Hiddify</a></p>

4. Hiddify asks **Add profile?** Tap **OK** and wait until the list is added.
5. Tap the big round **Tap to connect** button. Hiddify chooses the fastest server on its own.
6. The iPhone asks about a VPN configuration: tap **Allow**, then enter your iPhone passcode. You only do this once.
7. Wait for **Connected** and open the site or app you need.

If a site still does not open, Hiddify may have picked a server in your own country: tap the server card below the big button and choose a server in another country.

If the one-tap link does nothing, open the [servers page](https://proxyworkbench.com/servers.html), tap **Copy link** (or hold and copy the **mirror** link next to it), then in Hiddify tap **+** at the top right and **Clipboard**. To get a fresh list later, tap the button with two arrows on the profile card. Other people make Hiddify, and this project does not control it.

<div class="caution" role="note"><p>Strangers run these free servers and see which sites you open. Do not type passwords or open your bank through them.</p></div>

More details: [A free VPN on an iPhone without a computer](iphone-without-computer.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">It does not work?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Try the next way</button>
    <button type="button" class="station iphone-prev" hidden>Previous way</button>
    <a class="iphone-alt-link" href="it-does-not-work.html" hidden>Open the help guide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Best match for you</span></p>

## Karing (the second app when Hiddify does not work)

Use **Karing** if Hiddify is missing in your App Store, refuses to connect, or if you want the iPhone Shortcuts automation below. Karing is free (developer Supernova Nebula LLC, iOS or iPadOS 15.0 or newer).

1. Install [Karing](https://apps.apple.com/app/id6472431552) from the App Store.
2. Open the [servers page](https://proxyworkbench.com/servers.html) on the iPhone and tap **Copy link** in the row of the country you want (avoid your own country). If GitHub does not open, hold your finger on the **mirror** link next to it and copy it instead.
3. Open Karing and tap **Accept & Continue**. Choose your language and tap **Next** at the top right. Under **Country Or Region**, choose where you are now. Tap **Next**, then **Done** on the last screen without changing anything else. The menu for adding a list opens on its own.
4. Tap **Import From Clipboard** and allow pasting if the iPhone asks.
5. On the **Add Profile Link** screen, the address is already filled in. If **Remark** is empty, type any name there. Tap the check mark at the top right, wait for **Added successfully** and tap **Ok**.
6. Tap the arrow at the top left to return to the main screen, then tap the round button with the red shield at the bottom. When the iPhone asks about a VPN configuration, tap **Allow** and enter your passcode.
7. When the shield turns green, open the site or app you need.

To turn the VPN off, tap the same shield. Karing updates the list on its own every 12 hours. To refresh by hand, open **My Profiles** and tap the cloud with an arrow. Check the developer name in the App Store (Supernova Nebula LLC) so you do not install a paid look-alike.

<div class="caution" role="note"><p>Strangers run these free servers and see which sites you open. Do not type passwords or open your bank through them.</p></div>

More details: [A free VPN on an iPhone without a computer](iphone-without-computer.md#if-hiddify-is-not-in-your-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">It does not work?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Try the next way</button>
    <button type="button" class="station iphone-prev" hidden>Previous way</button>
    <a class="iphone-alt-link" href="it-does-not-work.html" hidden>Open the help guide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="your own key" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Best match for you</span></p>

## Your own key or server

If you already have a server link (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) or an `https://` subscription, add it directly on the iPhone. It works without a computer and keeps working when you leave home.

1. Copy the whole line, from the first letter to the last.
2. Install **Hiddify Proxy & VPN** from the [App Store](https://apps.apple.com/app/id6596777532) (developer Holistic Resilience). If it is not in your App Store, install [Karing](https://apps.apple.com/app/id6472431552) (developer Supernova Nebula LLC).
3. In Hiddify, tap **+** at the top right and **Clipboard** (allow pasting if asked). In Karing, open **My Profiles** (or the add menu), tap **Import From Clipboard**, type a name in **Remark** if empty, and tap the check mark at the top right.
4. Tap the big connect button (in Karing, the round shield). When the iPhone asks about a VPN configuration, tap **Allow** and enter your passcode.
5. Open the site or app you need.

**Have a paid proxy with a login and password, or want the computer to prepare the QR code?** Open Proxy Workbench on the computer, choose **Internet**, press **I have my own proxy**, paste the line and press **Check and connect**. Then press **All ways and settings**, **Connect a phone, a TV, a console or a router**, **iPhone and Apple TV** and **With my server**. Scan the code with your iPhone camera and follow the page.

Keep your link private: anyone who has it can use your server. The hosting company or proxy seller sees where the traffic goes. Guides: [Connect your own server](i-have-a-key.md) · [Connect through my own proxy](own-proxy.md) · [Set up your own server](own-server.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">It does not work?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Try the next way</button>
    <button type="button" class="station iphone-prev" hidden>Previous way</button>
    <a class="iphone-alt-link" href="it-does-not-work.html" hidden>Open the help guide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="computer in the same Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Best match for you</span></p>

## Through the computer in the same Wi-Fi (one QR code)

You do not need any app on the iPhone. Your computer stays on and shares its VPN connection with Safari and most apps over your home Wi-Fi. No Proxy Workbench yet? [Download it for your computer](https://proxyworkbench.com/download.html).

For a single file, choose **iPhone and Apple TV → Home Wi-Fi** and [install the Wi-Fi profile](phone-iphone.md#2-without-apps-over-this-wi-fi). If the computer is off, Safari waits or shows an error by default.

The manual setup below allows direct access on failure.

1. On the computer, open Proxy Workbench, choose **Internet**, press **Connect** and wait for **You are connected**.
2. Press **All ways and settings**, then **Connect a phone, a TV, a console or a router**, **iPhone and Apple TV** and **Without apps, over this Wi-Fi**. You see a QR code.
3. Point the iPhone camera at the code and open the page. On that page, tap **Copy the address**.
4. On the iPhone, open **Settings → Wi-Fi** and tap the “i” next to your network.
5. At the very bottom, open **Configure Proxy**, choose **Automatic**, paste the address into **URL** and tap **Save**.
6. Go back to the phone page and tap **Check**.

**Good to know:** calls, games, mail and some messengers go past the computer (Telegram has its own button on the same page). Up to 8 devices can connect at once. If the computer turns off or loses its connection for about a minute and a half, the iPhone silently switches back to direct internet. **When you are done, set Configure Proxy back to Off** so sites do not stall while the computer is off.

<div class="caution" role="note"><p>If the computer uses free servers, strangers run them and see which sites you open. Do not type passwords or open your bank through them.</p></div>

More details: [Connect an iPhone: three ways](phone-iphone.md#2-without-apps-over-this-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">It does not work?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Try the next way</button>
    <button type="button" class="station iphone-prev" hidden>Previous way</button>
    <a class="iphone-alt-link" href="it-does-not-work.html" hidden>Open the help guide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="the home gateway" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Best match for you</span></p>

## The home gateway (all apps, no app on the iPhone)

This is for a Linux computer that stays on at home and connects to the router with an Ethernet cable (a NAS, a Raspberry Pi or a mini computer with Docker; see the [requirements](home-gateway.md#will-it-fit-me)). Wi-Fi on the Linux computer does not work, and Docker on Windows and Mac cannot give a container its own address in your home network. Nothing is installed on the iPhone, and every app's IPv4 traffic goes through the gateway while you are on home Wi-Fi (turn IPv6 off in your router so traffic does not go past it).

1. Download [compose.gateway.yml](../../compose.gateway.yml) into a folder on your Linux machine.
2. Create a `.env` file beside it using the values from `ip route` (put values in single quotes):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Have your own key or subscription? Put it in `PW_VPN_KEY='...'` and remove `PW_VPN_STRANGERS`.
3. Start the container: `docker compose -f compose.gateway.yml up -d`.
4. Wait until `docker compose -f compose.gateway.yml ps` shows `healthy`.
5. Print the exact numbers for your iPhone:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   If your router gives out IPv6, turn IPv6 off in the router settings first, otherwise part of the traffic goes past the VPN.

6. On the iPhone, open **Settings → Wi-Fi** and tap the “i” next to your home network. Open **Configure IP**, choose **Manual**, enter the **IP Address**, **Subnet Mask** and **Router** from the output above, and tap **Save**. Then open **Configure DNS**, choose **Manual**, remove the old DNS entries, add the **DNS** address from the output and tap **Save**.

When you leave home or want normal internet back, switch **Configure IP** and **Configure DNS** back to **Automatic**. If no VPN server answers, IPv4 traffic stops instead of leaving directly (with IPv6 turned off in the router, nothing leaves directly).

<div class="caution" role="note"><p>With <code>PW_VPN_STRANGERS='yes'</code>, strangers run the servers and see which sites you open (banks, payment services, seller accounts and state services from our list go directly unless address hiding is on). Do not type passwords or open your bank through free servers.</p></div>

More details: [VPN for the whole home: console, TV, iPhone](home-gateway.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">It does not work?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Try the next way</button>
    <button type="button" class="station iphone-prev" hidden>Previous way</button>
    <a class="iphone-alt-link" href="it-does-not-work.html" hidden>Open the help guide</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Turn on by itself

For a one-tap VPN button, connect once in sing-box or through your own IKEv2 profile. Open **Shortcuts**, tap **+**, search for VPN and choose Connect with your saved VPN. Add the shortcut to your Home Screen.

For automatic starts, open **Automation → + → App**, pick your apps, choose **Is Opened** and **Run Immediately**, then select the shortcut. You can also [add a rule for unfamiliar Wi-Fi](iphone-auto-vpn.md). Connecting can take a few seconds.

To stop automatic starts, disable the rule in Shortcuts. If VPN still reconnects, check **Connect On Demand** in VPN settings.

</section>

More iPhone guides: [all five free apps](iphone-apps.md) · [older iPhone (iOS 12–14)](iphone-old.md) · [auto-start on Wi-Fi or per app](iphone-auto-vpn.md) · [bypass VPN for one app](iphone-exclude-app.md) · [broken after an iOS update](iphone-after-update.md) · [encrypted DNS and Wi-Fi proxy](iphone-dns-proxy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
