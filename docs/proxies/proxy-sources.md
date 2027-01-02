# Lists of proxies: choose, add, import
[Русский](proxy-sources.ru.md)

Choose where Proxy Workbench gets addresses each time it collects proxies, or add a file to a list once.

Strangers who run public proxies can see which sites you visit. Never enter passwords or use online banking through them.

## Find a list and see what was checked

1. Open Proxy Workbench and choose **Sources** on the left. For the full page, turn on **Advanced mode** at the top.
2. Under **Source catalog**, press **Update catalog**. The app counts new, changed and retired entries. It leaves your selection alone.
3. Under **Access conditions**, choose a group to narrow the list.
4. Type part of a name in **Name, ID, publisher or host**. You can also filter by **Protocol**, **Data format** and **State**.
5. Click the source name. The details below the table show separate checks for a reply from the site, a readable format and signs that the data gets updated.
6. Follow **Primary source of the terms** if available. **Terms checked** gives the date of the review.

- **State** shows the last result. **Data age** tells you how old the last successful download is.
- **Check availability and format** reads the list again. A site can reply without sending any usable addresses. This check never connects through the proxies.

## Choose several lists or just one

1. On **Sources**, go to **Source catalog**.
2. For a group of lists, find **Sets**. Skip to step 4 to keep your current selection.
3. Press **Use this set** beside the group you want. It replaces your catalog selection, keeps your own feeds and respects pauses. Future additions to the group stay out until you choose them.
4. Under **Your choice**, press **Add to the set** beside any other list you need. The app saves the change.

- **Pause download** keeps the list in your set. **Resume download** turns it back on.
- **Remove from the set** stops future downloads. Addresses already collected stay in the database.

### Why some lists are off

On 29 December 2026 we looked up when the built-in lists were last renewed. 25 of them had not changed for six weeks to almost four years, so a new installation does not read them. If you never changed the choice of lists, an update brings yours to the same state. A choice of your own stays as it is.

To get such a list back, find it in **Source catalog** and press **Add to the set**. Its row says **Has not changed since** and the date of the last change.

There are 93 lists now. Five of them are new, and their authors allow the use of the lists: three have the MIT licence, and the two exports of [free-proxy-list.net](https://github.com/didsoft-ltd/free-proxy-list) have CC BY 4.0.

### Lists that stopped

The program remembers when each list last changed. For that it keeps a fingerprint of the list and a day, the addresses themselves are not in this memory. Only the days up to the last reading count: if the computer was off for a month, that month says nothing about the list.

1. Open **Sources → Source catalog**. A list that stands still has the line **Has not changed for N days**.
2. If lists in use have not changed for 30 days or more, their number stands above the filters. **Show them** leaves only these lists in the catalog.
3. **Switch off the ones that stopped** ends reading them. Each one can be switched on again in its row.

The program switches nothing off by itself, and the button does not touch lists you have added yourself.

A new computer does not know the past of the lists. So once a day, after reading lists from GitHub, the program takes the table `proxy-lists.json` of our project with the days of the last changes from there as well. If you read no lists from GitHub, or have given the collection limits of your own, there is no such request.

## Try a list by URL before adding it

1. On **Sources**, find **Source catalog**.
2. Press **Add your own list address** below the table.
3. Paste the direct link in **Address of the list**, for example `https://example.org/list.txt`.
4. Choose **Data format**. For a list of SOCKS5 addresses, choose `socks5`.
5. Only for a test server you run yourself, tick **Allow local addresses (only for your own test services)**. This applies to the preview only.
6. Press **Preview**. Look at the accepted and rejected counts. The preview may read only part of the list and saves no proxies.
7. For a public URL you want to keep, press **Add to my set**. The app selects it for the next collection.

## Add new lists or get the built-in ones back

1. On **Sources**, find **Public lists**.
2. Copy the current lines somewhere safe if you want to keep a copy.
3. Choose one of the buttons below.

- **Get new sources** adds and saves published lists missing from both your installed version and your current list. It leaves removed built-in lists out.
- **Built-in sources** replaces the lines in the editor with the defaults. Press **Save settings** to keep them.

## See which lists supplied working proxies

1. On **Sources**, make sure **Load proxies from sources** is on.
2. Press **Collect addresses only**. This downloads addresses without testing them.
3. After collection, press **Show source report**.
4. In **Source report**, check **Download**, **Rejected** and **Blocked** for each list.
5. Read **Working** as how many addresses passed out of the number checked in the last export. A dash means there are no figures for that list.

**Remove dead sources** under **Public lists** saves the shorter list immediately. It removes a source only if at least 20 addresses were checked and none passed. A failed or stale export does not count.

## Add a file without losing earlier addresses

1. On **Sources**, find **Import a list from a file, with a preview**.
2. Choose the destination under **Into which list**.
3. Under **Mode**, leave **Merge** selected. Existing addresses stay in place.
4. Press **↑ Choose a file to import**. The preview opens automatically.
5. If **Which column is which** appears, match **Host** and **Port** to the columns in your table.
6. After changing the columns, press **Preview** again.
7. Press **Apply to the list**. If some rows were rejected, confirm only if you are happy to leave them out.

## Import a Clash or sing-box file

1. Open a terminal in the folder with your UTF-8 file.
2. Replace `work` with the name or ID of an existing collection. To create it first, use **Collections and the scope of the check** on **Sources**, or add `--allow-private-endpoints` so the command creates a new private list.
3. Run the matching command below. With `import preview` instead of `import commit` you only see the counts and nothing is saved.
4. Check the accepted and rejected counts. Entries with credentials are rejected. Routing rules are ignored.

For Clash, the app reads `http`, `socks` and `socks5` entries in `proxies`. Use simple block YAML without anchors or aliases.

```sh
proxy-workbench import commit --collection work --input config.yaml --import-format clash
```

For sing-box, it reads `http` and `socks` entries in `outbounds`. Each `socks` entry must set `version` to `4`, `4a` or `5`.

```sh
proxy-workbench import commit --collection work --input config.json --import-format singbox
```

## Compare two suppliers

1. On **Sources**, find the two lists in **Source catalog**.
2. Copy the ID below each name.
3. In a terminal, run `proxy-workbench source compare --suppliers ID1,ID2 --json` with those two IDs separated by a comma.
4. Check `equal_terms`. If it is `false`, read `warnings` before comparing the results. One supplier may have no data yet or too few checks for a fair comparison.
5. Compare `left` and `right` for the same time window. When available, `overlap.shared` counts addresses both supplied.

## If it did not work

- **Nothing matches these filters.** Clear the search and reset the filters, including **Access**.
- **Download paused.** Press **Resume download** beside the source.
- **No downloads yet.** Turn on **Load proxies from sources** and press **Collect addresses only**.
- **No valid addresses.** Check the link and **Data format** with **Preview**.
- **Import files must be at most 20 MiB.** Split the file into smaller parts. Keep the column headings in each table and use **Merge** for each part.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
