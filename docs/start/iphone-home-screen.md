---
layout: guide
lang: en
title: "Proxy Workbench on the iPhone Home Screen"
description: "Add the icon in Safari, import a country profile and connect through a shortcut. Check the country websites see and keep the last result offline."
entrance: open
order: 14.06
---

# Proxy Workbench on the iPhone Home Screen

[Русский](iphone-home-screen.ru.md)

Open [Proxy Workbench](https://proxyworkbench.com/my.html) in Safari on iPhone or iPad. Tap **Share → Add to Home Screen**. If you see **Open as Web App**, leave it on. Tap **Add**. Open the new icon while online.

We find, check and update the servers. The [sing-box app by SagerNet and its contributors](https://github.com/SagerNet/sing-box-for-apple) turns on VPN. Its [licence is GPL 3 or later](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Strangers run the free servers and may see which sites you visit. Avoid passwords and banking.

## First connection

1. Tap **Set up**, then [**Install sing-box from the App Store**](https://apps.apple.com/app/id6785326793). Skip installation if you already have the app.
2. Keep **All countries** or tap **Choose a country**. Tap **Add to sing-box**, then **Open** and confirm the import. In sing-box, tap **Import**, then **Create**.
3. The first time, tap **Install Network Extension** in sing-box, then **Allow**, and enter your iPhone passcode. Select the new profile and tap ▶︎. On the setup page, tap **Check VPN**.

Want to pick countries for individual sites or block ads? In step 2, keep **All countries** and select **Profile with controls**. This option starts off. The page checks the list on GitHub. If the profile is missing, the regular one stays selected. Clear the checkbox to choose the regular profile again. In sing-box, open [Groups](iphone-auto-switch.md). If you’ve already added both profiles, switch back to the regular one in sing-box.

## Use the big button to connect

1. In **Shortcuts**, tap **+** and search for **sing-box**. Add **Start sing-box** and choose the Proxy Workbench profile you just used.
2. Name the shortcut **Proxy Workbench**. Run it in Shortcuts and check the connection in sing-box.
3. In our web app, open **Connect in one tap** and turn on **Use my Proxy Workbench shortcut**. **Connect** now [runs that shortcut](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS may ask for confirmation. Turn the option off to restore **Set up**. To disconnect, use sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) targets iOS 16 and later. The actions you see depend on your version of the app and iOS. If it is missing, on iOS 16.4 or later try Apple's [Set VPN](https://support.apple.com/en-us/101583) action. Choose **Connect** and the **sing-box** VPN configuration. If it isn't listed, connect in sing-box. The import link only adds a profile.

To change countries, add the new profile and select it in sing-box. If the shortcut specifies a profile, select the new one there too.

## What the check means

**Check VPN** asks Cloudflare which country it sees for your IP address. Compare it with your own country. If you check again with the page still open, it also compares the two addresses. The result is a clue. A VPN can use a server in your country, and a proxy can also change the address. Only iOS and sing-box can confirm the VPN switch. For more detail, [check the connection](https://proxyworkbench.com/vpn-check.html).

Open the icon from the Home Screen. Under **Add to Home Screen**, turn on **Keep an offline copy**. Wait for **Ready offline**. The device keeps the page, the chosen country, the last checked country and check time, and public server counts (**Profile with controls** starts off and is not saved). It does not save your IP address. Turn the option off to remove the copy. Safari and the icon may keep separate settings. Offline results describe the last check only.

## Not working?

- **Same country?** The server may be in your country. Check the profile and VPN switch in sing-box. Choose another country and tap **Check VPN** again.
- **Offline?** Connect to Wi-Fi or turn on mobile data and tap **Check VPN**.
- **List over a day old?** Tap **Update list** and refresh the profile in sing-box.

1. If import fails, open **Not working?** and copy the address into a new remote profile in sing-box. Name it **Proxy Workbench**.
2. If the shortcut fails, check its name and profile. Try turning on VPN in sing-box.
3. Refresh the country list and try a different profile. See [VPN on iPhone without a computer](iphone-without-computer.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
