# Review static provider entries for replacement

Use this offline review before deciding whether to contact a provider. It reads
the existing system-store index in your Workbench data directory. The planner never
reads credentials, performs a check, submits a request, purchases anything, changes
provider settings or selects a new address. A manual decision updates only the
local decision history.

## Review in Desktop

1. Open **Sources → My proxies → Review replacements**. This uses the
   existing private list. Only system-store entries are available. If there
   is no choice, check [Providers](provider-adapters.md) and make sure you
   have saved checks for your service and a separate control proxy.
2. Select your provider. Mark each fixed entry covered by your agreement
   **Static**. Choose **Static · submitted outside this log** for requests
   you made separately and have yet to record here. Pick **Control** for
   independent entries on different IPs. Leave other entries at **Skip**.
   Select only profiles of services you own. The origin and short profile
   ID match the ones in the seven-day history.
3. Enter the first day and the **excluded** end date of the current UTC
   period, the replacement limit and the number already used outside this
   log. Include the marked external requests in that number. Keep decisions
   already logged here out of both external counts and marks.
4. Choose **Review saved checks**. Compare the failure counts and times with
   the [eligibility criteria](#run-the-preview). The remaining allowance
   includes slots reserved for the rows ready for review in this preview.
   If a row has no available slot, keeping an earlier row can free one.
5. On a confirmed row, choose **Keep for this period** to exclude it until
   the period ends. Use **Record an existing request** only after you
   submitted it separately. Confirm the displayed address. Both decisions
   are final. The latter uses one slot and excludes that address permanently.
6. Review the updated list and balance. Choose **Review saved checks** again
   to read the latest decisions. Editing the policy clears the preview.
   If a decision fails or the reply is lost, review again before retrying.
   Reopen the panel after the private list changes.

The form lives only in this panel. Changing provider or closing the panel
clears it. To revisit a decision later, enter the same policy and period.
The Desktop and CLI use the same local log and revision checks. Desktop
shows private addresses from **My proxies** so you can identify the rows.
The replacement request uses entry IDs and revisions, profile IDs and policy
values. It takes no file, path, address or credential. The response identifies
rows by position.

## Prepare a private policy

For the CLI, put the same choices in a local file.

1. In **Sources → Providers**, identify your [connected account](provider-adapters.md)
   in the system store. Resolve any pending list review or refresh error first.
   Check the date of the last successful sync. The tool cannot verify current
   provider inventory or quota. Encrypted-file and session stores are outside
   this command's scope.
2. In **Sources → My proxies**, identify the static entries covered by your
   agreement and separate control entries that you own. Use the existing
   authenticated local `POST /api/personal/list` response for that view.
   From `items[]` in `system` storage, copy each selected `id` and `revision`.
   Copy `profile_id` from `history.sites[]` only for checks of your own services.
   Keep the full response private. Do not copy URLs, credentials or notes.
3. Save a private UTF-8 JSON file, for example `review.json`. Replace the
   synthetic values below, including the dates. Each field is required.

```json
{
  "schema": "provider-replacement-policy/1",
  "source": "webshare",
  "static": [
    {"id": "acc_111111111111111111111111", "revision": 1},
    {"id": "acc_222222222222222222222222", "revision": 1}
  ],
  "controls": [
    {"id": "acc_333333333333333333333333", "revision": 1}
  ],
  "owned_profiles": ["0123456789abcdef01234567"],
  "period_start": "2026-12-01",
  "period_end": "2027-01-01",
  "limit": 2,
  "prior_used": 1,
  "already_submitted": ["acc_222222222222222222222222"]
}
```

Choose `webshare`, `proxycheap` or `proxyseller`. Each static row must still
belong to that connection. A provider label alone cannot establish ownership.
Listing a row in `static` is your confirmation that its address is fixed.
Exclude rotating services and shared gateways. Use 1–500 static rows and
1–20 controls, all on distinct public IP literals. Other logins and ports on
the same IP cannot provide independent control. Choose 1–10 exact profiles.
The file size limit is 128 KiB.

Enter your own allowance for the UTC period from `period_start` inclusive
to `period_end` exclusive, spanning 1–366 days. Zero disables planning.
`prior_used` counts all requests already charged to that allowance outside
this log, including entries in `already_submitted`. List the corresponding
static IDs in that array, or use `[]`. Do not count local `submitted` decisions
again. In this example one request remains and only item 1 can qualify.

## Run the preview

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json --dry-run
```

Omitting `--dry-run` also gives a read-only preview. Match each `item` number
to the one-based position in your private `static` array. The JSON omits
addresses, logins, access IDs, profile IDs, service names and raw errors.
Keep it private because decision counts, timestamps and the review digest
can still reveal operational information.

The planner reads the current revision's retained [seven-day history](personal-history.md).
A row reaches `review` only when all these conditions hold.

- At least three distinct observation times in the latest failure series
  show refused or timed-out TCP connections to that particular proxy.
  The series spans at least 15 minutes, has no gap over one hour, and ends
  no more than 15 minutes ago. The span describes observed failures only.
- Each time has a separate successful control within two minutes on the
  same owned profile, through a different IP. A conflicting control failure
  within that interval invalidates the match. Future checks are ignored.
- No later success, out-of-scope check or inconclusive result interrupts
  the series. Site blocks, verification pages, rate limits, authentication
  errors, DNS errors, ambiguous timeouts and device outages never qualify.
- The item has no prior submission or current-period decision and fits
  the remaining allowance. Entries are considered in policy order.

`planned` counts rows ready for manual review. `remaining` is the allowance
before those potential decisions. `limit_reached` means a qualifying row
did not fit. Other rows explain the missing evidence, for example
`missing_control`, `short_series`, `gap`, `stale`, `recovered`,
`inconclusive`, `outside_scope` or `no_checks`. The report includes observed
failure counts and first and last times in Unix seconds.

## Record one decision

Use the exact `revision` from the preview and an item marked `review`.
For example, to keep item 1 for the rest of the period, run

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json \
  --record kept --item 1 --revision "$REVISION"
```

Set `REVISION` to the 64-character digest from your preview. Use
`--record submitted` only for a request you have already made separately.
It consumes one local slot. Neither decision sends a request. Each success
returns a fresh plan, including the revision for the next decision.

The local transaction rechecks the policy, evidence, account, revisions and
available allowance. A stale digest or a duplicate attempt fails without
adding a decision. A nonzero exit with `revision_conflict` requires a fresh
preview and a check of the selected revisions. If a submission happened
outside the log, include it in the external usage before continuing.

The append-only log in `personal.sqlite3` retains counts, evidence times,
decision times and address digests separately from check history. It groups
decisions by provider within this data directory. Once a decision is recorded,
overlapping periods, changed limits and reduced external usage are refused.
A new period resets the local count and releases `kept` decisions. A recorded
`submitted` address remains excluded across periods and credential changes.
Carry any still outstanding external submissions into your next policy.

## Follow up on submitted requests

Keep the private policy used to record the requests. After a successful
[provider refresh](provider-adapters.md), run

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json --follow-up
```

This read-only CLI report works even after the period ends or a listed entry
disappears. It reads the local system-store index without starting a refresh
or a check. It includes every local `submitted` decision for that provider
and period. It excludes `kept` decisions and external requests listed only
in `already_submitted`. The latter still count through `prior_used`.

Match `rows[].item` to the one-based position in the supplied `static` list.
Each row has a decision time (`recorded_at`), a state and a reason. Check
`last_sync` for the connected account's most recent successful refresh. All
times are Unix seconds. The `counts` object totals these four states.

| State | What the local evidence shows |
| --- | --- |
| `present` | The IP is still linked. Recovery is unverified. A changed access ID or revision gives `access_changed`, even if the new login passed a check. |
| `missing` | The original entry is gone and the IP is absent from the current local managed list. Local deletions and omitted entries can also cause this result. |
| `recovered` | The original access and revision remain. Every profile in the failure series passed within the last 15 minutes, strictly after submission and any conflicting check. |
| `unknown` | Evidence is insufficient. Check the reason before drawing a conclusion. |

For `sync_required`, check the clock and wait for a successful refresh
strictly after the decision. For `account_unavailable`, check for errors
and pending list reviews. Reconnecting creates a new connection, so
`account_changed` prevents attribution to the old one. Ambiguous addresses,
unavailable entries and incomplete lists can also prevent a match.
New submissions save the connection identifier, refresh time and digests
of the entry with its revision and the failing profiles in the private log.
Older submissions without this context return `missing_context`. Their
`item` is null, as it is for `policy_entry_changed` when the original ID and
revision are absent from the policy.

No state confirms a replacement, a charge or a refund. Verify these with
the provider separately. Repeating the report never changes the log, frees
a slot or makes an address eligible again. The reported `used` and
`remaining` apply to the selected period only.
