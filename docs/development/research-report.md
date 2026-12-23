# Export a standalone check report

Create an offline HTML report and an aggregate CSV from saved observations. Optional outputs include a SQLite dataset of released groups and a private CSV of individual measurements. The history export runs no checks. A separate reference mode runs the HTTP checker on built-in synthetic responses. Neither mode opens a vault, resolves hosts or publishes anything.

## Reproduce the offline reference measurements

Run the built-in set in a new local directory, then verify the saved files.

```sh
python -m proxy_workbench research-report --reproduce --output ./reference-run
python -m proxy_workbench research-report --reproduce --verify --output ./reference-run
```

The equivalent module command starts with `python -m proxy_workbench.research_report`.
The fixed set requires only `--output`. The command rejects `--db`, `--before`,
`--measurements` and `--sqlite` in this mode. It never uses a personal proxy,
a saved check profile or a user-supplied target.

The Workbench HTTP checker processes eight fixtures twice, in order, through
HTTPX MockTransport. There is one attempt per input and no network traffic.
The first and last inputs are the unchanged reference. The other cases cover
a same-size replacement, a shorter and a longer body, HTTP 403, HTTP 502
and a simulated connection timeout. The checker applies the HTTP status,
body size and SHA-256 rules to each response. These measurements describe
the behavior of this software on controlled inputs. They cannot reconstruct
addresses from an export or establish how a real proxy performed.

The two passes must agree on every exported value before any files are written.
Timing, timestamps and identifiers are omitted. The `research-fixtures/1`
format is separate from the history export.

| File | Contents |
| --- | --- |
| `protocol.json` | Workbench, Python, SQLite and HTTPX versions, parameters, reference digest and ordered synthetic inputs. Each body is a single byte value repeated the stated number of times. |
| `methodology.md` | Procedure, interpretation and commands to repeat the run. |
| `measurements.csv` | One row per fixture with sequence number, observed HTTP status, counted bytes, outcome, reference verdict, length change and pass flag. |
| `dataset.sqlite` | The same rows in the `measurements` table. Read them with `ORDER BY sequence`. |

The checker caps counted bytes at the reference length. A longer response can
therefore have the same counted size as the original. The length evidence
distinguishes it. A missing status or length change is empty in CSV and NULL
in SQLite. Sequence numbers are positions within this fixed set.

Verification runs the built-in procedure again and compares the exact file
set and bytes, including software versions. It never executes a supplied
protocol or opens supplied SQLite bytes as a database. A match exits with 0,
a changed report with 1. Invalid inputs, unsafe files and failed or inconsistent
measurements exit with 2. Verification leaves the supplied files unchanged.

## Review every stored observation privately

Use a closed current-schema database or a standalone backup without SQLite
journals. Choose a new directory on a local disk. Keep the directory private.
Rare rows, their order and the total count can reveal activity.

```sh
python -m proxy_workbench research-report --all-history --db ./snapshot.sqlite3 --output ./private-history
python -m proxy_workbench research-report --all-history --db ./snapshot.sqlite3 --output ./private-history --verify
```

`history.csv` contains one row per record in `observations`, including repeats,
the current month and unfinished checks. An empty table produces only the header.
Sequence numbers start at 1 in SQLite rowid order for this snapshot. No source
identifier, address, profile name, site, session, credential or error text is
exported. The exporter never contacts a target or tries to reconstruct deleted
observations. It does not open a credential store.

Completed checks need matching endpoint, anonymous access, public collection,
profile, revision and start time. Only public literal addresses with a recognized
protocol qualify. The CSV records UTC start month, protocol (`socks5h` grouped
with `socks5`), saved outcome, rounded latency in milliseconds and request count.
The outcome follows the saved Boolean verdict, with the historical last-success
marker used only when the verdict is absent. Missing or invalid numbers stay blank.

The [history notebook](../../examples/notebooks/history.ipynb) plots pass rates, latency and unknown outcomes with invented data. Keep any private exports and their chart outputs local.

