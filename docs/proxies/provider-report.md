# Provider report

Open **Sources → Compare my providers → Compare by sample size**. The report
reads saved [personal proxy checks](personal-history.md) from the last seven
days. It makes no requests to providers or test sites. For a quick overview of
one profile using its whole history, use [Load history](provider-comparison.md).

1. Select two to five named providers and one to ten profiles. Each profile
   has an ID so you can distinguish different checks on the same host.
   A profile can appear even if only one provider has checked it.
2. Enter the number of latest checks to include for each provider and profile
   pair (1–500, default 100). Optionally enter each provider’s price in USD
   per decimal GB. Leave unknown rates blank. Zero means free traffic. To
   give each provider the same number of conclusive checks per profile,
   enable [matched samples](#matched-samples).
3. Choose **Build report**. For multiple profiles, the first table pools the
   samples by provider. A separate table for each profile shows actual and
   requested counts. Check **Missing checks** before comparing rates. An
   asterisk marks history that discarded older checks.
4. To keep the result, choose **Save HTML** and confirm. The unencrypted
   `provider-report.html` includes the selected names, sites, profile IDs,
   measurements, rates and estimates. Review the file before sharing it.

Editing the selection, sample size or rates clears the result. Choose **Build
report** again for an updated snapshot. Refreshing or closing the panel or
leaving **Sources** clears the selection and rates.

## Request

The panel loads the list of options through `POST /api/personal/compare`
with `{}`. It requests the report through `POST /api/personal/provider-report`
with the JSON fields below.

`proxy_workbench.proxies.providers.report.build(connections, request, now=None)`
takes the private stores that are already open (the same `PersonalDesk._db`
mapping that `personal_history.compare_many` receives) and a JSON object:

| Field | Required | Values |
| --- | --- | --- |
| `providers` | yes | 2–5 distinct provider labels exactly as saved in **My proxies**, 1–80 characters |
| `profiles` | yes | 1–10 distinct profile IDs, 24 lowercase hex characters |
| `sample` | yes | Integer N from 1 to 500 |
| `matched` | no | Boolean. Set to `true` for equal sample sizes within each profile’s shared time range. Defaults to `false`. |
| `rates` | no | `{provider: USD per decimal GB}`: a number or decimal string from 0 to 100000 |

Unknown fields are rejected. Provider labels that contain a URL, `@`, a
`host:port:user:pass` pattern, control characters or an IP address are rejected.
Errors raise `ReportError`, a `ValueError` subclass. Its `code` is one of
`invalid_request`, `invalid_providers`, `invalid_profiles`, `invalid_sample`,
`invalid_rates` or `invalid_time`.

Example:

```json
{"providers": ["Alpha", "Beta"], "profiles": ["3f0c9e2b7a1d4c5e6f708192"],
 "sample": 100, "rates": {"Alpha": 3, "Beta": "2.75"}}
```

## Sample

By default, for each provider and profile the report takes the newest N observations from
the last seven days. The same rolling window applies to history and
`compare_many`. Future readings are ignored. All current access revisions with
that provider label count, across every open store, including logins with
different credentials. Observations from older installations without a
profile are never assigned to a profile.

The report filters by provider in each open store before decoding check
histories. Leading and trailing spaces, including Unicode spaces, are
ignored. Letter case, internal spacing and Unicode spelling must match.
For example, `Alpha West` and `Alpha  West` are separate labels. A damaged
history for an unrelated provider does not prevent the report from loading.

A cell with fewer than N observations has `insufficient: true` and a
`shortfall`. The report's `comparable` flag is true only when every cell reached
N. Each login keeps at most 128 observations, so a single login cannot supply
more than 128. `truncated: true` means at least one contributing login has
discarded older observations within the window.

## Matched samples

Set `"matched": true` on the same request to compare saved checks within a
common period. Omitting the option or passing `false` preserves the usual
report format and sampling rules.

For each profile separately, the report finds every selected provider’s
first and last conclusive check in the seven-day history. Their shared
period starts at the latest first check and ends at the earliest last
check. Both endpoints count. The report then takes the newest checks
inside that interval, up to N or the smallest available count across
providers, whichever is lower. The two passes use one read snapshot per
open store. No checks are repeated.

For example, if the requested sample is 100 and three providers have 70,
120 and 90 conclusive checks within the common period, the report takes
70 for each. Each row has a shortfall of 30. A different profile may have
a different period and sample size. If any provider lacks a check in the
common period, that profile contributes zero rows of evidence for everyone.
The report keeps the empty cells visible and never fills them with checks
from another period or profile.

Conclusive checks use the same denominator as `success_rate`. They include
successes, confirmed access failures and site failures. Inconclusive
results such as device network failures and rate limits cannot extend the
interval or supply a sample. The report recomputes latency, response bytes,
costs, pooled totals and reliability from the selected checks alone. These
traffic estimates exclude skipped observations. They cannot establish a
provider’s bill, throughput or the number of distinct exit IPs.

Each `profiles[]` entry in this mode adds a `matching` object.

| Field | Meaning |
| --- | --- |
| `since`, `until` | Inclusive Unix seconds of the shared period, or null when no period can be established |
| `actual` | Number selected for **each** provider for this profile |
| `conclusive`, `excluded_unknown` | Per-provider counts of conclusive and inconclusive checks over the full seven days |
| `available` | Per-provider counts inside the common period before applying the sample cap |
| `state` | `full` for N, `short` for a smaller positive sample, `unavailable` for zero |
| `reason` | Null for a full sample. Otherwise one of the codes below |

The three arrays follow the request’s `providers` order.

| Reason | Meaning |
| --- | --- |
| `insufficient_sample` | Some provider has fewer than N usable checks in the shared period. |
| `no_checks` | At least one provider lacks conclusive checks for this profile. |
| `periods_disjoint` | The providers’ conclusive histories have no common time range. |
| `empty_overlap` | The histories span a common period, but at least one provider has a gap throughout it. |
| `profile_conflict` | One profile ID has conflicting saved site origins. Its site is withheld. |

Matching aligns counts and the eligible time range. Individual requests
may still have run at different times. `comparable` indicates whether all
cells reached N. Check `reliability.comparisons` for cautions and for
disjoint times among the actual selected samples. Empty comparisons never
identify a higher provider.

## Cells

`rows` holds one cell per profile and provider, grouped by profile and ordered
as requested. `totals` pools each provider's sampled cells. Its latency combines
different sites, so read it as an overview only. A total is insufficient when
any of its cells is.

| Field | Meaning |
| --- | --- |
| `accesses` | Logins that contributed observations to the sample. This is not a count of unique exit IPs |
| `observations`, `shortfall`, `insufficient` | Sample size and the gap to N |
| `oldest_at`, `newest_at` | Time range of the sample, in Unix seconds |
| `checks`, `passed`, `unknown`, `success_rate` | Same rules as site results in [history](personal-history.md): proxy and site failures count, inconclusive outcomes do not |
| `errors.proxy` | Connection or authentication failures at the proxy |
| `errors.site` | Site refusals, verification pages, service errors and response mismatches |
| `errors.network` | Timeouts, DNS failures and lost device network |
| `errors.other` | Rate limits, unavailable targets, local denials, a locked vault and unknown outcomes |
| `latency_ms.median`, `latency_ms.p95` | Successful checks with recorded timings, in milliseconds. The p95 uses the nearest rank, so it is always an observed value |
| `traffic_bytes` | Recorded response-body bytes in the sample, including failed checks |
| `rate_usd_per_gb` | The rate after half-up rounding to 6 decimals |
| `cost_usd`, `cost_per_success_usd` | `traffic_bytes × rate / 10^9`, and that divided by `passed`, rounded half-up to 10 decimals |

A missing rate or zero recorded bytes leaves both costs empty. A cell with no
successes has no cost per success. A positive rate that would round to zero is
rejected. For example, 300,000 bytes at 3 USD per GB with six successes cost
0.0009 USD, or 0.00015 USD per success. The estimate excludes headers,
connection overhead, minimum charges and other billing rules.

## Reliability

The `reliability` field (`provider-reliability/1`) shows how much the
success rates can be trusted. It is computed from the same cells, adds no
labels, IDs, sites or raw events, and refers to the rest of the report by
index only. Readers of `provider-report/1` that do not know it ignore it, and
the [provider audit](provider-audit.md) gives the same result with or without it.

```text
reliability = {schema: 'provider-reliability/1', method: 'wilson', confidence: 0.95,
  metric: 'success_rate', denominator: 'checks', independence: 'assumed_not_verified',
  thresholds: {min_checks: 30, unknown_share: 0.2, unknown_gap: 0.2,
               dominant_access_share: 0.5, short_span_seconds: 3600},
  rows:   [assessment, ...],   # rows[i] describes report.rows[i]
  totals: [assessment, ...],   # totals[i] describes report.totals[i]
  comparisons: [{profile, a, b, status, higher, reasons, cautions}, ...]}

assessment = {checks, passed, interval: {low, high} | null, warnings: [...]}
```

`interval` is the 95% Wilson score interval for `passed / checks`, the same
denominator as `success_rate`. Inconclusive outcomes stay out of it. Bounds are
rounded outward to four decimals and are `null` without conclusive checks.
Smaller samples get wider intervals, so cells with different sizes can be
shown side by side without extra correction.

Cell `warnings`, in this order:

| Code | Meaning |
| --- | --- |
| `no_checks` | No conclusive checks, no interval |
| `few_checks` | Fewer than 30 conclusive checks |
| `many_unknown` | More than 20% of the observations are inconclusive |
| `single_access` | One login supplied every observation: the interval describes that login, not the provider |
| `dominant_access` | One login supplied more than half of the observations |
| `short_span` | The whole sample falls within one hour |
| `pooled_profiles` | Totals only: the provider's checks come from more than one profile |

The interval assumes independent checks. Repeated checks through one login or
in one burst are correlated, so the real uncertainty can be larger; the last
three warnings above flag that case. The report does not combine logins or
sites into a single unit and does not try to correct for the correlation.

`comparisons` holds one entry per profile (`profile` indexes `profiles`) and
unordered provider pair (`a < b` index `providers`). Totals are never compared,
because they mix sites. `cautions` is the sorted union of both cells' warnings.

| `status` | `higher` | Meaning |
| --- | --- | --- |
| `no_data` | `null` | At least one side has no conclusive checks (`reasons: ['no_checks']`) |
| `not_comparable` | `null` | `reasons` holds `periods_disjoint` (the samples' time ranges do not overlap) and/or `unknown_share_differs` (inconclusive shares differ by more than 20 points) |
| `overlap` | `null` | The intervals overlap; no difference is shown. This does not mean the rates are equal |
| `tentative` | `a` or `b` | The intervals do not overlap, but at least one cell has warnings |
| `separated` | `a` or `b` | The intervals do not overlap and neither cell has warnings |

`higher` is the index of the provider whose interval lies entirely above the
other one. It is a description of this sample, not a significance test, not a
ranking and not a recommendation. There is no overall winner field.

Suggested UI: show each cell's interval as `low–high` next to its success
rate, list warnings as short notes, and for comparisons print only `status`
with the provider names from `providers[a]` and `providers[b]`. Show `higher`
only for `separated` and `tentative`, and label `tentative` as preliminary.

## Privacy

The result contains the requested provider labels, profile IDs, counts,
timings and estimates. Each profile carries its `site` as scheme, host and
optional port. A literal IP host is reduced to its leading part, for example
`https://203.0.x.x:8443`. Paths, query strings, response content, credentials,
endpoints, access IDs, exit IPs and raw events are never returned. Treat the
labels and sites as private metadata.

The report only reads. It does not create tables in a store that has no history
yet, and it opens no databases of its own.

### Share a comparison without site or provider names

Select **Save anonymized HTML** in the sample comparison. This file uses
`provider-1`, `profile-1` and similar labels in selection order. It excludes
names, sites, profile identifiers, generation time and exact comparison
windows. Counts, latency, success rates, traffic, sample limitations and any
prices you entered remain visible. Review the file before sharing it.

**Save HTML** and **Save report as JSON** still include the original labels
and other identifying details. Use them only when those details are needed.

## Reuse the measurements

Choose **Save report as JSON** to download the same sample as a `provider-report/1` document. Confirm the warning about names, origins and prices first. Use the resulting file with the [provider audit](provider-audit.md). Treat the JSON and HTML as unencrypted private files.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
