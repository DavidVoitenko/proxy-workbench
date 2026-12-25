# Purchase acceptance report

`proxy_workbench.proxies.providers.purchase_history.build(connections, request, now=None, *, public_conn=None, asn_lookup=None, denylist_path=None)`
reviews one purchased batch from a named provider. It uses saved
[personal proxy checks](personal-history.md) and the conditions you enter. It
produces a JSON table with one numbered row per access. Check the timestamps and counters before attaching it to
a manual refund request. Use the [provider audit](provider-audit.md) to compare
the batch with the plan terms and invoice.

The function reads already open stores, the same `PersonalDesk._db` mapping
that [`provider_report.build`](provider-report.md) takes. The optional network
review uses the configured local CSV. The function creates no tables, runs no
checks, resolves no credentials and sends no data to outside services.

## From the desktop

Open **Sources → Review a purchase**. Select one provider and the time when you added
the entries to the app. Choose the check interval and enter a refund deadline if known.
Choose how many days of upcoming expirations to review. The default is seven including today.
Select **Include the UTC time and status of each saved check in the JSON report**
to share the detailed timeline. Leave this unchecked to keep the smaller
report. If a deadline was supplied, the panel counts down in hours, minutes
and seconds while the report is open. At expiry the panel withdraws any
recommendation to repeat checks. Saving still exports the original snapshot.
Build the report again for current numbers.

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
| `network_type` | no | Expected type of the saved endpoint IP. Choose `residential`, `mobile`, `hosting` or `isp`. Omit this field or leave it empty to skip. |
| `public_overlap` | no | Set to `true` to check exact endpoint membership in the local public base. Defaults to `false`. |
| `blacklist_overlap` | no | Set to `true` to compare saved literal entry IPs against an explicit local IP/CIDR denylist file. Defaults to `false`. The request never accepts a filename or path. |
| `traffic_limit_mb` | no | Refund traffic limit in decimal MB (1 MB = 10^6 bytes), an integer from 1 to 10^12 |
| `include_timeline` | no | Set to `true` to include each retained check’s time and status. Defaults to `false`. |
| `acceptance_summary` | no | Set to `true` to compute the opt-in `purchase-acceptance/1` summary over the saved results. Defaults to `false`. |
| `acceptance_stale_hours` | no | Optional freshness cutoff in whole hours (1–8784, default `24`). Requires `acceptance_summary: true`. |

Times are Unix seconds or ISO 8601 strings with an explicit offset or `Z`, for
example `2026-12-14T09:30:00+03:00`. Each interval and the period from purchase
to the deadline can span up to 366 days. A batch can hold up to 500 accesses.
The request rejects unknown fields.
Errors raise `PurchaseError`, a `ValueError` subclass. Its `code` is one of
`invalid_request`, `invalid_provider`, `invalid_time`, `invalid_interval`,
`invalid_country`, `invalid_network_type`, `invalid_limit` or `too_many_items`.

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

With `include_timeline` enabled, `conditions.include_timeline` is `true` and
each item has a `timeline` array with exactly `observations` entries. For
example, `[{"at":1797242400.125,"status":"passed"}]` records one success.
An unchecked item has an empty array. Omitting the flag or setting it to
`false` omits both fields.

The timeline covers the same closed interval and current credential revision
as the counters. It starts no earlier than the access was added. Checks appear
in chronological order, with fractional Unix seconds preserved. Checks at the
same instant remain separate in saved order. A truncated history contributes
only retained checks. Each entry contains only `at` and the saved status code.
Review the exact check times before sharing a report.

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

## Cross-check the measured exit country

Before starting Workbench, set `PROXY_WORKBENCH_EXIT_COUNTRY_CSV` to an
absolute path to an independently sourced local `.csv` or `.csv.gz` file.
Use DB-IP range rows such as `11.22.33.0,11.22.33.255,DE` with inclusive
IPv4 or IPv6 bounds and a two-letter code. The built-in DB-IP country file
is the primary source. Neither file is downloaded during checks.

