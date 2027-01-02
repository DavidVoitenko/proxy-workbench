---
layout: guide
lang: en
title: "Android TV, Google TV, TV boxes, Apple TV, Samsung and LG"
description: "Install the app on Android TV, Google TV and Fire TV, and see what works on Apple TV, Samsung and LG."
entrance: open
order: 20
---

# Android TV, Google TV, TV boxes, Apple TV, Samsung and LG

[Русский](android-tv.ru.md)

On Android TV, Google TV, TV boxes and Fire TV (where APK files can be installed), the app installs directly on the TV. For TVs without Android and Apple TV, use a router, whole-screen mirroring, an HDMI cable, or a proxy setting where available.

Not sure which system your TV has? [Which way fits my TV](tv-brands.md). For a Fire TV Stick see [Fire TV](fire-tv.md) (it needs Fire OS 7 or newer). For Tizen and webOS see [Samsung and LG](tv-samsung-lg.md).

**The button you need: Connect**

## On Android TV, Google TV, a box or Fire TV

You need Android 8 or newer ([what is different on Android 8 and 9](../phone/old-android.md)). Take `android-arm64.apk`. If the TV refuses it, take `android-armv7.apk`. See [which file to take](../phone/personal-vpn-android.md#which-file-to-take).

### How to put the APK on the TV

- **From a computer on your home network.** Connect both devices to the same trusted home network. Turn on network debugging (or wireless debugging on newer Android TV and Google TV, or ADB Debugging on Fire TV with Fire OS 7 or newer) in Developer options on the TV. Open Proxy Workbench on the computer and go to **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Android TV, Google TV or Fire TV → Find a TV**. Search and transfer go directly to local devices, outside the VPN. Wireless debugging with a pairing code uses Android Platform Tools (`adb`) installed on the computer. Check the TV address, press **Install on the TV** and approve debugging on the TV (choose allow once and leave "Always allow" off). The computer checks the SHA-256 and signature of the APK before sending it. After installation, turn debugging off and remove this computer from paired devices on the TV.
- **Through a browser or Downloader on the TV.** Open a browser or the Downloader app on the TV, go to the [download page](https://proxyworkbench.com/download.html), and download the Android APK.
- **On a USB stick.** Download the APK on a computer, copy it to a USB stick, plug the stick into the TV, and open the file with a file manager.
- <a id="from-a-phone"></a>**From an Android phone with Share over Wi-Fi.** On the phone open **Workbench VPN** and tap **More → Share the app → GitHub does not open?**. Under **Which device is it for?** choose **A TV, a TV box or an old phone**. The phone holds only the file for itself, so the first time tap **Download the file**: it fetches the right one of the same version, checks its checksum and signature and keeps it until the next version. Then tap **Share over Wi-Fi**. In the TV browser or Downloader on the same Wi-Fi, open the address shown on the phone and download the first file. Android says that it does not fit? Take the second file on that page, it is the one of the phone. The TV needs no internet for this. Without internet on the phone only the file that is already there can be handed over, so fetch the other one before a trip.

### Allow installation and connect with the remote

Menu labels differ slightly across system versions.

- On Android TV and Google TV open Settings → System → About (on older Android TV: Settings → Device Preferences → About), highlight Android TV OS build (or Build), and press OK 7 times to unlock Developer options. Then open Settings → Apps → Security & restrictions (or Special app access → Install unknown apps) and allow your browser, Downloader or file manager.
- On Fire TV open Settings → My Fire TV (or Device & Software) → About, press Select 7 times on the device name to unlock Developer Options, press Back, open Developer Options, and turn on Install Unknown Apps (or Apps from Unknown Sources) for Downloader or your browser.

1. Install the APK and open **Workbench VPN** from the TV app list.
2. A bright outline marks the focused item. The big **Connect** button is focused first: press **OK**.
3. Use the arrow keys to choose **Got it, connect** or **Without strangers’ servers**, then confirm the Android VPN permission prompt. Back returns to the previous screen; pressing down below the last row reaches the bottom tabs.
4. After installation, turn off the unknown-apps installation permission for the browser or Downloader.
5. To start with the TV after a restart, open **More → Turn on automatically** and enable Always-on VPN in Android settings.

With the remote:

- Small buttons inside a row, such as the star and the three dots of a server: press the right arrow on the row. The left arrow leads back.
- Long pages, such as **Countries** and **More**: the left arrow leads from any row straight to the tabs at the bottom.
- Long texts move with the down arrow, also where there is nothing to press.
- **Links.** If the TV has no browser, it shows the address and a code for your phone.
- <a id="help"></a>**Help in three questions, without internet.** Open **More → Help → Help in three questions**. Choose what you see and which network it is, and the app names one step with a button that leads there. The same help is under an error on the main page and on the page of the self-check.
- **Your own server without typing.** Open **More → My own server or proxy → Type on a phone**. Connect the phone to the same Wi-Fi, scan the code, paste the link or the line and press **Send to the TV**. The TV shows what has arrived and asks before it saves anything. The text goes over Wi-Fi without encryption, so do this only in your home network. The page on the phone works while the code is on the screen, for 15 minutes at most.

After standby, a restart of the TV, an update of the app or when Android has closed it, a VPN that was on comes back by itself. If you turned it off yourself, it stays off. Does your box close apps to save memory? Turn on Always-on VPN as in step 5.

When the app runs directly on the TV, the store, video, downloads and apps go through the VPN. Apps turned off in **More → Which apps use the VPN** go directly. Online games over UDP work when the chosen server passes UDP.

If you do not want to install the app, Android TV and Google TV also have a manual proxy under Settings → Network & Internet → your Wi-Fi network → Proxy settings → Manual. Share from a phone or computer as described in [a TV, a console or a router](tv-console-router.md), though installing the app directly is better.

## TVs without Android: Samsung, LG and others

Most home Samsung (Tizen) and LG (webOS) TVs have no proxy setting in their network menu: only IP and DNS are available. A manual proxy appears only on some older or commercial models.

- **Apple TV (tvOS).** Consumer Apple TV models have no manual proxy menu under Wi-Fi or Network settings (proxies on tvOS are set only with MDM or Apple Configurator configuration profiles). Use a free App Store VPN app (tvOS 17 or newer), the home gateway, a router, AirPlay whole-screen mirroring, or an HDMI cable. See [Apple TV through a VPN](apple-tv.md).
- **If a TV has a proxy setting.** Share the VPN from an Android phone (**More → Share the VPN**) or from a computer (**All ways and settings → Connect a phone, a TV, a console or a router → TV and console**). Enter the address and port in the TV proxy menu, leave login and password empty, and tap **Yes, allow**. Through a proxy, the store, video and downloads go through the VPN (TCP only); online play over UDP and apps that ignore the TV proxy go past it. When sharing stops, turn the proxy off on the TV so it has internet again.
- **HDMI cable or whole-screen mirror.** Connect a computer running Proxy Workbench to the TV with an HDMI cable and open the video on the computer. The cast or AirPlay button inside a video player does not help because the TV loads the video itself, past the VPN. Mirror the whole screen instead (some paid services forbid mirroring).
- **Home gateway on Linux.** If you have an always-on Linux computer connected to the router by Ethernet cable with Docker, you can run [VPN for the whole home](home-gateway.md) and enter only IP, Gateway and DNS on a Samsung, LG or Apple TV without touching the router.
- **A router.** A router with WireGuard or OpenClash and [your own server](i-have-a-key.md) works with the computer turned off. See [a TV, a console or a router](tv-console-router.md).

## If it did not work

- **The APK does not install.** Try `android-armv7.apk` and check that the device runs Android 8 or newer. Check the free space too: the page on which the phone hands over the app says how much the TV needs, usually 100 to 150 MB.
- **The box does not show the Android VPN permission prompt.** Some TV boxes remove that dialog, and the app reports it. Use an HDMI cable or a router instead.
- **Samsung, LG or Apple TV has no proxy menu.** That is normal on consumer Tizen, webOS and tvOS models. Use a router, whole-screen mirroring or an HDMI cable.
- **The TV lost internet after sharing stopped.** Turn off the manual proxy in the TV network settings.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