An `unknown` row retains just its sequence, result and a fixed reason.

| Reason | Meaning |
| --- | --- |
| `withheld` | Restricted, malformed, oversized or unmatched evidence |
| `incomplete` | Missing or invalid start or finish time |
| `inconclusive` | No reliable verdict, including cancellation or a target outage |

`methodology.md` records the release, schema, procedure and row count.
`SHA256SUMS` covers the CSV and methodology. Verification regenerates the
entire set from the closed snapshot and compares every byte without overwriting
files. A match exits with 0, differences with 1 and unsafe inputs or read errors
with 2. A match covers the exported fields only. Hidden details cannot be
authenticated from this report.

The private mode excludes `--before`, `--measurements`, `--sqlite` and
`--reproduce`. The usual public report keeps its month cutoff and suppression rules.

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

A successful command exits with 0 and prints the number of released groups. It creates three files plus one for each optional dataset.

| File | Contents |
| --- | --- |
| `report.html` | Check volumes, pass rates and their denominators, followed by month-over-month changes. Open the file by itself in a browser, even without Workbench or a connection. |
| `observations.csv` | One row per released UTC start month and proxy protocol. Columns are `month_utc,protocol,checks,passed,failed`. |
| `methodology.md` | The selection rules, version, cutoff, limitations and command to repeat the analysis. |
| `dataset.sqlite` | Only with `--sqlite`. Released rows and latency histograms of passed checks for SQL tools. |
| `measurements.csv` | Only with `--measurements`. Each qualifying check, including repeats and rare groups. Keep this file private. |

A header-only CSV means no groups met the rules. An unavailable rate is never displayed as zero. Exit status 2 means the export failed. All files are built and checked before the output directory is created. If writing fails, the command removes the files it created and the directory. Correct the problem and run it again.

The options work independently or together. They update the reproduction command and selection notes in `methodology.md`. The HTML report and aggregate CSV remain identical.

## Export individual measurements for private analysis

```sh
python -m proxy_workbench research-report \
  --db ./proxies.sqlite3 \
  --before 2026-01-01 \
  --output ./research-private \
  --measurements
```

**Keep `measurements.csv` separate from any report you share.** It contains the full eligible history before small-group suppression. The rows can reconstruct counts withheld from the aggregate reports. Timing patterns, rare outcomes or auxiliary data can make a check recognizable. A zero count of released groups can coexist with a nonempty measurement file.

The `measurements/1` CSV has six columns.

| Column | Meaning |
| --- | --- |
| `sequence` | Consecutive numbers from 1, in SQLite storage order after filtering. There are no gaps for excluded records. The order can differ from check time or change when the database is rebuilt. |
| `month_utc` | UTC month when the check started, in YYYY-MM format. |
| `protocol` | `http`, `https`, `socks4` or `socks5`. SOCKS5h joins SOCKS5. |
| `result` | `passed` or `failed` from the saved verdict. |
| `latency_ms` | Saved latency from 0 to 86,400,000 ms, rounded to the nearest millisecond with ties to even. A failed check may still have a saved measurement. |
| `requests` | Saved integer request count from 0 to 1,000,000. Zero is distinct from an empty field. |

The last two fields are blank for missing, invalid or out-of-range values. The reader does not interpret strings as numbers or estimate missing values from samples. The CSV omits addresses, hostnames, site names, account, job and profile IDs, per-host hashes, paths, location data, headers, errors and free text. You cannot use its sequence numbers to join repeated checks by host.

The reader writes only those six fields to a temporary file during the scan. It rechecks the input snapshot and the number of measurement rows before creating the output directory. Reserve space for both the temporary CSV and its final copy. Repeating the export with the same database file, cutoff and software versions gives byte-identical output. This reproduces the saved analysis. A fresh network run can produce different observations.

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

