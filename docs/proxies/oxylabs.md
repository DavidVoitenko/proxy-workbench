# Oxylabs Dedicated Datacenter Enterprise

**Version 3.2.0.** Connect one list from your own
Enterprise account per storage mode. You need its UUID from the
[Oxylabs list API](https://developers.oxylabs.io/products/proxies/dedicated-datacenter-proxies/enterprise/proxy-lists),
an API username and password, and separate credentials for the proxies.
If you only have a download link or a single pair of credentials, ask your
account manager about access before connecting.

## Connect a list

1. Open **Sources → Providers → Oxylabs**. Choose **This session**, the
   system password store or an unlocked encrypted file.
2. Enter your API username and password, the list UUID with hyphens,
   and the HTTP proxy username and password. Use the same proxy login
   for every address in the list. Keep the UUID and both logins private.
3. Choose **Preview list**. Workbench clears the fields, checks that
   your account owns this list and compares the number of addresses
   with the declared count. Check how many entries will be added or
   skipped. An existing manual login at the same address takes priority.
4. Choose **Connect and import** within two minutes. The entries appear
   in **My proxies** as unchecked. If needed, check them separately
   against a service you control. These checks can consume proxy traffic.
5. Choose **Refresh Oxylabs** or enable a [refresh schedule](provider-adapters.md#choose-a-refresh-interval).
   A scheduled read leaves pending changes for review. Choose **Review
   changes** to read the latest list, then [review the counts](provider-adapters.md#review-a-provider-list-before-applying-it)
   and choose **Apply changes**. Even additions and country changes need
   approval. A new IP appears as an addition, a missing IP as a removal.
6. Clear automatic refresh to pause the schedule. **Disconnect account**
   removes the API login, list selector and schedule. The imported proxies
   and their proxy credentials remain as manual entries. If changing the
   proxy password, update or remove corresponding manual entries before
   reconnecting to avoid skipped logins.

**Connection security.** Only the API uses HTTPS. The adapter imports
[HTTP proxies with username and password on port 60000](https://developers.oxylabs.io/products/proxies/dedicated-datacenter-proxies/enterprise/making-requests).
Their credentials may travel unencrypted when a client or check uses
them. Use a trusted network. Preview and refresh never contact the proxies,
test their password, configure an IP allowlist, use the rotator or make
changes at Oxylabs.

## Desktop API

Use the authenticated local `POST /api/personal/provider-preview` with
`source` set to `oxylabs`, `storage` set to `session`, `file` or `system`,
and these five required fields in the JSON body.

| Field | Value |
| --- | --- |
| `api_username`, `api_password` | Basic credentials for the Oxylabs API |
| `list_uuid` | One UUID in 8-4-4-4-12 format |
| `proxy_username`, `proxy_password` | Separate login for HTTP proxies |

Use printable ASCII. Usernames allow up to 255 characters and exclude
spaces and colons. Passwords allow up to 1,024 characters. Keep all
five fields out of URLs, shell arguments and logs. They belong to one
private vault reference. After preview send only the same source and
storage, the returned `ticket` and `confirm` set to `true` to
`/api/personal/provider-connect`. Optionally include `automatic` and
`interval_minutes` (15–1440). Use `provider-refresh` with just the source
and storage. If `review` is true, submit the new ticket to `provider-apply`
with the same source, storage and confirmation. Confirmation uses the
reviewed data without another download.

## What happens during a read

Workbench sends HTTPS GET requests with Basic authentication to
`https://api.oxylabs.io/v1/proxies/lists`, then to the same path with
`/{uuid}` appended only after validating the selection. The provider
can see this path. Workbench ignores response links, list keys and
cookies, and never follows redirects. No proxy password goes to the API.

The two responses share a 4 MiB and 30-second budget. Each array can
have up to 1,000 rows. A duplicate UUID, incomplete download, count
mismatch, empty selected list, repeated IP, nonpublic address or
unsupported port stops the entire update. Country codes are provider
labels. During an app session, [provider pauses](provider-adapters.md#provider-refresh-calendar)
cover the same API username across lists and storage modes.

## Resume an interrupted Oxylabs list

**Source checkout.** Unlock the same encrypted file, wait for any provider
pause to end and choose **Refresh Oxylabs**. An enabled schedule also
retries when due. Preview, session storage and the system password store
always download both responses again.

Workbench reads the entire account index on every attempt and checks
that the selected UUID still belongs to the account. If the index or
its ETag changes, Workbench reads the IP list from the beginning. A
missing UUID stops the refresh before the IP list request.

After a timeout or broken connection during the second response,
Workbench can continue just after the last validated record and comma.
The IP list must have a strong ETag, a full length and
`Accept-Ranges: bytes`. A weak ETag or a storage restriction on either
response disables recovery. The encrypted file keeps the checked IPs,
ports and country labels, the offset, length, validator and a digest
binding them to the selected list and index. No login or password is
copied into this progress. A change to the account, credentials, managed
entry revisions or schedule invalidates progress. Workbench clears it
and stops that attempt before sending a request. Check the connection
and refresh again.

Workbench sends `Range` and `If-Range` only for the selected IP list.
HTTP 206 must match the exact remaining bytes and the original strong
ETag. An inconsistent range clears progress. HTTP 200 replaces the
partial read. HTTP 412 or 416 allows one fresh request after discarding
progress. The full list still has to pass the count, duplicate, public
address and size checks. Every change still needs your approval.

The [Desktop and API tests](../../tests/proxies/own/test_oxy246.py) and
[recovery test](../../tests/project/test_oxy_desktop157.py) use synthetic accounts
and a local HTTPS server. Live account access, range support and proxy
authentication remain unverified.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
