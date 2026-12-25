# Provider adapter contract

Under **Sources → Providers**, pick a provider and storage mode first. Each storage mode can hold one account each for Webshare, Webshare Dedicated (source checkout), Proxy-Cheap, Proxy-Seller, Decodo Residential, IPRoyal Residential and Oxylabs Dedicated Datacenter Enterprise. Manual imports and refreshes run one at a time. Activating a second provider leaves the first provider’s key, rows and schedule in place.

The [IPRoyal Datacenter adapter](iproyal.md#connect-a-local-export) reads a
private file you maintain. It has its own schedule and confirmation. It
does not send an API key, contact the dashboard or count as a remote sync.

| Provider | How to connect | Supported input |
| --- | --- | --- |
| [Webshare](https://apidocs.webshare.io/proxy-list/list) | API key | Direct list on the default plan. Every page must arrive with a consistent count. |
| [Webshare Dedicated](webshare-dedicated.md) | API key and numeric plan ID | Source checkout. One active dedicated plan of subtype `default` with Auto-Refresh and Auto-Replace off. Every change needs approval. |
| [Proxy-Cheap](https://docs.proxy-cheap.com/) | API key and API secret | Active list with username and password. Supported types are HTTP, HTTPS and SOCKS5 with a matching port and connect address. |
| [IPRoyal Residential](iproyal.md#connect-iproyal-residential-by-api) | API token and protocol | Residential sub-users with traffic remaining. Choose HTTP or SOCKS5 for this connection. |
| [Oxylabs Dedicated Datacenter Enterprise](oxylabs.md) | API username and password, one list UUID and separate proxy credentials | A complete list of public IPs for HTTP proxies on port 60000. Every change needs approval. |
| [Decodo Residential](#decodo-residential) | API key, exact proxy username and proxy password | One selected active sub-user, the default HTTPS gateway and reported traffic. |
| [Proxy-Seller](https://docs.proxy-seller.com/api-v2/actions-with-proxies-2/retrieve-active-proxy) | API key or [local JSON](personal-import.md) | Active v2 entries with an HTTP port, login and password. A local file requires no key. |

**Preview list** is a read operation initiated by the user. The app supplies credentials only to the selected provider host, never to a location supplied by an earlier page. A sync never orders proxies or buys bandwidth. Responses are bounded to 1,000 records, 4 MiB and a 30-second budget. Duplicate records, empty usable lists, unrecognized data and failed pages leave saved accounts in place. Workbench rejects unsolicited ranges, including a `Content-Range` header on HTTP 200. HTTP 206 can complete a requested download for [Proxy-Cheap or Proxy-Seller](#resume-an-interrupted-proxy-cheap-or-proxy-seller-list), [Decodo](#resume-an-interrupted-decodo-user-list) or, in a source checkout, [Oxylabs](oxylabs.md#resume-an-interrupted-oxylabs-list). Pending and expired Proxy-Cheap rows are excluded. Automatic refresh waits for any open review in the same storage mode to finish.

All remote providers can ask Workbench to pause manual and automatic refreshes.

- HTTP 429 imposes a minimum wait of one hour. A longer `Retry-After` extends the wait.
- HTTP 503 with a future `Retry-After` pauses manual refresh until that deadline. Automatic refresh also waits for the configured interval. Without a valid future deadline, a 503 leaves manual retry available.

Workbench accepts seconds or an HTTP date in UTC, including the older format without a time zone. If multiple delays arrive, the latest valid deadline applies, including when a server combines values on one line. A broken response body or an invalid value cannot cancel a valid delay. The deadline survives a restart for saved accounts, even when automatic refresh is turned off and on.

During the same app session, the pause also covers repeated previews with the same provider and API key across storage modes. The default and Dedicated Webshare connections share this pause for the same key. A different key has its own deadline. Oxylabs groups these pauses by API username. A blocked attempt never extends the pause. Before connection, the app keeps this retry information only in memory and saves no credentials.

While a connected account is paused, the authenticated `provider-status` response includes `rate_limited_until` in Unix seconds (UTC). This remains available with automatic refresh disabled, when `next_sync` is null. Checking the status sends no request to the provider. At the deadline the pause disappears from the status. For an unconnected preview, the deadline is specific to the submitted key. The preview error reports that deadline, and the calendar shows the pause without identifying the key.

Webshare shows **Earliest retry** in local time. If a refresh error omits the deadline, the panel can recover it from the local calendar for the connected Webshare account in the selected storage mode. An earlier calendar value cannot shorten the delay reported by the refresh. If neither source provides a deadline, the panel shows the minimum wait without guessing a date from the automatic schedule or another account. Reading progress does not retry the download.

A preview holds a one-time ticket for two minutes. Its source, storage, operation and database revision must match at confirmation. Automatic refresh is optional. When an update would reduce the number of managed entries, the app leaves the previous list in place until you review the difference and choose **Apply changes**. Proxy-Cheap and Proxy-Seller require approval for any missing managed ID, even when a new ID would offset the loss. For the default Webshare plan, only a single-page refresh outside a batch can replace missing IDs without prompting, and only if the list has at least as many entries and no earlier review is pending. Oxylabs and Webshare Dedicated require approval even for additions or country-only changes. Disconnect removes the selected connection and its API credentials, leaving its imported proxies as manual entries.

For all remote providers, Workbench compares the complete response with saved entries in batches. It checks every entry linked to the selected account, including addresses that moved or disappeared. For manual entries and entries from other providers, it checks logins only at matching addresses. If one of those entries also has the same username, Workbench skips the incoming entry. An edit saved by another window during comparison invalidates the update.

Changing a provider password for the same provider ID invalidates old results, keeps the note and limit and carries forward measured gateway usage and unconfirmed reservations. The current gateway must be stopped before replacing its login. Prices, provider-side IP allowlists and usage shown on the provider's bill are not synchronized.

The implementation has been exercised against synthetic responses through the desktop API, both with an in-memory vault and the encrypted file. No production account was used.

## Retrying Proxy-Cheap and Proxy-Seller after a pause

Unlock the same encrypted file after restarting Desktop. Wait until the
provider pause ends, then choose **Refresh Proxy-Cheap** or **Refresh
Proxy-Seller**. An enabled schedule can also retry when due. A short
HTTP 503 pause can end before the next scheduled refresh.

For a connected account, Workbench saves a check of the file, account,
API credentials and managed entry revisions alongside the HTTP 429 or
503 deadline. A mismatch clears the stale check and stops that attempt
before sending a request. Check the connection before refreshing again.
The check survives an interrupted download or a closed review. Applying
the complete list or disconnecting the account clears it.

### Resume an interrupted Proxy-Cheap or Proxy-Seller list

Choose the usual **Refresh** action for the same account and unlocked
encrypted file. An enabled schedule also resumes when due. Workbench
can reuse downloaded bytes after a broken connection or timeout if the
server advertises `Accept-Ranges: bytes`, supplies a strong ETag and the
full length, and permits storage. Preview,
session storage and the system password store start over after a break.

Workbench seals the partial bytes, ETag and length inside the encrypted
file. A changed endpoint, account, credential, managed entry revision,
automatic setting or interval invalidates the saved bytes. Workbench
drops incompatible progress and stops before sending a request. Check
the connection and refresh again to start over.

The next GET sends `Range` and `If-Range` to the same fixed endpoint.
HTTP 206 must return the exact remaining range and length with the same
strong ETag. An inconsistent response clears progress. HTTP 200 replaces
the partial download. HTTP 412 or 416 discards the saved bytes before
one fresh GET. Provider pauses apply to both requests.

Workbench checks the entire reconstructed list for duplicates, size and
record limits and rejects pagination, a `Link` header or HTTP 304. The
previous entries stay available until validation and any required review
finish. Review missing IDs and changes to an existing ID's endpoint,
login or password with **Apply changes**. This includes Proxy-Cheap access
changes after a pause or a resumed download in an encrypted file.
Additions alone can proceed automatically. Replacing an access retains
its local traffic limit, recorded usage and outstanding reservations.

## Review a provider list before applying it

When a refresh needs approval, check the counts above **Apply changes**.
If a scheduled refresh stopped for approval, choose **Review changes**
first to retrieve the current list. The panel and confirmation dialog
show the same comparison for the selected connection.

- The arrow shows the current and proposed numbers of managed entries.
  A change from 10 to 10 can still mean one removal and one addition.
- Removals include missing provider IDs and previously managed entries
  whose new login conflicts with another saved entry. Skipped incoming
  rows count separately and never overwrite that other entry.
- For the same ID, access changes count once per entry. The breakdown
  separates changes to the password, the endpoint or username, and both.
  The endpoint includes the protocol, host and port.
- A change to the country label alone appears separately. Unchanged
  entries in this comparison retain both the access and the label.

Cancel the confirmation to keep reviewing. Close the review to discard it.
Applying uses the reviewed list without another download. The usual ticket
expiry, local revision checks and file checks still apply.

With `review: true`, the local `provider-refresh` response includes
`review_counts` with integer counts only. It contains `before`, `after`,
`missing`, `collision_removals`, `password_only`, `parameters_only`, `both`,
`country_only` and `unchanged`. The existing top-level `added`, `removed`,
`changed`, `unchanged` and `skipped` keep their meanings. Top-level
`unchanged` counts unchanged access, including country-only edits.

## Resume an interrupted Webshare list

The steps below describe the default Webshare connection. In a source
checkout, [Webshare Dedicated](webshare-dedicated.md#resume-an-interrupted-dedicated-list)
has separate page progress for connected accounts in **Encrypted file**.
Choose **Webshare Dedicated** to resume or discard its download. Workbench
rechecks that plan and its Auto-Replace settings, rejects invalid assignments
and requires approval for every change. In the authenticated actions below,
use `websharededicated` and `file` for this connection.

Open the connected Webshare account or the provider refresh calendar to see
the current page, the number of recorded pages and the number of rows out
of the declared total. These counts include invalid entries that Webshare
returned but that Workbench will exclude from the usable list.

In **Sources → Providers**, select **Webshare** and the same storage
mode. Choose **Resume from page …** to continue the displayed download.
The button waits for any provider pause or running operation. **Check
progress** reads the local calendar without contacting Webshare. At
**Earliest retry**, the panel checks the calendar again. A manual account
still needs a click to continue. A separately enabled automatic schedule
can also resume an eligible download.

If another window already resumed or discarded the download, check the
current progress before trying again. An outdated resume request cannot
start a new download. **Discard page progress** clears only the unfinished
download after confirmation. The previous list, API key, schedule and
provider pause stay in place.

If Workbench cannot establish a connection or receives HTTP 408, 429,
500, 502, 503 or 504 after recording a complete page, the next permitted
refresh starts at the interrupted page. This applies to manual refresh,
the timer and batches of overdue accounts. There is no immediate automatic
retry.

**Encrypted file.** After a restart, unlock the same file. If automatic
refresh is enabled, Workbench resumes in the background when the account
is due, even if the provider panel is closed. Keep the file unlocked and
Workbench running. The panel shows the scheduled time and checks local
progress then. **Earliest retry** is the first time you can resume
manually. A longer refresh interval can postpone the automatic attempt.
Discarding progress leaves any provider pause in place.

Workbench seals each completed page before requesting the next one.
If a connection breaks while reading a later page or the attempt reaches
its 30-second budget, the next attempt resumes at the unfinished page.
This also applies when time runs out while saving a page or rechecking
earlier pages. The last successful list remains available. The size and
record limits still apply to the whole list, including any reused pages.

The [Webshare list API](https://apidocs.webshare.io/proxy-list/list)
uses numbered pages. Workbench requests the missing pages first, then
checks every earlier page against the provider. It ignores continuation
URLs and checks the full list for duplicate IDs and logins.

If a page has a strong HTTP ETag and permits storage, Workbench saves the
fields needed for import in encrypted form inside the same file. On a
retry, a 304 response with that exact tag and consistent length and
encoding lets it reuse the page without downloading its body. Workbench
ignores tags containing the API key or a login or password from the page.
It sends no provider cookies between requests.

If Webshare rejects the tag with HTTP 412 or returns an inconclusive
304, Workbench drops that cached page and requests it once without the
tag. The original time and size limits still apply. If a provider pause
or connection failure interrupts this read, the next permitted attempt
requests the page without the old tag, even after a restart. Other pages
keep their own valid tags.

Workbench compares each newly downloaded page with a keyed digest of
the recorded fields. A changed count or a mismatch on any recorded page
clears progress and leaves the previous list in place. The next refresh
starts from page one.

A checkpoint belongs to its file, connected account, API credential
revision and managed entries. An incompatible checkpoint stops the attempt
before a provider request and clears progress. Review any proposed removal
from a multi-page refresh in any storage mode, even if another ID takes
its place. Only **Apply changes** commits those removals. Closing the
review or letting it expire keeps this protection for later refreshes,
including a one-page response that still omits an ID.

**Session and system password store.** Progress lasts only until the app
closes. Workbench keeps counts, a page number and keyed digests in memory.
A read timeout or a broken response body clears that progress. A successful
retry reads all pages again. In every mode an invalid page clears progress.
An interrupted first page and an unconnected preview have no saved progress.
Decodo uses [separate gateway recovery](#recovering-a-decodo-refresh).

If the full list is unchanged, Workbench records the successful refresh
and updates the schedule without rewriting the saved entries. A change
to a country label alone keeps the same local entry and its history.

Use **Stop this download** to cancel one transfer at a page or body
boundary, or **Discard page progress** to start over on the next refresh.
An in-flight request may take time to return. Neither action disconnects
the account, cancels the other accounts in a batch or clears a provider
pause. To stop the whole batch, use **Stop batch refresh**.

The authenticated `provider-status` response and connected calendar rows
optionally include `sync_progress`. It holds `progress_id`, `state`
(`downloading`, `checking`, `paused` or `cancelling`), `page`, `pages`,
`records` and `expected`. The total is null until a page is accepted.
For paused downloads, `can_resume` reports whether a manual attempt is
currently available. The account's `rate_limited_until` is the earliest
retry time during a provider pause. When `can_discard` is true, you can
discard the checkpoint locally even during that pause.

Send `POST /api/personal/provider-refresh` with `source` set to
`webshare`, the selected `storage`, the paused `progress_id` and
`confirm` set to `true` for a revision-checked resume. A stale ID returns
`preview_expired` before any provider request. Each new attempt or file
unlock issues a new ID. The ordinary refresh with just the source and
storage still picks up the latest compatible progress. Send the same
four fields to `POST /api/personal/provider-reset-pages` to discard
paused progress or stop a running download using its current ID.

## Choose a refresh interval

Each connection has its own interval in whole minutes from 15 to 1440.
Previously connected accounts keep the one-hour default, their current
automatic setting and their existing due date. When connecting an account,
set its interval alongside the automatic refresh checkbox. Automatic
refresh remains optional.

To change an existing connection, open **Sources → Provider refresh
calendar** and choose the interval in that account's schedule column.
Edit the minutes and choose **Save refresh schedule**. A changed interval
starts a new period at the time you save it. Changing the schedule sends
no request to the provider. The schedule for a session account lasts only
until Workbench closes. The system index and encrypted file retain their
settings across restarts. An encrypted account runs only while unlocked.

Clear the automatic refresh checkbox to pause. Pausing preserves the
saved interval and due date. Check it again and confirm to resume. A
previously overdue account can run promptly after resuming. Pausing does
not prevent a separate manual refresh. A provider pause applies
to both kinds of refresh even if you shorten the interval or pause and
resume. A longer chosen interval can postpone the automatic attempt beyond
the end of the provider hold.

The local `provider-connect` and `provider-configure` actions accept the
optional integer `interval_minutes`. An interval-only change preserves
the automatic setting. The status and connected calendar rows report the
saved value. Saving changed settings invalidates earlier batch selections
and clears that account's previous retry offer.

### When several schedules are due

**Source checkout.** If several providers are due when the computer wakes,
Workbench reads their lists in parallel. Open **Sources → Provider refresh
calendar** to check each result. A completed list can update while another
provider is still responding. Manual changes stay unavailable until the
scheduled reads finish.

Workbench starts at most one read per provider across all storage modes.
Both Webshare connections count as one provider. Additional accounts
with the same provider wait for a later timer check,
so a pause for a shared API key applies before another request goes out.
Each account keeps its interval, review requirements and provider delays.
An open review defers reads in that store. The encrypted file must be unlocked.

Concurrent reads share a 30-second budget. A request already in progress
can take longer to return. A late list cannot replace saved entries.
Closing Workbench stops further pages and discards uncommitted results.

If only some lists arrive, wait for the other requests to finish and
choose [**Retry failed accounts**](#retry-failed-accounts) in the calendar.
You can retry eligible failures before the next scheduled check. Completed
lists stay in place and their providers receive no repeat requests.

## Provider refresh calendar

Open **Sources → Provider refresh calendar** to compare the next manual and scheduled refreshes across providers and storage modes. **Refresh** rereads the local schedule. It sends no requests to providers, opens no password store and leaves approvals and timers alone. The calendar uses local time. Unlock the encrypted file separately to include its accounts.

**Available** means no known pause or running operation prevents a manual attempt. It does not confirm that the credentials still work. An overdue time is a scheduled refresh whose deadline has passed. An open review can postpone a scheduled refresh in the same store. Disabled schedules and unknown times are shown separately. A preview paused by HTTP 429 or 503 appears as an unsaved preview until its deadline or the end of the session. A manual JSON import has no connected account or refresh schedule.

The authenticated local action `POST /api/personal/provider-calendar` accepts only `{}`. Its `items` include the built-in provider code, storage mode, connection and schedule flags, last success, manual and automatic timing, active pause and fixed error code. Times are Unix seconds (UTC). Unknown or disabled times are null. The response omits user labels, addresses, vault references, API keys, credential fingerprints and preview tickets.

### Refresh selected accounts

Tick the overdue accounts you want to refresh. Choose **Refresh selected
accounts** and check the provider and storage names in the confirmation.
The all-accounts button is disabled while any boxes are ticked. Cancelling
the confirmation sends no request. The batch leaves other accounts and
their normal automatic schedules alone. Refreshing the calendar clears
the selection.

Each connected account has a local `account_id` that remains stable across
refreshes and restarts of a saved account. Disconnecting and reconnecting
creates a new ID. The calendar also returns a `selection_id` when an overdue
selection is available. Send `POST /api/personal/provider-refresh-selected`
with `confirm` set to `true`, the current `selection_id` and a nonempty
`account_ids` array of distinct overdue account IDs. If any ID is unknown
or ineligible, the entire selection is rejected before the batch starts.
Changes to the overdue schedule, restarting Workbench or starting a batch
invalidate the old selection. Reload the calendar before trying again.

### Refresh all overdue accounts

Choose **Refresh all overdue accounts** and confirm to contact only providers
whose automatic refresh time has already passed. This is separate from the
calendar's **Refresh** button, which only reads the local schedule. The batch
uses existing credentials and the same fixed provider destinations. It skips
manual accounts, unknown dates, locked files, pending review windows and
active provider delays. It checks each eligible account again before its turn.
An unavailable credential is a failed attempt and sends no provider request.

The batch runs one account at a time. The calendar shows updated, awaiting
review, failed and skipped counts. Even if the total stays the same, removal
of a managed ID requires a separate **Review changes** and **Apply changes**
in the provider panel. Completed changes stay in place if you stop the batch.

If a later refresh fails or hits a provider wait, the account shows the
latest error and still requires review before any removal. For a saved
account, that requirement survives a restart. Refresh the account again
after the wait. If all saved IDs return, the review clears automatically.
Otherwise, check the proposed changes before applying them.

**Stop batch refresh** discards the current uncommitted response and skips the
remaining accounts. A request already in flight may take time to finish.
Its next automatic attempt waits the saved interval or a longer provider delay.
Untouched accounts keep their existing automatic schedules. Closing the
panel leaves the batch running. Reopen the calendar to see the result.

The authenticated local actions are `POST /api/personal/provider-refresh-overdue`
with `{"confirm":true}` and `POST /api/personal/provider-cancel-overdue` with
the integer `run` from the active batch. Neither accepts URLs or credentials.
The calendar's `batch` field holds the current or last result for this session.

### Retry failed accounts

After an interrupted or incomplete download, reopen the calendar and choose
**Retry failed accounts**. Review the provider and storage names in the
confirmation. Each confirmed retry starts a new batch. With a compatible
encrypted file checkpoint, Webshare can resume at the interrupted page.
In a source checkout this also applies to Webshare Dedicated. Proxy-Cheap,
Proxy-Seller and Decodo can resume an interrupted list.
In a source checkout, [Oxylabs](oxylabs.md#resume-an-interrupted-oxylabs-list)
can resume the selected IP list after checking the full account index.
Other downloads restart from the beginning. The last successful list remains available
until the full response passes validation. Removing a managed ID still
requires separate review.

**Source checkout.** The button includes eligible failures from completed
manual batches and parallel scheduled reads in this session. Check the
account names in the confirmation even if the last manual batch succeeded.
When all accounts in a retry have different providers, Workbench reads them
in parallel with a shared 30-second budget. If a provider appears more than
once, the retry runs one account at a time. **Stop batch refresh** stops
all outstanding reads and keeps any changes already applied.

Network, format, size, timeout and empty-list failures can be
retried manually before the next scheduled run. A provider pause after HTTP 429 or 503
must expire first. Refresh the calendar to see which accounts are ready.
Retrying other accounts during a pause keeps the delayed account eligible
once its pause expires.
Successful accounts, pending reviews, rejected credentials and cancelled
batches are excluded. A later manual or automatic attempt supersedes the
failure. Turning off automatic refresh or locking a store removes its
accounts from the offer while unavailable.

When a retry is available, `provider-calendar` returns `retry` with the
offer's `run`, a one-time `retry_id` and the eligible `account_ids`.
Use `retry.run` even if `batch` is absent or has a different run number.
Send only `run`, `retry_id` and `confirm` set to `true` to
`POST /api/personal/provider-retry-failed`. If eligibility changes, reload
the calendar and review the list again. Use the usual **Stop batch refresh**
action with the new run number to cancel.

## Decodo Residential

1. Open **Sources → Providers**, select **Decodo** and choose a store.
   Supply the [dashboard API key](https://help.decodo.com/api-reference/public-api-key-authentication),
   the exact username of one active Residential proxy user and that user's
   proxy password. Use the plain username without session or country options.
   The integration supports one sub-user per store. The provider's public
   API does not expose Datacenter or ISP accounts in this workflow.
2. Select **Preview list**. Workbench reads the [Residential user list](https://help.decodo.com/api-reference/sub-users/get-sub-users)
   using the key in the Authorization header. It matches the username locally.
   The [gateway catalog](https://help.decodo.com/api-reference/endpoints/get-endpoints-by-type)
   is read separately, without the API key or cookies. Only the documented
   [HTTPS gateway](https://help.decodo.com/docs/residential-proxy-protocols)
   at `gate.decodo.com:7000` is eligible. An entry represents a gateway.
   The external address may change between requests.
3. Confirm **Connect and import**. The private index records the last
   reported traffic used and optional limit in GB. Refresh manually or
   enable a schedule. These values belong to the selected sub-user. They
   can include other clients and are independent of local traffic limits.
4. **Check the imported login separately in My proxies.** The API does
   not supply the proxy password. Preview and sync do not use that
   password over the network. A successful sync cannot establish that
   proxy authentication works. A separate live check can use paid traffic.

A missing or recreated sub-user, exhausted quota, malformed response or
gateway mismatch leaves the previous entry and successful reading intact.
A failed sync does not revoke a login locally. Stop any active use and
review the account before resuming. To change the saved proxy password,
disconnect the provider, then [change the existing login](personal.md).
Reconnecting the same login while a manual copy still exists is refused
to avoid replacing manual entries. A new connection needs a separate store
or removal of that manual copy after you have preserved the required data.

### Resume an interrupted Decodo user list

Under **Sources → Providers**, select **Decodo** and the same encrypted
file. Unlock it after a restart. Choose **Refresh Decodo** when any
provider pause ends, or let an enabled schedule run. The previous entry
and traffic reading stay available until the user list and gateway pass
all checks.

If the server advertises `Accept-Ranges: bytes`, supplies a strong ETag
and a full byte length, and permits storage, Workbench can resume after
a broken connection or a timeout. Otherwise the next attempt reads the
whole list. This depends on the response headers. Support on a live
Decodo account has not been verified.

Decodo supplies an array. After an interruption Workbench keeps the byte
position after the last fully validated record and its comma. It seals
the position, length, ETag, numeric IDs, keyed username digests and any
selected traffic reading in the encrypted file. It saves no response
body. A change to the account, credentials, managed entry, automatic
setting or interval invalidates this progress. The first attempt clears
incompatible progress and stops before sending a request.

The next GET uses `Range` and `If-Range` on the same fixed URL. HTTP 206
must supply the exact remaining bytes with the same strong ETag. Duplicate
checks and size and record limits cover the whole list. An inconsistent
range clears progress. A complete HTTP 200 replaces the partial read.
HTTP 412 or 416 discards the range before one fresh request. Preview,
session storage and the system password store always read the entire user
list again after an interrupted body.

### Recovering a Decodo refresh

If the public gateway catalog goes offline after the user list arrives,
the last successful reading stays visible. Choose **Refresh Decodo** or
leave automatic refresh enabled. The next permitted attempt checks the
catalog first. While it remains unavailable, Workbench avoids repeating
the authenticated user request. A provider pause still applies.

Once the catalog passes validation, Workbench checks the user list again.
If the provider permits caching and supplies a strong ETag, an HTTP 304
with that tag and consistent length and encoding lets Workbench reuse
the selected numeric ID and traffic figures. A changed response is checked
in full. An ambiguous 304 or an HTTP 412 invalidates the old tag before
one fresh request. If a pause or broken download interrupts that request,
the next permitted attempt checks the catalog and fetches the user list
without the rejected tag. A revoked key, exhausted quota or recreated
login leaves the previous successful reading intact.

**Encrypted file.** Workbench saves recovery information before requesting
the catalog. Unlock the same file after a restart. Choose **Refresh Decodo**
or wait for an enabled schedule. The provider pause still applies. Without
a usable tag the file records only that the catalog needs checking first.
If the recovery record is damaged or belongs to a previous credential or
managed entry, Workbench clears it and stops before contacting Decodo.
The next refresh starts from the beginning.

**Session and system password store.** Recovery information lasts only
until Workbench closes. Disconnecting the account clears recovery in any
storage mode. Preview does not save progress.

## Proxy-Seller

Use **Sources → Providers → Proxy-Seller**. The account-wide [active-list endpoint](https://docs.proxy-seller.com/api-v2/actions-with-proxies-2/retrieve-active-proxy) places your key inside the HTTPS path. The provider may retain the path in its server logs. Review the [access controls for your key](https://docs.proxy-seller.com/api-v2/authorization). Workbench sends GET requests without system proxies, redirects or HTTPX client URL logging. It never uses an entry's rotation or renewal link. Use **Add my proxies** with a saved JSON file if you prefer to keep the key outside Workbench.

The linked account accepts the grouped response for IPv4, IPv6, mobile, ISP, mix and mixed ISP lists, with an optional resident list. Every row must be active and include a unique provider ID. Only the HTTP port is imported. A paginated `items` response, duplicate ID, unsupported authorization or incomplete group set stops sync. A single-type JSON export can still be reviewed as a manual import. A malformed response leaves the current account unchanged. The provider's country label is not treated as an observed exit country.

After an interrupted refresh, choose **Refresh Proxy-Seller** to
[resume or restart the download](#resume-an-interrupted-proxy-cheap-or-proxy-seller-list)
once any provider pause ends. Workbench rejects
responses with a `Link` header, a continuation marker or an unsolicited
HTTP 304. It never requests a continuation page.

A refresh consisting only of additions can proceed automatically.
Removals and replacements require **Apply changes**. This
includes a new address, login or password for an existing ID even when
the number of entries stays the same. An automatic refresh leaves the
current entries in place. Choose **Review changes** to fetch the current
list and check the added, changed and removed counts before confirming.

## Adding another provider

1. Implement a function in [proxies/providers/adapters.py](../../proxy_workbench/proxies/providers/adapters.py) that accepts a token and a keyword-only test transport. Use a constant HTTPS destination, short deadlines, bounded pages and total bytes, no redirects and no environment proxies. Construct the next request locally. Never forward a key to a URL supplied by an earlier page.
2. Return a complete list of `Account` records. Use a stable opaque identity derived from the provider's row ID. Provide a validated `personal.Entry` and an optional endpoint country code. Keep observed exit countries separate. Reject malformed, duplicate, incomplete or empty lists with fixed `PersonalError` codes. Keep response bodies and credentials out of exceptions and logs.
3. Register the adapter in `ADAPTERS`. Also register the stable source ID and display label in [proxies/providers/sync.py](../../proxy_workbench/proxies/providers/sync.py) and the desktop picker. Link keys include the source prefix. Existing unprefixed keys belong only to Webshare. Keep the provider hostname fixed in code. The storage and one-time preview must refer to the same account. Do not repurpose the Webshare key.
4. Exercise the new adapter with `httpx.MockTransport`. Cover a failed second page, invalid credentials, quota limits, changed passwords, manual collisions, a locked vault and an active gateway. Include the provider's host and opt-out controls in both privacy guides.

Run `python -m unittest tests.proxies.own.test_provider_sync tests.proxies.providers.test_provider_sync_recovery tests.proxies.providers.test_provider_lists tests.proxies.providers.test_sync240 tests.proxies.own.test_sync245 tests.proxies.own.test_sync321 tests.base.test_file_vault tests.proxies.providers.test_webshare_dedicated160` for the shared behavior. These tests use synthetic credentials and temporary indexes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
