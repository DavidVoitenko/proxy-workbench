# What the Internet page says about your connection

[Русский](connection-truth.ru.md)

The page says only what the app has measured. If nobody could find something out, it says that too.

## Is my address hidden?

| On the page | What it means |
| --- | --- |
| **Sites see [country], not you** or **Your address is hidden** | The app asked an outside service directly and through the server. The two addresses differ. |
| **Sites in the browser do not see your address** | The same, but **Entire computer** is off. Calls in the browser and programs that do not follow the system setting go past the server. |
| **Checking whether sites see your address…** | The answer takes up to 40 seconds. |
| **Could not find out whether sites see your address** | The service did not answer, or the server is Cloudflare WARP, where its answer proves nothing. |
| **Sites see your own address** | The server has the same address as you, or the connection works without a server. |

## Always hide my address

Open **All ways and settings → Choose which sites go through the connection**.

With this tick no site opens in the browser without a working server: from the moment you press **Connect**, while
another server is looked for, and after a search that found none. The page then says **The internet is closed**
and goes on looking. **Disconnect: sites will see your address** opens the internet again.

The tick counts at once, also for a connection that is running. Sites that are open without a server at that moment
close, because they see your address. While the tick is set, nothing opens without a server. The same is true for **Double**
and **Through Tor**: a single server does not go on while the app looks for a pair.

- Only you open the internet again: with **Disconnect**, or by unticking the box. A fault, a cancelled search and a restart do not. Importing settings from your own backup file replaces saved checkboxes, including **Always hide my address**.
- In another network the app first asks what sites see behind your server. For a second or two nothing opens.
- The mode **Everything except** waits: your exceptions go through the server as well. They stay in your list.
- **Why does this site not open?** and similar checks go past the server. The app asks you first each time. A local proxy
  that goes past the server, such as the one for Telegram, stops when you set the tick.

What it cannot do:

- It works while the app is running. For the first seconds after the computer starts, sites see your address.
- Calls in the browser and some programs go past the server until you turn on **Entire computer**.
- If the network wants a sign-in first, press **Disconnect**, sign in and connect again. Until then sites see your address.
- With **Entire computer** on, the system or a fault can end that connection. Then only the browser stays closed, and
  other programs go out directly. The page says so and waits for you to connect again.
- If another program holds the proxy settings of the computer, nothing can be closed. The page then says that sites open directly.

The internet also stays closed when your own server is turned off or deleted. The app asks your servers again once a
minute, or searches further if you connected with the big button. Untick the box, and the internet opens again.

Without this tick, a search for another server also keeps the internet closed. If it finds none, sites open directly,
and the page says so. A server that you added yourself and connected by hand has no such search: turn on
**Stay offline if the connection drops** for it. Then nothing opens directly from the moment you press **Connect** until you
press **Disconnect**, also after a restart. Sites may see your address then, because this box does not ask what they see.

## Games and calls

Games and calls use another kind of traffic (UDP). After connecting, the app sends a small question through the server. Open **All ways and settings → Speed and cleanliness** to see the result.

- **Games and calls: they work**: an answer came back and **Entire computer** is on.
- **Games and calls: they work once you turn on “Entire computer”**: an answer came back, but **Entire computer** is off.
- **Games and calls: they do not get through** or **Games and calls: this server would not let them through**: the server cannot carry them, or three services stayed silent twice.
  **Another server** (shown when you have more than one server and are not using **I choose it myself**) tries the other working servers and stays with the first that lets games and calls through. If none passes, the line changes to **Games and calls: none of the working servers lets them through**.

Without **Entire computer** a game goes past the server, so it may work although the server would not let it through. The app does not change to a better
server by itself while a call or a game is running through the present one. A dead server is replaced at once.

## Torrents

Open **All ways and settings → For torrents: hide my address from the others** (shown where **Entire computer** is supported) and press **Connect for torrents**. It needs a server or a VPN link of your
own, because the owner of a free server would answer for your download. The app connects the entire computer. If the
system does not allow that, the app does not connect for torrents at all. If the server stops answering, the internet closes.

Connect first, then open your torrent program. This holds for one connection: after a restart of the computer or of the
app, connect again. If the system or a fault ends the connection of the entire computer, the torrent program goes out directly.

## After the computer has started

**Connect when the computer starts** brings the connection back. If you had **Entire computer** on, only the browser is
protected at first, because the system asks for a password. The app shows a message, and the switch under
**All ways and settings** does the rest. With
[no more questions](../start/whole-computer.md#connect-without-a-question-each-time) all programs
are protected again without you.

## Another VPN, for example from work

- For **Entire computer** only one VPN can be on. The app offers **Connect the browser only** and leaves the other one alone.
- When only the browser is connected, the work sites go through the server too, and may not open. Press
  **Name the work sites** and enter them: they then open directly. The app notices another VPN only if it takes all traffic.

## The date or the time is wrong

With a wrong date every site and most servers look broken. If several well-known sites agree that the clock is the
reason, the page says so, shows what the clock says and offers **Open date and time**. The search goes on after you
have corrected it.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
