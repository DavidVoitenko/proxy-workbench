# Sort, mark and compare results
[Русский](proxy-results.ru.md)

Find proxies that meet your needs, add notes and see what changed between two exports. If strangers run the proxies, never enter passwords or use online banking through them.

## Keep my addresses separate

1. Open Proxy Workbench in a wide window (at least 768 px). If the first-launch screen asks what you want to do, choose **Find proxies**. If **Advanced mode** at the top is off, press it. Use this mode for the rest of the guide (in a narrow window, **Settings → Interface → Advanced** unlocks advanced sections, while the left menu needs a wider window).
2. Choose **Sources** on the left.
3. Under **Collections and the scope of the check**, type a name in **Name of a new collection**.
4. Press **Create**. The new list starts empty.

## Check just one list

1. In **Sources**, open **Addresses of the selected collection**. If the list already has addresses, skip to step 5.
2. Choose your list under **Collection to view and edit**.
3. Paste one address per line, for example `http://192.0.2.10:8080`.
4. Press **Add addresses**.
5. Select that list under **Scope of the check**.
6. Under **Public lists**, turn off **Load proxies from sources** and leave **Add your own list** empty so public lists are not added to your collection.
7. Choose **Scan** on the left.
8. Press **Find and check**.

## Find the addresses I need

1. Choose **Results** on the left.
2. Open **Columns**.
3. Tick the columns you want to see. The app remembers your choice.
4. Under **Filters**, choose your collection in **List**. This changes the table without running another check.
5. Under **Find in the list**, enter part of the address or port in **Search by address or port**. Leave it blank to see the whole list.
6. Under **Protocol**, choose **HTTP**, **HTTPS**, **SOCKS4** or **SOCKS5**.
7. Under **Order**, choose **By speed** for the shortest replies first or **By bandwidth** for the fastest downloads.

Under **Filters**, you can narrow down **Fresh** results further.

- **Hides your address**. Choose **Anonymous or elite** or **Elite only**. This works when the check profile measured anonymity. Addresses below that level or with no known level drop out.
- **Successful checks**. Choose **At least 1**, **At least ⅔** or **All attempts** for each service.
- **Slowest reply, ms (0: any)**. Enter a limit in milliseconds. A reply right at the limit counts. Enter `0` to remove the limit.

## See which checks failed or have a speed reading

1. Choose **Results** on the left.
2. Under **Show only**, press the button for the cause you want. The table switches to **All rows**, and one failed attempt is enough even if another succeeded.
3. To see a different cause, press its button, or press **All** to clear it. Pressing **All** also resets **Protocol**, **Hides your address**, **Slowest reply** and **Order**, while leaving the tab on **All rows** until you press **Fresh**. Only one quick filter is active at a time.

- **Connection failure**. The connection failed.
- **Proxy authentication**. The proxy required a login or rejected it.
- **403, 429 or verification**. The site refused the request, limited requests or asked for verification.
- **Rate limit (429)**. Show just the requests that hit the limit.
- **HTTP 5xx**. The server returned an error.

The same row of buttons also helps you find measured results.

- **Fast (<300ms)**. Sets **Slowest reply** to 300 ms, including 300, and sorts by reply time. That 300 ms limit stays on when you pick another quick filter until you press **All** or set **Slowest reply** back to `0`.
- **With Speed**. Keeps addresses with a download speed above zero and sorts by bandwidth.
- **Verified clean IP**. Shows addresses marked clean in the saved check, sorted by quality. This does not guarantee the proxy is safe.

## Check selected addresses again

1. In **Results**, tick the rows you want.
2. Make sure **Bulk scope** is set to **Selected**.
3. Press **Re-check** when no check is running.
4. Confirm the number of addresses. The limit is 50 addresses and 45 seconds per batch.

This updates saved checks for service profiles that do not check anonymity or DNSBL. During a scan, the circular arrow **Full re-check** on an individual row puts that address in a queue. **Cancel pending rechecks** appears below the table while addresses are waiting. It clears the queue and leaves the running check alone.

## Add a note without losing earlier notes

1. In **Results**, tick the rows you want.
2. Make sure **Bulk scope** is set to **Selected**.
3. Enter the note in **Note text**. An empty field starts a request to clear notes.
4. Press **Note**.
5. Under **Existing notes**, keep **Fill empty notes only** selected.
6. Check how many addresses will change.
7. Press the button with that count, for example **Apply to 2 addresses**.

## Hide addresses or stop checking them

1. In **Results**, tick the addresses you want to stop checking.
2. Press **Add to Denylist** when no check is running and confirm. Those addresses leave **Fresh** results and are skipped in future checks and exports while **Local denylist** is on.
3. To bring back addresses excluded from your source scope (for example with `proxy-workbench source exclude-scope ID`), choose **Sources** on the left.
4. Under **Source catalog**, press **Excluded addresses…**. Excluded addresses stay in the database and collections while hidden from the **Results** table.
5. Press **Return all of them** to undo all exclusions.
6. To restore just one source, press **Return the addresses of this source** next to its name instead. Returning excluded addresses does not remove them from the denylist.

The bulk bar in **Results** also has **Exclude from my list** and **Return to my list**. **Exclude from my list** saves an exclusion mark on the chosen rows in your local annotations without hiding them from the table or exports, and **Return to my list** clears that mark.

## Compare two exports

1. In **Results**, choose the ranking under **Order**.
2. In **How many to show (0: all)**, enter how many top addresses to export. Use `0` for all matches. The table still shows every match.
3. Press **Build export**. Changing the filters alone leaves existing files as they are.
4. Open **Compare export reports**.
5. Under **Before**, choose the earlier saved report.
6. Under **After**, choose the later one.

The table shows how many addresses were considered, checked, matched and exported each time. When both reports have the same recorded scope and settings, **Change** shows the difference. Below the table you see how many exported addresses were added, removed or retained.

## If it did not work

- **Nothing would change.** With **Fill empty notes only**, choose rows without notes.
- **Run a full check for this profile.** **Re-check** skips profiles with anonymity or DNSBL checks. Start a full check on **Scan** instead.
- **At least two saved export reports are needed.** Use **Build export** until you have two reports, then press **Refresh reports**.
- **Choose two different export reports.** Pick another date or report number under **After**.
- **The scope or settings differ. Only the original counts are shown.** Choose reports for the same scope and settings to see the difference.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