In **My proxies**, enable local exit lookup and use an authorized HTTPS
target that echoes a single public address as plain text or in a JSON
`ip` or `origin` field. Both lookups use that same response. The entry
address, the provider's country label and the expected country never supply
missing data. No additional request is sent. The history omits the address,
response body and database paths.

`items[].country_evidence` describes the latest saved lookup in the selected
window. It contains `primary` and `secondary` country codes (or null),
`status`, per-status `counts` and `last_conflict_at` (Unix seconds or null).
With no saved lookup it is null. Building a report never reloads the files
or upgrades older records to two-source confirmation.

| Status | Meaning |
| --- | --- |
| `confirmed` | Both local indexes returned the same code. This does not certify their independence or accuracy. |
| `single` | Only the primary was configured. Its code remains usable for the original country comparison. |
| `conflict` | The two codes disagree. Both are shown, and neither counts as a match or mismatch. |
| `missing` | A required file or an address range is absent. |
| `error` | A file cannot be used, ranges overlap, or the two indexes are identical after parsing. |

Conflicts and incomplete lookups count as `unrecorded`. A recent conflict
makes country acceptance `disputed` with reason `exit_country_conflict`,
even if another check matched. When the latest lookup is incomplete,
country acceptance is `missing` unless a recent conflict takes precedence.
Availability and entry network comparisons remain separate.

## Local labels for the last measured exit

