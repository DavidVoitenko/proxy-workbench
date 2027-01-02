# Choose a country for the free VPN

In versions newer than 4.0.0 the desktop app shows every country of the free lists, not only those where it has already found a server.

1. On the **Internet** page press **Country** (if you are already connected, press the current country or **Change the country**).
2. Find the country by its name in your language, in English or by its two letters. **The fastest one** picks a server in any country.
3. Press the country. If you have not allowed free servers yet and have no server of your own there, the app asks once first. Then it checks servers in that country and connects you once the sites open.

## What the rows mean

- **Checked countries** (shown first in the default **Fastest first** order): a server there has already opened your sites, and the app has seen that it really is in this country. Beside it stand the speed and counts such as **working 3 · in the lists 119**.
- **In the lists: 119**: so many servers name this country in their title. Whether they work is not known yet.
- **We will look for a server there**: the last reading of the lists had no such country, or the lists have not been read yet.

The numbers appear after you allow free servers. The lists are read again at most once in six hours, or after half an hour when most of them did not answer. After a restart the app remembers the numbers only, without any address. With **Always hide my address** switched on, a connected app reads them only through the connection; while disconnected, it waits until you press **Read lists**.

## How the search works

The owner of a server writes its title, so a title proves nothing. The app first takes servers that name the chosen country, then those that name none. One search checks up to 300 servers and takes up to a minute. Somebody else's server fits only if your sites open through it and sites see it in the chosen country. When there is none, the app looks for free proxies of that country.

Already connected? The present connection keeps working until a checked server in the new country is found. When there is none, the present connection and the earlier choice of a country stay. With **Entire computer** switched on, servers are checked inside the connection itself, so it can break off during the search.

If nothing is found in that country, **Search for more** appears and takes the next servers. Those that were silent are left out for half an hour, unless your own network was gone during the search. Up to two countries where a server already works are shown next to it.

## Another server and favourites

In the list of countries, the checked servers of the present country appear in the **Servers: <country>** section at the top (and you can open any country's list with the arrow on its row). The star on the right means: try this server first, and keep it in the list when new ones come. When you are connected through a free server, **Try another server** changes over to the next checked one at once (when there is none, a search begins and the present connection stays), and **Find more servers here** checks up to 60 more servers in the background without interrupting a single-server connection (when **Entire computer** is off).

## The country in the search for proxies

In the proxy finder, open **Check** (called **Scan** in the full layout) and choose the country before starting. In the simple layout, pick one country under the site field or enter several two-letter codes under **More settings**; in the full layout, choose or type one or several countries directly in the **Countries** field. For an exact choice, open **Sources → Country database** and press **Download / update**: without it the country is known only for some addresses.

[Who owns the free servers and what not to do through them](../start/no-key.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
