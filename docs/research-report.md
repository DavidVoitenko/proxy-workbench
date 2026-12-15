# Export a standalone check report

Create an offline HTML report, an aggregate CSV and, on request, a SQLite dataset from the same saved observations. This command runs no checks, opens no vault, resolves no hosts and publishes nothing.

## Run the export

Use a **standalone Workbench backup** or close Workbench and its workers before reading the database. Leave any SQLite journal files in place. If the tool detects a WAL, shared-memory file or rollback journal, use a completed backup instead. A copy of the main file alone from a running database may be incomplete.

From a checkout or an environment with Proxy Workbench installed, run

```sh
python -m proxy_workbench.research_report \
  --db ./proxies.sqlite3 \
  --before 2026-01-01 \
  --output ./research-2025
```

The example scans all retained history from after the Unix epoch through the end of December 2025. The cutoff is exclusive at midnight UTC. Supply the first day of a month no later than today to keep exports on whole-month boundaries. Use a current-schema database and local paths without symbolic links. The output directory must be new and its parent must exist.

A successful command exits with 0 and prints the number of released groups. It creates three files, or four with `--sqlite`.

| File | Contents |
| --- | --- |
| `report.html` | Check volumes, pass rates and their denominators, followed by month-over-month changes. Open the file by itself in a browser, even without Workbench or a connection. |
| `observations.csv` | One row per released UTC start month and proxy protocol. Columns are `month_utc,protocol,checks,passed,failed`. |
| `methodology.md` | The selection rules, version, cutoff, limitations and command to repeat the analysis. |
| `dataset.sqlite` | Only with `--sqlite`. Released rows and latency histograms of passed checks for SQL tools. |

A header-only CSV means no groups met the rules. An unavailable rate is never displayed as zero. Exit status 2 means the export failed. All files are built and checked before the output directory is created. If writing fails, the command removes the files it created and the directory. Correct the problem and run it again.

`--sqlite` only adds `dataset.sqlite`. The other three files are identical with and without it.

## Add the SQLite dataset

```sh
python -m proxy_workbench.research_report \
  --db ./proxies.sqlite3 \
  --before 2026-01-01 \
  --output ./research-2025 \
  --sqlite
```

`dataset.sqlite` contains three tables. Text values are limited to UTC months, fixed protocol names and the fixed metadata below.

| Table | Columns | Contents |
| --- | --- | --- |
| `checks_by_month` | `month_utc, protocol, checks, passed, failed` | The same released rows as `observations.csv`. |
| `passed_latency` | `month_utc, protocol, lower_ms, upper_ms, checks` | Passed checks by saved latency. Bounds are 0, 100, 250, 500, 1000, 2000 and 5000 ms. `lower_ms` is inclusive and `upper_ms` is exclusive. A NULL `upper_ms` marks the open last bucket. Both bounds NULL count passed checks without a valid saved latency. |
| `meta` | `key, value` | Dataset and report schema, Workbench release and schema, cutoff and minimum host count. |

A histogram exists only for a released row. Every nonempty bucket must cover at least ten distinct IPs. If any bucket falls short, the whole histogram for that month and protocol is withheld and the row itself stays. Empty buckets are omitted. Failed checks have no latency. Each histogram sums to the row's `passed`, so a withheld bucket can never be computed from the rest:

```sql
SELECT c.month_utc, c.protocol, c.passed, sum(l.checks)
  FROM checks_by_month c JOIN passed_latency l USING (month_utc, protocol)
 GROUP BY 1, 2;
```

Tables are `STRICT` and enforce `checks = passed + failed`. Before writing, the tool reads the file back, runs the SQLite integrity and foreign key checks and compares every row and sum with the CSV values. Any mismatch refuses the whole export.

## Interpret the sample

Only saved observations from the public collection with a credential-free access and the default consumer revision qualify. The report checks endpoint, profile revision and timestamp consistency. It excludes hostnames, malformed addresses, nonpublic IPs, unfinished checks, inconsistent records and inconclusive run or target errors. It uses the saved pass decision or the legacy last-success marker. It does not recompute the verdict against current policy.

Each check contributes once, including repeat measurements of the same host. SOCKS5h and SOCKS5 share one category. Divide the sum of `passed` by the sum of `checks` to pool rows. A simple average of row percentages gives a different weight to each check. Profiles may differ in targets and thresholds. Results describe the released checks and do not estimate the share of unique hosts working today.

For each month and protocol, **every nonempty outcome must span at least ten distinct IPs**. More ports, logins or checks on one IP cannot meet this threshold. IPv4-mapped IPv6 counts with its IPv4 equivalent. If either outcome falls short, the entire row is withheld, including its denominator. No hidden-group totals or counts of exclusions are exported. Missing rows can reflect filtering, suppression or retention. Suppression can bias the observed pass rate.

Only month, protocol, latency bucket and counts leave the data reader. Raw latency values are never stored. Addresses, domains, labels, credentials, exact times, samples, hashes and per-host identifiers are absent. Review before sharing. A small or homogeneous population may be recognizable from other information or from differences between releases. This is aggregate suppression and provides no formal differential privacy guarantee.

## Compare months

The **Month over month** section of `report.html` uses only released rows and released latency histograms. It adds no identifiers, raw values or rows that the privacy rules withhold.

- A comparison pairs the same protocol in **consecutive UTC calendar months** when both rows are released. December and the following January are consecutive.
- A missing or withheld month appears as a gap row, for example `No released row for 2024-02`. Months on either side of a gap are never compared, and protocols are never compared with each other.
- Each pair shows both check counts and their difference, both pass rates as `passed/checks = rate`, and the change in percentage points.
- Rates and changes are computed from exact counts and rounded half to even to 0.1. A change is the difference of unrounded rates, so it can differ by 0.1 from the difference of displayed rates. A nonzero change below 0.1 points appears as `+<0.1 pp` or `-<0.1 pp`, and `0.0 pp` means no change.
- Latency compares the share of measured passed checks below 1,000 ms and the bucket that holds the lower median measured check. A pair is compared only when both months have a released histogram in which every nonempty bucket covers at least ten distinct IPs and at least one passed check has a saved latency. Otherwise the row says it was not compared. No average or exact median is shown, because raw latency is not stored.

Repeated checks of the same hosts are correlated, so the report gives no confidence interval or significance test. Profiles, targets and how often checks ran can change between months. The cutoff always falls on a month boundary and checks that finished on or after it are excluded, so the last month is complete. The earliest month may still cover only part of the month if history began mid-month. Treat a change as a description of two released samples, not as a trend in availability.

## Reproduce the result

Keep the input backup private. Use the same backup, UTC cutoff, Workbench release and Python version with a new output directory. Output order is month then protocol. Files contain no generation timestamp, random identifiers or paths. `dataset.sqlite` is byte-identical between runs with the same SQLite library. The command reads a closed SQLite snapshot in read-only immutable mode, checks its metadata again before writing and runs no migrations.

The reader streams observations, retaining up to ten host identities per outcome and per latency bucket of each group in memory. Memory grows with the number of months and protocols, not with the number of checks. It skips verdicts larger than 512 KiB and bounds SQLite values at 2 MiB. A database error fails the export. Runtime depends on retained history size.
