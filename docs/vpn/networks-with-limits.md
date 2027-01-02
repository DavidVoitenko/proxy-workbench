# Networks with limits
[Русский](networks-with-limits.ru.md)

Find out whether your network opens only approved sites. You can save public servers in advance or set up a way in through a server inside the country and another one abroad.

## Find out why only a few sites open

1. Open Proxy Workbench and choose **Internet** on the left.
2. Open **All ways and settings**.
3. Choose **Find out why a site does not open**.
4. In **Why does this site not open?**, press **Check whether only allowed sites open here**. Leave the site address blank.
5. Read the result. The app compares several sites. If other sites open too, you may have trouble with just one site.

## Save servers while the internet still works

1. On a network without limits, open **Internet** → **All ways and settings** → **Choose which sites go through the connection**.
2. If you accept the risk, tick **Also use servers and proxies of strangers**. Their owners can see which sites you visit. Never enter passwords or use online banking through them.
3. Press **Save**.
4. In **All ways and settings**, choose **Find out why a site does not open**.
5. Open **Only a few sites open here**. This is also where you will find the setup wizard.
6. Press **Refresh** below the wizard.
7. Check the number of saved servers and the date.

With your permission to use public servers, the running app tries to refresh the reserve daily. If it cannot download or check the list, it keeps the old reserve. A server that works today may fail under limits.

## Find out whether I need two servers

1. On the network with limits, open **All ways and settings** → **Find out why a site does not open** → **Only a few sites open here**.
2. Turn off all VPNs.
3. Under **Check the network**, press **Check from this computer**. If the app says an ordinary key with an approved site name is enough, stop here.
4. Under **A server abroad**, paste the key for your own server abroad (or pick an existing personal key from the list). The connection to it must be encrypted.
5. Press **Continue**.
6. On **Whose name is on the server**, if you accept the risk, tick **I understand that the provider knows who I am**. Traffic through the entry server can be traced back to you.
7. Press **Continue** to see providers.

**Prepare in advance** lets you start while the network is open. You still need the network with limits to check the entry address.

## Check an entry address before setup and track the cost

1. In the wizard under **Rent a server inside the country**, press **Copy the key**.
2. Paste it into the provider’s SSH key field when you rent the entry server. A provider on the list may give you an address that does not work here.
3. Enter the new public IP in **Server address**. Use a different address from the server abroad.
4. To track costs, fill in **What you paid, if you want to count**. Use one currency and enter numbers only, with up to two decimal places.
5. Press **Continue**. The total includes the current address and rejected addresses with amounts you entered.
6. Under **Check its address**, press **Check from this computer** on the restricted network. Keep all VPNs off.

- **Take another address** lets you enter a replacement and test it again. Enter the new cost too. A blank field here keeps the previous amount.
- **Another provider** takes you back to the provider list. Get the new address before giving up the old server.

## Check from a phone or ask someone on another network

1. In **Only a few sites open here**, go to the check for the network, the address or both servers.
2. Choose **Check from a phone** or **Ask someone who is there**.
3. Press **Copy link**. Share the link privately with someone on that network. In Workbench VPN on Android, open **More → Help → Somebody asked me to check** and tap **Scan a QR code** or **Paste the link**.
4. On Android, turn off Wi-Fi if you want to check mobile data (to check Wi-Fi instead, tap **Check this network anyway**). Leave all VPNs off.
5. After checking the destination, tap **Check**.
6. Tap **Share** or **Copy the answer** to take the result back to the computer.
7. Paste it into **Answer from the device** and press **Accept the answer**.

The answer works once, within 30 minutes of creating the task. A new task replaces the old one. At the last step the phone checks the entry only. The computer checks the full path.

## Answer a request on my computer

1. On the network you were asked to check, open **Internet** → **All ways and settings** → **Find out why a site does not open**.
2. Turn off all VPNs.
3. Under **Only a few sites open here**, open **Somebody asked me to check**.
4. Paste the whole link into **Link with the task**.
5. Press **Check**. If the app shows an address, confirm only if you trust the destination.
6. When you see **The answer is ready. Copy it and send it back.**, press **Copy**.
7. Send the answer privately to the person who asked.

## Set up the entry and check both servers together

1. After the address passes, switch to a network without limits.
2. In the wizard, check **User** and **SSH port** against the provider’s settings.
3. Press **Start setting up**.
4. Compare the SSH fingerprint with the one in the provider’s panel. Press **They are the same** only if every character matches.
5. Review the changes before pressing **Set up the server**.
6. Under **Check both servers together**, press **Check from this computer** on the restricted network. Keep all VPNs off.
7. When you see **Everything works.**, press **Connect**.

If you checked the entry from a phone, run the computer check too. If the two checks used different networks, try opening a blocked site on the phone to make sure.

## Go back to one server when the limits end

1. While limits are in place, open **Internet** on the left.
2. Press **Connect** on the main page. An active personal key, a chain or a preset way without a server can skip the automatic search.
3. If asked, choose whether the app may use other people’s servers.
4. Leave the automatic connection on when the limits end.

The app checks twice, 15 seconds apart. It tries your own server first, then public servers if allowed. It keeps the current connection if no single server opens the sites you need. Switching can interrupt open connections. The app waits during calls or games. This automatic return applies to a route the app found under limits, not a pair you connected manually in the wizard.

## If it did not work

- **Could not find out whether only allowed sites open here. Check the connection and try again.** Make sure you are on the network you want to check.
- **The task has expired. Make a new one.** Go back to the same check and send a fresh link.
- **The server inside the country does not answer.** Check that the server is running and port 443 is open in the provider’s panel.
- **The network has stopped letting the address through. Get another one.** Choose **Take another address** or **Another provider**.
- **The server inside the country answers, but no site opened through both. Check the server abroad and the clock on both servers and on this computer. Only then replace the key.** Repeat the check after correcting the time.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
