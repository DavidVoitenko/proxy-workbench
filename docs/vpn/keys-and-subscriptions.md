# Keys and subscriptions

[Русский](keys-and-subscriptions.ru.md)

A VPN key gives you access to a server. A subscription link gives you a list of servers that Proxy Workbench keeps up to date.

## Connect with a key or a subscription link

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **I have my own proxy**.
3. In **Paste the line from the seller**, paste the whole link. A key can start with `vless://`, `trojan://` or `ss://` (Shadowsocks). For a subscription, use the `https://` link from your provider.
4. Press **Check and connect**. For a subscription, the app downloads the list first.
5. Wait for **You are connected**. If you have other keys, look in **My servers** for the one marked **In use**.

To save several keys without connecting, paste one per line in step 3. Instead of step 4, open **What else fits** and press **Add only**. The app skips duplicates and shows which lines it could not read. If you are already connected, press **Add**.

Keep keys and subscription links private. When you use a stranger’s server or proxy, do not enter passwords or open your bank account.

## Bring servers over from another app

1. Open a terminal in the folder with your UTF-8 configuration file. You need the `proxy-workbench` command.
2. Run `proxy-workbench unblock add --file FILE` with your file name in place of `FILE`. For a WireGuard or AmneziaWG profile named `tunnel.conf`, use `proxy-workbench unblock add --file tunnel.conf`.
3. Check how many keys were added and how many were already saved. The command also shows up to 20 skipped entries.

The app reads supported servers from Clash YAML, sing-box and Xray JSON, and Shadowsocks JSON (SIP008). Routing rules stay in the original app. Importing a file does not start a connection.

For WireGuard and AmneziaWG, the app reads the tunnel settings in `[Interface]` and adds a server for each valid `[Peer]` with an `Endpoint`.

## Check data use and the end date of a subscription

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Expand **For experienced people**.
4. Open **My servers**.
5. Find your provider under **Subscriptions**. You can see the server count and the last successful update. If the provider sends a data limit, you also see how much you have used. The end date appears when the provider supplies it.

While connected, the app checks about every 10 minutes for lists due for an update. The usual interval is 12 hours unless the provider specifies another one.

- **Refresh**. Get the latest list now. If the download fails, your previous keys stay.
- **Delete**. Confirm to remove the subscription link and the keys that came only from that subscription. Keys you also added by hand or got from another list stay.

## Find a working server and use it

1. Open **My servers** as shown above.
2. If you have at least 10 servers, type part of a name in **Find by name**.
3. Open **Details** for a server. You can see its address and port, connection type, protection and, when available, the site name the network sees.
4. Press **Check**. Look for the response time in milliseconds beside the name. If the check fails, **Details** shows the reason and error code.
5. Press **Use** beside the server name to connect through that server. The active server is marked **In use**.
6. When you want the app to pick a server again, press **Choose automatically again**.

**Check all** tests available servers that are turned on, even those hidden by a name search. If you chose a country, the app checks only servers there.

## Rename a server or take it out of the list

1. Open **My servers** as shown above.
2. Open **Details** for the server.
3. Press **Rename**.
4. Type a name in **New name**.
5. Press **Save**. You can now find the server by that name.

- **Turn off**. The app skips this server but keeps its key in the list. Press **Turn on** to use it again.
- **Delete**. Press it in **Details** to remove one key after confirmation. The same subscription will skip that key on its next update.
- **Delete those that do not work**. This appears above the list if any checks failed. The number in parentheses counts every server that failed its last check, even those hidden by a name search. Check the count before you confirm. You cannot undo the deletion.

## Try another address for the same server

1. Open **My servers** as shown above.
2. Open **Details** for a key that uses a content delivery network (CDN).
3. Press **Find a working address**. If the app warns that the check will reveal a hidden site name to the network, continue only if you agree.
4. Press **Use** beside one of the addresses that answered. This saves a separate key and keeps the original.
5. Press **Use** beside the new entry in the server list to connect through it.

The check needs TLS and a domain name. It works with VLESS, VMess or Trojan over WebSocket or gRPC, and with some VLESS keys over XHTTP. You may see up to five addresses.

## Replace a local subscription link after sleep

Use these steps for a link you created in Proxy Workbench for a VPN app on this computer. The old link stays closed. You have up to 30 minutes from the interruption to replace it, less if the original link expires sooner.

1. Open Proxy Workbench and choose **Sources** on the left.
2. Expand **More settings** if you see it.
3. If you see **Show VPN setup for this session**, save any edits first. Press the button and confirm the reload. Then return to the same place.
4. Open **VPN setup · preview** (under **Your proxies and providers**).
5. Press **Review interrupted subscriptions**. This appears only when there is a saved setup to review. Each review is valid for up to two minutes.
6. Select the proxies you still trust. Country rules require all the original entries.
7. If the link was limited to certain sites, enter the same domains or country and domain pairs in the same order.

Once the list is ready, tick **I trust these personal proxies for this operation.**

- **Include passwords**. You can leave this box unchecked if it appears. Anyone with the link can read the passwords if you include them.
- **Create replacement link**. Confirm that you want a new link. Nothing connects automatically.
- **Copy**. Press it within one minute, before the field disappears. Replace the old link in your local VPN app.

## If it did not work

- **This does not look like a link or a proxy. Copy it once more, from the first letter to the last.** Paste only the link, without any text around it.
- **The subscription did not load. Your previous keys are kept. Check the address or try from another network.** Once you have a connection, press **Refresh** beside the subscription.
- **No other address answered. Try another key.** Keep the original entry and try **Check** on another server.
- **The review expired or the connection changed. Review the selection again.** Press **Review interrupted subscriptions** again and select the entries you trust.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
