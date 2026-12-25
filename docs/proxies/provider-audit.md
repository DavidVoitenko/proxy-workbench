# Audit a proxy purchase offline

Use a saved [comparison by sample size](provider-report.md) and your own
purchase terms. You can review checks before a renewal, compare the gateway
meter with the provider's bill and price the same workload on several plans.
The command makes no connections and opens no private store.

## Run

1. Save the original `provider-report/1` JSON from **Compare my providers**
   or `provider_report.build`. The [history overview](provider-comparison.md)
   and the HTML export lack the required structure. Keep the original JSON
   private because it contains provider names and sites.
2. Create a UTF-8 file named `terms.json`. Use the example below with your
   own values. Include only providers you want to review.
3. Run the command from the project directory.

```sh
python -m proxy_workbench.provider_audit --report provider-report.json \
  --terms terms.json --output audit.json --html audit.html
```

Omit `--output` to print the JSON to standard output. Omit `--html` to skip
the standalone printable report in Russian. Each output must be a new local
file. The tool refuses URLs, network share paths, symbolic links, duplicate
JSON fields, reports over 128 KiB and terms over 32 KiB. Invalid input
returns code 2 with a short JSON error on standard error.

## Purchase terms

```json
{
  "schema": "provider-terms/1",
  "providers": [
    {
      "provider": "Alpha",
      "ordered": 20,
      "purchased_at": 1700000000,
      "exclusive_batch": true,
      "refund_until": 1700172800,
      "refund_max_bytes": 1000000000,
      "renewal_at": 1702592000,
      "usage": {
        "start": 1700000000,
        "end": 1700086400,
        "uploaded_bytes": 400000000,
        "downloaded_bytes": 600000000,
        "failed_bytes": 175000000,
        "billed_bytes": 1200000000,
        "billed_usd": "3.20",
        "rate_usd_per_gb": "2.50"
      },
      "forecast": {
        "days": 30,
        "sample_runs": 2,
        "sample_bytes": 1000000000,
        "runs": 8,
        "per_gb": "2.25",
        "per_ip": "0.5",
        "unlimited": "15"
      }
    }
  ]
}
```

Only `provider`, `ordered` and `purchased_at` are required for each purchase.
The label must exactly match a provider in the report. Use each label once.
Use integer Unix seconds in UTC for dates. Counts and bytes are integers.
Prices are nonnegative USD decimal strings with up to six fractional digits
or whole numbers. Rates are capped at 100,000. Enter zero only for an
explicitly free plan. A decimal GB is 1,000,000,000 bytes.

## What the sample proves

`provider-audit/1` identifies providers and profiles by their one-based
position in the original comparison. It omits names, sites, profile IDs,
addresses, logins and credentials. Review financial data and dates before
sharing either output. Nothing is sent automatically.

- Check `report_at` and the oldest and newest observation times. This is a
  saved seven-day sample with a cap per profile. A shortfall or truncated
  history limits coverage. The source has no individual check timestamps
  beyond those bounds. A sample before or straddling purchase cannot establish
  the condition of that batch.
- `errors.proxy` counts connection and authentication failures. Site refusals,
  network errors and other inconclusive attempts remain separate. A failed
  attempt does not establish that a purchased entry is still unusable.
- Set `exclusive_batch` only if this label covers just this purchase and each
  ordered entry corresponds to one login. Then `unsampled_entries` counts
  entries missing from the post-purchase sample. `entries_with_proxy_error`
  is available only for one observation per sampled login. Otherwise it is
  `null`. The sample cannot confirm unique exits, country, IP type or reputation.
- The optional dates `refund_until` and `renewal_at` show time left when the
  command runs. Re-run to update them. `refund_max_bytes` means strictly less
  than the threshold. Only billed bytes count. A bill crossing the deadline
  leaves the result unknown. A reading below the threshold is useful only
  when it covers the period from purchase. No eligibility decision is made.

## Compare counters and charges

