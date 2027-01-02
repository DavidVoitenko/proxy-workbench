# The gateway from day to day
[Русский](gateway-daily.ru.md)

Check which IP address a site sees, how busy the gateway is and when errors started. If you have yet to connect an app, start with [One address for my program](../start/one-address.md).

## How busy is the gateway?

1. Open Proxy Workbench and choose **Gateway** in the left menu.
2. If you see **Off**, turn on the switch beside it.
3. Look under **Who uses it** for the number of connections open now. Press **View connections** there to jump straight to **Active connections**.
4. Open **More settings**.
5. Under **Connect an app**, find **Proxies in pool** to see how many proxies are available now. The number beside it, **Active sessions**, counts all connections since the gateway started.

In the advanced view, choose **Rotating Gateway**. The tools under **More settings** are already on the page: start the gateway with **Start rotating proxy** under **Connection path**, and check open connections under **Active connections** → **Show connections**.

## Which IP address does a site see?

1. Open Proxy Workbench and choose **Gateway** in the left menu.
2. Check that the switch says **On** (if it says **Off**, turn it on first). While the gateway is off, the examples show the default `127.0.0.1:8899` without a password and nothing is listening there.
3. Open **More settings**.
4. Under **Connect an app**, choose **cURL** or **Python**.
5. Press **Copy Code**.
6. Run the copied command in a terminal or the Python code in an environment with HTTPX and SOCKS support. The result is the public IP address for that connection.

- **cURL**. The page shows SOCKS5 and HTTP commands. The button copies only the `socks5h` command, which lets the proxy look up the site name.
- **Python**. The button copies a shorter HTTPX example for the current gateway address. It prints just the IP address.

Where you see `PASSWORD`, the copy includes the real gateway password. Keep it out of shared files and terminal history. Strangers who run proxies can see which sites you visit. Never enter passwords or use your bank through them.

## When did errors start?

1. Open Proxy Workbench and choose **Gateway** in the left menu.
2. Open **More settings**.
3. Under **What goes through the gateway**, find **Gateway traffic** and press **Refresh** to include the latest activity.
4. Under **Pool gateway** or **Private gateway**, press **Requests and errors**.
5. Set **Period** to **Last 24 hours · hours** to find the busiest hour for errors.
6. For a problem in the past hour, choose **Last hour · minutes**. Compare **Requests** and **Errors** in local time. A connection can fail later than it started.

The counters reset when the gateway restarts. Use the same panel for more detail.

- **Top proxies**. Under **Pool gateway** only, set **Highest first** to **Attempts** to see the most used proxies. One request can take several attempts. The default order puts **Errors** first. Choose **Traffic** to compare bytes sent and received together.
- **Recent requests**. Check the finish time, type, outcome and bytes in each direction. You can see up to 200 finished requests, 20 per page, without destination addresses.
- **Destination format since startup**. Once a connection has finished without error, expand this line. Compare **Hostnames**, **IPv4** and **IPv6** across HTTP, CONNECT and SOCKS5. An IP address alone does not prove a DNS leak.

## How do I change the local password?

1. Open Proxy Workbench and choose **Gateway** in the left menu. If you see **Off**, turn on the switch beside it so the **Password** row appears (in the advanced view, open **Rotating Gateway** and start it if it is stopped).
2. Beside **Password**, press **New password**. The button is hidden while LAN access is on. LAN has its own password.
3. Confirm the change. The gateway restarts, which can interrupt connections. The old password stops working immediately.
4. Press **Copy** beside **Password**.
5. Replace the password in each app that uses the gateway.

If you set the password at startup with `--gateway-token` or `PROXY_WORKBENCH_GATEWAY_TOKEN`, the app refuses to replace it here: change it there and restart Proxy Workbench.

## How do I remove the site restrictions from one port?

1. Open Proxy Workbench and choose **Gateway** in the left menu.
2. Open **More settings**.
3. Under **Change of address and ports** → **Group ports**, press **Stop port** for the group if it is running.
4. Press **Access rules** (shown with the rule count) for that group.
5. To keep a copy, press **Save a rules file**.
6. Press **Remove access rules**. This button is available only if the stopped group has saved rules.
7. Confirm removal. The port stays off.

Once you press **Start port**, the group no longer blocks destinations that had no matching rule. Built-in safety restrictions still apply, and other groups keep their rules.

## How do I limit connections through each proxy?

1. Open a terminal in the Python environment where Proxy Workbench is installed.
2. Run `python -m proxy_workbench gateway --max-per-proxy 3`. By default this uses local port `8899`; if Proxy Workbench is already using that port, add `--port 8901` (or another free port).
3. Point your app at the address printed in the terminal.
4. Press `Ctrl+C` when you want to stop this gateway.

This starts a separate gateway using the latest export. It skips a proxy with three open connections until one closes; if every proxy is at the limit, new requests fail until a connection closes. Use `--max-per-proxy 0` for no limit. Without a password set at startup, any program on this computer can use this local port.

## If it did not work

- **Both gateways are off.** Turn on the switch at the top of **Gateway** (or start the private gateway in **My proxies**), then press **Refresh** beside **Gateway traffic**.
- **No entries yet.** Open a page through the gateway, close the connection and press **Refresh** again.
- **Could not load gateway statistics.** Check that Proxy Workbench is running and press **Refresh**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
