# What the program contacted

[Русский](what-it-asks.ru.md)

Proxy Workbench shows a live list of the host names that the program itself has contacted since it started.

Open **Internet → All ways and settings → What the program contacted**, or follow the link at the end of **How safe is it?**.

## What the list shows

- **Host name** — only the domain name (for example `api.github.com`). Paths, queries, tokens, logins, and passwords are never kept.
- **Reason** — entries are grouped by why the program contacted them: server and proxy lists, app updates, connection and site checks, address checks, name services (DNS), country and network database, call checks (STUN), Tor and its bridges, Cloudflare WARP, optional services and providers, or a list or site you chose.
- **Unknown names** — if a host name is not in any built-in table or your chosen lists, it is shown openly under **Reason not recorded**.
- **Direct or via VPN** — **direct** means this computer resolved the name locally and contacted it directly. **via VPN** means the request went through the local VPN or proxy port (including redirects).
- **Count and last time** — how many times the name was contacted since start and when it was last requested.

## Where the list lives

- The main process keeps the list **in memory only** and clears it when the program closes. Nothing is written to disk in the main process.
- At most 400 distinct host names are kept; any additional distinct names are counted as a single number.
- When proxy search runs in a separate child process, it records its host names in `<data>/asked-search.json` (private permissions, updated at most every 5 seconds and when the search ends). The page merges that file into the view without altering it, and the program deletes it at start and on close.

## What is not in the list

- **The VPN core (Mihomo)** runs separately. Your own browser and app traffic go through it, and the core itself checks the active server via `www.gstatic.com` (every 300 seconds by default).
- **Numeric IP addresses** — proxies, servers, loopback, and private addresses contacted only by IP without a host name are not listed.

## Copy the list

Press **Copy list** to copy the grouped text in the current language. Press **Refresh** to reload the list with new requests.

See also: [Privacy and responsible use](../privacy.md) and [How safe is it?](../start/is-it-safe.md).
