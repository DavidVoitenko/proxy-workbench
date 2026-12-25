# Compare actual provider trial costs and model tariffs offline

Use a saved anonymized [provider trial](provider-trial.md) export
(`provider-trial-anonymized.json`) together with the actual charges from your
invoices for that exact trial. While the in-app trial view prices only
recorded response bodies (`cost_basis: "response_bodies_only"`),
`provider-cost` separates declared rates, actual invoice cost per successful
check, and transport or billing overhead.

The command makes no network connections and opens no private store. To price
several plans for one measured workload, see [Choose a tariff](#choose-a-tariff).

## Run

1. Run a controlled [provider trial](provider-trial.md) across 2–5 providers.
   Choose **Export JSON with trial start and end times (UTC)** to save
   `provider-trial-timed.json` (`provider-trial-export/2`). This explicit action
   includes the trial's UTC start and end and its duration in milliseconds.
   It can reveal when you ran the trial. Keep the file private.
2. Compute the SHA-256 digest of the saved file without editing or reformatting it.

   ```sh
   shasum -a 256 provider-trial-timed.json
   ```

3. Prepare a UTF-8 `bills.json` file using the example below. Copy
   `trial_period` from the saved export. For each provider, enter the actual
   period, billed bytes, and USD charge from the invoice. Preserve any
   discrepancy between the invoiced period and the recorded trial.
4. Run the command from the project directory.

   ```sh
   python -m proxy_workbench provider-cost \
     --trial provider-trial-timed.json \
     --bills bills.json \
     --output cost.json \
     --html cost.html
   ```

**Export anonymized JSON** still saves `provider-trial-anonymized.json`
(`provider-trial-export/1`) without dates or duration. To use it, substitute
that filename in both commands. The report labels the trial period
`bills_only_unverified` because both periods come from the billing document.
Any ranking from that file is conditional on the supplied period.

With a timed export, `trial.period_source` is `trial_export`. The app takes
the timestamps from its saved in-memory trial result. Reloading the page
does not change them. Save the export before quitting the application.
A saved file remains usable after a restart. If the end is no later than
the start at millisecond resolution, the timed download is unavailable.
The app truncates both timestamps to whole milliseconds and subtracts
the start from the end to obtain `duration_ms`. The CLI checks this difference
and both UTC boundaries. These checks cannot authenticate the computer's
clock, the invoice, or a jointly altered export and billing file.

Omit `--output` to print canonical `provider-cost/1` JSON to standard output.
Omit `--html` to skip the standalone printable Russian HTML report. Each output
flag requires a new local file path and creates it with `0600` permissions.

The command refuses URLs, network share paths, symbolic links, duplicate JSON
fields, `NaN`/`Infinity`, trial exports larger than 128 KiB, and bill files
larger than 64 KiB. Invalid inputs return exit code `2` with a short JSON error
on standard error (`{"error":"<code>"}`) without echoing paths or labels.

An export from an HTTPS exit-lookup trial can include
`providers[].exit_diversity`. The cost reader validates the number of
observations, unique exits and repeats. Missing readings do not imply
additional exits and these counts do not alter the bill calculation.

Both export versions also accept optional `providers[].exit_quality`. If
present, every provider must have both `exit_diversity` and `exit_quality`.
The reader checks two sets of non-negative integer counts. Each set must
sum to `exit_diversity.unique_exits`, even when that count is zero.

- `network` includes `mobile`, `hosting`, `residential`, `isp` and `unknown`.
- `denylist` includes `listed`, `not_listed` and `unknown`.

A `not_listed` result means the local list had no match. It cannot establish
a clean reputation. These counts do not affect rates, charges or rankings.

## Reference input (`provider-trial-bills/1`)

```json
{
  "schema": "provider-trial-bills/1",
  "trial_export_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "provider_count": 2,
  "trial_period": {
    "start": "2026-12-15T10:00:00Z",
    "end": "2026-12-15T10:15:00Z"
  },
  "providers": [
    {
      "alias": "provider-1",
      "order": 1,
      "exclusive_to_trial": true,
      "bill_period": {
        "start": "2026-12-15T10:00:00Z",
        "end": "2026-12-15T10:15:00Z"
      },
      "billed_bytes": 12000000,
      "billed_usd": "0.12",
      "declared_rate_usd_per_gb": "5"
    },
    {
      "alias": "provider-2",
      "order": 2,
      "exclusive_to_trial": true,
      "bill_period": {
        "start": "2026-12-15T10:00:00Z",
        "end": "2026-12-15T10:15:00Z"
      },
      "billed_bytes": 6000000,
      "billed_usd": "0.08",
      "declared_rate_usd_per_gb": "10"
    }
  ]
}
```

### Field rules

- `trial_export_sha256`: 64 lowercase hex characters matching the SHA-256 of
  the exact `--trial` file bytes. Any mismatch is rejected with
  `report_sha256_mismatch`.
- `provider_count`: integer `2..5`, matching the trial export.
- `trial_period` and `bill_period`: UTC ISO-8601 timestamps
  (`YYYY-MM-DDTHH:MM:SSZ` or `YYYY-MM-DDTHH:MM:SS.sssZ`) with `start < end`.
  Even a one-millisecond difference in a provider's `bill_period` prevents
  attribution. A mismatch in the top-level `trial_period` rejects the file.
- `providers`: `1..provider_count` entries. Each entry uses the sequential
  `alias` (`provider-1`, `provider-2`, …) and 1-based `order` from the export.
  Extra keys such as raw provider names or account IDs are rejected.
- `exclusive_to_trial`: strict boolean. Set `true` only when the bill covers
  exclusively this trial and no background or shared traffic. When `false`
  (or when a provider has no entry in `providers`), actual cost and overhead
  remain `null` and the provider is marked `uncertain`.
- `billed_bytes`: non-negative integer (`0..2^53 - 1`).
- `billed_usd`: non-negative integer or decimal string with up to 6 fractional
  digits (binary floats, signs, and exponents are rejected).
- `declared_rate_usd_per_gb` (optional): non-negative integer or decimal string
  (`<= 100000`, up to 6 fractional digits). If also present in the trial export,
  both values must agree (`declared_rate_mismatch` otherwise).

## Calculations and overhead separation

All calculations use exact `Decimal` arithmetic (`1 GB = 1,000,000,000 bytes`),
rounded `ROUND_HALF_UP` for display (`0.0000000001` for USD, `0.01` for
percentages, `0.0001` for ratios):

- **Declared body cost** (from the export's `traffic_bytes` and declared rate):
  - `body_cost_usd = observed_body_bytes * rate / 1e9`
  - `body_cost_per_success_usd = body_cost_usd / passed`
- **Actual cost** (only when `attribution == "attributed"`):
  - `cost_usd = billed_usd`
  - `cost_per_success_usd = billed_usd / passed`
  - `cost_per_check_usd = billed_usd / checks`
  - `cost_per_observation_usd = billed_usd / observations`
  - `effective_usd_per_billed_gb = billed_usd * 1e9 / billed_bytes`
  - `effective_usd_per_observed_gb = billed_usd * 1e9 / observed_body_bytes`
- **Overhead breakdown** (only when `attribution == "attributed"`):
  - `overhead_bytes = billed_bytes - observed_body_bytes`
  - `overhead_percent = overhead_bytes * 100 / observed_body_bytes`
  - `billed_to_body_ratio = billed_bytes / observed_body_bytes`
  - `overhead_share_of_billed_percent = overhead_bytes * 100 / billed_bytes`
  - With a declared rate:
    - `declared_billed_volume_cost_usd = billed_bytes * rate / 1e9`
    - `traffic_overhead_cost_at_declared_rate_usd = overhead_bytes * rate / 1e9`
    - `billing_variance_vs_declared_rate_usd = billed_usd - declared_billed_volume_cost_usd`
    - `actual_minus_declared_body_cost_usd = billed_usd - body_cost_usd`

Note that `traffic_overhead_cost_at_declared_rate_usd + billing_variance_vs_declared_rate_usd`
equals `actual_minus_declared_body_cost_usd`: this shows separately how much of
the extra cost came from transport/protocol bytes versus invoice rounding,
minimums, or pricing differences.

## Attribution, equal conditions, and exclusions

- **Uncertainty (`uncertain`)**: `missing_bill`, `bill_not_exclusive`,
  `period_mismatch`, or `period_disjoint`. Actual cost and overhead are `null`.
- **Contradiction (`contradictory`)**: `billed_below_observed_body_bytes`
  (`billed_bytes < observed_body_bytes`) or `declared_rate_mismatch`. Actual
  cost and overhead are `null`.
- **Excluded denominators (`excluded`)**: `insufficient_sample`,
  `truncated_history`, `zero_observations`, `zero_checks`, `zero_passed`,
  `zero_observed_bytes`, `zero_billed_bytes`, or `zero_billed_usd`.
- **Equal-condition blockers (`ranking.state == "not_comparable"`)**:
  - `trial_not_completed`, `trial_incomplete`, `trial_not_comparable`
  - `unequal_access_counts` (eligible providers used different access counts or
    pooled/repeated accesses)
  - `unknown_share_differs` (difference in `unknown / observations` across
    eligible providers exceeds `0.2`)
  - `reliability_not_comparable` (eligible pair marked `not_comparable` in the
    export's Wilson reliability block)
- **Ranking**: When all checks pass and at least two providers are `eligible`,
  `ranking.ordered` sorts eligible providers by exact rational
  `billed_usd / passed` (without intermediate rounding) and assigns standard
  competition ranks (`1, 1, 3` on exact ties).
- **No routing advice**: `provider-cost/1` is strictly descriptive and never
  recommends routing or provider switching.

## Choose a tariff

Use the same saved trial and bills as above. Pick **one** provider alias from
that export. The calculator takes the provider's billed bytes per observation
and applies the same workload to each candidate plan. Use plans that meter
the same traffic. A new export may assign a different provider to the same
alias. Confirm the alias each time.

Save this example as `tariffs.json`. Replace the daily observation counts with
your own low, expected and high daily volumes of work similar to the trial.
The trial's elapsed seconds include setup and scheduling. They do not determine
how often you normally use the service.

```json
{
  "schema": "provider-tariffs/1",
  "provider": "provider-1",
  "days": 30,
  "observations_per_day": {"low": 100, "expected": 500, "high": 1500},
  "plans": [
    {
      "currency": "USD",
      "period_days": 30,
      "base_fee": "0",
      "minimum": "4",
      "included_gb": "0",
      "tiers": [
        {"up_to_gb": "5", "per_gb": "2"},
        {"up_to_gb": null, "per_gb": "1.50"}
      ]
    },
    {
      "currency": "USD",
      "period_days": 14,
      "base_fee": "3",
      "minimum": "3",
      "included_gb": "3",
      "tiers": [
        {"up_to_gb": null, "per_gb": "1"}
      ]
    }
  ]
}
```

```sh
python -m proxy_workbench provider-cost \
  --trial provider-trial-timed.json --bills bills.json \
  --tariffs tariffs.json --text --output plans.json --html plans.html
```

`--text` prints a Russian summary. The two optional files contain
`provider-cost-forecast/1` JSON and a standalone Russian summary. Omit
`--text` and `--output` to pipe the JSON to another local program.
Without `--tariffs` the original invoice comparison is unchanged.
No plan is activated, no payment is made and no routing settings change.

### Read the result

Plan aliases follow file order (`plan-1`, `plan-2`, …). The example covers
30 days from the start of a fresh billing cycle. Plan 1 charges at least
4 USD. Plan 2 charges for **three** 14-day periods, at least 9 USD total.
Its last period has two days of demand and a fresh 3 GB allowance. Unused
volume expires at each boundary. No fee is prorated.

For example, if the selected provider recorded 40 observations and an
exclusive 12,000,000-byte bill, 500 similar observations per day for 30 days
would use about 4.5 GB. Plan 1 would cost 9 USD. Plan 2 would also cost
9 USD, with 2.1, 2.1 and 0.3 GB in the three periods. The lower workload
favours plan 1. The higher one favours plan 2. This example illustrates
why a single central estimate can hide a change in the cheapest plan.

- `source` keeps the selected alias, observation counters, recorded body and
  attributed invoice byte counts. Every observation counts, including failed
  and unknown outcomes. The old USD charge is separate from the new price.
- `workloads` reports scenario totals. `plans[].prices` includes the estimated
  total, the difference from the cheapest comparable plan and a breakdown
  by repeated full periods and the final short period. Each segment shows
  volume, excess, overage charge, whether the minimum increased the price,
  and the amount payable **per period**. Multiply by `periods` for the segment.
- `groups[].lowest` lists all cheapest options per scenario within each
  currency. `same_lowest` means the same unique minimum in those three cases,
  `tie` means the same tied group throughout, and `load_sensitive` means
  the set changes. No claim is made for intermediate loads. `single_plan`
  has no peer. There is no exchange rate assumption or global ranking.

### Inputs and limits

- Supply 2–32 plans and a horizon of 1–366 days. Each plan has a fixed
  `period_days` of 1–366 days. Calendar months, carry-over, prepaid balances,
  volume discounts applied retroactively to the whole bill, connection fees
  and tax rules require a different model.
- The three daily counts are integers from 0 to 1,000,000,000 with
  `low < expected < high`. Each scenario assumes the same demand every day.
  Bursts straddling a renewal can change the bill. These scenarios are your
  inputs, not statistical confidence bounds.
- `base_fee` is charged every period. `minimum` is the floor on the sum of
  that fee and all graduated overage charges. `included_gb` resets each
  period. For the 1–16 tiers, `up_to_gb` is a strictly increasing positive
  cumulative threshold **above the allowance**. Only the final threshold
  is `null`. Only excess bytes in each band pay its `per_gb` rate.
- Use nonnegative integers or decimal strings with up to 6 fractional digits,
  up to 12 integer digits for fees, allowances and thresholds, and up to 6
  integer digits for rates. 1 GB is 1,000,000,000 bytes. Projected GB are
  shown to three significant digits. Prices use the unrounded volume, with
  the final amount rounded half up **once per billing period**. A rounded
  overage line is informative and does not feed back into the total.
- Supported currency codes with two decimal places are USD, EUR, GBP, CHF,
  CAD, AUD, NZD, HKD, SGD, CNY, INR, RUB, UAH, KZT, PLN, CZK, SEK, NOK,
  DKK, BRL, TRY and AED. JPY and KRW use zero, KWD and BHD use three.

### When to withhold a decision

`confidence` is at most `limited` because the model uses one trial and
user-supplied invoices. `low` flags a trial reliability warning, an unverified
period, a trial shorter than an hour, or an expected count over 100 times
the sample. The last threshold is a caution about extrapolation. These are
qualitative warnings. The trial's success interval does not measure forecast
uncertainty.

If daily counts are absent or null, the trial is incomplete, the source is
missing an exclusive matching bill, or usable observations are missing,
`confidence` is `unavailable`. Read `blockers`. Only the contractual
`committed_minimum` is shown, with empty prices and no winner. The command
still requires the bills file. A missing entry for the selected provider
is valid if another provider has an entry. A zero historical USD charge
by itself does not invalidate a positive, attributed byte count. The model
never substitutes response-body bytes for missing billed traffic.

## Privacy and error codes

The JSON report includes the periods. The printable HTML shows the source
of the trial period and the measured duration when available, omitting exact
dates. Both reports use sequential aliases (`provider-1`..`provider-5`) and omit
provider names, profile and trial IDs, IP addresses, URLs, credentials, and
input file paths.

| Error code | Meaning |
| --- | --- |
| `invalid_arguments` | Missing or unknown CLI flags. |
| `local_file_required` | Missing file, symlink, URL, or network share path. |
| `input_too_large` | `--trial` > 128 KiB or `--bills` / `--tariffs` > 64 KiB. |
| `invalid_tariff*` / `invalid_workload` / `invalid_currency` / `invalid_tiers` | Invalid plan file, selected alias, horizon, daily counts, currency or graduated rates. |
| `invalid_destination` | `--output` or `--html` already exists, has a missing parent directory, or points to the same file. |
| `duplicate_field` / `invalid_number` | Duplicate JSON keys or non-finite numbers (`NaN`/`Infinity`). |
| `invalid_trial*` | Malformed, inconsistent, or tampered `provider-trial-export/1` or `/2` payload. |
| `trial_period_mismatch` | The declared trial period in the bills file differs from the timed export. |
| `invalid_bills*` / `report_sha256_mismatch` / `provider_count_mismatch` | Malformed `provider-trial-bills/1` file, SHA-256 mismatch against `--trial`, or mismatched provider count. |
| `invalid_bill_*` / `duplicate_bill_provider` / `invalid_trial_period` / `invalid_declared_rate` | Invalid timestamps, period order, identity, exclusivity flag, byte count, USD amount, or duplicate provider order. |
| `cannot_read_or_write` | Local filesystem read or write error. |

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
