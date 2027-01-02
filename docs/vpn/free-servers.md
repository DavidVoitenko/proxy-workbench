# Free servers and proxies for the connection
[Русский](free-servers.ru.md)

You can find a free proxy that opens a site, use a saved address or give a browser profile its own server. Strangers who run free servers and proxies can see which sites you visit and change pages without HTTPS, so never enter passwords or open your bank through them.

## Open a site through a free proxy

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Free ways: without a server, Telegram**.
4. Open **Free proxies found and checked by the app**.
5. Enter the site name, for example `example.org`. Leave it blank to check the sites already on your list (or run a standard connectivity check if the list is empty).
6. If you agree, tick **I understand the risk and will not enter passwords**.
7. Press **Find and connect**. The app checks public lists. The connection applies to all sites, even if you named just one.

After the search, extra buttons appear. The number on the first one depends on how many proxies are available (for example, with 20):

- **Connect through the 20 already checked**. Checks up to 50 previous results again without searching for new ones. To check a different site, use **Find and connect**.
- **Copy the addresses**. Paste them into another app. The list includes enabled public HTTP and SOCKS5 proxies, working ones first. Untested addresses can follow. Failed checks and addresses with logins are left out.
- **Delete the found proxies**. Removes the group from the connection. Your own proxies stay. The last search results can still be used again.

## Connect through a proxy I saved

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **I have my own proxy**.
3. Open **What else fits**.
4. Under **Or take them from “My proxies”**, choose one address or the first entry for all of them.
5. Press **Check and connect**. The app uses the saved logins and connects if at least one proxy works.

To take your own enabled HTTP and SOCKS5 addresses already added to **Internet** (not entries that are only in “My proxies”) to another app, run `proxy-workbench unblock proxies copy --own` in a terminal. It skips proxies with logins. Use `proxy-workbench unblock proxies copy --own --with-logins` to include them. This prints passwords on screen. Copy the output only into an app you trust.

## Find proxies in one country and keep them as a backup

1. Open a terminal on the computer with Proxy Workbench.
2. Run `proxy-workbench unblock proxies find --country DE --want 20`. Replace `DE` with the two-letter country code you need. Set `--want` to a number from 1 to 200. You may get fewer.
3. If you accept the risk, confirm the search when asked.
4. Run `proxy-workbench unblock proxies use` to check up to 50 results and add them to the list for the connection. The app asks for consent again.
5. To try your own servers first, run `proxy-workbench unblock up --own --found --agree`. The last flag gives consent without asking. Other public servers already on the list can also take over.

To connect only through the found proxies in step 5, use `proxy-workbench unblock up --found` instead.

## Add public servers or bring them back

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Free ways: without a server, Telegram**.
4. Open **Public servers**.
5. If you agree, tick **I understand the risk and will not enter passwords**.
6. Press **Find public servers**. This also allows the app to use public servers.
7. Press **Connect** when the app finds servers.

- **Delete all public servers**. Confirm to remove all public entries, including found proxies. Your own keys stay.
- **Bring back the removed ones**. This appears if a search skipped servers you deleted. It searches again and lets them back in if they are still listed. In a terminal, use `proxy-workbench unblock public --restore --agree`. This gives permission again.

## Stop using other people’s servers and proxies

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Open **Choose which sites go through the connection**.
4. Clear **Also use servers and proxies of strangers**.
5. Press **Save**. Automatic search and regular connections now skip them (an active connection through them stops). The entries stay on your list.

## Keep one server for a browser profile

1. Open Proxy Workbench, press **Find a tool** (`Ctrl+K` / `Cmd+K`), and search for **Separate address for a browser profile** (or open Proxy Workbench in a browser, choose **Internet** on the left, and replace `#unblock` at the end of the page address with `?ob=ports#unblock`).
2. Under **Your server**, choose one of your own servers that has no address here yet.
3. Press **Give it an address**. You can have up to 20 local ports. Each stays with one server, even if it stops working.
4. Press **Open a browser**. This opens a separate profile for that port. The button appears when the port is on and the app finds a supported browser.

Keep Proxy Workbench running. You can also use **Copy the address** and set it as an HTTP proxy without a login in your own browser. Calls in that browser can reveal your real IP address.

To switch, press **Change the server**, choose another unused server of your own and press **Save**. The local port and profile data stay the same. Sites see the new server’s address.

## Make a file to import into a browser

1. Open Proxy Workbench Desktop and choose **Internet** on the left.
2. For the current local port, press **Connect** if needed. For individual proxies, you can skip this step.
3. From the local Desktop browser session (same origin `http://127.0.0.1:<port>`), send `POST /api/unblock` with headers `X-Workbench-Session`, `X-Workbench-Request: gui`, `Content-Type: application/json`, and the same-origin `Sec-Fetch-*` headers (set automatically by a same-origin `fetch` inside the app page), and JSON body `{"action":"antidetect.export","format":"adspower"}`. Without those headers the server returns `403 session_required` or `400 invalid_request`. This exports the active connection as a local SOCKS5 proxy.
4. Save the text from `file.content` under the name in `file.name`.
5. Import that file into AdsPower. Keep the connection running if you exported its local port.

For individual HTTP or SOCKS5 proxies, first send `{"action":"state"}` to the same endpoint. In step 3 use `{"action":"antidetect.export","format":"adspower","ids":["ID"]}`, replacing `ID` with a value from `nodes[].id`. You can list several IDs. Logins and passwords are omitted unless you add `"include_credentials":true` to the request. Keep such a file private.

## If it did not work

- **Enter a site address, for example example.org.** Enter just the site name and try again.
- **No public servers were found. Try again later or from another network.** If you see **Bring back the removed ones**, press it to include servers you deleted.
- **Add a server or a proxy of your own first.** [Add your own proxy](../start/own-proxy.md) before assigning a profile address.
- **The server does not answer. Sites do not open here.** Press **Change the server** if you have another unused server.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
