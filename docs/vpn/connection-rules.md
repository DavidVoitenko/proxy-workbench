# What goes through the connection
[Русский](connection-rules.ru.md)

On your computer, you can send all sites through a server or choose which ones go through it. Sites you open directly see your usual IP address.

## Use the connection for every site in my browser

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Press **Choose which sites go through the connection**.
4. Choose **Everything**.
5. Under **Where the connection applies**, choose **Browser and most programs**.
6. Press **Save**.
7. If you are offline, go back to **Internet** and press **Connect**.

This works in programs that follow the computer’s proxy settings. Other programs can still go online directly.

If you use a stranger’s server or proxy, its owner can see which sites you open. Do not enter passwords or open your bank through it.

## Use the server for some sites and open others directly

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Press **Choose which sites go through the connection**.
4. Choose one of the two rules below.
5. Enter one site per line, for example `example.org`. The rule covers its subdomains too.
6. Press **Save**.

- **Only sites from my list**. The listed sites go through the server. All others open directly.
- **Everything except**. The listed sites open directly. All others go through the server.

Keep each site on just one list. The app remembers both lists. If a site is on both, the other list takes priority.

To save data on your server, keep **Only sites from my list** selected. Under **More settings**, turn on **Open sites without a server when that is enough** and press **Save**. The app tries to get around blocks on sites outside your list. Those sites still see your IP address.

## Find a connection that opens every site I need

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Press **Set which sites must open**.
4. Expand **Which sites must open?**
5. Enter up to eight site names, one per line, for example `example.org`.
6. Press **Save**.

The search only accepts a connection that opens all these sites. This list leaves your routing rules unchanged. To check the sites again while connected, press **A site stopped opening**.

For each of these sites the app remembers the servers that have opened it lately and tries them first the next time, so the search is shorter. It keeps up to 12 servers for a site, for 14 days and only on this computer. A server that the site refuses leaves the list at once. Take a site out of your list, and the app forgets everything about it.

## Hide my IP address even if the server stops working

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Press **Choose which sites go through the connection**.
4. Choose **Everything** so no site goes directly.
5. Tick **Always hide my address**.
6. Press **Save**.

The search skips methods that leave your IP address visible. If no server works, the app blocks traffic that uses the connection. **Always hide my address** overrides **Only sites from my list** and puts **Everything except** on hold: your exceptions go through the server as well, and stay saved in your list.

Browser calls and some programs can ignore the system proxy. To include them, choose **Whole computer, every program (VPN)** if available. The computer asks for permission.

## Choose how the app uses my servers

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Press **Choose which sites go through the connection**.
4. Expand **More settings**.
5. Under **How to choose a server**, choose an option below.
6. Press **Save**.

- **The fastest one**. The app compares response times and picks a server that answers quickly.
- **The first working one, in order**. The app tries servers in order and uses the first one that works.
- **Several at once**. Different sites can use different servers at the same time. Connections to the same site usually stay on one server.

These choices apply to [servers you add](../start/i-have-a-key.md). The automatic search for free servers makes its own choice.

## Go through two servers in a row

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Press **Choose which sites go through the connection**.
4. Expand **More settings**.
5. Under **Double protection with two servers you choose**, choose the **First server**.
6. Choose a different server under **Second server (sites see it)**.
7. Press **Save**.

The second server sees the address of the first. Sites see the address of the second. This can be slower. To stop using the pair, choose **Do not use** in both lists and press **Save**.

## Go through three or more servers

1. Open a terminal on the computer with Proxy Workbench.
2. Run `proxy-workbench unblock list` to see the server IDs.
3. In `proxy-workbench unblock up --chain ID1,ID2,ID3`, replace the IDs with different server IDs in order, starting with the one your computer contacts first.
4. Run the command. Sites see the last server’s address.
5. Press `Ctrl+C` when you want to disconnect.

The chain lasts for this session. To use it in programs that follow the system proxy settings, add `--system-proxy` to the command.

## If it did not work

- **Add at least one site.** Enter a site under **Only sites from my list** or choose **Everything**.
- **Leave at most 8 sites in the list.** Keep only the sites that must open for you to connect.
- **Choose the second server**. Pick two different servers. If **Double protection with two servers you choose** is missing, [add a second server](../start/i-have-a-key.md).
- **These two servers do not work together. Choose another pair.** Replace one of the servers and press **Save**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
