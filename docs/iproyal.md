# IPRoyal Datacenter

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

## Why the sync uses an export

The [Datacenter API](https://docs.iproyal.com/proxies/datacenter/api)
documents authentication. The [Get Orders and Get Order examples](https://docs.iproyal.com/proxies/datacenter/api/orders)
include ports and quantities but show empty `proxy_data.proxies` arrays.
There is no documented format there for the complete set of purchased
Datacenter endpoints and their credentials. The [Proxies API](https://docs.iproyal.com/proxies/datacenter/api/proxies)
reports availability by country. The dashboard export lets you choose
the actual connection details.

Run `python -m unittest tests.test_iproyal tests.test_iproyal197` for the
synthetic tests. Set `PROXY_WORKBENCH_TEST_CHROME=1` with Chrome and
Playwright installed to include the loopback Desktop test.
