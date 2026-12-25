# Compare two provider audits offline

Compare two saved [provider audits](provider-audit.md) of different dates in
one standalone HTML page. The command makes no connections, takes no new
measurements and opens no private store. It reads only the two
`provider-audit/1` JSON files that you already produced.

```sh
python -m proxy_workbench.audit_compare --before audit-june.json \
  --after audit-july.json --match 1:2 --same-profiles --html compare.html
```

| Flag | Meaning |
| --- | --- |
| `--before PATH` | older saved `provider-audit/1` JSON, at most 256 KiB |
| `--after PATH` | newer saved `provider-audit/1` JSON, at most 256 KiB |
| `--html NEW_FILE` | required new standalone HTML report in Russian |
| `--output NEW_FILE` | optional new JSON file; without it the JSON goes to standard output |
| `--match BEFORE:AFTER` | confirms that provider number `BEFORE` in the older audit is provider `AFTER` in the newer one; repeat for each pair |
| `--same-profiles` | confirms that both underlying reports used the same profiles in the same order |

Outputs must be new local files in an existing folder. The tool refuses URLs,
network share paths, symbolic links, existing files, duplicate JSON fields
and oversized input. Errors print one fixed code on standard error, such as
`{"error":"invalid_before"}`, with exit code 2. File names and contents are
never echoed.

Optional [overuse alerts](provider-audit.md) are verified against the saved counters before comparison. Changing a threshold alone does not count as a change in observed usage.

## Matching

An audit identifies providers only by their position in its own source
report. Position 1 in June may be a different provider from position 1 in
July. The command therefore never pairs numbers on its own. At least one
`--match` is required and each number can be used once on each side.
Providers without a confirmed pair are listed by number as only before
(dropped or unconfirmed) or only after (new or unconfirmed). Their data are
not compared.

A confirmed pair with a different `ordered` count or `purchased_at` date is
treated as a different purchase. Batch-specific counts are then not compared.

## Validation and order

Each input is checked against the full `provider-audit/1` structure. Sample
states, totals, deadlines, usage arithmetic, forecasts and invoice results
are recomputed with the audit's own rules. Any unknown field, free text,
inconsistent number or non-canonical amount rejects the file as
`invalid_before` or `invalid_after`. The output therefore contains only
numbers and fixed codes, never provider names, sites, profile IDs, addresses,
logins or keys.

`report_at` of the older file must be strictly earlier than that of the newer
one. Equal times give `ambiguous_order`, and reversed files give
`before_is_newer`. A summary is marked stale when its audit was made more than
seven days after the history it uses. Deadlines and `reached` flags remain
relative to the time of each audit.

## Sections

Each section has `state` `compared`, `not_comparable` or `absent`, with fixed
`reasons`. Rows hold `before`, `after`, `change` (after minus before) and
`comparable`. `null` means unknown, never zero. In the HTML, unknown values
read «неизвестно», and changes that may not be computed read «не
сравнивается».

- Reliability compares sample totals and per-profile rows. It requires
  `--same-profiles`, the same profile count and sample size, and
  non-overlapping seven-day windows. Otherwise counts are shown side by side
  without changes. A shortfall or truncated history is noted as incomplete.
- Purchase compares `unsampled_entries` and `entries_with_proxy_error` only
  for the same purchase and a comparable sample.
- Time shows the observation bounds and whether `refund_until` or
  `renewal_at` stayed, changed, appeared or disappeared.
- Spending needs `usage` on both sides. The newer period must start no
  earlier than the older one ends. Absolute bytes and amounts are compared
  only for periods of equal length. Per-day values, the difference percentage,
  the rate and the price per billed GB are compared for any such pair.
- Invoice detail is compared only when spending is comparable and both
  audits reached the `compared` invoice state.
- Forecast compares bytes per task, tasks per GB and rates. Period costs are
  compared only for the same days and task count, and the per-IP cost also
  needs the same ordered count.

## Formulas

- Success share, % = passed × 100 / (passed + proxy errors + site errors).
- Proxy error share, % = proxy errors × 100 / (passed + proxy errors + site
  errors).
- Share without a conclusion, % = (network + other) × 100 / attempts.
- Share changes are in percentage points.
- Per day = value × 86,400 / period length in seconds.
- Price per billed GB, USD = bill × 1,000,000,000 / billed bytes.
- Bytes per task = sample bytes / sample tasks.
- A zero denominator gives unknown.

The comparison relies on figures you entered in each audit. A difference
does not establish overbilling, a faulty proxy or a refund right. Review
financial data before sharing either file. Nothing is sent automatically.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
