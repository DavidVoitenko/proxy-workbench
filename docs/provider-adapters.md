# Provider adapter contract

The first adapter is a read-only implementation of the [Webshare direct proxy list](https://apidocs.webshare.io/proxy-list/list). The UI supports the default plan and one linked Webshare account per storage mode. It calls the provider only on preview, a manual update or an explicitly enabled hourly schedule.

## Adding another provider

1. Implement a function in [providers.py](../proxy_workbench/providers.py) that accepts a token and a keyword-only test transport. Use a constant HTTPS destination, short deadlines, bounded pages and total bytes, no redirects and no environment proxies. Construct the next request locally. Never forward a key to a URL supplied by an earlier page.
2. Return a complete list of `Account` records. Use a stable opaque identity derived from the provider's row ID. Provide a validated `personal.Entry` and an optional endpoint country code. Keep observed exit countries separate. Reject malformed, duplicate, incomplete or empty lists with fixed `PersonalError` codes. Keep response bodies and credentials out of exceptions and logs.
3. Register the adapter in `ADAPTERS`. Before exposing a second adapter, namespace the account and link tables in [provider_sync.py](../proxy_workbench/provider_sync.py) by provider and account. The current single-provider UI deliberately has no configurable server address. The storage and one-time preview must refer to the same account. Do not repurpose the Webshare key.
4. Exercise the new adapter with `httpx.MockTransport`. Cover a failed second page, invalid credentials, quota limits, changed passwords, manual collisions, a locked vault and an active gateway. Include the provider's host and opt-out controls in both privacy guides.

Run `python -m unittest tests.test_provider_sync tests.test_file_vault` for the shared behavior. These tests use synthetic credentials and temporary indexes.
