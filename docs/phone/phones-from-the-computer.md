# Connect phones from the computer
[Русский](phones-from-the-computer.ru.md)

Use a QR code to put your servers on an Android phone or iPhone without typing the settings. You can also give the phone a list that updates itself.

## Find the phone settings on the computer

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Connect a phone, a TV, a console or a router**.

If you already see **Phone and other devices** under **Internet**, press it to go straight there.

Keep codes, links and files with your keys private. Anyone who gets them can use your servers. Strangers run the free servers and proxies, including those in the reserve. They can see which sites you open. Do not enter passwords or open your bank through them.

## Set up Workbench VPN on Android

1. Under **Phone and other devices** on the computer, choose **Android phone**.
2. Scan the first code with the phone camera to download Workbench VPN.
3. Install the downloaded `.apk` file. [Help with installation](../start/phone-android.md)
4. On the computer, press **The app is installed**.
5. In Workbench VPN, open **More → My own server or proxy → Scan a QR code**. On first launch, tap **Get started** first.
6. Scan the server code in the app. If there are several, press **Next** on the computer after each scan until the phone has read them all.
7. On the phone, tap **Add and connect**. Allow the VPN connection if Android asks.

The computer includes up to 15 servers from the reserve if it has some and you allow public servers on the computer. If there are no servers to pass on, the computer says so and the button reads **Go on**: skip the scan in the app and tap **Connect** on the phone to let it find a server.

## Connect an iPhone with my server or free servers

1. Under **Phone and other devices** on the computer, choose **iPhone**. Both devices need to be on the same home network.
2. Choose **With my server** or **With free servers**. The first choice appears only if you have [added your own server](../start/i-have-a-key.md) and it is enabled.
3. For free servers, press **Find servers and show the code** if the code is not already there.
4. Scan the code with the iPhone camera. The page is available for up to 15 minutes.
5. On the page, tap **Install** followed by the app name if you need the app.
6. Return to the page and tap **Add to** followed by the app name. If you see **Copy the keys** or a file instead, paste the keys or open the file in that app.
7. Turn on the connection in the app. Allow the VPN configuration if asked.

Safari may warn about the certificate on your computer. Continue only if the address matches the one on your computer and you trust the network. If the page asks for a code, enter the one below the QR code and tap **Receive**.

Your own server works without the computer after setup. The free list updates while Proxy Workbench is running and the phone is on the same Wi-Fi. Allow the app access to the local network if asked. Away from home, the phone keeps the last list. **Turn off** on the computer stops updates.

## Find an iPhone app for my servers

1. Open a terminal on the computer where you saved your servers.
2. Run `proxy-workbench unblock share --advise --country CC`. Replace `CC` with the two-letter code for the country of your App Store account.
3. Compare the number of keys each app can use. The command considers up to 15 servers and leaves out apps known to be missing from that store.
4. Open the link beside your choice on the iPhone to get the app.

## Use an app I already have

1. Under **Phone and other devices** on the computer, open **Choose another app**.
2. Select your app under **App on the phone**.
3. Choose a server under **Server**. If several have answered, you can select all of those together.
4. Press **Show QR code**. The computer lists any servers it skipped and why.
5. Scan the server code with the app on the phone. A separate code for installing the app may appear above it.

If there is no server code, use the option shown for your app. Transfer the result privately.

- **Copy link.** Lets you paste the link into the phone app.
- **Copy the settings.** Gives you the settings as text.
- **Save file.** Saves a file you can open in the phone app.

## Let my phone update a subscription on its own

1. In a terminal on the computer, run `proxy-workbench unblock list`.
2. Find the ID after **Subscription** on the line with your provider's address.
3. Run `proxy-workbench unblock share --subscription ID --page` with that ID. Leave the terminal open. The page stays open for 10 minutes by default (add `--minutes N` to change it).
4. On the same home Wi-Fi, scan the code with the phone camera.
5. Add the subscription to the app shown on the page. It can now get fresh servers directly from your provider, even when the computer is off.

## Send just one group of servers

1. Open a terminal on the computer that has the servers.
2. To send your own servers, run `proxy-workbench unblock share --group own --page`. For the reserve, use `proxy-workbench unblock share --group reserve --agree --page`.
3. On the same home Wi-Fi, scan the code while the command is running. The page stays open for 10 minutes by default (add `--minutes N` to change it).
4. Import the list into the app shown on the page. This gives the phone a copy of the list.

In the second command, `reserve` means servers saved for networks where few sites open. Replace it with `servers` for public servers that answered, `proxies` for working free proxies or `strangers` for all three groups together. The page offers up to 15 compatible entries from these groups. `--agree` saves your consent to use strangers' servers on the phone.

## Encrypt DNS requests on my iPhone

1. In a terminal on the computer, run `proxy-workbench unblock share --dns cloudflare`.
2. On the same home Wi-Fi, scan the code with the iPhone camera.
3. Open the page in Safari.
4. Tap **Download the setting** and allow the download.
5. Within 8 minutes, open **Settings → Profile Downloaded**.
6. Tap **Install** if the profile is the one you requested.

This needs iOS 14 or later. The page stays open for 10 minutes by default (add `--minutes N` to change it). Safari warns about the certificate on your computer, which is expected; continue only if the address matches and you trust the network. The profile encrypts DNS requests to Cloudflare (you can use `google`, `quad9` or `adguard` instead). It is not a VPN, and your IP address stays the same.

## If it did not work

- **The computer does not answer. Check that the phone is on the same Wi-Fi.** Use your home network on both devices. A guest network may keep them apart.
- **The time is over. Create a new code on the computer.** On the computer (for iPhone), press **Another way** and choose the same option again. In a terminal, repeat the command.
- **This app does not take this kind of key. Choose another app in the list above.** Open **Choose another app** and select a different one under **App on the phone**.
- **No servers of your own yet.** [Add a server](../start/i-have-a-key.md) on the computer or choose **With free servers** for the iPhone.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
