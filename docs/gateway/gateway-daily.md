# The gateway from day to day
[Русский](gateway-daily.ru.md)

Check which IP address a site sees, how busy the gateway is and when errors started. If you have yet to connect an app, start with [One address for my program](../start/one-address.md).

## How busy is the gateway?

1. Open Proxy Workbench and choose **Gateway** on the left.
2. If you see **Off**, turn on the switch beside it.
3. Look under **Who uses it** for the number of connections open now.
4. Open **More settings**.
5. Find **Proxies in pool** to see how many proxies are available now. The number beside it, **Active sessions**, counts all connections since the gateway started.

In the advanced view, choose **Rotating Gateway**. The tools under **More settings** are already on the page.

## Which IP address does a site see?

1. Open Proxy Workbench and choose **Gateway** on the left.
2. Check that the switch says **On**. When the gateway is off, the examples show a default address.
3. Open **More settings**.
4. Under **Connect an app**, choose **cURL** or **Python**.
5. Press **Copy Code**.
6. Run the copied command in a terminal or the Python code in an environment with HTTPX and SOCKS support. The result is the public IP address for that connection.

- **cURL**. The page shows SOCKS5 and HTTP commands. The button copies only the `socks5h` command, which lets the proxy look up the site name.
- **Python**. The button copies a shorter HTTPX example for the current gateway address. It prints just the IP address.

Where you see `PASSWORD`, the copy includes the real gateway password. Keep it out of shared files and terminal history. Strangers who run proxies can see which sites you visit. Never enter passwords or use your bank through them.

## When did errors start?

1. Open Proxy Workbench and choose **Gateway** on the left.
2. Open **More settings**.
3. Beside **Gateway traffic**, press **Refresh** to include the latest activity.
4. Under **Pool gateway** or **Private gateway**, press **Requests and errors**.
5. Set **Period** to **Last 24 hours** · hours to find the busiest hour for errors.
6. For a problem in the past hour, choose **Last hour** · minutes. Compare **Requests** and **Errors** in local time. A connection can fail later than it started.

The counters reset when the gateway restarts. Use the same panel for more detail.

- **Top proxies**. Under **Pool gateway** only, set **Highest first** to **Attempts** to see the most used proxies. One request can take several attempts. The default order puts **Errors** first. Choose **Traffic** to compare bytes sent and received together.
- **Recent requests**. Check the finish time, type, outcome and bytes in each direction. You can see up to 200 finished requests, 20 per page, without destination addresses.
- **Destination format since startup**. Once a client has supplied a destination, expand this line. Compare **Hostnames**, **IPv4** and **IPv6** across HTTP, CONNECT and SOCKS5. An IP address alone does not prove a DNS leak.

## How do I change the local password?

1. Open Proxy Workbench and choose **Gateway** on the left.
2. Beside **Password**, press **New password**. The button is hidden while LAN access is on. LAN has its own password.
3. Confirm the change. The gateway restarts, which can interrupt connections. The old password stops working immediately.
4. Press **Copy** beside **Password**.
5. Replace the password in each app that uses the gateway.

If you set the password at startup, change it in the same place and restart Proxy Workbench.

## How do I remove the site restrictions from one port?

1. Open Proxy Workbench and choose **Gateway** on the left.
2. Open **More settings**.
3. Under **Group ports**, press **Stop port** for the group if it is running.
4. Press **Access rules** for that group.
5. To keep a copy, press **Save a rules file**.
6. Press **Remove access rules**. This button is available only if the stopped group has saved rules.
7. Confirm removal. The port stays off.

Once you press **Start port**, the group can accept destinations without a matching rule. Other groups keep their rules.

## How do I limit connections through each proxy?

1. Open a terminal where you can run Proxy Workbench with Python.
2. Choose a free local port. The default is `8899`.
3. Run `python -m proxy_workbench gateway --max-per-proxy 3`. If the app already uses that port, add `--port 8901` if that port is free.
4. Point your app at the address printed in the terminal.
5. Press `Ctrl+C` when you want to stop this gateway.

This starts a separate gateway using the latest export. It skips a proxy with three open connections until one closes. Use `--max-per-proxy 0` for no limit. Without a password set at startup, any program on this computer can use this local port.

## If it did not work

- **Both gateways are off.** Turn on the switch at the top of **Gateway**, then press **Refresh** beside **Gateway traffic**.
- **No entries yet.** Open a page through the gateway, close the connection and press **Refresh** again.
- **Could not load gateway statistics.** Check that Proxy Workbench is running and press **Refresh**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
