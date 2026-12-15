# Purchase acceptance report

`proxy_workbench.purchase_history.build(connections, request, now=None)`
reviews one purchased batch from a named provider. It uses saved
[personal proxy checks](personal-history.md) and the conditions you enter. It
produces a JSON table with one numbered row per access. Check the timestamps and counters before attaching it to
a manual refund request. Use the [provider audit](provider-audit.md) to compare
the batch with the plan terms and invoice.

The function only reads stores that are already open, the same `PersonalDesk._db`
mapping that [`provider_report.build`](provider-report.md) takes. It opens no
files, creates no tables and makes no connections. It does not run checks,
resolve credentials, rank sites or send anything.

## From the desktop

Open **Sources → Review a purchase**. Select one provider and the time when you added
the entries to the app. Choose the check interval and enter a refund deadline if known.
Choose how many days of upcoming expirations to review. The default is seven including today.
All times are UTC. The optional country field accepts two letters and does not
look up the country. Click **Build report** and review the counts before choosing
**Save report as JSON**. Changing an input clears the previous result. The authenticated
local GUI reads exact labels from `POST /api/personal/purchase-providers` with
`{}` and calls `POST /api/personal/purchase-history`. It never sends a claim.

## Request

| Field | Required | Values |
| --- | --- | --- |
| `provider` | yes | Provider label exactly as saved in **My proxies**, 1–80 characters. The same rules as `provider_report` apply. |
| `purchased_from`, `purchased_until` | yes | The batch is every current access with this label that was added to **My proxies** in this closed interval. |
| `checks_from`, `checks_until` | yes | Saved checks in this closed interval count. `purchased_from ≤ checks_from < checks_until ≤ now` |
| `refund_until` | unless `renewal_days` is set | Refund deadline. Must not be earlier than `purchased_until` or `checks_until`. |
| `renewal_days` | unless `refund_until` is set | Include the renewal review for 1–366 UTC calendar days starting today. Whole numbers only. |
| `country` | no | Expected exit country, ISO 3166-1 alpha-2 code |
| `traffic_limit_mb` | no | Refund traffic limit in decimal MB (1 MB = 10^6 bytes), an integer from 1 to 10^12 |

Times are Unix seconds or ISO 8601 strings with an explicit offset or `Z`, for
example `2026-12-14T09:30:00+03:00`. Each interval and the period from purchase
to the deadline can span up to 366 days. A batch can hold up to 500 accesses.
The request rejects unknown fields.
Errors raise `PurchaseError`, a `ValueError` subclass. Its `code` is one of
`invalid_request`, `invalid_provider`, `invalid_time`, `invalid_interval`,
`invalid_country`, `invalid_limit` or `too_many_items`.

```json
{"provider": "Alpha", "purchased_from": "2026-12-12T10:00:00Z",
 "purchased_until": "2026-12-12T11:00:00Z", "checks_from": "2026-12-12T10:00:00Z",
 "checks_until": "2026-12-14T10:00:00Z", "refund_until": "2026-12-15T10:00:00Z",
 "country": "NL", "traffic_limit_mb": 1000}
```

## Result (`purchase-history/1`)

Items are numbered from 1 in the order they were added. Each item has
`added_at`, the `expires` date from **My proxies** and these counters:
`observations = passed + access_failures + site_failures + unknown`, and
`statuses` gives the count for each saved status. `access_failure_at` lists the
time of each access failure. `first_check_at`, `last_check_at` and
`last_passed_at` bound the evidence.

| Verdict | Saved checks in the window |
| --- | --- |
| `fault_confirmed` | The last two or more conclusive checks were access failures. `failing_since` is the first of them. |
| `unconfirmed` | One access failure and no success |
| `intermittent` | Both successes and access failures |
| `working` | Successes only |
| `not_attributable` | Only site failures or inconclusive outcomes |
| `unchecked` | No saved check |

