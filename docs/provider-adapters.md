# Provider adapter contract

Under **Sources → Providers**, pick a provider and storage mode first. A storage mode can hold one Webshare account and one Proxy-Cheap account at the same time. A single import or refresh runs at a time. Activating a second provider leaves the first provider’s key, rows and schedule in place.

| Provider | How to connect | Supported input |
| --- | --- | --- |
| [Webshare](https://apidocs.webshare.io/proxy-list/list) | API key | Direct list on the default plan. Every page must arrive with a consistent count. |
| [Proxy-Cheap](https://docs.proxy-cheap.com/) | API key and API secret | Active list with username and password. Supported types are HTTP, HTTPS and SOCKS5 with a matching port and connect address. |
| [Proxy-Seller](https://docs.proxy-seller.com/api-v2/actions-with-proxies-2/retrieve-active-proxy) | Local JSON via **Add my proxies** | Saved v2 list with HTTP ports and login credentials. No provider key is needed. |

**Preview list** is a read operation initiated by the user. The app supplies credentials only to the selected provider host, never to a location supplied by an earlier page. A sync never orders proxies or buys bandwidth. Responses are bounded to 1,000 records, 4 MiB and a 30-second budget. Duplicate records, empty usable lists, unrecognized data and failed pages leave saved accounts in place. Pending and expired Proxy-Cheap rows are excluded. HTTP 429 pauses updates for an hour.

A preview holds a one-time ticket for two minutes. Its source, storage, operation and database revision must match at confirmation. Automatic refresh is optional. When an update would reduce the number of managed entries, the app leaves the previous list in place until you review the difference and choose **Apply changes**. Proxy-Cheap requires approval for any missing managed ID, even when a new ID would offset the loss. Webshare can replace missing IDs without prompting if its full list has at least as many entries. Disconnect keeps existing proxies as manual entries and removes only the selected account's API credential.

Changing a provider password for the same provider ID invalidates old results, keeps the note and limit and carries forward measured gateway usage and unconfirmed reservations. The current gateway must be stopped before replacing its login. Prices, provider-side IP allowlists and usage shown on the provider's bill are not synchronized.

The implementation has been exercised against synthetic responses through the desktop API, both with an in-memory vault and the encrypted file. No production account was used.

## Adding another provider

1. Implement a function in [providers.py](../proxy_workbench/providers.py) that accepts a token and a keyword-only test transport. Use a constant HTTPS destination, short deadlines, bounded pages and total bytes, no redirects and no environment proxies. Construct the next request locally. Never forward a key to a URL supplied by an earlier page.
2. Return a complete list of `Account` records. Use a stable opaque identity derived from the provider's row ID. Provide a validated `personal.Entry` and an optional endpoint country code. Keep observed exit countries separate. Reject malformed, duplicate, incomplete or empty lists with fixed `PersonalError` codes. Keep response bodies and credentials out of exceptions and logs.
3. Register the adapter in `ADAPTERS`. Also register the stable source ID and display label in [provider_sync.py](../proxy_workbench/provider_sync.py) and the desktop picker. Link keys include the source prefix. Existing unprefixed keys belong only to Webshare. Keep the provider hostname fixed in code. The storage and one-time preview must refer to the same account. Do not repurpose the Webshare key.
4. Exercise the new adapter with `httpx.MockTransport`. Cover a failed second page, invalid credentials, quota limits, changed passwords, manual collisions, a locked vault and an active gateway. Include the provider's host and opt-out controls in both privacy guides.

Run `python -m unittest tests.test_provider_sync tests.test_provider_sync_recovery tests.test_provider_lists tests.test_file_vault` for the shared behavior. These tests use synthetic credentials and temporary indexes.