Supply `usage` only if both counters cover the same provider, accounts and
completed interval from `start` inclusive to `end` exclusive. Use the change
in each counter over that interval. Include retries. `failed_bytes` is an
optional subset of upload plus download, so it is never added twice.

The difference is billed bytes minus gateway bytes. Percentages use gateway
bytes as the denominator, or `null` at zero. With the example inputs the
difference is 200,000,000 bytes (+20%). At 2.50 USD/GB the gateway amount
is 2.50 USD, the provider volume costs 3.00 USD and the invoice is 3.20 USD.
The optional price and invoice amount apply only to this comparison.

Saved check bytes cover recorded response bodies, including failed checks.
Zero can mean that the check supplied no count. They exclude gateway traffic,
headers and transport overhead. The [gateway meter](../gateway/gateway-stats.md) can
also differ from provider accounting for handshakes, retransmissions and
other traffic. Taxes, minimums and rounding rules may affect a bill. A
discrepancy alone does not establish overbilling.

## Reconcile a traffic detail CSV

Add `--invoice-csv FILE` to compare billing detail rows from several providers
with the `usage` gateway counters of each purchase. Without the flag the JSON
and HTML stay unchanged. The CSV is entered by you, so the command treats it as
unverified: it checks structure and arithmetic, not the provider's accounting.

```sh
python -m proxy_workbench.provider_audit --report provider-report.json \
  --terms terms.json --invoice-csv detail.csv --output audit.json
```

The neutral `provider-invoice/1` format is UTF-8 CSV (a BOM is allowed), at
most 256 KiB and 10,000 rows, with exactly this header and six cells per row:

```csv
provider,period_start,period_end,unit,billed_quantity,billed_usd
Alpha,2023-11-14T22:13:20Z,2023-11-15T00:00:00Z,MB,700,1.50
Alpha,2023-11-15T00:00:00Z,2023-11-15T22:13:20Z,B,500000000,
```

- `provider` must exactly match a provider label in the terms. Unknown labels
  are rejected. Output identifies providers only by `provider_index`.
- `period_start` is inclusive and `period_end` exclusive. Both must be UTC in
  the form `YYYY-MM-DDTHH:MM:SSZ`. Offsets, spaces and plain dates are
  rejected. Periods must end no later than the time of the run.
- `unit` is one of `B`, `kB`, `MB`, `GB`, `TB` (powers of 1000) or `KiB`,
  `MiB`, `GiB`, `TiB` (powers of 1024). Check which one your provider means.
  `KB` and lowercase spellings are rejected as ambiguous.
- `billed_quantity` is a plain decimal with up to nine fractional digits. It
  must convert to whole bytes, so `0.1 GiB` is rejected. An empty cell means
  unknown, not zero.
- `billed_usd` is optional. An empty cell means unknown. Amounts follow the
  price rules above.

Cells with surrounding spaces, blank lines and extra columns are rejected.
Two rows with the same provider and period are duplicates. Overlapping
periods of one provider are rejected because the same traffic would be
counted twice, so do not include a period total next to its daily rows.
Errors print a fixed code and the CSV line number, for example
`{"error":"overlapping_invoice_rows","line":3}`, and never cell contents.

Each reviewed provider gets an `invoice` object. Its `state` is:

- `no_rows` when the CSV has no rows for it;
- `no_gateway_usage` when its terms have no `usage`; totals are shown, with
  no comparison;
- `period_mismatch` when the rows do not cover exactly the `usage` interval.
  `gap_seconds` counts uncovered time and `outside_seconds` time outside it.
  Nothing is compared;
- `incomplete_quantity` when any row lacks a quantity;
- `compared` otherwise.

`invoice_bytes` and `invoice_usd` are sums over the rows, or `null` if any row
lacks the value. For `compared`, `invoice_minus_gateway_bytes` and
`difference_percent` use gateway bytes as in `usage`, and
`invoice_minus_terms_billed_bytes` checks the detail against the billed bytes
you entered in the terms. The two are never added together. `reasons` lists
known causes:

