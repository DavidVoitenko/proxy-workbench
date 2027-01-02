# Android 8 and 9: old phones and TV boxes
[Русский](old-android.ru.md)

Workbench VPN runs on Android 8.0, 8.1 and 9 from version 4.7.0. Version 4.6.1 and older need Android 10. The button, the search for servers and the other pages are the same as on a new phone. This page tells what an old Android does differently.

## Install the app

1. Look up the version of your system in **Settings → About phone**, on a television in **Settings → About** or **Device Preferences → About**. You need Android 8.0, 8.1 or 9 (Android 7 and older cannot install the app).
2. Open the [download page](https://proxyworkbench.com/download.html#android). On a phone take the `ARM64` file. TV boxes and small phones often need `ARMv7`. [Which file to take](personal-vpn-android.md#which-file-to-take).
3. Install the file, open **Workbench VPN** and press **Connect**. The first time, choose **Got it, connect** or **Without strangers’ servers**, and approve Android’s VPN permission prompt.

On a television the steps with the remote are in [Android TV and TV boxes](../start/android-tv.md). For Fire OS 7 see [Fire TV](../start/fire-tv.md) and [Fire tablets](../start/amazon-fire-tablet.md).

<a id="switch"></a>

## Check one switch yourself

Android has two switches for a VPN: **Always-on VPN** and **Block connections without VPN**. With both of them on, Android itself closes the internet while the VPN is not running, for example when the system has closed the app to free memory.

Since Android 10 the system tells the app whether these switches are on. Android 8 and 9 do not. So the app never says there that sites stay closed when the VPN stops. It asks you to look:

1. Open **More → Turn on automatically**.
2. Press **Open the Android settings**.
3. Tap the gear next to **Workbench VPN**.
4. Turn on **Always-on VPN**, then **Block connections without VPN**.
5. Go back to the app and press **Connect** if the VPN is off.

The apps that you keep outside the VPN then have no internet. To undo it, turn both switches off in the same place.

**Your TV box has no such page?** Many boxes leave it out, and then the main page of the settings opens instead. While the app is running, it closes the internet itself when a server is lost. If Android closes the app, sites open directly, without the VPN. Look at the sign of the VPN before you open something that must not see your address.

## What else is different

- **App updates.** Silent updates start in Android 12, so Android 8 and 9 ask before every installation. The app shows a notification, and you confirm.
- **App lock.** It opens the usual window for the PIN, the pattern or the password of the phone.
- **Saving a picture with a result.** The button is named **Save** (instead of **Save to the gallery**). Android asks where to put the file. The app needs no access to your other files for that.
- **A site does not open?** An old Android does not tell why a name was not found, so the explanation can be shorter.

## If the phone is slow or has little memory

- Let the app run in the background: **More → Turn on automatically → Does the VPN stop by itself?**
- Close games and the browser before the first search for servers. It is the hardest part, later connections are lighter.
- On a phone with 1 GB of memory choose one server that works instead of searching each time.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions). Name the model and the version of Android.
