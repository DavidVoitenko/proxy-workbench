# Provider trial

Compare your own saved personal proxy accounts on one saved HTTPS profile or
a [series of two to four profiles](#multi-profile-series). Each stage uses the
desk's standard personal checker (`PersonalDesk.handle('check', ...)`) and records observations in the
local private history so they can also be reviewed later in
[Provider report](provider-report.md).

## Scope and guarantees

- **One storage and one saved HTTPS profile per stage.** Select accesses and
  profiles from the same open storage (`session` or `file`). Profiles must have
  no query string and require only one request per access. Clients cannot supply target URLs, search strings,
  access IDs, credentials, import batches, or `retry_quarantined`.
- **Equal-size sample without duplicates:** selects the exact same number of
  distinct, eligible accesses (`sample`) per requested provider (2–5 providers),
  preferring accesses checked least recently across the selected profiles.
- **Two-step confirmed launch:** `preview` computes the exact selection,
  request ceiling, and byte ceiling, returning a single-use `ticket` and
  `selection_digest` valid for 120 seconds. `start` requires `confirm: true` and
  re-verifies the profile fingerprint, access revisions, provider labels,
  expiry, quarantine, cooldown, local denylist, active listener, concurrency
  limits, and traffic budgets under `desk.lock`. If a selected ID occurs in a
  different open store, the desk rejects the launch with `selection_changed`.
- **No leaks:** responses never contain URLs, target origins, IP addresses,
  passwords, keys, usernames, notes, or access IDs—only local provider labels,
  opaque 24-hex `profile_id`, opaque tokens/IDs, and numeric counters.

## Limits

| Limit | Value | Notes |
| --- | --- | --- |
| `min_providers` | 2 | Distinct saved provider labels |
| `max_providers` | 5 | Distinct normalized provider keys |
| `max_sample_per_provider` | 40 | Distinct valid accesses per provider |
| `max_total_requests` | 200 | `len(providers) * sample * profile_count <= 200` |
| `max_bytes_per_request` | 262144 | Enforced by `personal_check.check_config` |
| `max_total_bytes` | 52428800 | `200 * 262144` bytes |
| `global_concurrency` | 8 | Shared desk check worker ceiling (`CHECK_WORKERS`) |
| `rate_limit_per_sec` | 10 | Shared desk check rate ceiling (`CHECK_RATE`) |
| `preview_seconds` | 120 | Preview ticket lifetime (`PREVIEW_SECONDS`) |

At preview and again at admission, Workbench compares the maximum response
body size with the remaining access and provider gateway budgets. These are
point-in-time checks. The trial reserves no gateway bytes. Checks run through
the personal checker and their response bytes appear in the check history and
trial report. They do not count toward gateway usage or reduce its budget.
The provider may still charge for the requests, headers and transport overhead.

## Local API

Authenticated local route: `POST /api/personal/provider-trial` (dispatched to
`PersonalDesk.handle('provider-trial', body)`).

Successful requests return HTTP 200. Conflicts such as `busy`,
`preview_expired` and `stale_trial` return 409. Invalid input returns 400.

### 1. List available providers and HTTPS profiles (`options`)

Request:

```json
{"action": "options", "storage": "session"}
```

Response:

```json
{
  "schema": "provider-trial/1",
  "storage": "session",
  "running": false,
  "providers": [
    {"provider": "Alpha", "total": 5, "eligible_base": 4},
    {"provider": "Beta", "total": 4, "eligible_base": 4}
  ],
  "profiles": [
    {"profile_id": "3f0c9e2b7a1d4c5e6f708192", "interval_min": 0}
  ],
  "limits": {
    "min_providers": 2,
    "max_providers": 5,
    "max_sample_per_provider": 40,
    "max_total_requests": 200,
    "max_bytes_per_request": 262144,
    "max_total_bytes": 52428800,
    "global_concurrency": 8,
    "rate_limit_per_sec": 10,
    "preview_seconds": 120
  }
}
```

### 2. Preview sample and budget ceiling (`preview`)

Request (`max_bytes` is optional, `1..52428800`):

```json
{
  "action": "preview",
  "storage": "session",
  "providers": ["Alpha", "Beta"],
  "profile_id": "3f0c9e2b7a1d4c5e6f708192",
  "sample": 3,
  "max_bytes": 2097152
}
```

Response when ready (`ready: true`):

```json
{
  "schema": "provider-trial/1",
  "ready": true,
  "reason": null,
  "storage": "session",
  "profile_id": "3f0c9e2b7a1d4c5e6f708192",
  "providers": ["Alpha", "Beta"],
  "sample": 3,
  "max_equal_sample": 4,
  "ticket": "opaque-preview-token",
  "selection_digest": "a1b2c3d4e5f60718",
  "expires_at": 1765850120.0,
  "expires_in_s": 120,
  "estimates": {
    "requests_per_provider": 3,
    "total_requests": 6,
    "max_bytes_per_request": 262144,
    "max_bytes_per_provider": 786432,
    "max_total_bytes": 1572864,
    "applied_max_bytes": 2097152,
    "global_concurrency": 8,
    "rate_limit_per_sec": 10
  },
  "per_provider": [
    {
      "provider": "Alpha",
      "selected": 3,
      "eligible": 4,
      "total": 5,
      "concurrency_limit": 2,
      "budget_remaining_bytes": null,
      "skipped": {
        "unusable": 0,
        "quarantined": 1,
        "busy": 0,
        "cooldown": 0,
        "budget": 0,
        "denied": 0
      }
    },
    {
      "provider": "Beta",
      "selected": 3,
      "eligible": 4,
      "total": 4,
      "concurrency_limit": null,
      "budget_remaining_bytes": 10000000,
      "skipped": {
        "unusable": 0,
        "quarantined": 0,
        "busy": 0,
        "cooldown": 0,
        "budget": 0,
        "denied": 0
      }
    }
  ]
}
```

Response when insufficient eligible accesses exist (`ready: false`, no ticket is issued):

```json
{
  "schema": "provider-trial/1",
  "ready": false,
  "reason": "insufficient_accesses",
  "storage": "session",
  "profile_id": "3f0c9e2b7a1d4c5e6f708192",
  "providers": ["Alpha", "Beta"],
  "sample": 5,
  "max_equal_sample": 4,
  "ticket": null,
  "selection_digest": null,
  "expires_at": null,
  "expires_in_s": 0,
  "estimates": {
    "requests_per_provider": 0,
    "total_requests": 0,
    "max_bytes_per_request": 262144,
    "max_bytes_per_provider": 0,
    "max_total_bytes": 0,
    "applied_max_bytes": 2097152,
    "global_concurrency": 8,
    "rate_limit_per_sec": 10
  },
  "per_provider": [
    {
      "provider": "Alpha",
      "selected": 0,
      "eligible": 4,
      "total": 5,
      "concurrency_limit": 2,
      "budget_remaining_bytes": null,
      "skipped": {"unusable": 0, "quarantined": 1, "busy": 0, "cooldown": 0, "budget": 0, "denied": 0}
    },
    {
      "provider": "Beta",
      "selected": 0,
      "eligible": 4,
      "total": 4,
      "concurrency_limit": null,
      "budget_remaining_bytes": 10000000,
      "skipped": {"unusable": 0, "quarantined": 0, "busy": 0, "cooldown": 0, "budget": 0, "denied": 0}
    }
  ]
}
```

### 3. Confirmed start (`start`)

Request (`selection_digest` is optional; when provided it must match the active preview):

```json
{
  "action": "start",
  "ticket": "opaque-preview-token",
  "confirm": true,
  "selection_digest": "a1b2c3d4e5f60718"
}
```

Response while running (`state` is `"running"`):

```json
{
  "schema": "provider-trial/1",
  "state": "running",
  "trial_id": "9f8e7d6c5b4a3210",
  "running": true,
  "desk_running": true,
  "storage": "session",
  "profile_id": "3f0c9e2b7a1d4c5e6f708192",
  "providers": ["Alpha", "Beta"],
  "sample": 3,
  "started_at": 1765850010.0,
  "finished_at": null,
  "estimates": {
    "requests_per_provider": 3,
    "total_requests": 6,
    "max_bytes_per_request": 262144,
    "max_bytes_per_provider": 786432,
    "max_total_bytes": 1572864,
    "applied_max_bytes": 2097152,
    "global_concurrency": 8,
    "rate_limit_per_sec": 10
  },
  "progress": {"checked": 0, "total": 6, "skipped": 0, "error": null},
  "outcomes": {},
  "results": null,
  "has_preview": false,
  "preview_expires_at": null
}
```

### 4. Status and aggregated results (`status`, `result`, or `{}`)

Request:

```json
{"action": "status"}
```

(`{"action": "result"}` and `{}` are accepted equivalents.)

The worker freezes the completion time, counters and results when it finishes,
after saving the encrypted file if applicable. Polling is optional. Only
observations committed by that trial contribute to the snapshot. Later manual
checks, password changes and deletions cannot change it. A service delay in
`progress.retry_at` blocks a new preview or start for that storage and profile
until the indicated Unix timestamp, even if nobody has polled the result.
The snapshot and this delay live in the current desk session. Starting another
trial replaces the snapshot. Locking the encrypted store hides its trial
results even after the store is unlocked again.

Response after completion (`state` may be `"idle"`, `"running"`, `"stopping"`, `"completed"`, `"partial"`, `"stopped"`, `"failed"`, or `"vault_locked"`):

```json
{
  "schema": "provider-trial/1",
  "state": "completed",
  "trial_id": "9f8e7d6c5b4a3210",
  "running": false,
  "desk_running": false,
  "storage": "session",
  "profile_id": "3f0c9e2b7a1d4c5e6f708192",
  "providers": ["Alpha", "Beta"],
  "sample": 3,
  "started_at": 1765850010.0,
  "finished_at": 1765850012.5,
  "estimates": {
    "requests_per_provider": 3,
    "total_requests": 6,
    "max_bytes_per_request": 262144,
    "max_bytes_per_provider": 786432,
    "max_total_bytes": 1572864,
    "applied_max_bytes": 2097152,
    "global_concurrency": 8,
    "rate_limit_per_sec": 10
  },
  "progress": {"checked": 6, "total": 6, "skipped": 0, "error": null},
  "outcomes": {"passed": 5, "failed": 1},
  "results": {
    "schema": "provider-trial-result/1",
    "profile_id": "3f0c9e2b7a1d4c5e6f708192",
    "storage": "session",
    "sample": 3,
    "providers": ["Alpha", "Beta"],
    "comparable": true,
    "insufficient_cells": 0,
    "rows": [
      {
        "profile_id": "3f0c9e2b7a1d4c5e6f708192",
        "provider": "Alpha",
        "accesses": 3,
        "observations": 3,
        "shortfall": 0,
        "insufficient": false,
        "truncated": false,
        "oldest_at": 1765850011.1,
        "newest_at": 1765850011.9,
        "checks": 3,
        "passed": 3,
        "unknown": 0,
        "success_rate": 1.0,
        "traffic_bytes": 384,
        "errors": {"proxy": 0, "site": 0, "network": 0, "other": 0},
        "latency_ms": {"samples": 3, "median": 42.0, "p95": 51.0}
      },
      {
        "profile_id": "3f0c9e2b7a1d4c5e6f708192",
        "provider": "Beta",
        "accesses": 3,
        "observations": 3,
        "shortfall": 0,
        "insufficient": false,
        "truncated": false,
        "oldest_at": 1765850011.2,
        "newest_at": 1765850012.0,
        "checks": 3,
        "passed": 2,
        "unknown": 0,
        "success_rate": 0.6666666666666666,
        "traffic_bytes": 256,
        "errors": {"proxy": 0, "site": 0, "network": 0, "other": 1},
        "latency_ms": {"samples": 2, "median": 65.0, "p95": 70.0}
      }
    ],
    "reliability": {
      "schema": "provider-reliability/1",
      "method": "wilson",
      "confidence": 0.95,
      "metric": "success_rate",
      "denominator": "checks",
      "independence": "assumed_not_verified",
      "thresholds": {
        "min_checks": 30,
        "unknown_share": 0.2,
        "unknown_gap": 0.2,
        "dominant_access_share": 0.5,
        "short_span_seconds": 3600
      },
      "rows": [
        {"checks": 3, "passed": 3, "interval": {"low": 0.4385, "high": 1.0}, "warnings": ["few_checks", "short_span"]},
        {"checks": 3, "passed": 2, "interval": {"low": 0.2076, "high": 0.9386}, "warnings": ["few_checks", "short_span"]}
      ],
      "totals": [
        {"checks": 3, "passed": 3, "interval": {"low": 0.4385, "high": 1.0}, "warnings": ["few_checks", "short_span"]},
        {"checks": 3, "passed": 2, "interval": {"low": 0.2076, "high": 0.9386}, "warnings": ["few_checks", "short_span"]}
      ],
      "comparisons": [
        {
          "profile": 0,
          "a": 0,
          "b": 1,
          "status": "overlap",
          "higher": null,
          "reasons": [],
          "cautions": ["few_checks", "short_span"]
        }
      ]
    }
  },
  "has_preview": false,
  "preview_expires_at": null
}
```

#### Optional fields for your HTTPS echo

For a profile with exit lookup, `exit_diversity` gives the number of usable
measurements (`observations`), distinct addresses (`unique_exits`) and
`repeated_assignments`. Each provider has a separate count. No address or
stable identifier is retained for these measurements.

[Optional local files](provider-trial-ui.md) also enable `exit_quality` on
the trial result rows, cost rows and anonymous provider rows. For example,
three successful observations could cover two distinct exits.

~~~json
{
  "exit_diversity": {"observations": 3, "unique_exits": 2, "repeated_assignments": 1},
  "exit_quality": {
    "network": {"mobile": 0, "hosting": 1, "residential": 0, "isp": 0, "unknown": 1},
    "denylist": {"listed": 1, "not_listed": 1, "unknown": 0}
  }
}
~~~

Each block sums to `unique_exits`. Zero observations cannot establish any
network or denylist result. These fields do not affect availability, pricing,
routing or permissions. A historical report cannot reconstruct them.

### 5. Stop running trial (`stop`)

Request:

```json
{"action": "stop", "trial_id": "9f8e7d6c5b4a3210"}
```

Pass the `trial_id` returned by `start` for the displayed trial. A stop request
for an active trial returns its status with state `stopping`. Once the worker
finishes, the state becomes `stopped`. For an already finished trial with
the same ID, the response keeps its original state. A stale request cannot
stop a newer trial or an unrelated manual check. The separate desk-wide
`POST /api/personal/stop` stops whichever personal check is active.

### 6. Calculate response-body cost on the latest finished trial (`cost`)

Calculates response-body cost and cost per confirmed success strictly on the
frozen snapshot of the active finished trial (`completed`, `partial`, `stopped`,
or `failed`), without running checks, mixing with history, or persisting rates.

Request (`storage` and `rates` are optional; when `storage` is given it must
match the trial's store):

```json
{
  "action": "cost",
  "trial_id": "9f8e7d6c5b4a3210",
  "storage": "session",
  "rates": {"Alpha": "12.5", "Beta": 8}
}
```

Each rate in `rates` is validated on the server via `provider_report._rate`
(`0` or `0.0000005..100000` USD per decimal GB, rounded half-up to 6 decimals)
and keyed by provider labels from the displayed trial. Cost formulas reuse
`provider_report._cost`:

- `cost_usd = traffic_bytes * rate / 1_000_000_000` (rounded half-up to 10
  decimals; `null` when rate is omitted or `traffic_bytes == 0`)
- `cost_per_success_usd = traffic_bytes * rate / 1_000_000_000 / passed`
  (`null` when rate is omitted, `traffic_bytes == 0`, or `passed == 0`)

Response:

```json
{
  "schema": "provider-trial/1",
  "action": "cost",
  "trial_id": "9f8e7d6c5b4a3210",
  "state": "completed",
  "storage": "session",
  "profile_id": "3f0c9e2b7a1d4c5e6f708192",
  "providers": ["Alpha", "Beta"],
  "sample": 3,
  "comparable": true,
  "incomplete": false,
  "insufficient_cells": 0,
  "cost_basis": "response_bodies_only",
  "rows": [
    {
      "profile_id": "3f0c9e2b7a1d4c5e6f708192",
      "provider": "Alpha",
      "accesses": 3,
      "observations": 3,
      "shortfall": 0,
      "insufficient": false,
      "truncated": false,
      "oldest_at": 1765850011.1,
      "newest_at": 1765850011.9,
      "checks": 3,
      "passed": 3,
      "unknown": 0,
      "success_rate": 1.0,
      "traffic_bytes": 384,
      "errors": {"proxy": 0, "site": 0, "network": 0, "other": 0},
      "latency_ms": {"samples": 3, "median": 42.0, "p95": 51.0},
      "rate_usd_per_gb": 12.5,
      "cost_usd": 0.0000048,
      "cost_per_success_usd": 0.0000016
    }
  ]
}
```

### 7. Export allowlisted anonymized JSON of the latest finished trial (`export`)

Builds an allowlisted JSON payload (`provider-trial-export/1`) strictly from the
current finished trial snapshot. Rates are optional (export works with `{}` or
without `rates`).

Excluded by allowlist from `export`: provider names, `profile_id`, `trial_id`,
`storage`, access IDs, timestamps, URLs, hostnames, IP addresses, credentials,
notes, and tokens. Providers appear only by sequential alias (`"provider-1"`,
`"provider-2"`, …) and 1-based `order`.

Request:

```json
{
  "action": "export",
  "trial_id": "9f8e7d6c5b4a3210",
  "storage": "session",
  "rates": {"Alpha": "12.5"}
}
```

Response:

```json
{
  "schema": "provider-trial/1",
  "action": "export",
  "trial_id": "9f8e7d6c5b4a3210",
  "filename": "provider-trial-anonymized.json",
  "export": {
    "schema": "provider-trial-export/1",
    "state": "completed",
    "sample": 3,
    "provider_count": 2,
    "comparable": true,
    "incomplete": false,
    "insufficient_cells": 0,
    "cost_basis": "response_bodies_only",
    "has_rates": true,
    "progress": {"checked": 6, "total": 6, "skipped": 0},
    "providers": [
      {
        "alias": "provider-1",
        "order": 1,
        "accesses": 3,
        "observations": 3,
        "shortfall": 0,
        "insufficient": false,
        "truncated": false,
        "checks": 3,
        "passed": 3,
        "unknown": 0,
        "success_rate": 1.0,
        "errors": {"proxy": 0, "site": 0, "network": 0, "other": 0},
        "latency_ms": {"samples": 3, "median": 42.0, "p95": 51.0},
        "traffic_bytes": 384,
        "rate_usd_per_gb": 12.5,
        "cost_usd": 0.0000048,
        "cost_per_success_usd": 0.0000016
      }
    ],
    "reliability": {
      "schema": "provider-reliability/1",
      "method": "wilson",
      "confidence": 0.95,
      "metric": "success_rate",
      "denominator": "checks",
      "independence": "assumed_not_verified",
      "rows": [
        {"alias": "provider-1", "order": 1, "checks": 3, "passed": 3, "interval": {"low": 0.4385, "high": 1.0}, "warnings": ["few_checks", "short_span"]}
      ],
      "comparisons": []
    }
  }
}
```

## Multi-profile series

Use the same authenticated local route. `preview` and its single-profile
response are unchanged. A series starts with an ordered list of **2–4 distinct
saved HTTPS profile IDs** from `options` for the chosen storage.

```json
{
  "action": "series-preview",
  "storage": "session",
  "providers": ["Alpha", "Beta"],
  "profile_ids": ["3f0c9e2b7a1d4c5e6f708192", "abcdef0123456789abcdef01"],
  "sample": 3,
  "max_bytes": 3145728
}
```

This example plans six requests per stage and twelve in total. The optional
`max_bytes` applies to the **entire series**. The hard limits are 200 requests
and 52,428,800 response body bytes across all stages, with at most 40 distinct
accesses per provider. The preview checks the full allowance against access
and provider budgets. Later stages check the ceiling for all remaining
requests against current budgets. Ordinary gateway accounting still applies.

Only accesses eligible for every profile can enter the sample. The sort
uses the latest observation across those profiles in the last seven days,
oldest first, then the access's last check and its internal ID. An absent
time sorts first. The same ordered accesses and revisions are used at each
stage. A sample below the requested size returns `ready: false`, the ordered
`profile_ids`, availability and no ticket. A budget violation can reject
the request before a preview is available.

1. For a ready plan, read `profile_id` and `estimates` for the current stage.
   The nested `series` contains the one-based `stage`, ordered `profile_ids`,
   combined `estimates` and the fixed `sample_digest`. Display both ceilings,
   the sample code, the selected providers and the stage profile.
2. Ask the owner to confirm **this stage only**. Call `start` with that
   plan's `ticket`, `confirm: true` and **required** `selection_digest`.
   Every stage needs a fresh single-use ticket, valid for 120 seconds.
   The stage digest changes with the stage. The sample code stays fixed.
3. Poll `status` for the returned `trial_id`. The top-level progress, state
   and results describe the current stage. Only when
   `series.state` is `awaiting_confirmation` can the owner request another
   preview with `{"action":"series-next","trial_id":"9f8e7d6c5b4a3210"}`.
   Supply the latest stage ID. No profile, sample, provider or access overrides
   are accepted. This returns a new preview without contacting a site.
   Repeat the confirmation step for each profile. Nothing starts automatically.
4. `stop` targets the displayed stage ID. Between stages it ends the series and
   revokes any open next-stage ticket. Starting another comparison replaces
   the snapshot. Older stage IDs cannot stop or export a newer stage.

The checker retains its concurrency and rate limits. Stages cannot overlap.
The next launch also observes a minimum gap of one request interval after
completion. The desk rechecks the exact store, profile fingerprints, access
revisions, credential availability, labels, pending profile cooldowns,
quarantine, local denylist, active listener and budgets at preview and start.
No substitutes are selected. An expired ticket requires a fresh preview.
A failed revalidation, access denial, inconclusive observation, proxy failure,
stop or service pause prevents further stages. The current profile's
`progress.retry_at`, when present, still blocks that profile. A locked or
replaced store hides the report and disallows continuation and export.

### Reading and exporting a series

`series.rows` contains each provider and service pair in profile order,
`series.totals` pools observations by provider and `series.services` pools them
by profile. The local `service` field identifies the saved profile. Frozen
numbers come from committed observations of finished stages only.
`shortfall` is `planned - observations`. Unstarted cells have a full shortfall.
`unknown` counts observations excluded from the denominator of
`success_rate = passed / checks`. With zero conclusive checks the rate is
`null`. Median and P95 use all timed successes in the group. Traffic is the
sum of measured response body bytes. `incomplete` remains true until the
entire series finishes successfully, even when some pairs have no shortfall.

After any finished stage, submit
`{"action":"series-export","trial_id":"9f8e7d6c5b4a3210"}`.
Save only the returned `export` object as `provider-series-anonymized.json`.
Its schema is `provider-series-export/1`. The only identifiers are sequential
`provider-1`, `service-1` aliases in selection order. The file contains the
state, sample size, incomplete flag, count of insufficient cells and three
numeric tables. It omits labels, profile and access IDs, sample codes, times,
addresses and credentials. The existing `series-export` action
accepts no rates or time options. Single-profile `cost` and `export` still
cover only the latest stage.

### Response-body costs and printable report for the entire series

After any stage ends, including a stop or interruption, send the latest
`trial_id` and the matching `series.sample_digest` from the displayed status.
The optional `rates` object uses the same provider labels, USD per decimal GB
and [rate validation](#6-calculate-response-body-cost-on-the-latest-finished-trial-cost)
as a single trial.

```json
{
  "action": "series-report",
  "trial_id": "9f8e7d6c5b4a3210",
  "sample_digest": "1a2b3c4d5e6f7081",
  "rates": {"Alpha": "12.5", "Beta": 8}
}
```

The local response echoes the trial ID and sample code for verification.
Only the nested `report` (`provider-series-report/1`) supplies data for
[the standalone HTML](provider-trial-ui.md#save-the-series-and-compare-costs).
It uses the same aliases, sample order and incomplete flags as series JSON.
It adds `summary` across all pairs and `cost_basis: "response_bodies_only"`.

- `rows` and `totals` include `rate_usd_per_gb`. For each pair, provider,
  service and the overall summary, `cost_usd` is the sum of each provider's
  recorded bytes times its rate, divided by 1,000,000,000.
  `cost_per_success_usd` divides that unrounded sum in USD by the group's
  `passed`. The numerator includes recorded bodies from unsuccessful checks.
  Both results round half up to ten decimal places. Positive estimates that
  would round to zero retain their positive value.
- A missing rate leaves the provider's costs and combined costs `null`.
  Zero is an explicit free rate. With no recorded bytes both costs are
  `null`. Without successes only the unit cost is undefined if bytes and
  rates are available. An interrupted series prices only recorded bytes and
  keeps the full planned count and shortfall.
- The report and local series status include `summary`, plus `duration_ms`
  for each service and the whole series. Duration uses elapsed stage time
  including worker completion. The sum excludes pauses between confirmations.
  An unstarted stage or unavailable duration has `null`. Providers run
  concurrently, so pair and provider rows report timed successes, median
  and nearest-rank P95 without assigning them a share of elapsed time.
- For stages with exit lookup, only pair rows may include
  [exit counts and local quality](#optional-fields-for-your-https-echo).
  The same exit can appear in several stages. No unique count is pooled
  across providers or services.

The action reads the frozen measurements in memory. It sends no service
requests, reads no earlier history, and retains no rates. A stale stage or
replaced store, mismatched sample code, locked vault or active run prevents
the report. No request can override the selection.

## Error codes

| Code | Meaning |
| --- | --- |
| `invalid_request` | Malformed body, unknown action, disallowed keys, or missing or non-string required IDs or sample code. |
| `stale_trial` | HTTP 409. No current trial, the given `trial_id` belongs to a different trial, or the trial's session store/storage changed. |
| `select_storage` | `storage` is neither `"session"` nor `"file"`. |
| `vault_locked` | Encrypted `file` vault is locked or was relocked after preview/start. |
| `invalid_providers` | Fewer than 2 or more than 5 providers, duplicate normalized keys, or unsafe/IP/URL labels. |
| `invalid_selection` | Unknown profile in the chosen storage, invalid series size or duplicate profile ID. |
| `selection_changed` | Mismatched `selection_digest`, ambiguous access ID, removed or quarantined access, changed selection before `start`, or mismatched `sample_digest` for `series-report`. |
| `invalid_target` | Selected profile is not a valid HTTPS profile without a query string. |
| `invalid_sample` | `sample` is not an integer `1..40` or `len(providers) * sample * profile_count > 200`. |
| `invalid_limits` | Invalid `max_bytes` or damaged saved provider concurrency/budget settings. |
| `invalid_rates` | Invalid `rates` object, unknown/duplicate provider key, or rate outside `0` or `0.0000005..100000` USD/GB. |
| `confirmation_required` | `start` was called without `"confirm": true`. |
| `preview_expired` | Missing, mismatched, already consumed, or expired preview `ticket`. |
| `profile_changed` | The saved HTTPS profile was modified or deleted between `preview` and `start`. |
| `revision_changed` | An access revision changed, expired, or became unavailable between `preview` and `start`. |
| `disconnect_first` | The personal listener connected to one of the previewed accesses before `start`. |
| `interval_active` | Profile cooldown, service `Retry-After` or the gap between stages prevents running now. |
| `vault_unavailable` | A selected access no longer has a usable saved credential. |
| `check_cooldown` | A saved service delay still applies. |
| `budget_exhausted` | Estimated bytes exceed `max_bytes`, per-access `limit_mb`, or remaining shared provider traffic budget. |
| `busy` | Another personal check or provider sync is currently running (`HTTP 409`). |
| `unavailable` | The personal desk has been closed or the finished trial snapshot is unavailable. |

## Single-profile UI wiring summary

1. Load storage choices (`options`) to populate provider checkboxes (2–5) and saved HTTPS profile selector.
2. Call `preview` on selection/sample changes and display `estimates` (`total_requests`, `max_total_bytes`), `per_provider[].skipped`, and `max_equal_sample`.
3. Require explicit user confirmation on the displayed preview (`ready: true`), then call `start` with `ticket`, `selection_digest`, and `confirm: true`.
4. Poll `status` while `running: true`, bind the **Stop** button to the displayed `trial_id`, and render `results.rows` and `results.reliability` when available.
5. For a finished trial (`results` present), allow optional per-provider `USD/GB` inputs bound to `trial_id` via `cost` and allowlisted anonymized download (`provider-trial-anonymized.json`) via `export` without mixing with history. Entered rates are included in the exported file, not retained as settings. Use `provider-report` for multi-profile historical analysis.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
