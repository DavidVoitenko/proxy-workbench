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
   per decimal GB. Leave unknown rates blank. Zero means free traffic.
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

`proxy_workbench.provider_report.build(connections, request, now=None)`
takes the private stores that are already open (the same `PersonalDesk._db`
mapping that `personal_history.compare_many` receives) and a JSON object:

| Field | Required | Values |
| --- | --- | --- |
| `providers` | yes | 2–5 distinct provider labels exactly as saved in **My proxies**, 1–80 characters |
| `profiles` | yes | 1–10 distinct profile IDs, 24 lowercase hex characters |
| `sample` | yes | Integer N from 1 to 500 |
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

For each provider and profile, the report takes the newest N observations from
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

## Privacy

The result contains the requested provider labels, profile IDs, counts,
timings and estimates. Each profile carries its `site` as scheme, host and
optional port. A literal IP host is reduced to its leading part, for example
`https://203.0.x.x:8443`. Paths, query strings, response content, credentials,
endpoints, access IDs, exit IPs and raw events are never returned. Treat the
labels and sites as private metadata.

The report only reads. It does not create tables in a store that has no history
yet, and it opens no databases of its own.

## Reuse the measurements

Choose **Save report as JSON** to download the same sample as a `provider-report/1` document. Confirm the warning about names, origins and prices first. Use the resulting file with the [provider audit](provider-audit.md). Treat the JSON and HTML as unencrypted private files.
