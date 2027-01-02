# Everything about the connection
[Русский](connection-control.ru.md)

Connect without a key, switch to your own server or get back online after a break. You can also see how much data went through the connection and what happened when it dropped.

## Connect without a key

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **Connect**. On a familiar network the app tries what worked there before.
3. If you see **Free servers**, choose **Got it, connect** to allow public servers and proxies, or **Only without other people’s servers** to skip them. The app remembers your choice and may skip this question next time.
4. If Wi-Fi asks you to sign in, open a site in your browser to bring up the network’s sign-in page.
5. On that page, sign in to Wi-Fi. The search resumes by itself. With **Always hide my address**, **Double** protection or Tor the internet is closed until you are connected: press **Disconnect** first, sign in, then connect again.
6. Open the site when you see **You are connected** or **On, without a server**. Without a server, sites see your own IP address.
7. When you want your usual internet back, press **Disconnect**. The app restores the previous network settings.

People who run public servers and proxies can see which sites you visit. Do not enter passwords or use online banking through them.

**Only without other people’s servers** lets the app try your own servers and proxies or open sites without a server. It can still try Tor if already installed, or Cloudflare WARP if you allowed it separately.

Leave the app running if the search fails. For up to 90 minutes it can try again after Wi-Fi sign-in, a change of network, or when the connection comes back. If you change networks while connected, the app checks the sites again and looks for another way if needed.

## Keep another VPN on while browsing

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Open **Choose which sites go through the connection**.
4. Select **Browser and most programs**.
5. Press **Save**.
6. Close the settings window.
7. Back on **Internet**, press **Connect** if you are disconnected.

If you tried **Entire computer** and another VPN prevented the connection, press **Connect the browser only** when offered. This sets the system proxy. Other programs that follow the system settings use it too. Some apps and browser calls can go past it.

## Reconnect when I start the computer

1. Open Proxy Workbench and choose **Internet** on the left.
2. If you do not see the setting yet, press **Connect** first. It appears once you have connected.
3. Press **All ways and settings**.
4. Open **Choose which sites go through the connection**.
5. Turn on **Connect when the computer starts**. The change takes effect right away.

The app starts when you sign in. The switch is hidden on portable copies for Windows and Linux.

If you quit the desktop app with the system proxy on, it tries to reconnect next time, even if you open it yourself. Closing the browser tab leaves the connection running. Press **Disconnect** before quitting if you want to stay disconnected.

Sites may see your own IP address during startup. If you used **Entire computer**, the app starts with the system proxy. Under **All ways and settings**, turn **Entire computer** back on and approve the system prompt. With [no more questions](../start/whole-computer.md#connect-without-a-question-each-time) the app does this by itself.

## Switch from a free server to my own

1. Open Proxy Workbench and choose **Internet** on the left.
2. If the app chose a server marked **Free, a stranger’s**, press **I have my own proxy**.
3. Paste your server key or proxy address.
4. Press **Add**.
5. Close the window once the app adds your key or proxy.
6. Look for **Yours** next to the timer.

The app can switch automatically if your server opens all the sites you need. It waits during a call or game. If the check fails, the free server can stay in use.

## Get a different IP address

1. Open Proxy Workbench and choose **Internet** on the left.
2. With a server connected, press **All ways and settings**.
3. Choose **Get another IP address**.
4. Press **Take another address**.
5. [Check which address sites see](../start/check-connection.md).

The app prefers servers you haven’t picked on this page, then the ones you picked least recently. Two servers can share an IP address. Only sites you open through the server can see a change.

## Check my speed and data usage

1. Open Proxy Workbench and choose **Internet** on the left.
2. Look at **Download** and **Upload**. The graphs appear when the browser uses the connection. They show current speeds in Mbit/s and can read zero when nothing is moving.
3. Press **All ways and settings**.
4. Open **Set which sites must open**.
5. Expand **Details**. You can see how much data you received and sent through this connection and how long it has been open.

## Find out why the connection dropped

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Expand **For experienced people**.
4. Open **Log and other tools**.
5. Choose **What happened**. The last 30 events appear with the newest first.
6. Find the time the connection dropped. You might see **The network changed** or **A server stopped answering**. **Another server was chosen** marks a switch.

## Check or stop the connection from a terminal

1. Open a terminal on the same computer. Use the same data folder as the desktop app or the other terminal.
2. Run `proxy-workbench unblock status` to see the connection state, current server and data totals.
3. To end that connection, run `proxy-workbench unblock down`.

If the download is blocked, use the exact Mihomo archive the app names for this computer. Leave it packed. A `.pwopen` file containing that archive works too.

Run `proxy-workbench unblock install --file FILE` with the full path in place of `FILE`. This installs only the connection component.

## If it did not work

- **No internet**. Check Wi-Fi or the cable. Once you are online, press **Try again**.
- **You have not allowed free servers, and without them the sites did not open here.** Press **I have my own proxy** to add your server. If you accept the risks, press **Allow free servers**.
- **There is no other working server. Check them or add a new one.** Press **Add a server** or [choose another country](../start/choose-country.md).
- **The computer’s network settings are not back to what they were before the connection. Sites may not open.** Press **Restore the settings**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
