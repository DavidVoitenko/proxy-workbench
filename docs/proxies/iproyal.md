# IPRoyal providers

## Connect IPRoyal Residential by API

**Version 3.2.0.** Use this option for your own IPRoyal
Residential sub-users. For Datacenter orders, follow the [local export
instructions](#connect-a-local-export) below. Both connections can coexist.

1. Open **Sources → Providers → IPRoyal Residential**. Choose the store
   that will hold your API token and the imported sub-user logins. Use
   **This session** for temporary access. Unlock the encrypted file first
   if you want automatic refreshes to continue after a restart.
2. Enter your [Residential API token](https://docs.iproyal.com/proxies/residential/api)
   and choose one of the [documented proxy endpoints](https://docs.iproyal.com/proxies/residential/proxy/making-requests).
   Workbench uses `geo.iproyal.com` with HTTP on port 12321 or SOCKS5
   on 32325. The choice applies to every login in this connection. Proxy
   credentials on either transport can travel unencrypted to the gateway.
   Use a trusted network.
3. Choose **Preview list**. This sends only read requests to the
   [sub-user API](https://docs.iproyal.com/proxies/residential/api/sub-users).
   Check the counts for sub-users with remaining traffic and the number
   excluded. There is no gateway test, purchase or top-up. A positive
   allowance is not proof of reachability. Manual matches are skipped.
4. Select **Connect and import** within two minutes. In **My proxies**
   check the imported accounts against a service you operate. Those
   separate checks can consume provider traffic.
5. Choose **Refresh IPRoyal Residential** or approve an optional refresh
   interval. Review password changes, renamed logins or removals before
   applying them. An empty, truncated or inconsistent list leaves the
   saved accounts unchanged. If every sub-user has zero traffic, check
   the balances in the provider dashboard before using old logins.
   A disconnect removes the provider connection and leaves the imported
   proxies as manual entries.

### What the adapter reads

The authenticated Desktop request to `/api/personal/provider-preview`
takes `source` set to `iproyalresi`, `storage`, `key` and `protocol` set
to `http` or `socks5`. Keep the key out of command arguments and logs.
Only a GET to `https://resi-api.iproyal.com/v1/residential-subusers`
carries the Bearer token. Workbench constructs each page URL itself,
requests 20 rows per page and discards any returned cookies. It never
uses a reply to choose an API or proxy destination.

Limits per read are 1,000 rows including exhausted accounts, 50 requests,
4 MiB and a 30-second budget. Workbench verifies page bounds, totals,
unique sub-user hashes, usernames and nonnegative traffic readings. It
uses the provider's sub-user hash as the identity, independently of the
legacy numeric ID. Only a digest of that identity is kept in the index.
A provider pause covers both protocol choices for the same token in
this app session. See [delays and the calendar](provider-adapters.md#provider-refresh-calendar).

### If a Residential download stops

During a preview or refresh, Workbench can retry one interrupted page
after the first. It discards the broken response and requests that page
in full. This requires a safe, strong ETag from every preceding page and
room for the retry and all checks within the same limits. Even bytes from
the interrupted response count toward the limit.

After reading the remaining pages, Workbench sends a conditional GET for
each earlier page. Each must return HTTP 304 with its original strong ETag.
The check covers individual pages. It cannot guarantee that the provider
froze the entire list during the read. If a check fails, the connection
breaks again or the provider requests a pause, saved logins stay unchanged.
Once any pause ends, choose **Preview list** or **Refresh IPRoyal Residential**
again to start from page one. No partial pages survive the operation.

The [integration checks](../../tests/proxies/own/test_royal241.py) use synthetic accounts.
A [loopback HTTPS test](../../tests/proxies/own/test_royal_tls241.py) exercises two pages,
a cookie and an interrupted response. The [recovery tests](../../tests/proxies/providers/test_iproyal244.py)
exercise conditional reads over loopback HTTPS and the Desktop controls.

## IPRoyal Datacenter

Desktop can keep saved logins in sync with a private **Formatted Proxy
List** on this computer. You supply an updated export. Refresh reads it
locally, without contacting IPRoyal, testing the proxies or using a
dashboard API token. Workbench cannot verify ownership, expiry or whether
the credentials work from this file. Use only your own active orders.

## Connect a local export

1. In the [IPRoyal dashboard](https://docs.iproyal.com/proxies/datacenter/dashboard/order-configuration),
   open **Datacenter → Details → Proxy details → Formatted Proxy List**.
   Select **all** the entries you want to manage. Download the list for
   one [protocol and port](https://docs.iproyal.com/proxies/datacenter/using-proxy-strings).
   HTTP and SOCKS5 use different ports. Keep the port from your order.
2. In your Workbench data folder create a private directory named
   `private-imports`. Use the filename below for your chosen protocol.
   Use UTF-8 and end **every** row, including the last, with LF or CRLF.
   A missing final line break could hide an interrupted password.
   The maximum is 1,000 entries and 2 MiB. Use a domain name or public IP,
   a port, a username and a password on each line. Bracket IPv6 addresses.
   An explicit URL must match the selected protocol.
3. In **Sources → Providers**, select **IPRoyal Datacenter**, the storage
   mode and the matching protocol. Select **Preview list** and compare the
   counts with the export. An existing manual login at the same address
   is skipped. Confirm **Connect and import** within two minutes. This
   saves the previewed list under **My proxies**. If the file changed
   during review, preview it again first.
4. To update the list, replace the file with a complete new export at
   the same location, then select **Refresh IPRoyal Datacenter**.
   To automate the read, enable and confirm the optional
   [refresh schedule](provider-adapters.md#choose-a-refresh-interval).
   Workbench must be running and encrypted storage unlocked. Each storage
   mode can have one IPRoyal connection. Different stores using the same
   protocol read the same file.

| Selected protocol | File inside the data folder | Fictional example line |
|---|---|---|
| HTTP | `private-imports/iproyal-http.txt` | `one.invalid:12323:synthetic-dc-login:synthetic-dc-password` |
| SOCKS5 | `private-imports/iproyal-socks5.txt` | `socks5://synthetic-dc-login:synthetic-dc-password@one.invalid:12324` |

### Where to put the file

Use the active data folder, including any custom or portable location.
A source checkout normally uses `data/`. Installed defaults are
`~/Library/Application Support/proxy-workbench` on macOS,
`%LOCALAPPDATA%\proxy-workbench` on Windows and
`$XDG_DATA_HOME/proxy-workbench` or `~/.local/share/proxy-workbench` on Linux.

The export **contains plaintext passwords** even when you select encrypted
storage. Keep the original download and any copies private too. Use
a local folder you control, without symlinks, junctions or hard-linked
files. On macOS and Linux, own both the import directory and file, with
permissions `700` and `600` respectively. On Windows, restrict access
using the folder's Security settings. Use a fixed local drive. Both
the folder and file must be owned by your account, local Administrators or
SYSTEM, with only simple access grants to those identities. Check inherited
entries too. Prepare each replacement in private and rename the finished file
into place to avoid partial reads. A changed export invalidates an outstanding
preview, even when only a password of the same length has changed. If the file
changes during credential staging, the entire update is cancelled.

### Changes and removal review

The protocol, normalized host, port and username identify each login.
Reordering lines has no effect. Changing a password updates that login
and preserves its note and traffic limit. A username or address change
counts as a removal and an addition. A scheduled refresh that finds any
missing login preserves the previous list, even when counts match.
Review the complete file, then choose **Review changes → Apply changes**
to approve removals. If the export was incomplete, replace it and refresh
again. Empty, duplicate, malformed and unreadable lists leave saved
entries in place.

Clear automatic refresh to pause scheduled reads. **Disconnect account**
stops sync and keeps the proxies as manual entries. The export remains
on disk. Remove private exports when you no longer need them.

## One-time import

For a single [manual import](personal-import.md) use **Sources → Add my
proxies**. Paste or select the list, include the scheme for SOCKS5, review
the counts and confirm. These entries stay manual. Change an existing
password in **My proxies → Change password**.

## Why Datacenter sync uses an export

The [Datacenter API](https://docs.iproyal.com/proxies/datacenter/api)
documents authentication. The [Get Orders and Get Order examples](https://docs.iproyal.com/proxies/datacenter/api/orders)
include ports and quantities but show empty `proxy_data.proxies` arrays.
There is no documented format there for the complete set of purchased
Datacenter endpoints and their credentials. The [Proxies API](https://docs.iproyal.com/proxies/datacenter/api/proxies)
reports availability by country. The dashboard export lets you choose
the actual connection details.

Run `python -m unittest tests.proxies.own.test_iproyal tests.proxies.own.test_iproyal197` for the
synthetic tests. Set `PROXY_WORKBENCH_TEST_CHROME=1` with Chrome and
Playwright installed to include the loopback Desktop test.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