An item can include `exit_quality` from the last check in the selected window.
The check must have passed over HTTPS, returned an unambiguous public exit
address and saved the [two local labels](personal-history.md#local-labels-for-the-last-measured-exit).
The report reads the saved labels without opening the exit databases.

| Field | Meaning |
| --- | --- |
| `at` | Check time in Unix seconds, preserving fractions. |
| `network` | Measured exit network type, one of `mobile`, `hosting`, `residential`, `isp` or `unknown`. |
| `denylist` | `listed`, `not_listed` or `unknown` in the local exit IP/CIDR list at check time. |

The default freshness limit is 24 hours before report generation. A supplied
`acceptance_stale_hours` sets the limit for both the summary and these labels.
The report omits the field if the latest check lacks evidence, shares its
timestamp with another check, touches the history cutoff or cannot be tied
to the current credentials. It never substitutes an older successful check.

These labels do not change acceptance or the entry comparisons below.
A missing match in a particular local file cannot establish reputation.

## Compare the endpoints you bought

The optional comparisons are independent. If you skip all of them, the existing
report format is unchanged. They use local data available when you build the
report. They cannot establish the situation at the time of the purchase.
Two logins at one address count as two accesses.

**Expected network type.** The report checks the saved proxy endpoint against
[local network facts](../vpn/network-facts.md). The endpoint is where the client
connects. A rotating service can use a different network for its exit.
The report makes no DNS request or inference from the organization name.
An ISP label does not establish a residential connection.

The selected type is in `conditions.network_type`. Each numbered item gets
`network_type` and `network_match`. The top-level `network` section counts
`matched`, `mismatched` and `unknown`. A mismatch means the available label
differs from the requested one. Missing labels, hostnames, conflicting facts
and unverifiable endpoints count as unknown. The section's `state` is
`ready`, `disabled` or `error`. A missing or invalid dataset does not count
against the provider. A conflicting local ASN also makes the type unknown
when the caller supplies the optional local `asn_lookup` function.

### Cross-check with a second local file

For the purchase report only, set `PROXY_WORKBENCH_PURCHASE_NETWORK_FACTS`
to the absolute path of a second independently sourced CSV or CSV.gz file.
Keep `PROXY_WORKBENCH_NETWORK_FACTS` set to the primary file. Both use the
same [file format and limits](../vpn/network-facts.md). The browser cannot supply
either path. Without the second setting or a requested network type, the
report keeps its original format.

The optional `network.crosscheck` gives a `state` and three counts. Each
numbered access gets one `network_crosscheck` value.

| Value | Meaning |
| --- | --- |
| `agreed` | Both files explicitly classify the endpoint's range with the same type. |
| `disputed` | The explicit classifications differ. |
| `unknown` | At least one classification is missing, ambiguous or based only on the broader AS category. |

An explicit `network_type=isp` can corroborate another explicit ISP label.
The fallback `as_type=isp` alone cannot. A positive range flag such as
`is_residential=true` also supplies explicit evidence. Agreement can still
mean that both labels differ from the type you requested. The primary
`network_type` and `network_match` continue to describe the first file.

The state is `ready` for two distinct validated datasets. The same file,
a hard link, or identical indexed data (even reordered or recompressed)
gives `duplicate`. An inaccessible, invalid or changed file gives
`unavailable`. In either case all cross-check rows are `unknown`. The app
cannot establish whether different datasets share an upstream source.
Check the source and date of each file before relying on agreement.

### Public collection

With `public_overlap` enabled, a match requires the
same protocol, address and port in the local public base. A match tells you
only that this endpoint appears in that collection. It cannot establish
whether the paid login is public or whether the service is currently open.

Each item's `public_overlap` gives one of `matched`, `not_listed` or `unknown`.
The top-level `public_overlap` counts those results and gives the state
`ready` or `unavailable`. Without a readable public collection all results
are unknown. Python callers pass an open local read-only snapshot as
`public_conn`. The desktop request accepts no database or CSV path.

### Local IP/CIDR denylist

With `blacklist_overlap` set to `true`, the report compares only already saved
literal IPv4 and IPv6 entry addresses against an explicit local IP/CIDR denylist
file (`scope: "local_entry_ip_cidr"`). IPv4-mapped IPv6 addresses are normalized
to IPv4. The comparison performs no DNS lookup, no network call, no external
reputation or DNSBL query, and no exit-IP claim.

Sources are resolved in this order:

1. `denylist_path` passed by a Python caller.
2. `PROXY_WORKBENCH_PURCHASE_DENYLIST` set to the absolute path of a local regular
   non-symlink file.
3. `<data>/denylist.txt` in the active Workbench data directory, including
   for session storage and unlocked file storage. A standalone Python caller
   using only in-memory databases must provide a path or set the variable.

In **Sources → Review a purchase**, select **Check entry IPs against the local
denylist**. Selecting or clearing this box invalidates an earlier download.
The exported summary includes aggregate counts and item numbers only for
this comparison. A missing match gives no information about exit reputation.

Client requests never supply filenames or arbitrary paths. Exact proxy-URL
lines in `denylist.txt` are accepted as valid non-IP/CIDR rules and do not
produce IP/CIDR matches. A missing file gives `state: "missing"`; a valid file
with no IP/CIDR rules gives `state: "empty"`; unreadable, oversized, symlinked,
non-regular, changed or malformed files fail closed as `state: "corrupt"` with
a fixed `error` code.

The top-level `blacklist_overlap` object reports `state`, `error`, `scope`,
`matched`, `not_listed`, `unknown_ip`, `incomplete`, `no_data`, per-family counts
(`families.ipv4` and `families.ipv6`), and `unique_ips` (`matched` and
`not_listed`) so repeated logins, ports or overlapping rules are not double
counted. Each item gets `blacklist_overlap`:

| Value | Meaning |
| --- | --- |
| `matched` | Saved literal entry IP matches at least one local IP or CIDR rule. |
| `not_listed` | Saved literal entry IP is not in the local IP/CIDR list. Not a clean or external-reputation claim. |
| `unknown_ip` | Entry endpoint is a hostname or non-literal address; never resolved. |
| `incomplete` | Endpoint evidence in the store is missing/corrupt, or the denylist file is `corrupt`. |
| `no_data` | No local IP/CIDR list is present (`missing` or `empty`). |

The comparison never changes the check verdict, exit-country counts, traffic or
refund period, and never includes raw IPs, CIDRs, URLs, rule text or paths.

Neither comparison changes the original check verdict, exit-country counts,
traffic or refund period. The file omits endpoint addresses and their hashes,
organization names, AS numbers, credentials and local filenames.

## Automatic renewal notice

**Sources** checks upcoming expirations in the open stores when you enter
the tab and every 15 minutes while it is visible. Changes to the personal
list, providers or vault trigger a refresh. The panel is cleared on leaving
the tab. No operating-system service or external notification is required.

The default window is seven UTC days including today. Use **Before renewal**
in the provider comparison panel to review or change it for this tab, even
if no account expires in the default window. The range is 1–366 days.
The warning distinguishes repeated access failures from unavailable sites,
stale data and untested entries. Review the provider's actual billing terms
before deciding what to renew. The tool does not contact the provider.

Authenticated local clients may send an empty JSON object or
`{"days": 7}` to `POST /api/personal/renewal-alerts`. The response contains
only the aggregate counts described below. An unopened system index is
read in read-only mode. Locked encrypted stores stay locked.

## Before renewal

The desktop includes this section in each report. For the API, pass
`"renewal_days": 7` to include it. Without this field, the existing
request and response format stays the same.

`renewal.due` counts entries in the selected batch whose saved expiration
date falls between `from_date` and `through_date`, inclusive. The report
counts `expired`, `later` and `unknown_expiry` separately. A missing or
invalid expiration stays unknown. The provider alone can confirm automatic
renewal and the actual charge date. The detailed report is on demand. No payment or cancellation is performed.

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

### Renewal alert summary

`proxy_workbench.proxies.providers.renewal_alerts.summarize(connections, *, days=7, now=None)`
summarizes upcoming and overdue expirations across all active current-revision
entries in the open private stores (`PersonalDesk._db`, a mapping of storage
name to `sqlite3.Connection` or an iterable of connections), without filtering by
provider or purchase interval.

It returns a flat JSON-ready dict with ten integer counts:

| Field | Meaning |
| --- | --- |
| `days` | Requested UTC calendar window length (`1`–`366`, default `7` including today). |
| `due` | Sum of the six status counts below for active entries expiring from today through `today + days - 1` UTC. |
| `working`, `fault_confirmed`, `stale`, `unchecked`, `inconclusive`, `incomplete` | Classifications of `due` entries using the same 24-hour `purchase_history._renewal_state` rules above. |
| `unknown_expiry` | Active entries with an empty, missing or invalid expiration date. |
| `expired` | Active entries whose saved expiration date is earlier than today UTC. |

Entries marked `delete_pending` or with mismatched credential revisions are
excluded; multiple logins sharing an entry address are counted separately. The
function is strictly read-only, creates no tables, makes no network, DNS,
provider or payment calls, reads no secrets, endpoints, provider labels, URLs
or IDs, decodes retained history only for due entries, and fails closed on
corrupt rows (`incomplete` or `unknown_expiry`). Callers sharing live
`PersonalDesk._db` connections across threads must hold the desk lock around the
call.

## Acceptance summary (`purchase-acceptance/1`)

Open **Sources → Review a purchase**, select **Assess the batch using saved checks**,
choose a maximum age in hours (24 by default), then choose **Build report**.
The table shows availability and the additional checks you requested for each
numbered entry. The final column flags entries that need another check.
Review the refund and traffic warning before spending any of your allowance.
No requests to providers or target services are made here.
**Save report as JSON** includes the detailed reasons. Editing the form
removes the previous result and the download button.


To include the anonymous `acceptance_summary` section, set
`"acceptance_summary": true` in the `purchase-history` request. Omitting the
option leaves the historical report unchanged. No check, claim, payment or
renewal starts when you build the report.

The original `summary` and item counters cover the whole selected window.
The acceptance section separately assesses whether the saved evidence is
recent enough to support a decision. Its cutoff is `generated_at` minus
`acceptance_stale_hours`, with a default of 24 hours. An observation exactly
at the cutoff counts as recent. Shortening the age limit never adds checks
from outside the selected window.

### Reading an item

Each item has an overall status and a separate status for each requested
check. The five counts under `acceptance_summary.summary` add up to the
number of items. See `checks` on each numbered item for the supporting
reasons, evidence scope and recheck flag.

| Status | Meaning |
| --- | --- |
| `sufficient` | Saved evidence supports the requested condition within the stated scope. |
| `disputed` | The evidence is incomplete, conflicting or inconclusive. A local list hit also falls in this group. |
| `stale` | The supporting checks are too old to establish the current condition. |
| `missing` | No relevant check or usable local data is available. |
| `order_mismatch` | Recent checks establish a repeated access failure or show a different exit country. |

**Availability.** Only access failures at two or more distinct recent times
after the last successful check can set `proof_of_fault`. For example, an
access failure two days ago and another one five minutes ago may give a
historical verdict of `fault_confirmed`. With a 24-hour age limit, acceptance
reports `disputed` and `single_recent_access_failure`. Two profiles failing
at the same instant count once.

A conflicting success and failure at the same time, a truncated window or
a credential change in the window prevents confirmation. Site errors, rate
limits, DNS failures and other inconclusive readings never count toward the
two failures. An inconclusive observation at or after the latest conclusive
check calls for another check. A saved access fault alone cannot identify
the underlying cause or establish eligibility for a refund.

**Exit country.** Only a recent successful HTTPS observation with a recorded
country can set `proves_exit`. A later success without a country leaves the
older observation's date unchanged. An old mismatch followed by a recent
match counts as a historical mismatch and a current match. A match and a
mismatch at different recent times flag a mismatch for recheck. Contradictory
countries recorded simultaneously are disputed. Missing, stale or disputed
country evidence always has `proves_exit: false`. A country difference alone
never sets `proof_of_fault`.

**Local comparisons.** Network type and public or blacklist overlap concern
the saved entry endpoint. They always have `local_source_only: true` and
`proves_exit: false`. They cannot establish an exit address, reputation,
access fault or order mismatch. Review the local dataset when those checks
are missing or disputed.

### Rechecking before the refund deadline

`acceptance_summary.recheck.items` lists the item numbers that need fresh
checks. `by_check_type` groups them by reason. Local comparisons have
`proxy_recheck_applicable: false`.

| Recheck status | Meaning |
| --- | --- |
| `no_items` | The batch is empty. |
| `not_needed` | No item requires another proxy check. |
| `recommended` | The deadline is open and no recorded traffic restriction blocks a recheck. |
| `needed_with_caution` | The deadline is unknown or the traffic counter gives only a lower bound. |
| `blocked` | The deadline has been reached or passed, or observed traffic has reached or exceeded the limit. |

If the observed lower bound already equals the traffic limit, no allowance
is known to remain. The recheck is blocked even when the exact total is
unknown.

### Evaluating an exported report

`proxy_workbench.proxies.providers.purchase_acceptance.evaluate(report)` evaluates a saved
`purchase-history/1` report as of its original `generated_at`. It uses the
saved age limit or the 24-hour default. Pass `stale_after_seconds` to override
the age limit. Rebuild the report from local history to assess it at a later
time.

Only the last database conflict has its own country timestamp in the export. If
the check window crosses the cutoff and different countries or unrecorded
passes make the recent result ambiguous, standalone evaluation returns
`disputed` with `country_timing_unknown`. The embedded summary can use
individual timestamps while local history is available. Similarly,
`inconclusive_timing_unknown` means the saved counters cannot rule out a
site error or unknown outcome at the time of the latest result. The optional
timeline contains no addresses, country codes or profile identifiers.

## Privacy and limits

The result contains no provider label, access ID, address, login, password,
note, URL, site or exit IP. It contains only your conditions, times, dates,
fixed status codes and counters. Review it before sending.

- The report does not query external blacklists, DNSBL zones, external
  geolocation databases or provider APIs. Country data comes from the saved
  check alone, and the optional `blacklist_overlap` comparison reads only an
  explicit local IP/CIDR denylist file against already saved entry IPs.
- The batch is based on when each access was added to **My proxies**, which may
  differ from the provider's order time. Deleted accesses, earlier
  credentials and accesses without a saved time are not included.
- Each access keeps at most 128 checks. The gateway counter covers the
  access's whole lifetime and excludes bytes from a session that is still
  running.
- The function cannot map item numbers back to proxies. Keep the
  **My proxies** list if you need that mapping.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
