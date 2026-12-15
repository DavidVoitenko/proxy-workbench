# Export a standalone check report

Create an offline HTML report and an aggregate CSV from the same saved observations. This command runs no checks, opens no vault, resolves no hosts and publishes nothing.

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

A successful command exits with 0 and prints the number of released groups. It creates three files.

| File | Contents |
| --- | --- |
| `report.html` | Check volumes, pass rates and their denominators. Open the file by itself in a browser, even without Workbench or a connection. |
| `observations.csv` | One row per released UTC start month and proxy protocol. Columns are `month_utc,protocol,checks,passed,failed`. |
| `methodology.md` | The selection rules, version, cutoff, limitations and command to repeat the analysis. |

A header-only CSV means no groups met the rules. An unavailable rate is never displayed as zero. Exit status 2 means the export failed. Do not rely on partial files after a write error. Correct the problem and choose a new output directory.

## Interpret the sample

Only saved observations from the public collection with a credential-free access and the default consumer revision qualify. The report checks endpoint, profile revision and timestamp consistency. It excludes hostnames, malformed addresses, nonpublic IPs, unfinished checks, inconsistent records and inconclusive run or target errors. It uses the saved pass decision or the legacy last-success marker. It does not recompute the verdict against current policy.

Each check contributes once, including repeat measurements of the same host. SOCKS5h and SOCKS5 share one category. Divide the sum of `passed` by the sum of `checks` to pool rows. A simple average of row percentages gives a different weight to each check. Profiles may differ in targets and thresholds. Results describe the released checks and do not estimate the share of unique hosts working today.

For each month and protocol, **every nonempty outcome must span at least ten distinct IPs**. More ports, logins or checks on one IP cannot meet this threshold. IPv4-mapped IPv6 counts with its IPv4 equivalent. If either outcome falls short, the entire row is withheld, including its denominator. No hidden-group totals or counts of exclusions are exported. Missing rows can reflect filtering, suppression or retention. Suppression can bias the observed pass rate.

Only month, protocol and counts leave the data reader. Addresses, domains, labels, credentials, exact times, samples, hashes and per-host identifiers are absent. Review before sharing. A small or homogeneous population may be recognizable from other information or from differences between releases. This is aggregate suppression and provides no formal differential privacy guarantee.

## Reproduce the result

Keep the input backup private. Use the same backup, UTC cutoff, Workbench release and Python version with a new output directory. Output order is month then protocol. Files contain no generation timestamp, random identifiers or paths. The command reads a closed SQLite snapshot in read-only immutable mode, checks its metadata again before writing and runs no migrations.

The reader streams observations, retaining up to ten host identities per outcome per group in memory. It skips verdicts larger than 512 KiB and bounds SQLite values at 2 MiB. A database error fails the export. Runtime depends on retained history size.
