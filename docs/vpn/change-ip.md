# Change the IP address
[Русский](change-ip.ru.md)

You can ask your mobile proxy provider for a new IP address, reconnect your own device or change the public IPv4 address of your cloud server. Choose the connection you use.

## Get a new address for my mobile proxy

1. Open Proxy Workbench and choose **Internet** on the left.
2. [Connect through your mobile proxy](../start/own-proxy.md). The app checks the address through the current connection.
3. Open **All ways and settings**.
4. Choose **Get another IP address** (opens **Change IP address**).
5. Open **Your mobile proxy**.
6. Paste the provider’s link into **Link that changes the address**. Use HTTPS. Keep the link private like a password.
7. Press **Change the address**. The app saves the link on this computer and sends the request. Next time leave the field empty.

- **More settings**. Before pressing **Change the address**, set **Pause between changes, seconds**. The default is 60 seconds; clearing the field sets it to 0. If you ask too soon, wait and press the button again. To change the settings later, paste the link again.
- **The provider asks for a POST request**. Tick this under **More settings** only if the provider specifies `POST`. Otherwise the app uses `GET`.
- **Allow a link without encryption (http)**. With this option, others on the network could read and use an HTTP link.
- **Forget the link**. Removes the saved link from this computer.

If a stranger runs the proxy or server, do not enter passwords or open your bank through it.

## Check who may lose internet access when I reconnect

1. Open Proxy Workbench and choose **Internet** on the left.
2. Under **All ways and settings** → **Get another IP address**, open **Your own modem or phone**.
3. Choose your **Device**. For **Android phone on a cable**, you need `adb` on the computer, USB debugging on the phone and permission for this computer.
4. Fill in the device settings shown. For **Keenetic / Netcraze**, the modem name in the router is required.
5. Press **See what will change**. You can stop here. The app estimates how long you’ll be offline and warns if everyone on the router could lose access. Calls and downloads may stop.
6. If asked, tick **This may be the only connection of this computer. Cut it for a moment anyway** only when you can go offline. The app checks the preview again automatically before enabling **Change the address**.
7. Press **Change the address**. The device reconnects. Your provider may give you the same address.

Open **Details** to compare **Before** and **After** when both addresses are available. The check uses the computer’s direct internet connection. It can go through another device if you have several connections.

## Save my cloud access key and find my server

1. Open Proxy Workbench and choose **Internet** on the left.
2. Under **All ways and settings** → **Get another IP address**, open **Your own cloud server**.
3. Choose your **Provider**. The choices are **Hetzner**, **DigitalOcean**, **Vultr**, **Scaleway** and **Amazon Lightsail**.
4. For Scaleway or Lightsail, fill in **Region or zone, as in the provider’s panel**. Use the zone for Scaleway and the region for Lightsail.
5. For Lightsail, enter the **Access key ID**.
6. Paste the key into **Access key of the provider (API token)**. For Lightsail, use the secret part of the key.
7. Press **Show my servers**. The app saves the key in the system password store before it asks for the list. Next time leave the key fields empty.

To save the key from a terminal instead, run `proxy-workbench unblock cloud token --provider hetzner` for Hetzner (with the Windows installer, use `proxy-workbench-cli` in place of `proxy-workbench`). Enter the key at the hidden prompt.

- **Forget the access key**. Asks the system password store to delete the selected provider’s key. The app shows the same confirmation even if the store had no key or could not be reached, so check the store if you need to be sure. The key stays valid with the provider.

## Check the cost and change my server’s address

1. Open Proxy Workbench and follow **Internet** → **All ways and settings** → **Get another IP address** → **Your own cloud server**.
2. Choose a running server in **Name or number of the server** from the [list above](#save-my-cloud-access-key-and-find-my-server). The list shows only the first address, if any.
3. If the server has several addresses, enter the exact IPv4 address to replace in **Blocked address, if the server has several**.
4. To keep the old IP in your account, tick **Keep the old address too, it may cost money**. The provider may detach it from the server. A dynamic address can still be lost.
5. Press **See what will change** to review the price and warnings without changing the server. The server may restart, connections may drop and a deleted address cannot be recovered. You may need to set up the new address on the server.
6. If you agree, tick **I understand what it costs and what will be deleted**.
7. Press **Change the address**. Do not run this while connected through the same server. The app tries up to three addresses to find one it can reach on your saved non-UDP port for that server (or port 22 if none), allows up to three changes per 24 hours, and adds updated personal keys pointing to the new address while turning off the old-address copies.

Check any addresses the app says are still in your account. The provider may keep charging for them.

## Finish a change that was interrupted

1. Open Proxy Workbench and choose **Internet** on the left.
2. Under **All ways and settings** → **Get another IP address**, open **Your own cloud server**.
3. Find the interrupted change by provider and time. Make sure the saved key is for the same account as before.
4. Select the same **Provider**.
5. For Lightsail or Scaleway, enter the original region or zone. **Finish it** covers all unfinished changes for that provider in that region or zone. It may release extra addresses.
6. Press **Finish it** beside the record. The app keeps the new address if it already verified it. Otherwise it tries to restore the previous address.
7. Check each affected server in the provider’s panel. The app shows only the last result.

- **Close the record**. If the change cannot be finished, first check in the provider’s panel that no unwanted addresses remain. Confirm only then. This closes just that record and leaves the provider’s account unchanged.

## If it did not work

- **Paste the link from the provider first.** Paste the full HTTPS link for changing the address. The proxy’s address and port go in the connection settings.
- **The request went through, but the address could not be checked.** Open **Details**. For a modem, this can also mean the address stayed the same or the check went through another connection.
- **The device did not come back to the internet. Turn it off and on again.** Restart the modem or router before trying again.
- **The server has several addresses. Write the blocked one into the form.** Copy the exact address from the provider’s panel and press **See what will change** again.
- **The provider did not tell the price. Look it up in its panel first.** Check the cost of unused addresses too before you agree.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
