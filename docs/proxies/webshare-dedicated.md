# Webshare Dedicated

**Source checkout.** Connect one existing static [Webshare Dedicated
datacenter plan](https://help.webshare.io/en/articles/8627490-what-are-the-proxy-servers)
per storage mode. This connection has its own schedule and managed entries.
The separate **Webshare** connection still reads the default plan. If
both lists contain the same login at the same address, the saved entry
takes priority.

## Connect a plan

1. Check that the [plan](https://apidocs.webshare.io/subscription/plan)
   is active with type `dedicated`, subtype `default`, Auto-Refresh off
   and all three [Auto-Replace options](https://apidocs.webshare.io/proxy-config)
   off. Workbench never changes these settings. Have the numeric plan ID
   and an API key with read access to that plan, its configuration and
   its direct list ready. Keep both private.
2. Open **Sources → Providers → Webshare Dedicated**. Select the store
   for the connection and logins. Unlock encrypted storage first if
   using a file. Enter the key and plan ID, then choose **Preview list**.
   Both fields clear. Check the counts against your account, including
   skipped matches with existing entries.
3. Choose **Connect and import** within two minutes. The key and ID
   share one vault reference. **My proxies** shows the HTTP entries
   as unchecked. A country label comes from the provider. Preview and
   refresh never test a proxy. When used separately, the HTTP proxy
   credentials can travel unencrypted. Use a trusted network.
4. Choose **Refresh Webshare Dedicated** or enable an optional
   [refresh schedule](provider-adapters.md#choose-a-refresh-interval).
   Workbench checks the list without changing your plan. Every addition,
   removal, login, password, address or country change needs approval.
   After a scheduled read, choose **Review changes** to fetch the latest
   list. Check the [comparison](provider-adapters.md#review-a-provider-list-before-applying-it)
   and choose **Apply changes** to save that exact preview. Stop an
   active private gateway before replacing its login.
5. Turn off automatic refresh to pause scheduled reads. **Disconnect
   account** removes this connection, its saved key, plan ID and schedule.
   Imported logins stay as manual entries. A reconfigured plan can have
   a new ID. Check it before reconnecting and account for retained manual
   entries when reviewing skipped matches.

## Resume an interrupted Dedicated list

For a connected **Webshare Dedicated** account in **Encrypted file**,
unlock the same file after a restart. Open the account and choose **Resume
from page …**. **Check progress** reads the local calendar. A provider
pause still applies. An enabled schedule or a confirmed batch can also
resume the download when due. Keep Workbench running and the file unlocked
for scheduled refreshes.

Workbench records completed pages in the encrypted file. On each attempt
it checks the selected plan and Auto-Replace settings before requesting
any list page. It starts at the interrupted page and rechecks every earlier
page. A matching strong ETag and a valid HTTP 304 let it reuse that page
without transferring its body. If the server supplies no usable validator,
Workbench downloads the full page and compares the imported fields with a
keyed digest. A lost final plan response also allows page recovery.

If the plan version, eligibility, configuration or a recorded page changes,
Workbench rejects the attempt and keeps your previous list. A changed key,
plan ID or managed entry revision invalidates the checkpoint before any
provider request. Refresh again to start over after checking the connection.
Every proposed change still needs **Apply changes**.

**Stop this download** or **Discard page progress** clears only this
account's unfinished read. The last successful list, schedule, any provider
pause and the default Webshare account's progress stay in place. Previews,
session storage and the system password store start Dedicated reads at
page one.

## Requests and limits

The authenticated Desktop `POST /api/personal/provider-preview` body takes
`source` set to `websharededicated`, `storage` set to `session`, `file` or
`system`, `key` and `plan_id`. Send the ID as a positive decimal string
without leading zeros, at most 9223372036854775807. Keep credentials
out of command lines and URLs. For `provider-connect` and `provider-apply`,
send the same source and storage, the returned ticket and `confirm` set
to true. An ordinary `provider-refresh` takes just the source and storage.
For a specific paused download in `file`, use the
[Webshare progress controls](provider-adapters.md#resume-an-interrupted-webshare-list)
with `source` set to `websharededicated`. The two connections have separate
progress IDs.

Each read uses HTTPS GET with the key in the Authorization header.
The sole destination is `proxy.webshare.io`. The provider can see the
plan ID in the path and query.

- Workbench reads the [plan](https://apidocs.webshare.io/subscription/plan)
  at `/api/v2/subscription/plan/{id}/` before and after the list. The ID,
  eligibility, number of proxies and any reported update timestamp must
  agree. These checks cannot guarantee a frozen snapshot during a read.
- It checks the [configuration](https://apidocs.webshare.io/proxy-config/get_proxy_config)
  at `/api/v3/proxy/config?plan_id={id}` before reading the list. Connected
  encrypted-file refreshes check it again after multi-page or resumed
  reads. The download token is never saved or used for requests.
- It builds every [list request](https://apidocs.webshare.io/proxy-list/list)
  locally at `/api/v2/proxy/list/` with `mode=direct`, the chosen `plan_id`,
  page number and page size 100. No redirects, returned URLs, cookies or
  environment proxies are used.

Limits are 1,000 records, 40 list pages, 4 MiB across all responses and a
30-second budget. Empty, invalid or incomplete assignments, duplicate
IDs or IPs, failed pages and count mismatches preserve the saved list.
The limits include any reused page bodies. Both Webshare connections
share [provider pauses](provider-adapters.md) for the same key during the
app session and never refresh in parallel. After a restart a read in the
same encrypted file also checks the other connection's saved pause before
contacting the provider.

The [connection tests](../../tests/proxies/providers/test_webshare_dedicated160.py) and
[recovery tests](../../tests/proxies/own/test_dedicated_pages162.py) use synthetic provider
responses, a loopback TLS server and Chrome against a local Desktop server.
No live account or proxy was tested.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