Access failures are proxy errors, proxy timeouts, refused connections and
authentication failures. Site refusals, verification pages, timeouts, DNS
errors, rate limits and other outcomes never count as faults of the access.

`country` is `null` unless requested. Otherwise it counts successful checks
whose recorded exit country `matched` or `mismatched` the request, and
`unrecorded` ones. `summary.country_mismatch` counts items with at least one
mismatch.

`traffic` adds the bytes counted by the local gateway (`gateway_bytes`) to the
response bytes of saved checks since each access was added (`check_bytes`).
`lower_bound: true` means history was trimmed or an earlier credential
revision may have consumed traffic. Actual use may be higher. `exceeded`
is `null` without a limit or when incomplete evidence cannot establish
whether the limit was exceeded.

`refund` gives the deadline in UTC, `remaining_seconds` and `passed`. If no deadline
is supplied, `refund` is `null` and `conditions` omits `refund_until`. The
`summary` gives counts for each verdict, for example 20 items with 6
`fault_confirmed`. `coverage.complete` is true only when every item has
checks, no item lost older checks in the window and no credentials changed
during it.

`notes` lists only the codes that apply:

| Code | Meaning |
| --- | --- |
| `no_items` | No access matches the provider and purchase interval |
| `unchecked_items` | Some items have no saved check in the window |
| `history_truncated` | An item kept only its newest 128 checks, and older ones in the window are lost |
| `credentials_rotated` | Credentials changed after `checks_from`; only checks of the current login remain |
| `traffic_lower_bound` | Check traffic is incomplete, see `lower_bound` |
| `country_unrecorded` | Some item passed checks without any recorded country |
| `refund_deadline_passed` | The report was built after `refund_until` |

## Before renewal

The desktop includes this section in each report. For the API, pass
`"renewal_days": 7` to include it. Without this field, the existing
request and response format stays the same.

`renewal.due` counts entries in the selected batch whose saved expiration
date falls between `from_date` and `through_date`, inclusive. The report
counts `expired`, `later` and `unknown_expiry` separately. A missing or
invalid expiration stays unknown. The provider alone can confirm automatic
renewal and the actual charge date. This is an on-demand review. There is
no scheduled alert, payment or cancellation.

The six counts below add up to `due`. Each numbered item has a
`renewal_status` with its classification. The review uses saved checks of
the current login in the 24 hours ending at `generated_at`, including
`renewal.checks_from`. It can show a recovery or a new fault after the
selected refund period. Future checks and checks before the current
credentials took effect are excluded.

| Status | Evidence for an expiring access |
| --- | --- |
| `working` | The latest check in the last 24 hours passed. |
| `fault_confirmed` | The last two conclusive results at distinct times in the last 24 hours were access failures, with no newer inconclusive check. |
| `stale` | The last conclusive check is older than 24 hours. |
| `unchecked` | No retained check of the current login. |
| `incomplete` | Recent observations were discarded or the credential change time cannot be verified. |
| `inconclusive` | Other cases, including a single failure, a newer site error, conflicting latest results or no conclusive evidence. |

For example, 20 expiring entries can include 6 repeated faults, 10 recent
passes, 2 stale and 2 unchecked entries. The last four need fresh evidence
before you judge their current condition.

## Privacy and limits

The result contains no provider label, access ID, address, login, password,
note, URL, site or exit IP. It contains only your conditions, times, dates,
fixed status codes and counters. Review it before sending.

- Results come only from saved observations. The function does not check
  blacklists, IP type, other geolocation databases or provider APIs. Country
  data comes from the saved check alone.
- The batch is based on when each access was added to **My proxies**, which may
  differ from the provider's order time. Deleted accesses, earlier
  credentials and accesses without a saved time are not included.
- Each access keeps at most 128 checks. The gateway counter covers the
  access's whole lifetime and excludes bytes from a session that is still
  running.
- The function cannot map item numbers back to proxies. Keep the
  **My proxies** list if you need that mapping.
