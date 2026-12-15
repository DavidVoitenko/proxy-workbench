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
headers and transport overhead. The [gateway meter](gateway-stats.md) can
also differ from provider accounting for handshakes, retransmissions and
other traffic. Taxes, minimums and rounding rules may affect a bill. A
discrepancy alone does not establish overbilling.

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