The aggregate files contain only month, protocol, latency buckets, counts and derived statistics. Addresses, domains, labels, credentials, exact times, samples, hashes and per-host identifiers are absent. Review before sharing. A small or homogeneous population may be recognizable from other information or from differences between releases. Aggregate suppression provides no formal differential privacy guarantee.

## Compare months

The **Month over month** section of `report.html` uses only released rows and released latency histograms. It adds no identifiers, raw values or rows that the privacy rules withhold.

- A comparison pairs the same protocol in **consecutive UTC calendar months** when both rows are released. December and the following January are consecutive.
- A missing or withheld month appears as a gap row, for example `No released row for 2024-02`. Months on either side of a gap are never compared, and protocols are never compared with each other.
- Each pair shows both check counts and their difference, both pass rates as `passed/checks = rate`, and the change in percentage points.
- Rates and changes are computed from exact counts and rounded half to even to 0.1. A change is the difference of unrounded rates, so it can differ by 0.1 from the difference of displayed rates. A nonzero change below 0.1 points appears as `+<0.1 pp` or `-<0.1 pp`, and `0.0 pp` means no change.
- Latency compares the share of measured passed checks below 1,000 ms and the bucket that holds the lower median measured check. A pair is compared only when both months have a released histogram in which every nonempty bucket covers at least ten distinct IPs and at least one passed check has a saved latency. Otherwise the row says it was not compared. No average or exact median is shown, because raw latency is not stored.

Repeated checks of the same hosts are correlated, so the report gives no confidence interval or significance test. Profiles, targets and how often checks ran can change between months. The cutoff always falls on a month boundary and checks that finished on or after it are excluded, so the last month is complete. The earliest month may still cover only part of the month if history began mid-month. Treat a change as a description of two released samples, not as a trend in availability.

## Verify an existing report

Use the closed snapshot and the same cutoff and options you used for the export. For the private CSV example above, run

```sh
python -m proxy_workbench research-report --verify \
  --db ./proxies.sqlite3 \
  --before 2026-01-01 \
  --output ./research-private \
  --measurements
```

The equivalent module command starts with `python -m proxy_workbench.research_report --verify`. Include `--sqlite` if you originally requested it. Omit both optional flags for a report with just the three standard files. In verification mode, `--output` identifies the existing report directory. Keep other files outside it, including hidden files and the input database.

Verification checks the exact set of filenames and recomputes all expected files using the export rules above. The tool reads only the expected regular files and compares their bytes in blocks of up to 64 KiB. It never runs the saved HTML, opens the supplied dataset as a database or executes a command from the saved methodology. The original report stays untouched. Allow temporary disk space for a recomputed measurement CSV when using `--measurements`.

| Exit code | Meaning |
| --- | --- |
| 0 | All expected files match byte for byte. |
| 1 | The set of files or their contents differ. Check the original cutoff, flags, snapshot and software versions. Keep the original and make any new export in a different directory. |
| 2 | Verification could not complete. Check the command, permissions, input database and report directory. Links, special files and changes during the read can prevent verification. |

Messages omit file contents, paths, record numbers and measurements. Even a single edited byte or deleted CSV line can cause a mismatch. A match establishes only that these outputs can be reproduced. It cannot authenticate the snapshot or prove that the underlying history is identical. For example, removing a check hidden by aggregate suppression can leave an aggregate report unchanged. Use `--measurements` at export and verification time to check the individual rows as well.

## Reproduce the result

Keep the input backup private. Use the same backup, UTC cutoff, Workbench release and Python version with a new output directory. Aggregate rows are ordered by month then protocol. Files contain no generation timestamp, random identifiers or paths. `dataset.sqlite` is byte-identical between runs with the same SQLite library. The command reads a closed SQLite snapshot in read-only immutable mode, checks its metadata again before writing and runs no migrations.

The reader streams observations, retaining up to ten host identities per outcome and per latency bucket of each group in memory. Memory grows with the number of months and protocols, not with the number of checks. It skips verdicts larger than 512 KiB and bounds SQLite values at 2 MiB. A database error fails the export. Runtime depends on retained history size.