- `equal`: detail and gateway agree;
- `detail_differs_from_terms_billed`, `detail_usd_differs_from_terms`: the
  detail does not add up to the figures entered in the terms;
- `not_above_failed_bytes`: the excess is no larger than `failed_bytes`, so a
  provider billing failed requests could explain it;
- `binary_decimal_unit_ratio`: the ratio is within 0.1% of 1024ⁿ/1000ⁿ,
  which suggests GB and GiB were confused;
- `unexplained`: a difference remains with neither of the two causes above.

With the example terms, the example CSV covers the `usage` interval exactly
and sums to 1,200,000,000 bytes. It matches the billed bytes in the terms and
exceeds the gateway by 200,000,000 bytes (+20%). That is more than
`failed_bytes`, so the reason is `unexplained`. `invoice_usd` is `null`
because the second row has no amount.

These are hints, not findings. A matching ratio may be a coincidence.

## Warn about overuse

Add an optional `overuse_alert` object to a purchase in `terms.json` to flag
a provider count that exceeds the gateway meter by more than you accept.
Without it the JSON and HTML stay unchanged, and no flag is needed.

```json
{"overuse_alert": {"max_excess_bytes": 150000000, "max_excess_percent": "10"}}
```

Supply one or both settings. `max_excess_bytes` is an integer of bytes,
zero or more. `max_excess_percent` is a decimal string or a whole number from
0 to 10000 with up to two fractional digits; binary numbers such as `10.5`
without quotes, signs, exponents and spaces are rejected with
`invalid_overuse_alert`. The output repeats the settings in canonical form
(`"07.50"` becomes `"7.5"`), with `null` for a setting you omitted.

The excess is the provider count minus the gateway bytes (upload plus
download). Each criterion is strict:

- bytes: excess is greater than `max_excess_bytes`;
- percent: excess × 100 is greater than `max_excess_percent` × gateway bytes.

The percent is compared in exact decimal arithmetic. It is never taken from
the displayed `difference_percent`, which is rounded half up to 0.01. A
difference shown as `20.00` can therefore exceed a threshold of `20`. A count
at or below the gateway never triggers a warning.

`overuse_alert.terms_billed` compares the `billed_bytes` you entered in
`usage`. With `--invoice-csv`, `overuse_alert.invoice_detail` also compares
the detail rows. Each has `state`, `excess_bytes`, `bytes` and `percent`.
`state` is:

- `exceeded` when at least one criterion is exceeded;
- `within` when every configured criterion is within the threshold;
- `undetermined` when nothing is exceeded but the percent cannot be
  computed;
- for a source that cannot be compared, its reason: `no_gateway_usage`
  without `usage`, or, for the detail, the `invoice` state `no_rows`,
  `period_mismatch` or `incomplete_quantity`. Then `excess_bytes`, `bytes`
  and `percent` are `null`. A missing quantity is never treated as zero.

`bytes` and `percent` are `exceeded`, `within` or `not_set`. With zero
gateway bytes `percent` is `unknown_denominator`, even when the provider count
is zero too; only the byte criterion can then decide. The HTML report shows
the same verdicts in a table. A warning is a reason to check the bill, not
proof of overbilling.

## Compare plans

For `forecast`, measure both directions across `sample_runs` typical tasks.
Include all retries in `sample_bytes`. Enter the number of tasks expected
over the entire period in `runs`, and the period length in `days` (1–366).
Supply at least one rate. `per_ip` and `unlimited` are prices for this whole
period, with one billed IP per ordered entry for the former.

The example projects 4 GB across eight tasks, or two tasks per GB. It
compares 9 USD by traffic, 10 USD by IP and 15 USD unlimited. Fractional
bytes round up once for the period. Costs use decimal arithmetic and remain
strings in JSON. Ties are preserved. A single quote has no ranking. This
scenario assumes the same workload and retry frequency throughout the period.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
