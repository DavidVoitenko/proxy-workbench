# Move one Webshare IP authorization

Use `provider-allowlist` in a private terminal after **your own public IPv4
address** changes. It is a one-time operator action, separate from [automatic
provider refresh](provider-adapters.md). It never watches your network,
discovers an address to authorize on its own, changes a subscription or
requests an upgrade. Only a synthetic Webshare transport has been tested.

## Before you start

IP authorization allows use of the proxies without the proxy password.
Do not use a shared address, guest network, a VPN exit or a proxy address.
Webshare's [IP authorization guide](https://help.webshare.io/en/articles/8375312-ip-authorization)
warns that adding an address can move its authorization from another
account or plan. The [create API](https://apidocs.webshare.io/ipauthorization/create)
also documents possible rejection of an existing address. The command
cannot check other accounts. Proceed only if you control the address
exclusively and have verified it is unused elsewhere.

Check the specific plan and both operations in the Webshare dashboard.
The [plan API](https://apidocs.webshare.io/subscription/plan) must report
an active paid plan with `is_unlimited_ip_authorizations` already enabled.
The tool checks the monthly plan price against your snapshot. That price
does not establish the cost of the move. Webshare's authorization API
does not supply a per-operation quote. Only declare zero additional cost
when you have independently confirmed it. If unsure, stop. A single-slot
plan is unsupported because removing the old address first can lock you out.

## Prepare a private snapshot

Create an owner-only UTF-8 JSON file, at most 8 KiB, mode `0600` on POSIX.
Copy exactly the old entry you own from Webshare's [authorization
list](https://apidocs.webshare.io/ipauthorization/list) or [record
lookup](https://apidocs.webshare.io/ipauthorization/retrieve) for the chosen
plan. Preserve the ID, both timestamps and null values. Enter the new
address yourself. Set `approved_at` to the moment you checked ownership
and cost, with a time zone. The snapshot expires after ten minutes.
The sample addresses below are reserved for documentation and will be
rejected. Never put an API key in the file.

```json
{
  "schema": "webshare-allowlist/1",
  "approved_at": "2026-12-16T10:00:00Z",
  "plan_id": 71,
  "monthly_price_usd": 9.99,
  "owned_authorization": {
    "id": 42,
    "ip_address": "192.0.2.1",
    "created_at": "2026-03-01T10:00:00Z",
    "last_used_at": null
  },
  "new_ip": "192.0.2.2",
  "exclusive_ip": true,
  "additional_cost_usd": 0
}
```

## Preview and confirm

Run the read-only preview first. It contacts only the fixed Webshare HTTPS
API with the key entered at the hidden prompt. It uses no environment
proxy, redirects or automatic retries.

```sh
python -m proxy_workbench provider-allowlist --snapshot owner.json
```

Compare the displayed plan, monthly price, addresses and unchanged record
IDs with the dashboard. The [public IP endpoint](https://apidocs.webshare.io/ipauthorization/whatsmyip)
must see exactly the approved new IPv4 address. The tool requires the
complete list on one page, with at most 99 entries before adding one.
A duplicate ID or IP, partial response or an already authorized destination
blocks the move. Keep the terminal private because it displays both IPs.

When ready, run the following command and check the fresh preview.

```sh
python -m proxy_workbench provider-allowlist --snapshot owner.json --apply
```

Type the exact displayed `MOVE` phrase containing the plan ID, old record
ID and new IP. Any other input cancels. The tool repeats the checks,
compares the snapshot and list, and adds the new address first. Only after
a verified creation and an exact list comparison does it recheck the
individual old record and [remove that ID](https://apidocs.webshare.io/ipauthorization/delete).
It verifies the final list again. Avoid simultaneous dashboard edits.
Webshare documents separate write operations, so a change between the
last read and a write cannot be ruled out.

## If interrupted

The JSON result contains fixed states and error codes. Exit 0 means
`preview` or `verified`. Exit 2 with `no_write` means no write was issued.
Exit 3 requires manual reconciliation in the dashboard.

| State | What to check |
| --- | --- |
| `add_unconfirmed` | The new address may have been added. No delete was attempted. |
| `added_no_delete` | Both entries were seen after creation. The command stopped before sending a delete. |
| `removal_unconfirmed` | Check whether the old entry remains and confirm the new address before acting again. |

No error triggers a retry, fallback or automatic cleanup. For HTTP 429,
wait at least [Webshare's documented minute](https://apidocs.webshare.io/#rate-limits)
and any longer delay specified by the provider. Never repeat a move blindly.
