# Choose a country for the free VPN

In versions newer than 4.0.0 the desktop app shows every country of the free lists, not only those where it has already found a server.

1. On the **Internet** page press **Country**.
2. Find the country by its name in your language, in English or by its two letters. **The fastest one** picks a server in any country.
3. Press the country. The app checks servers there and connects you once the sites open.

## What the rows mean

- **Checked countries**: a server there has already opened your sites, and the app has seen that it really is in this country. The speed of the last check stands beside it.
- **Servers: 119, not checked yet**: so many servers name this country in their title. Whether they work is not known yet.
- **We will look for a server there**: the last reading of the lists had no such country, or the lists have not been read yet.

The numbers appear after you allow free servers. The lists are read again at most once in six hours, or after half an hour when most of them did not answer. After a restart the app remembers the numbers only, without any address. With **Always hide my address** switched on, a connected app reads them only through the connection.

## How the search works

The owner of a server writes its title, so a title proves nothing. The app first takes servers that name the chosen country, then those that name none. One search checks up to 300 servers and takes up to a minute. Somebody else's server fits only if your sites open through it and sites see it in the chosen country. When there is none, the app looks for free proxies of that country.

Already connected? The present connection keeps working until a checked server in the new country is found. When there is none, the present connection and the earlier choice of a country stay. With **Entire computer** switched on, servers are checked inside the connection itself, so it can break off during the search.

**Search for more** takes the next servers. Those that were silent are left out for half an hour, unless your own network was gone during the search. Countries where a server already works are shown next to it.

## Another server and favourites

In the list of countries, the checked servers of the present country stand under its name with their speed. The star on the right means: try this server first. Such a server stays in the list when new ones come. **Try another server** changes over to the next checked one at once. When there is none, a search begins and the present connection stays.

## The country in the search for proxies

On the **Check** page you choose the country before the search, under the field for the site. For an exact choice download the country database in **Sources**: without it the country is known only for some addresses. Several countries can be entered as two-letter codes under **More settings**.

[Who owns the free servers and what not to do through them](../start/no-key.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
