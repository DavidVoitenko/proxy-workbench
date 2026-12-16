# Provider adapter contract

Under **Sources → Providers**, pick a provider and storage mode first. Each storage mode can hold one account each for Webshare, Proxy-Cheap and Proxy-Seller. A single import or refresh runs at a time. Activating a second provider leaves the first provider’s key, rows and schedule in place.

| Provider | How to connect | Supported input |
| --- | --- | --- |
| [Webshare](https://apidocs.webshare.io/proxy-list/list) | API key | Direct list on the default plan. Every page must arrive with a consistent count. |
| [Proxy-Cheap](https://docs.proxy-cheap.com/) | API key and API secret | Active list with username and password. Supported types are HTTP, HTTPS and SOCKS5 with a matching port and connect address. |
| [Proxy-Seller](https://docs.proxy-seller.com/api-v2/actions-with-proxies-2/retrieve-active-proxy) | API key or [local JSON](personal-import.md) | Active v2 entries with an HTTP port, login and password. A local file requires no key. |

**Preview list** is a read operation initiated by the user. The app supplies credentials only to the selected provider host, never to a location supplied by an earlier page. A sync never orders proxies or buys bandwidth. Responses are bounded to 1,000 records, 4 MiB and a 30-second budget. Duplicate records, empty usable lists, unrecognized data and failed pages leave saved accounts in place. Pending and expired Proxy-Cheap rows are excluded. After a timeout or interrupted page, the next Webshare refresh starts at page one. Automatic refresh waits for any open review in the same storage mode to finish.

For a connected account, HTTP 429 pauses manual and automatic refreshes for at least an hour. A longer `Retry-After` delay (in seconds or as an HTTP date) extends that pause. The deadline survives a restart for saved accounts, even when automatic refresh is turned off and on. HTTP dates use UTC, including the older format without a time zone. If multiple delays arrive, the latest valid deadline applies, including when a server combines values on one line. A broken response body or an invalid value cannot cancel a valid delay. When no valid delay is available the one-hour minimum still applies.

During the same app session, the pause also covers repeated previews with the same provider and API key across storage modes. A different key has its own deadline. A blocked attempt never extends the pause. Before connection, the app keeps this retry information only in memory and saves no credentials.

While a connected account is paused, the authenticated `provider-status` response includes `rate_limited_until` in Unix seconds (UTC). This remains available with automatic refresh disabled, when `next_sync` is null. Checking the status sends no request to the provider. At the deadline the pause disappears from the status. For an unconnected preview, the deadline is specific to the submitted key. The preview error reports that deadline, and the calendar shows the pause without identifying the key.

A preview holds a one-time ticket for two minutes. Its source, storage, operation and database revision must match at confirmation. Automatic refresh is optional. When an update would reduce the number of managed entries, the app leaves the previous list in place until you review the difference and choose **Apply changes**. Proxy-Cheap and Proxy-Seller require approval for any missing managed ID, even when a new ID would offset the loss. Webshare can replace missing IDs without prompting if its full list has at least as many entries. Disconnect keeps existing proxies as manual entries and removes only the selected account's API credential.

Changing a provider password for the same provider ID invalidates old results, keeps the note and limit and carries forward measured gateway usage and unconfirmed reservations. The current gateway must be stopped before replacing its login. Prices, provider-side IP allowlists and usage shown on the provider's bill are not synchronized.

The implementation has been exercised against synthetic responses through the desktop API, both with an in-memory vault and the encrypted file. No production account was used.

## Provider refresh calendar

Open **Sources → Provider refresh calendar** to compare the next manual and scheduled refreshes across providers and storage modes. **Refresh** rereads the local schedule. It sends no requests to providers, opens no password store and leaves approvals and timers alone. The calendar uses local time. Unlock the encrypted file separately to include its accounts.

**Available** means no known pause or running operation prevents a manual attempt. It does not confirm that the credentials still work. An overdue time is a scheduled refresh whose deadline has passed. An open review can postpone a scheduled refresh in the same store. Disabled schedules and unknown times are shown separately. A failed preview that received HTTP 429 appears as an unsaved preview until its deadline or the end of the session. A manual JSON import has no connected account or refresh schedule.

The authenticated local action `POST /api/personal/provider-calendar` accepts only `{}`. Its `items` include the built-in provider code, storage mode, connection and schedule flags, last success, manual and automatic timing, active pause and fixed error code. Times are Unix seconds (UTC). Unknown or disabled times are null. The response omits user labels, addresses, vault references, keys, fingerprints and tickets.

## Proxy-Seller

Use **Sources → Providers → Proxy-Seller**. The account-wide [active-list endpoint](https://docs.proxy-seller.com/api-v2/actions-with-proxies-2/retrieve-active-proxy) places your key inside the HTTPS path. The provider may retain the path in its server logs. Review the [access controls for your key](https://docs.proxy-seller.com/api-v2/authorization). Workbench makes a single GET without system proxies, redirects or HTTPX client URL logging. It never uses an entry's rotation or renewal link. Use **Add my proxies** with a saved JSON file if you prefer to keep the key outside Workbench.

The linked account accepts the grouped response for IPv4, IPv6, mobile, ISP, mix and mixed ISP lists, with an optional resident list. Every row must be active and include a unique provider ID. Only the HTTP port is imported. A paginated `items` response, duplicate ID, unsupported authorization or incomplete group set stops sync. A single-type JSON export can still be reviewed as a manual import. A malformed response leaves the current account unchanged. The provider's country label is not treated as an observed exit country.

## Adding another provider

1. Implement a function in [providers.py](../proxy_workbench/providers.py) that accepts a token and a keyword-only test transport. Use a constant HTTPS destination, short deadlines, bounded pages and total bytes, no redirects and no environment proxies. Construct the next request locally. Never forward a key to a URL supplied by an earlier page.
2. Return a complete list of `Account` records. Use a stable opaque identity derived from the provider's row ID. Provide a validated `personal.Entry` and an optional endpoint country code. Keep observed exit countries separate. Reject malformed, duplicate, incomplete or empty lists with fixed `PersonalError` codes. Keep response bodies and credentials out of exceptions and logs.
3. Register the adapter in `ADAPTERS`. Also register the stable source ID and display label in [provider_sync.py](../proxy_workbench/provider_sync.py) and the desktop picker. Link keys include the source prefix. Existing unprefixed keys belong only to Webshare. Keep the provider hostname fixed in code. The storage and one-time preview must refer to the same account. Do not repurpose the Webshare key.
4. Exercise the new adapter with `httpx.MockTransport`. Cover a failed second page, invalid credentials, quota limits, changed passwords, manual collisions, a locked vault and an active gateway. Include the provider's host and opt-out controls in both privacy guides.

Run `python -m unittest tests.test_provider_sync tests.test_provider_sync_recovery tests.test_provider_lists tests.test_file_vault` for the shared behavior. These tests use synthetic credentials and temporary indexes.
